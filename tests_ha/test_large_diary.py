"""Reading a diary near its limit must not copy it: copies block the event loop."""

from __future__ import annotations

from copy import deepcopy as real_deepcopy
from unittest.mock import patch

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import async_update_entity
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker import commands, model, storage as storage_module
from custom_components.ha_baby_tracker.const import DOMAIN

COUNT = 9000


async def _setup(hass: HomeAssistant, hass_storage) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Ola", data={CONF_NAME: "Ola"}, unique_id="ola")
    now = int(dt_util.utcnow().timestamp() * 1000)
    rows = [{"id": f"r{i}", "type": "wet", "time": "08:00", "notes": "", "timestamp": now - (COUNT - i) * 3_780_000}
            for i in range(COUNT)]
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1, "minor_version": 1, "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {"diapers": rows, "feeding": [{**row, "type": "bottle", "amount": "60"} for row in rows]},
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class _Copies:
    """Count records passed to deepcopy in the integration."""

    def __init__(self) -> None:
        self.records = 0

    def __call__(self, value, *args):
        def size(item):
            if isinstance(item, list):
                return len(item)
            return sum(map(size, item.values())) if isinstance(item, dict) else 0
        self.records += size(value)
        return real_deepcopy(value, *args)


def _counting(copies: _Copies):
    return (patch.object(storage_module, "deepcopy", copies), patch.object(model, "deepcopy", copies),
            patch.object(commands, "deepcopy", copies))


async def test_get_data_returns_a_detached_reply_without_copying_the_diary(
    hass: HomeAssistant, hass_storage, hass_ws_client
) -> None:
    entry = await _setup(hass, hass_storage)
    storage = hass.data[DOMAIN]["stores"][entry.entry_id]
    saved = await storage.async_get_state()
    client = await hass_ws_client(hass)
    copies = _Copies()
    first, second, third = _counting(copies)
    with first, second, third:
        await client.send_json_auto_id(
            {"type": f"{DOMAIN}/get_data", "entry_id": entry.entry_id, "category": "diapers"})
        reply = await client.receive_json()
        user = (await hass.auth.async_get_users())
        admin = next(item for item in user if item.is_admin and item.is_active)
        direct = await commands.BabyCommands(hass, storage).get_data(commands.Actor(admin.id), "diapers")
    assert copies.records == 0
    assert reply["success"] and reply["result"]["data"] == saved["diapers"] == direct["data"]
    # Changing a reply never reaches the saved diary.
    direct["data"][0]["type"] = "changed"
    direct["data"].clear()
    assert await storage.async_get_state() == saved


async def test_entity_refresh_reads_without_copying_and_a_reader_keeps_its_snapshot(
    hass: HomeAssistant, hass_storage
) -> None:
    entry = await _setup(hass, hass_storage)
    storage = hass.data[DOMAIN]["stores"][entry.entry_id]
    entities = [state.entity_id for state in hass.states.async_all(("sensor", "binary_sensor", "switch"))]
    assert len(entities) >= 7
    before = {entity_id: hass.states.get(entity_id).state for entity_id in entities}
    copies = _Copies()
    first, second, third = _counting(copies)
    with first, second, third:
        for entity_id in entities:
            await async_update_entity(hass, entity_id)
    assert copies.records == 0
    assert {key for key in entities if hass.states.get(key).state == "unavailable"} == set()
    assert {key: value for key, value in before.items() if "since" not in key} == {
        key: hass.states.get(key).state for key in entities if "since" not in key}

    # A write replaces the saved state, so a reader never sees a half-made change.
    snapshot = await storage.async_read_state()
    copy = real_deepcopy(snapshot)
    saved = await storage.async_add_entry("diapers", {"type": "dirty", "time": "09:00"})
    await storage.async_update_entry("diapers", saved["id"], {"notes": "later"})
    await storage.async_start_timer("sleep", start_ms=1_700_000_000_000)
    await storage.async_delete_entry("diapers", "r0")
    assert snapshot == copy
    assert await storage.async_read_state() is not snapshot
