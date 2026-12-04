"""Repairs issue for a stale card copy and the backend version handshake."""

from __future__ import annotations

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import CARD_URL, DOMAIN, VERSION
from custom_components.ha_baby_tracker.frontend import ISSUE_LEGACY_RESOURCE


async def _resources(hass: HomeAssistant):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data["lovelace"].resources
    await resources.async_load()
    resources.loaded = True
    return resources


async def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Demo", data={CONF_NAME: "Demo"}, unique_id="demo")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_old_card_copy_raises_repair_until_removed(hass: HomeAssistant) -> None:
    resources = await _resources(hass)
    old = await resources.async_create_item({"res_type": "module", "url": "/local/ha-baby-tracker.js?v=4.2.0"})
    entry = await _entry(hass)

    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE)
    assert issue is not None and issue.active
    assert issue.translation_key == ISSUE_LEGACY_RESOURCE
    assert issue.severity == ir.IssueSeverity.WARNING
    assert issue.translation_placeholders["urls"] == "/local/ha-baby-tracker.js?v=4.2.0"
    # The foreign copy is preserved (the user decides), so ours is not added.
    assert [item["url"] for item in resources.async_items()] == [old["url"]]

    await resources.async_delete_item(old["id"])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE) is None
    assert [item["url"] for item in resources.async_items()] == [f"{CARD_URL}?v={VERSION}"]


async def test_own_resource_raises_no_repair(hass: HomeAssistant) -> None:
    await _resources(hass)
    await _entry(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE) is None


async def test_list_children_reports_backend_version(hass, hass_admin_user, hass_ws_client) -> None:
    await _resources(hass)
    entry = await _entry(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/list_children"})
    response = await client.receive_json()
    assert response["success"]
    assert response["result"]["version"] == VERSION
    assert [child["entry_id"] for child in response["result"]["children"]] == [entry.entry_id]
