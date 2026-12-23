"""What an open card can rely on after a reload or a change of its user's rights."""

from __future__ import annotations

from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.ha_baby_tracker.const import DOMAIN, EVENT_ENTRY_ADDED, SIGNAL_CHILDREN_CHANGED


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


def _signals(hass: HomeAssistant) -> int:
    return len(hass.data.get("dispatcher", {}).get(SIGNAL_CHILDREN_CHANGED, {}))


async def _subscribe(client) -> int:
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    reply = await client.receive_json()
    assert reply["success"]
    return reply["id"]


async def _children(client) -> list[str]:
    await client.send_json_auto_id({"type": f"{DOMAIN}/list_children"})
    return [child["entry_id"] for child in (await client.receive_json())["result"]["children"]]


async def test_child_changes_reach_open_cards_but_no_automation(hass: HomeAssistant, hass_ws_client) -> None:
    """The public event stays for records: an automation without a category filter must not run."""
    first = await _setup(hass)
    assert await async_setup_component(hass, "automation", {"automation": {
        "alias": "Every event", "triggers": [{"trigger": "event", "event_type": EVENT_ENTRY_ADDED}],
        "actions": [{"event": "automation_ran"}]}})
    await hass.async_block_till_done()
    ran = async_capture_events(hass, "automation_ran")
    card, other = await hass_ws_client(hass), await hass_ws_client(hass)
    before = (hass.bus.async_listeners().get(EVENT_ENTRY_ADDED), _signals(hass))
    subscribed = await _subscribe(card)

    async def told() -> None:
        notice = await card.receive_json(timeout=5)
        # The category alone: neither the child nor what happened to it.
        assert notice["event"] == {"data": {"category": "access_policy"}}
        await hass.async_block_till_done()
        assert ran == []

    entry = MockConfigEntry(domain=DOMAIN, title="Second", data={CONF_NAME: "Second"}, unique_id="second")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await told()
    assert await _children(other) == [first.entry_id, entry.entry_id]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await told()
    assert await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await told()
    assert await _children(other) == [first.entry_id]
    assert await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await told()
    assert await _children(other) == [first.entry_id, entry.entry_id]
    await hass.config_entries.async_remove(entry.entry_id)
    await told()
    assert await _children(other) == [first.entry_id]
    # Exactly one notice each time; a record still runs the automation.
    await other.send_json_auto_id(_add(first))
    assert (await other.receive_json())["success"]
    assert (await card.receive_json(timeout=5))["event"]["data"]["category"] == "diapers"
    await hass.async_block_till_done()
    assert len(ran) == 1

    await card.send_json_auto_id({"type": "unsubscribe_events", "subscription": subscribed})
    assert (await card.receive_json())["success"]
    assert (hass.bus.async_listeners().get(EVENT_ENTRY_ADDED), _signals(hass)) == before
    # Closing the connection leaves nothing behind either.
    await _subscribe(card)
    await card.close()
    await hass.async_block_till_done()
    assert (hass.bus.async_listeners().get(EVENT_ENTRY_ADDED), _signals(hass)) == before


async def test_an_unloaded_child_is_reported_only_when_it_is_back(hass: HomeAssistant, hass_ws_client) -> None:
    entry = await _setup(hass)
    client, told = await hass_ws_client(hass), []
    async_dispatcher_connect(hass, SIGNAL_CHILDREN_CHANGED, lambda: told.append(1))
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert told == []
    # An unloaded child is not a refusal: the card may keep it for a moment.
    await client.send_json_auto_id({"type": f"{DOMAIN}/get_data", "entry_id": entry.entry_id, "category": "diapers"})
    assert (await client.receive_json())["error"]["code"] == "invalid_payload"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert told == [1]
    assert await _children(client) == [entry.entry_id]
