"""The diary, access and retained files on a real disk, through Home Assistant's real Store.

Home Assistant lists ``.storage`` once, at its start: a file put back later is
"not there" for ``Store.async_load``, and a file that is not JSON is set aside
as ``.corrupt.*`` and also answers None. Neither may become an empty diary that
the next save writes over the user's file.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import instance_id, issue_registry as ir, storage
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ha_baby_tracker import retained
from custom_components.ha_baby_tracker.const import DOMAIN
from custom_components.ha_baby_tracker.retained import async_discard_retained

ENTRY = "child-one"
OLD = {"id": "old", "type": "wet", "time": "08:00", "timestamp": 1_760_000_000_000}
NEW = {"type": "dirty", "time": "09:00", "timestamp": 1_760_003_600_000}
SIDES = ("running", "restarted")
DENIED = pytest.param("denied", marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file"))


@pytest.fixture
def hass_storage():
    """No mocked storage: these tests read and write real files."""
    yield {}


@pytest.fixture
def disk(hass, tmp_path):
    folder = tmp_path / ".storage"
    folder.mkdir()
    hass.config.config_dir = str(tmp_path)

    class Disk:
        path = folder

        async def start(self):
            """What Home Assistant does once at start: list the folder."""
            for key in [key for key in hass.data if "storage_manager" in str(key)]:
                hass.data.pop(key)
            await storage.get_internal_store_manager(hass).async_initialize()

        def file(self, suffix="", entry=ENTRY):
            return folder / f"{DOMAIN}.{entry}{suffix}"

        def write(self, kind, suffix="", data=None, entry=ENTRY):
            path = self.file(suffix, entry)
            data = {"diapers": [OLD]} if data is None else data
            body = json.dumps({"version": 99 if kind == "newer" else 1, "minor_version": 1, "key": path.name, "data": data})
            path.write_text('{"version": 1, "data": {"diapers": [' if kind == "damaged" else body)
            if kind == "denied":
                path.chmod(0)
            return path

        def bodies(self):
            """Everything on the disk, to prove that nothing got lost."""
            found = {}
            for path in folder.iterdir():
                mode = path.stat().st_mode
                path.chmod(0o600)
                found[path.name] = path.read_text()
                path.chmod(mode)
            return found

    return Disk()


async def put(disk, side, kind, **kwargs):
    if side == "running":
        await disk.start()
    path = disk.write(kind, **kwargs)
    body = disk.bodies()[path.name]
    if side == "restarted":
        await disk.start()
    return path, body


def child(hass, entry=ENTRY, **data):
    item = MockConfigEntry(domain=DOMAIN, title="QA", entry_id=entry, unique_id=entry, data={"name": "QA", **data},
                           options={"show_panel": False})
    item.add_to_hass(hass)
    return item


async def setup(hass, item):
    await hass.config_entries.async_setup(item.entry_id)
    await hass.async_block_till_done()
    return item.state


async def ask(client, command, **data):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **data})
    return await client.receive_json()


async def ids(client, entry=ENTRY):
    reply = await ask(client, "get_data", entry_id=entry, category="diapers")
    return [row["id"] for row in reply["result"]["data"]] if reply["success"] else reply["error"]


def kept(disk, body):
    return body in disk.bodies().values()


@pytest.mark.parametrize("side", SIDES)
async def test_no_file_is_an_empty_diary(hass, disk, hass_ws_client, side):
    await disk.start()
    item = child(hass)
    assert await setup(hass, item) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    assert await ids(client) == []
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    if side == "restarted":
        await disk.start()
    assert await hass.config_entries.async_reload(ENTRY)
    assert len(await ids(client)) == 1


@pytest.mark.parametrize("side", SIDES)
async def test_a_good_file_is_read_written_reloaded_and_kept(hass, disk, hass_ws_client, side):
    await put(disk, side, "good")
    item = child(hass)
    assert await setup(hass, item) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    assert await ids(client) == ["old"]
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    assert '"old"' in disk.file().read_text()
    assert await hass.config_entries.async_reload(ENTRY)
    assert len(await ids(client)) == 2


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind", ["damaged", "newer", DENIED])
async def test_an_unreadable_file_is_an_error_not_an_empty_diary(hass, disk, hass_ws_client, side, kind):
    path, body = await put(disk, side, kind)
    item = child(hass)
    state = await setup(hass, item)
    client = await hass_ws_client(hass)
    assert state is ConfigEntryState.SETUP_RETRY and item.reason
    # The card is served and asks: it gets the reason instead of "no child".
    listed = (await ask(client, "list_children"))["result"]
    assert listed["children"] == []
    [told] = listed["unreadable"]
    assert (told["entry_id"], told["reason"]) == (ENTRY, "damaged" if kind == "damaged" else "unreadable")
    assert "QA" in told["message"]["en"] and "QA" in told["message"]["pl"]
    # Nothing can be written over it, and a reload changes nothing.
    assert not (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    await hass.config_entries.async_reload(ENTRY)
    assert item.state is ConfigEntryState.SETUP_RETRY
    assert kept(disk, body)
    # A good copy put back works with "Reload", without a restart.
    if path.exists():
        path.chmod(0o600)
    disk.write("good")
    assert await hass.config_entries.async_reload(ENTRY)
    assert await ids(client) == ["old"]
    assert (await ask(client, "list_children"))["result"]["unreadable"] == []


@pytest.mark.parametrize("side", SIDES)
async def test_after_the_repairs_notice_a_damaged_diary_starts_empty(hass, disk, side):
    _path, body = await put(disk, side, "damaged")
    item = child(hass)
    assert await setup(hass, item) is ConfigEntryState.SETUP_RETRY
    [issue] = [key for key in ir.async_get(hass).issues if key[0] == "homeassistant" and "storage_corruption" in key[1]]
    ir.async_delete_issue(hass, *issue)  # what "Submit" does in Settings > System > Repairs
    assert await hass.config_entries.async_reload(ENTRY)
    assert item.state is ConfigEntryState.LOADED and kept(disk, body)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind", ["good", "damaged", "newer", DENIED])
async def test_remove_the_child_and_add_it_again(hass, disk, hass_ws_client, side, kind):
    _path, body = await put(disk, side, kind)
    item = child(hass)
    await setup(hass, item)
    client = await hass_ws_client(hass)
    await hass.config_entries.async_remove(ENTRY)
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    if kind == "good":
        assert result["step_id"] == "restore"
        diary = next(iter(json.loads(disk.file(entry="retained").read_text())["data"]["diaries"]))
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"diary": diary})
    else:
        assert result["step_id"] == "user" and kept(disk, body)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "QA"})
    await hass.async_block_till_done()
    assert await ids(client, result["result"].entry_id) == (["old"] if kind == "good" else [])
    if kind != "good":
        assert kept(disk, body)


@pytest.mark.parametrize("kind", ["good", "damaged", "newer", DENIED])
async def test_a_file_put_back_under_a_loaded_child(hass, disk, hass_ws_client, kind):
    await disk.start()
    item = child(hass)
    assert await setup(hass, item) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    disk.file().unlink()
    path = disk.write(kind)
    body = disk.bodies()[path.name]
    reply = await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW)
    await hass.async_block_till_done()
    if kind == "good":
        assert reply["success"] and len(await ids(client)) == 2 and "old" in await ids(client)
        return
    assert not reply["success"] and kept(disk, body)
    assert item.state is ConfigEntryState.SETUP_RETRY  # the open card is told at once
    await hass.config_entries.async_unload(ENTRY)  # stops the retries


POLICY = {"schema": 1, "features": {"diapers": {"read": {"mode": "admin"}, "execute": {"mode": "admin"}}}}


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind", ["good", "damaged", "newer", DENIED])
async def test_access_rules(hass, disk, hass_ws_client, hass_read_only_access_token, side, kind):
    path, body = await put(disk, side, kind, suffix=".access", data={"policy": POLICY, "revision": 4})
    disk.write("good")
    item = child(hass)
    await setup(hass, item)
    client = await hass_ws_client(hass)
    access = await ask(client, "get_feature_access", entry_id=ENTRY)
    if kind == "good":
        assert access["result"]["revision"] == 4 and access["result"]["policy"]["features"]["diapers"]["read"]["mode"] == "admin"
    else:
        # Never the open defaults while the real rules cannot be read.
        assert not access["success"] or access["result"]["status"] != "ready"
        household = await hass_ws_client(hass, hass_read_only_access_token)
        assert (await ask(household, "list_children"))["result"]["children"] == []
    saved = await ask(client, "set_feature_access", entry_id=ENTRY, expected_revision=4 if kind == "good" else 0,
                      policy={"schema": 1, "features": {}})
    if kind in ("newer", "denied"):
        assert not saved["success"]
    if kind != "good":
        assert kept(disk, body)


RETAINED = {"diaries": {"kept": {"name": "QA", "date_of_birth": None, "removed_at": "2099-01-01T00:00:00+00:00", "entries": 1,
                                  "source_entry_id": "gone", "data": {"diapers": [OLD]}, "access": None, "issue": True}}}


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind", ["good", "damaged", "newer", DENIED])
async def test_kept_diaries(hass, disk, side, kind):
    _path, body = await put(disk, side, kind, entry="retained", data=RETAINED)
    disk.write("good")
    item = child(hass)
    # Starting a child does not take a file that was put back for a confirmed deletion.
    assert await setup(hass, item) is ConfigEntryState.LOADED
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    if kind == "good":
        assert result["step_id"] == "restore"
    else:
        assert result["step_id"] == "user" and result["errors"] == {"base": "kept_diaries_unreadable"}
    # Another removed child does not replace what is there.
    await hass.config_entries.async_remove(ENTRY)
    await hass.async_block_till_done()
    bodies = "".join(disk.bodies().values())
    assert bodies.count('"old"') >= (2 if kind != "damaged" else 1)
    if kind != "good":
        assert kept(disk, body)


@pytest.mark.parametrize("mark", ["missing", "of another file"])
async def test_a_deletion_confirmed_later_is_honoured_once_its_notice_was_found_on_disk(hass, disk, mark):
    """An update from 5.4.4 writes no mark; a restored full backup brings the mark of another file."""
    await disk.start()
    disk.write("good", entry="retained", data=RETAINED)
    disk.write("good")
    item = child(hass)

    async def restart():
        assert await hass.config_entries.async_unload(ENTRY)
        await disk.start()
        assert await setup(hass, item) is ConfigEntryState.LOADED

    assert await setup(hass, item) is ConfigEntryState.LOADED  # shows the notice of the kept diary
    if mark == "missing":
        disk.file(entry="retained_mark").unlink()
    else:
        disk.write("good", entry="retained_mark", data={"file": [1, 2]})
    await restart()
    issue = (DOMAIN, "retained_diary_kept")
    assert issue in ir.async_get(hass).issues
    # "Submit" in Repairs while Baby Tracker is not loaded.
    await write_registry(hass)
    await restart()
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *issue)
    await write_registry(hass)
    await disk.start()
    assert await setup(hass, item) is ConfigEntryState.LOADED
    assert not disk.file(entry="retained").exists()
    assert issue not in ir.async_get(hass).issues


KEPT = (DOMAIN, "retained_diary_kept")


async def write_registry(hass):
    """Home Assistant writes its issue registry 10 s after a change, during start-up 180 s after.

    The registry of the test instance never writes by itself, so this is that write.
    """
    await storage.Store(hass, 1, ir.STORAGE_KEY, minor_version=2).async_save(ir.async_get(hass)._data_to_save())


async def start_again(hass, disk, item):
    if item.state is ConfigEntryState.LOADED:
        assert await hass.config_entries.async_unload(ENTRY)
    await disk.start()
    assert await setup(hass, item) is ConfigEntryState.LOADED


async def shown_and_written(hass, disk):
    """A kept diary whose notice a start has found in the registry's file."""
    await disk.start()
    disk.write("good", entry="retained", data=RETAINED)
    disk.write("good")
    item = child(hass)
    assert await setup(hass, item) is ConfigEntryState.LOADED
    await write_registry(hass)
    await start_again(hass, disk, item)
    return item


def still_kept(hass, disk):
    return disk.file(entry="retained").exists() and '"kept"' in disk.file(entry="retained").read_text() \
        and KEPT in ir.async_get(hass).issues


async def test_files_copied_to_another_installation_delete_nothing(hass, disk):
    item = await shown_and_written(hass, disk)
    # rsync -a of the diary and its mark: same content and times, but no notice and another installation.
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *KEPT)
    await write_registry(hass)
    with patch.object(instance_id, "async_get", AsyncMock(return_value="another-installation")):
        await start_again(hass, disk, item)
        assert still_kept(hass, disk)


@pytest.mark.parametrize("copy", ["just kept", "just put back"])
async def test_a_notice_lost_by_a_hard_restart_deletes_nothing(hass, disk, copy):
    """The diary and its mark are written at once, the notice 10 s (at start-up 180 s) later."""
    await disk.start()
    item = child(hass)
    if copy == "just kept":
        disk.write("good")
        assert await setup(hass, item) is ConfigEntryState.LOADED
        await hass.config_entries.async_remove(ENTRY)
        await hass.async_block_till_done()
        [diary] = json.loads(disk.file(entry="retained").read_text())["data"]["diaries"]
        item = child(hass)
    else:
        diary = "kept"
        disk.write("good", entry="retained", data=RETAINED)
        disk.write("good")
        assert await setup(hass, item) is ConfigEntryState.LOADED
        assert await hass.config_entries.async_unload(ENTRY)
    issue = (DOMAIN, f"retained_diary_{diary}")
    assert issue in ir.async_get(hass).issues
    ir.async_delete_issue(hass, *issue)  # never reached the registry's file
    await start_again(hass, disk, item)
    assert diary in disk.file(entry="retained").read_text() and issue in ir.async_get(hass).issues


async def test_a_deletion_confirmed_while_not_loaded_is_honoured(hass, disk):
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *KEPT)  # "Submit" in Repairs
    await write_registry(hass)
    for _ in range(2):
        await start_again(hass, disk, item)
        assert not disk.file(entry="retained").exists() and KEPT not in ir.async_get(hass).issues
    assert not disk.file(entry="retained_mark").exists()


@pytest.mark.parametrize("written", [True, False])
async def test_a_deletion_confirmed_after_the_last_child_is_gone(hass, disk, freezer, written):
    """No start loads Baby Tracker then, so the proof is taken in the run that kept the diary."""
    await disk.start()
    disk.write("good")
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    # The registry's own delayed write is held back: the test decides whether it happens.
    with patch.object(type(ir.async_get(hass)), "async_schedule_save"):
        await hass.config_entries.async_remove(ENTRY)
        await hass.async_block_till_done()
        [diary] = json.loads(disk.file(entry="retained").read_text())["data"]["diaries"]
        if written:
            await write_registry(hass)
        freezer.tick(16)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    ir.async_delete_issue(hass, DOMAIN, f"retained_diary_{diary}")  # "Submit", after a restart
    if written:
        await write_registry(hass)
    await disk.start()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    assert disk.file(entry="retained").exists() is not written


def registry_file(disk):
    return disk.path / "repairs.issue_registry"


async def confirmed_while_not_loaded(hass):
    """"Submit" in Repairs without Baby Tracker: the notice goes and Home Assistant writes that."""
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *KEPT)
    await write_registry(hass)


@pytest.mark.parametrize("registry", ["renamed as corrupt", "rewritten without the notice"])
async def test_a_registry_reset_by_home_assistant_deletes_nothing(hass, disk, registry):
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    path = registry_file(disk)
    # Home Assistant found the registry damaged: it renamed it and started with an empty one.
    os.rename(path, f"{path}.corrupt.2026-12-25T00:00:00")
    ir.async_get(hass).issues.clear()
    if registry == "rewritten without the notice":
        await write_registry(hass)
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)
    # The notice is new: a confirmation of it counts again, the old damaged copy does not stand in the way.
    await write_registry(hass)
    await start_again(hass, disk, item)
    await confirmed_while_not_loaded(hass)
    await start_again(hass, disk, item)
    assert not disk.file(entry="retained").exists()


async def test_a_clone_without_the_registry_deletes_nothing(hass, disk):
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    registry_file(disk).unlink()  # core.uuid copied, repairs.issue_registry not
    ir.async_get(hass).issues.clear()
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


@pytest.mark.parametrize("content", [
    None, "not json", '{"version": 1, "data": {"issues": [', '{"version": 1}', '{"data": {"issues": [{}]}}', "[]"],
    ids=["missing", "damaged", "partial", "no data", "another format", "a list"])
async def test_a_registry_file_that_says_nothing_deletes_nothing(hass, disk, content):
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *KEPT)
    registry_file(disk).unlink()
    if content is not None:
        registry_file(disk).write_text(content)
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


async def test_a_file_moved_away_for_one_start_and_back_is_kept(hass, disk):
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    aside = disk.path.parent / "aside"
    os.rename(disk.file(entry="retained"), aside)  # mv keeps mtime and size
    await start_again(hass, disk, item)
    assert KEPT not in ir.async_get(hass).issues  # its notice went with the file
    await write_registry(hass)
    assert await hass.config_entries.async_unload(ENTRY)
    os.rename(aside, disk.file(entry="retained"))
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


async def test_a_confirmation_not_yet_written_to_the_registry_deletes_nothing(hass, disk):
    """A child added within 10 s of "Submit" (during start-up 180 s): the file still has the notice."""
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    ir.async_delete_issue(hass, *KEPT)
    assert KEPT[1] in registry_file(disk).read_text()
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


async def test_a_registry_file_put_back_after_a_start_without_it_deletes_nothing(hass, disk):
    """Home Assistant started without the file, which is back before Baby Tracker loads."""
    item = await shown_and_written(hass, disk)
    assert await hass.config_entries.async_unload(ENTRY)
    aside = disk.path.parent / "registry-aside"
    os.rename(registry_file(disk), aside)
    ir.async_get(hass).issues.clear()  # the start that found no file
    os.rename(aside, registry_file(disk))
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


@pytest.mark.parametrize("files", [
    ("retained",),
    pytest.param(("retained", "retained_mark"), marks=pytest.mark.xfail(
        strict=True, reason="the README says to put back only the diary file")),
], ids=["the diary file", "with its mark"])
async def test_a_deleted_diary_put_back_by_hand_is_kept(hass, disk, files):
    item = await shown_and_written(hass, disk)
    backup = disk.path.parent / "backup"
    backup.mkdir()
    for name in files:
        shutil.copy2(disk.file(entry=name), backup)
    await async_discard_retained(hass, "kept")
    await write_registry(hass)
    assert not disk.file(entry="retained").exists()
    for name in files:
        shutil.copy2(backup / disk.file(entry=name).name, disk.file(entry=name))  # times kept
    await start_again(hass, disk, item)
    assert still_kept(hass, disk)


@pytest.mark.parametrize("choice", ["restore", "new diary"])
async def test_a_restore_chosen_after_a_confirmed_deletion_wins(hass, disk, choice):
    await shown_and_written(hass, disk)
    await hass.config_entries.async_remove(ENTRY)
    await hass.async_block_till_done()
    ir.async_delete_issue(hass, *KEPT)  # "Submit" in Repairs while not loaded
    await write_registry(hass)
    await disk.start()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "restore"
    other = child(hass, entry="child-two", **({"restore_diary": "kept"} if choice == "restore" else {}))
    assert await setup(hass, other) is ConfigEntryState.LOADED
    retained = disk.file(entry="retained").read_text()
    assert '"kept"' not in retained  # restored into the child, or deleted as confirmed
    restored = disk.file(entry="child-two")
    assert (restored.exists() and '"old"' in restored.read_text()) is (choice == "restore")
    assert KEPT not in ir.async_get(hass).issues


async def test_another_child_starting_first_leaves_the_chosen_diary(hass, disk):
    item = await shown_and_written(hass, disk)
    await confirmed_while_not_loaded(hass)
    child(hass, entry="child-two", restore_diary="kept")  # chosen, not set up yet
    await start_again(hass, disk, item)
    assert '"kept"' in disk.file(entry="retained").read_text() or '"old"' in disk.file(entry="child-two").read_text()


async def test_a_notice_of_a_kept_diary_is_not_tied_to_a_child(hass, disk):
    """Home Assistant 2026.12 deletes the issues of a removed config entry: that would read as consent."""
    await disk.start()
    disk.write("good")
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    with patch.object(ir, "async_create_issue", wraps=ir.async_create_issue) as create:
        await hass.config_entries.async_remove(ENTRY)
        await hass.async_block_till_done()
    assert create.called
    assert all("config_entry_id" not in call.kwargs for call in create.call_args_list)


async def test_a_notice_created_during_a_check_gets_all_its_checks(hass, disk):
    await disk.start()
    disk.write("good", entry="retained", data=RETAINED)
    disk.write("good")
    timers = []

    def later(_hass, delay, job):
        timers.append((delay, job))
        return lambda: None

    real = retained._written_notices

    async def during(hass_arg):
        if len(timers) == 1:
            retained._check_later(hass_arg)  # a child was removed meanwhile
        return await real(hass_arg)

    with patch.object(retained, "async_call_later", later):
        assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
        with patch.object(retained, "_written_notices", during):
            await timers[0][1].target(None)
    assert [delay for delay, _job in timers] == [15, 15]


async def test_restore_keeps_the_copy_until_the_access_rules_are_confirmed(hass, disk):
    await disk.start()
    data = {"diaries": {"kept": {**RETAINED["diaries"]["kept"], "access": {"policy": POLICY, "revision": 4}}}}
    disk.write("good", entry="retained", data=data)
    real = storage.Store._async_write_data

    async def fail(self, *args):
        if self.key.endswith(".access"):
            return None  # Home Assistant logs a disk error and raises nothing
        return await real(self, *args)

    item = child(hass, restore_diary="kept")
    with patch.object(storage.Store, "_async_write_data", fail):
        assert await setup(hass, item) is not ConfigEntryState.LOADED
    assert '"kept"' in disk.file(entry="retained").read_text()
    assert await hass.config_entries.async_reload(ENTRY)
    assert json.loads(disk.file(".access").read_text())["data"]["revision"] == 4
    assert '"old"' in disk.file().read_text()


async def test_a_disk_error_is_never_reported_as_saved(hass, disk, hass_ws_client):
    await disk.start()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)

    async def fail(self, *args):
        return None

    with patch.object(storage.Store, "_async_write_data", fail):
        reply = await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW)
    assert not reply["success"] and await ids(client) == []


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind", ["damaged", "newer", DENIED])
async def test_a_diary_with_unreadable_access_rules_is_kept_for_administrators(
        hass, disk, hass_ws_client, hass_read_only_access_token, side, kind):
    path, body = await put(disk, side, kind, suffix=".access", data={"policy": POLICY, "revision": 4})
    disk.write("good")
    await setup(hass, child(hass))
    await hass.config_entries.async_remove(ENTRY)
    await hass.async_block_till_done()
    assert kept(disk, body)
    assert not disk.file().exists(), "the diary is not left behind without a child"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "restore"
    diary = next(iter(json.loads(disk.file(entry="retained").read_text())["data"]["diaries"]))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"diary": diary})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "QA"})
    await hass.async_block_till_done()
    entry = result["result"].entry_id
    admin, household = await hass_ws_client(hass), await hass_ws_client(hass, hass_read_only_access_token)
    assert await ids(admin, entry) == ["old"]
    assert (await ask(household, "list_children"))["result"]["children"] == []
    assert (await ids(household, entry))["code"] == "unauthorized"
    # New rules open it again, by an administrator's decision only.
    assert (await ask(admin, "set_feature_access", entry_id=entry, expected_revision=0,
                      policy={"schema": 1, "features": {}}))["success"]
    assert await ids(household, entry) == ["old"]


async def test_a_file_put_there_during_a_save_is_not_written_over(hass, disk, hass_ws_client):
    await disk.start()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    store = hass.data[DOMAIN]["stores"][ENTRY]

    async def put_back():
        """After the diary was read for this save, before it is written."""
        disk.file().unlink()
        disk.write("good")

    with pytest.raises(ValueError):
        await store.async_add_entry("diapers", dict(NEW), before_save=put_back)
    assert '"old"' in disk.file().read_text()
    assert await ids(client) == ["old"]
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    assert len(await ids(client)) == 2


async def test_a_disabled_child_with_an_unreadable_file_is_told_to_open_cards(hass, disk, hass_ws_client):
    await disk.start()
    disk.write("newer")
    assert await setup(hass, child(hass)) is ConfigEntryState.SETUP_RETRY
    client = await hass_ws_client(hass)
    assert (await ask(client, "subscribe"))["success"]
    from homeassistant.config_entries import ConfigEntryDisabler
    await hass.config_entries.async_set_disabled_by(ENTRY, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    told = await client.receive_json(timeout=2)
    assert told["event"] == {"data": {"category": "access_policy"}}
    assert (await ask(client, "list_children"))["result"]["unreadable"] == []


@pytest.mark.parametrize("rules, hears", [
    (None, True),
    ({feature: {"visible": {"mode": "admin"}} for feature in
      ("feeding", "lactation", "diapers", "sleep", "growth", "history", "export")}, False),
    ("unreadable", False),
])
async def test_only_those_who_may_see_the_child_hear_about_its_file(
        hass, disk, hass_ws_client, hass_read_only_access_token, rules, hears):
    await disk.start()
    disk.write("newer")
    if rules is not None:
        disk.write("newer" if rules == "unreadable" else "good", suffix=".access",
                   data={"policy": {"schema": 1, "features": rules}, "revision": 1})
    assert await setup(hass, child(hass)) is ConfigEntryState.SETUP_RETRY
    admin, household = await hass_ws_client(hass), await hass_ws_client(hass, hass_read_only_access_token)
    [told] = (await ask(admin, "list_children"))["result"]["unreadable"]
    assert "QA" in told["message"]["en"]
    listed = (await ask(household, "list_children"))["result"]["unreadable"]
    assert [item["entry_id"] for item in listed] == ([ENTRY] if hears else [])
    assert [item["message"]["en"] for item in listed] == (
        ["The diary cannot be read. The card tries again by itself."] if hears else [])
    assert "QA" not in json.dumps(listed)
    assert (await ask(household, "list_children", purpose="panel"))["result"]["unreadable"] == []


@pytest.mark.parametrize("data, suffix", [
    ({"diapers": [OLD], "vaccines": [{"id": "secret"}]}, ""),
    ({"diapers": [OLD], "running_timers": {"nap": {"startTime": 1}}}, ""),
    ({"policy": {"schema": 1, "features": {"vaccines": {}}}, "revision": 1}, ".access"),
])
async def test_a_file_with_unknown_data_is_copied_once_before_it_is_written(
        hass, disk, hass_ws_client, caplog, data, suffix):
    await disk.start()
    path = disk.write("good", suffix=suffix, data=data)
    body = path.read_text()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    copies = lambda: [item for item in disk.path.iterdir() if ".before." in item.name]  # noqa: E731
    assert not copies(), "reading alone copies nothing"
    for revision in (1, 2):
        command = ("set_feature_access", {"expected_revision": revision, "policy": {"schema": 1, "features": {}}}) \
            if suffix else ("add_entry", {"category": "diapers", "entry": NEW})
        assert (await ask(client, command[0], entry_id=ENTRY, **command[1]))["success"]
    [copy] = copies()
    assert copy.read_text() == body and copy.stat().st_mode & 0o777 == 0o600
    assert copy.name in caplog.text and "secret" not in caplog.text and "vaccines" not in caplog.text


async def test_a_removed_child_keeps_the_unknown_data_and_a_failed_copy_stops_the_save(hass, disk, hass_ws_client):
    await disk.start()
    body = disk.write("good", data={"diapers": [OLD], "vaccines": [1]}).read_text()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    with patch("custom_components.ha_baby_tracker.safe_store.shutil.copy2", side_effect=OSError("full")):
        assert not (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    assert disk.file().read_text() == body
    # A file deleted after it was read has nothing to copy and does not block saving.
    assert await ids(client) == ["old"]
    disk.file().unlink()
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    disk.write("good", data={"diapers": [OLD], "vaccines": [1]})
    await hass.config_entries.async_remove(ENTRY)
    await hass.async_block_till_done()
    assert kept(disk, body) and not disk.file().exists()


async def test_repeated_failed_saves_leave_one_copy_of_one_file(hass, disk, hass_ws_client, caplog):
    await disk.start()
    body = disk.write("good", data={"diapers": [OLD], "vaccines": [1]}).read_text()
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    copies = lambda: [item for item in disk.path.iterdir() if ".before." in item.name]  # noqa: E731
    with patch("custom_components.ha_baby_tracker.safe_store.SafeStore.async_save", side_effect=OSError("full")):
        for _ in range(3):
            assert not (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
        await hass.config_entries.async_reload(ENTRY)
        assert not (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    [copy] = copies()
    assert copy.read_text() == body and caplog.text.count("An unchanged copy was kept") == 1
    # Another file is another copy.
    disk.file().unlink()
    disk.write("good", data={"diapers": [OLD], "vaccines": [2]})
    assert (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    assert len(copies()) == 2


def _half(path, target):
    """What a full disk leaves behind."""
    with open(target, "w", encoding="utf-8") as file:
        file.write("half")
    raise OSError("full")


async def test_a_half_written_copy_is_not_left_behind(hass, disk, hass_ws_client):
    await disk.start()
    disk.write("good", data={"diapers": [OLD], "vaccines": [1]})
    assert await setup(hass, child(hass)) is ConfigEntryState.LOADED
    client = await hass_ws_client(hass)
    with patch("custom_components.ha_baby_tracker.safe_store.shutil.copy2", side_effect=_half):
        assert not (await ask(client, "add_entry", entry_id=ENTRY, category="diapers", entry=NEW))["success"]
    assert not [item for item in disk.path.iterdir() if ".before." in item.name]
