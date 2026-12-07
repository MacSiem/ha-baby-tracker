"""One card source in a real core: the newer copy wins, no repair, YAML never edited (5.4.2).

Scenarios of the Dashboard (HACS plugin) download next to the integration:
same version (T3), plugin newer (T3a), integration newer (T3b), Remove and
update of the download without a restart (T4/T5/T5a), disabling and removing
the last child (T6), the 5.4.1 repair left in the registry (T10) and YAML (T7).
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import CONF_NAME
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ha_baby_tracker import frontend as card
from custom_components.ha_baby_tracker.const import CARD_URL, CONF_SHOW_PANEL, DOMAIN, PANEL_URL_PATH, VERSION

OWN = f"{CARD_URL}?v={VERSION}"
HACS = "/hacsfiles/ha-baby-tracker/ha-baby-tracker.js?hacstag=1181"
COMMUNITY = "/local/community/ha-baby-tracker/ha-baby-tracker.js"
UNRELATED = "/hacsfiles/other-card/other-card.js"


@pytest.fixture
def config_dir(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    yield tmp_path


@pytest.fixture
def fast_reconcile():
    with patch.object(card, "RECONCILE_DELAY", 0):
        yield


def _plugin(hass, version):
    """Write or remove the Dashboard (HACS plugin) download, as HACS does."""
    path = Path(hass.config.path("www", "community", "ha-baby-tracker", "ha-baby-tracker.js"))
    if version is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"/* HA Tools split — ha-baby-tracker v{version} (2026-12-07) — integration-backed with legacy fallback */\n")


def _shift(delta):
    major, minor, patch_ = (int(part) for part in VERSION.split("."))
    return f"{major}.{minor}.{patch_ + delta}"


def _stored(hass_storage, *items):
    hass_storage["lovelace_resources"] = {"version": 1, "minor_version": 1, "key": "lovelace_resources",
                                          "data": {"items": [{"id": item_id, "type": "module", "url": url}
                                                             for item_id, url in items]}}


def _items(hass):
    return [(item["id"], item["url"]) for item in hass.data["lovelace"].resources.async_items()]


def _issues(hass):
    return [issue_id for (domain, issue_id) in ir.async_get(hass).issues if domain == DOMAIN]


def _extra_modules(hass):
    extra = hass.data.get(frontend.DATA_EXTRA_MODULE_URL)
    return [url for url in (getattr(extra, "urls", extra) or ()) if "ha-baby-tracker" in url]


def _panel_module(hass):
    panel = hass.data.get(frontend.DATA_PANELS, {}).get(PANEL_URL_PATH)
    return panel and panel.config["_panel_custom"]["module_url"]


async def _setup(hass, name="Demo", *, panel=True):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(domain=DOMAIN, title=name, data={CONF_NAME: name},
                            options={CONF_SHOW_PANEL: panel}, unique_id=name.lower())
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _settle(hass):
    # The reconcile runs as a background task after the change notification.
    for _ in range(3):
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_same_version_download_is_switched_in_place_without_repair(hass, config_dir, hass_storage):
    """T3: one resource, the integration's, with the ID HACS created; T6: removal hands it back."""
    _plugin(hass, VERSION)
    _stored(hass_storage, ("hacs", HACS), ("other", UNRELATED))
    entry = await _setup(hass)
    assert _items(hass) == [("hacs", OWN), ("other", UNRELATED)]
    assert _panel_module(hass) == OWN
    assert _extra_modules(hass) == [] and _issues(hass) == []
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _items(hass) == [("hacs", f"{COMMUNITY}?v={VERSION}"), ("other", UNRELATED)]
    assert _issues(hass) == []


async def test_newer_download_keeps_its_resource_and_serves_the_panel(hass, config_dir, hass_storage):
    """T3a: the newer copy wins; the HACS resource stays as HACS set it, the panel imports it."""
    _plugin(hass, _shift(1))
    _stored(hass_storage, ("own", OWN), ("hacs", HACS))
    entry = await _setup(hass)
    assert _items(hass) == [("hacs", HACS)]
    assert _panel_module(hass) == HACS
    assert _extra_modules(hass) == [] and _issues(hass) == []
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _items(hass) == [("hacs", HACS)]


async def test_older_download_is_switched_to_the_integration(hass, config_dir, hass_storage):
    """T3b: the integration is newer; the HACS resource points at it in place. v4.1.4 too."""
    for version in (_shift(-1), "4.1.3"):
        _plugin(hass, version)
        _stored(hass_storage, ("hacs", HACS))
        entry = await _setup(hass)
        assert _items(hass) == [("hacs", OWN)]
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()


async def test_resource_changes_are_followed_without_restart(hass, config_dir, hass_storage, fast_reconcile):
    """T4/T5/T5a: the resource collection listener keeps one source; the panel follows it."""
    _plugin(hass, VERSION)
    _stored(hass_storage, ("hacs", HACS))
    entry = await _setup(hass)
    resources = hass.data["lovelace"].resources
    assert _items(hass) == [("hacs", OWN)]
    # T5a: re-download of the same version; HACS adds its resource again.
    await resources.async_create_item({"res_type": "module", "url": HACS})
    await _settle(hass)
    assert _items(hass) == [("hacs", OWN)]
    # T5: update to a newer version; new file, then HACS adds its resource.
    _plugin(hass, _shift(2))
    await resources.async_create_item({"res_type": "module", "url": HACS + "2"})
    await _settle(hass)
    assert [url for _, url in _items(hass)] == [HACS + "2"]
    assert _panel_module(hass) == HACS + "2"
    # T4: Remove in HACS; files first, then its resource. The integration's comes back at once.
    _plugin(hass, None)
    await resources.async_delete_item(resources.async_items()[0]["id"])
    await _settle(hass)
    assert [url for _, url in _items(hass)] == [OWN]
    assert _panel_module(hass) == OWN
    assert _issues(hass) == [] and _extra_modules(hass) == []
    # After the last child unloads nothing follows any more (the owned resource goes).
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert _items(hass) == []
    await resources.async_create_item({"res_type": "module", "url": HACS})
    await _settle(hass)
    assert [url for _, url in _items(hass)] == [HACS]


async def test_retired_repair_of_5_4_1_is_removed_on_update(hass, config_dir, hass_storage):
    """T10: a 5.4.1 issue is still registered; the update removes it and keeps one resource."""
    _plugin(hass, VERSION)
    _stored(hass_storage, ("hacs", HACS))
    ir.async_create_issue(hass, DOMAIN, "legacy_card_resource", is_fixable=False, is_persistent=False,
                          severity=ir.IssueSeverity.WARNING, translation_key="legacy_card_resource",
                          translation_placeholders={"urls": HACS, "card_url": CARD_URL})
    assert _issues(hass) == ["legacy_card_resource"]
    await _setup(hass)
    assert _issues(hass) == []
    assert _items(hass) == [("hacs", OWN)]


async def test_disabling_the_last_child_hands_the_card_back(hass, config_dir, hass_storage):
    _plugin(hass, VERSION)
    _stored(hass_storage, ("hacs", HACS))
    first = await _setup(hass, "Demo A")
    second = await _setup(hass, "Demo B")
    assert _items(hass) == [("hacs", OWN)]
    assert await hass.config_entries.async_set_disabled_by(first.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _items(hass) == [("hacs", OWN)], "another child still serves the card"
    assert await hass.config_entries.async_set_disabled_by(second.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _items(hass) == [("hacs", f"{COMMUNITY}?v={VERSION}")]
    assert PANEL_URL_PATH not in hass.data.get(frontend.DATA_PANELS, {})
    assert await hass.config_entries.async_set_disabled_by(second.entry_id, None)
    await hass.async_block_till_done()
    assert _items(hass) == [("hacs", OWN)]


async def test_disabling_without_the_download_removes_a_switched_resource(hass, config_dir, hass_storage):
    _stored(hass_storage, ("switched", OWN), ("other", UNRELATED))
    entry = await _setup(hass)
    assert await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _items(hass) == [("other", UNRELATED)]


async def test_removing_one_of_two_children_keeps_the_card(hass, config_dir, hass_storage):
    _stored(hass_storage, ("switched", OWN))
    first = await _setup(hass, "Demo A")
    await _setup(hass, "Demo B")
    assert await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    assert _items(hass) == [("switched", OWN)]


async def test_removing_the_last_child_removes_a_switched_resource(hass, config_dir, hass_storage):
    _stored(hass_storage, ("switched", OWN), ("other", UNRELATED))
    entry = await _setup(hass)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _items(hass) == [("other", UNRELATED)]


async def test_a_copy_at_another_path_is_left_to_the_administrator(hass, config_dir, hass_storage):
    manual = "/local/my-cards/ha-baby-tracker.js"
    _stored(hass_storage, ("manual", manual))
    entry = await _setup(hass)
    assert _items(hass) == [("manual", manual)], "nothing is added next to the administrator's copy"
    assert _panel_module(hass) == manual, "the panel imports the copy the dashboards load"
    assert _issues(hass) == [] and _extra_modules(hass) == []
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _items(hass) == [("manual", manual)]


async def _yaml(hass, *urls):
    assert await async_setup_component(hass, "lovelace", {"lovelace": {
        "mode": "yaml", "resources": [{"url": url, "type": "module"} for url in urls]}})


async def test_yaml_without_the_card_gets_the_module_and_no_repair(hass, config_dir):
    """T7a: YAML is never edited; the integration adds its module."""
    await _yaml(hass)
    entry = await _setup(hass)
    modules = _extra_modules(hass)
    assert len(modules) == 1 and modules[0].startswith(OWN)
    assert _panel_module(hass) == modules[0]
    assert _issues(hass) == []
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _extra_modules(hass) == [] and _issues(hass) == []


async def test_yaml_dashboard_download_is_followed_on_disk(hass, config_dir, fast_reconcile):
    """T7: YAML lists the Dashboard download; removing it brings the module without a restart."""
    _plugin(hass, VERSION)
    await _yaml(hass, COMMUNITY)
    await _setup(hass)
    assert _extra_modules(hass) == [] and _issues(hass) == []
    assert _panel_module(hass) == COMMUNITY
    _plugin(hass, None)
    async_fire_time_changed(hass, dt_util.utcnow() + card.YAML_RECHECK_INTERVAL)
    await _settle(hass)
    assert len(_extra_modules(hass)) == 1
    assert _panel_module(hass) == _extra_modules(hass)[0]
    _plugin(hass, VERSION)
    async_fire_time_changed(hass, dt_util.utcnow() + 2 * card.YAML_RECHECK_INTERVAL)
    await _settle(hass)
    assert _extra_modules(hass) == []
    assert [item["url"] for item in hass.data["lovelace"].resources.async_items()] == [COMMUNITY]
