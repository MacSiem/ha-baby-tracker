"""What an open card can rely on after a reload or a change of its user's rights."""

from __future__ import annotations

from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import DOMAIN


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
    notice = await card.receive_json(timeout=5)
    assert notice["type"] == "event" and notice["event"]["data"]["category"] == "diapers"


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
