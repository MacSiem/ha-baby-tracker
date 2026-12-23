"""The diary, access and retained files on a real disk, through Home Assistant's real Store.

Home Assistant lists ``.storage`` once, at its start: a file put back later is
"not there" for ``Store.async_load``, and a file that is not JSON is set aside
as ``.corrupt.*`` and also answers None. Neither may become an empty diary that
the next save writes over the user's file.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir, storage
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import DOMAIN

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
