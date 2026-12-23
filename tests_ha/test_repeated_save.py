"""A save whose reply was lost can be repeated: the same record id is stored once."""

from __future__ import annotations

import pytest
from homeassistant.core import callback
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import DOMAIN, EVENT_ENTRY_ADDED

ENTRY = "child-one"
WET = {"id": "own-1", "type": "wet", "time": "10:00", "notes": "text", "timestamp": 1766484000000}


@pytest.fixture
async def ws(hass, hass_ws_client):
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, title="QA", entry_id=ENTRY, data={"name": "QA"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(ENTRY)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    events = []
    hass.bus.async_listen(EVENT_ENTRY_ADDED, callback(lambda event: events.append(event.data["category"])))

    async def ask(command, **data):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", "entry_id": ENTRY, **data})
        reply = await client.receive_json()
        await hass.async_block_till_done()
        return reply

    async def rows(category="diapers"):
        return (await ask("get_data", category=category))["result"]["data"]

    ask.rows, ask.events = rows, events
    return ask


async def test_the_same_form_twice_is_one_record_and_one_event(ws):
    for _ in range(3):
        assert (await ws("add_entry", category="diapers", entry=WET))["result"]["entry"] == WET
    assert await ws.rows() == [WET] and ws.events == ["diapers"]


async def test_a_linked_pair_is_repeated_as_one(ws, hass):
    pair = [{"category": "feeding", "entry": {**WET, "type": "breast", "amount": "15 min", "linkedId": "l"}},
            {"category": "lactation", "entry": {**WET, "type": "breastfeed", "linkedId": "l"}}]
    first = (await ws("add_entries", entries=pair))["result"]["entries"]
    assert not any("existing" in item for item in first)
    # Also after a reload, when nothing is in memory any more.
    assert await hass.config_entries.async_reload(ENTRY)
    again = (await ws("add_entries", entries=pair))["result"]["entries"]
    assert [item["entry"] for item in again] == [item["entry"] for item in first]
    assert all(item["existing"] for item in again)
    assert len(await ws.rows("feeding")) == len(await ws.rows("lactation")) == 1
    assert sorted(ws.events) == ["feeding", "lactation"]


async def test_other_content_under_the_same_id_is_refused(ws):
    assert (await ws("add_entry", category="diapers", entry=WET))["success"]
    changed = {**WET, "notes": "corrected"}
    for command, data in (("add_entry", {"category": "diapers", "entry": changed}),
                          ("add_entries", {"entries": [{"category": "sleep", "entry": WET},
                                                       {"category": "diapers", "entry": changed}]})):
        reply = await ws(command, **data)
        assert not reply["success"] and reply["error"]["code"] == "id_in_use"
    assert await ws.rows() == [WET] and await ws.rows("sleep") == [], "nothing of a refused form is saved"
    # An edit goes through update_entry, and a late repeat does not undo it.
    assert (await ws("update_entry", category="diapers", record_id="own-1", entry={"notes": "corrected"}))["success"]
    assert (await ws("add_entry", category="diapers", entry=WET))["error"]["code"] == "id_in_use"
    assert [row["notes"] for row in await ws.rows()] == ["corrected"]


async def test_a_record_deleted_meanwhile_is_saved_again_when_asked(ws):
    for _ in range(2):
        assert (await ws("add_entry", category="diapers", entry=WET))["success"]
        assert await ws.rows() == [WET]
        assert (await ws("delete_entry", category="diapers", record_id="own-1"))["result"]["deleted"]
        assert await ws.rows() == []


async def test_without_an_id_every_save_is_a_new_record(ws, hass):
    """An older card kept in a browser, actions and buttons."""
    plain = {key: value for key, value in WET.items() if key != "id"}
    for entry in (plain, plain, {**plain, "id": ""}, {**plain, "id": None}):
        assert (await ws("add_entry", category="diapers", entry=entry))["result"]["entry"]["id"]
    assert (await ws("add_entries", entries=[{"category": "diapers", "entry": plain}]))["success"]
    assert len({row["id"] for row in await ws.rows()}) == 5 and len(ws.events) == 5
