"""No migration repair: the card source is settled automatically (5.4.2).

The 5.3-5.4.1 issue ``legacy_card_resource`` is deleted on start-up; a card
copy at any other path stays the administrator's and raises nothing.
"""

from __future__ import annotations

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import CARD_URL, DOMAIN, VERSION

ISSUE_LEGACY_RESOURCE = "legacy_card_resource"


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


async def test_other_card_copy_is_left_alone_without_a_repair(hass: HomeAssistant) -> None:
    resources = await _resources(hass)
    old = await resources.async_create_item({"res_type": "module", "url": "/local/ha-baby-tracker.js?v=4.2.0"})
    entry = await _entry(hass)

    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE) is None
    # The administrator's own copy loads the card; nothing is added or changed.
    assert [item["url"] for item in resources.async_items()] == [old["url"]]

    await resources.async_delete_item(old["id"])
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE) is None
    assert [item["url"] for item in resources.async_items()] == [f"{CARD_URL}?v={VERSION}"]


async def test_issue_left_by_5_4_1_is_deleted_on_start(hass: HomeAssistant) -> None:
    await _resources(hass)
    ir.async_create_issue(
        hass, DOMAIN, ISSUE_LEGACY_RESOURCE, is_fixable=False, is_persistent=False,
        severity=ir.IssueSeverity.WARNING, translation_key=ISSUE_LEGACY_RESOURCE,
        translation_placeholders={"urls": "/local/ha-baby-tracker.js", "card_url": CARD_URL},
    )
    await _entry(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_LEGACY_RESOURCE) is None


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
