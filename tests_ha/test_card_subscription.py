"""What an open card can rely on after a reload or a change of its user's rights."""

from __future__ import annotations

from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.ha_baby_tracker.const import DOMAIN, EVENT_ENTRY_ADDED


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Ola", data={CONF_NAME: "Ola"}, unique_id="ola")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _add(entry: MockConfigEntry) -> dict:
    return {"type": f"{DOMAIN}/add_entry", "entry_id": entry.entry_id, "category": "diapers",
            "entry": {"type": "wet", "time": "08:00"}}


async def test_subscription_outlives_a_reload_of_the_integration(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    card, other = await hass_ws_client(hass), await hass_ws_client(hass)
    await card.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await card.receive_json())["success"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await other.send_json_auto_id(_add(entry))
    assert (await other.receive_json())["success"]
    # First the child that is back, then its new record.
    notices = [await card.receive_json(timeout=5) for _ in range(2)]
    assert [notice["event"]["data"]["category"] for notice in notices] == ["access_policy", "diapers"]


async def test_rights_changed_in_home_assistant_apply_to_the_next_command(hass: HomeAssistant, hass_ws_client) -> None:
    """The open connection gets no notice, but the server refuses at once."""
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    read = {"type": f"{DOMAIN}/get_data", "entry_id": entry.entry_id, "category": "diapers"}
    await client.send_json_auto_id(_add(entry))
    assert (await client.receive_json())["success"]
    user = next(item for item in await hass.auth.async_get_users() if item.is_admin and not item.system_generated)
    await hass.auth.async_update_user(user, group_ids=[GROUP_ID_READ_ONLY])
    await client.send_json_auto_id(_add(entry))
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
    await client.send_json_auto_id(read)
    assert len((await client.receive_json())["result"]["data"]) == 1
    await hass.auth.async_update_user(user, group_ids=[])
    await client.send_json_auto_id(read)
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def _children(client) -> list[str]:
    await client.send_json_auto_id({"type": f"{DOMAIN}/list_children"})
    return [child["entry_id"] for child in (await client.receive_json())["result"]["children"]]


async def test_open_cards_are_told_when_a_child_is_disabled_enabled_or_removed(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    card, other = await hass_ws_client(hass), await hass_ws_client(hass)
    await card.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await card.receive_json())["success"]

    async def told() -> None:
        notice = await card.receive_json(timeout=5)
        # The category alone: neither the child nor what happened to it.
        assert notice["event"] == {"data": {"category": "access_policy"}}

    assert await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await told()
    assert await _children(other) == []
    assert await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await told()
    assert await _children(other) == [entry.entry_id]
    await hass.config_entries.async_remove(entry.entry_id)
    await told()
    assert await _children(other) == []


async def test_a_reload_reports_the_child_only_when_it_is_back(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    client, events = await hass_ws_client(hass), async_capture_events(hass, EVENT_ENTRY_ADDED)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []
    # An unloaded child is not a refusal: the card may keep it for a moment.
    await client.send_json_auto_id({"type": f"{DOMAIN}/get_data", "entry_id": entry.entry_id, "category": "diapers"})
    assert (await client.receive_json())["error"]["code"] == "invalid_payload"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert [event.data for event in events] == [
        {"entry_id": entry.entry_id, "category": "access_policy", "operation": "policy"}]
    assert await _children(client) == [entry.entry_id]
