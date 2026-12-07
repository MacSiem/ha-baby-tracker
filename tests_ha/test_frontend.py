"""Baby Tracker UI registration with multiple entries in Home Assistant."""

from __future__ import annotations

from homeassistant.components import frontend
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import (
    CARD_URL,
    CONF_SHOW_PANEL,
    DOMAIN,
    PANEL_URL_PATH,
    VERSION,
)


async def _setup(hass: HomeAssistant, name: str = "Demo", *, panel: bool = False) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(
        domain=DOMAIN, title=name, data={CONF_NAME: name},
        options={CONF_SHOW_PANEL: panel}, unique_id=name.lower(),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_first_child_gets_one_resource_and_no_sidebar_by_default(hass: HomeAssistant) -> None:
    await _setup(hass)
    resources = list(hass.data["lovelace"].resources.async_items())
    assert [(item["url"], item["type"]) for item in resources] == [
        (f"{CARD_URL}?v={VERSION}", "module")
    ]
    assert PANEL_URL_PATH not in hass.data[frontend.DATA_PANELS]


async def test_opted_in_panel_is_policy_filtered_and_has_no_child_data(hass: HomeAssistant) -> None:
    await _setup(hass, panel=True)
    panel = hass.data[frontend.DATA_PANELS][PANEL_URL_PATH]
    assert panel.require_admin is False
    assert set(panel.config) == {"_panel_custom"}
    assert panel.config["_panel_custom"]["name"] == "ha-baby-tracker"


async def test_enabling_option_registers_panel_after_entry_reload(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_SHOW_PANEL: True})
    await hass.async_block_till_done()
    assert hass.data[frontend.DATA_PANELS][PANEL_URL_PATH].require_admin is False


async def test_second_child_keeps_single_resource_and_panel_until_last_unload(hass: HomeAssistant) -> None:
    first = await _setup(hass, "Demo A", panel=True)
    second = await _setup(hass, "Demo B", panel=True)
    assert len(list(hass.data["lovelace"].resources.async_items())) == 1
    assert await hass.config_entries.async_unload(first.entry_id)
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]
    assert len(list(hass.data["lovelace"].resources.async_items())) == 1
    assert await hass.config_entries.async_unload(second.entry_id)
    assert PANEL_URL_PATH not in hass.data[frontend.DATA_PANELS]
    assert list(hass.data["lovelace"].resources.async_items()) == []


async def test_hacs_resource_without_a_newer_download_is_switched_in_place(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data["lovelace"].resources
    await resources.async_load()
    resources.loaded = True
    hacs_url = "/hacsfiles/ha-baby-tracker/ha-baby-tracker.js?hacstag=1"
    created = await resources.async_create_item({"res_type": "module", "url": hacs_url})
    await _setup(hass)
    assert list(resources.async_items()) == [{**created, "url": f"{CARD_URL}?v={VERSION}"}]


async def test_taken_panel_path_survives_opted_in_entry_unload(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "frontend", {})
    frontend.async_register_built_in_panel(
        hass, "iframe", sidebar_title="Other", sidebar_icon="mdi:web",
        frontend_url_path=PANEL_URL_PATH, config={"url": "/x"},
    )
    entry = await _setup(hass, panel=True)
    assert hass.data[frontend.DATA_PANELS][PANEL_URL_PATH].component_name == "iframe"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]


async def test_household_can_subscribe_to_child_updates(hass, hass_admin_user, hass_ws_client):
    from custom_components.ha_baby_tracker.const import EVENT_ENTRY_ADDED
    entry = await _setup(hass)
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    assert not hass_admin_user.is_admin
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ha_baby_tracker/subscribe"})
    assert (await client.receive_json())["success"]
    payload = {"entry_id": entry.entry_id, "category": "feeding"}
    hass.bus.async_fire(EVENT_ENTRY_ADDED, payload)
    await hass.async_block_till_done()
    event = await client.receive_json()
    assert event == {"id": 1, "type": "event", "event": {"data": payload}}
    await client.send_json({"id": 2, "type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]


async def test_household_can_correct_and_remove_one_record(hass, hass_admin_user, hass_ws_client):
    entry = await _setup(hass)
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    assert not hass_admin_user.is_admin
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ha_baby_tracker/add_entry", "entry_id": entry.entry_id, "category": "feeding", "entry": {"timestamp": 1700000000000, "type": "bottle", "amount": 175}})
    added = await client.receive_json()
    assert added["success"]
    record_id = added["result"]["entry"]["id"]
    await client.send_json({"id": 2, "type": "ha_baby_tracker/update_entry", "entry_id": entry.entry_id, "category": "feeding", "record_id": record_id, "entry": {"amount": 190}})
    updated = await client.receive_json()
    assert updated["id"] == 2 and updated["success"]
    assert updated["result"]["entry"]["id"] == record_id
    assert updated["result"]["entry"]["amount"] == 190
    await client.send_json({"id": 3, "type": "ha_baby_tracker/delete_entry", "entry_id": entry.entry_id, "category": "feeding", "record_id": record_id})
    deleted = await client.receive_json()
    assert deleted["id"] == 3 and deleted["success"] and deleted["result"]["deleted"]
    await client.send_json({"id": 4, "type": "ha_baby_tracker/get_data", "entry_id": entry.entry_id, "category": "feeding"})
    remaining = await client.receive_json()
    assert remaining["success"] and remaining["result"]["data"] == []


async def test_household_linked_form_is_atomic_and_cannot_target_unknown_child(hass, hass_admin_user, hass_ws_client):
    from unittest.mock import AsyncMock, patch
    from homeassistant.helpers.storage import Store
    from homeassistant.util.file import WriteError
    from custom_components.ha_baby_tracker.storage import BabyTrackerStorage

    child = await _setup(hass)
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    client = await hass_ws_client(hass)
    request = {"type": "ha_baby_tracker/add_entries", "entry_id": child.entry_id, "entries": [
        {"category": "feeding", "entry": {"amount": "10 min", "linkedId": "qa-link"}},
        {"category": "lactation", "entry": {"duration": 10, "linkedId": "qa-link"}},
    ]}
    with patch.object(Store, "_async_write_data", AsyncMock(side_effect=WriteError("disk unavailable"))):
        await client.send_json({"id": 1, **request})
        assert not (await client.receive_json())["success"]
    storage = BabyTrackerStorage(hass, child.entry_id)
    assert await storage.async_get_category("feeding") == []
    assert await storage.async_get_category("lactation") == []
    await client.send_json({"id": 2, **request})
    reply = await client.receive_json()
    assert reply["success"] and len(reply["result"]["entries"]) == 2
    persisted = await BabyTrackerStorage(hass, child.entry_id).async_get_state()
    assert len(persisted["feeding"]) == len(persisted["lactation"]) == 1
    await client.send_json({"id": 3, **request, "entry_id": "absent-child"})
    assert not (await client.receive_json())["success"]


async def test_household_invalid_dates_are_rejected_and_old_records_keep_sensors_alive(hass, hass_admin_user, hass_ws_client):
    from homeassistant.helpers.storage import Store
    from custom_components.ha_baby_tracker.model import default_state
    from custom_components.ha_baby_tracker.storage import BabyTrackerStorage

    child = await _setup(hass)
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    client = await hass_ws_client(hass)
    request_id = 0
    for field in ("timestamp", "ts", "startTime", "endTime"):
        for value in (10**18, -(10**18), True):
            request_id += 1
            await client.send_json({"id": request_id, "type": "ha_baby_tracker/add_entry",
                "entry_id": child.entry_id, "category": "feeding", "entry": {field: value}})
            assert not (await client.receive_json())["success"]
    storage = BabyTrackerStorage(hass, child.entry_id)
    assert await storage.async_get_category("feeding") == []

    # Simulate an old, representable JSON integer which is not a valid date.
    # Only a synthetic child's Store is seeded; actual sensors read it on reload.
    valid = {"id": "qa-valid", "timestamp": 1780000000000, "amount": 175}
    invalid = {"id": "qa-invalid", "timestamp": 10**18, "amount": 88}
    old = default_state()
    old["feeding"] = [valid, invalid]
    await Store(hass, 1, f"ha_baby_tracker.{child.entry_id}", private=True, atomic_writes=True).async_save(old)
    assert await hass.config_entries.async_reload(child.entry_id)
    await hass.async_block_till_done()
    from homeassistant.helpers import entity_registry as er
    entities = er.async_entries_for_config_entry(er.async_get(hass), child.entry_id)
    last = next(e for e in entities if e.unique_id == f"{child.entry_id}_last_feeding")
    count = next(e for e in entities if e.unique_id == f"{child.entry_id}_feedings_today")
    assert hass.states.get(last.entity_id).state == "2026-05-28T20:26:40+00:00"
    assert hass.states.get(count.entity_id).state not in ("unknown", "unavailable")
    storage = BabyTrackerStorage(hass, child.entry_id)
    assert await storage.async_get_category("feeding") == [valid, invalid]
    import pytest
    with pytest.raises(ValueError):
        await storage.async_update_entry("feeding", invalid["id"], {"amount": 190})
    assert await BabyTrackerStorage(hass, child.entry_id).async_get_category("feeding") == [valid, invalid]
    repaired = await storage.async_update_entry("feeding", invalid["id"], {"timestamp": 1780000000})
    assert repaired == {"id": "qa-invalid", "timestamp": 1780000000, "amount": 88}


async def test_child_policy_enforces_direct_ws_and_user_service_context(hass, hass_admin_user, hass_ws_client):
    import pytest
    from homeassistant.core import Context
    from homeassistant.exceptions import HomeAssistantError
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json({'id': 1, 'type': f'{DOMAIN}/set_feature_access',
        'entry_id': entry.entry_id, 'expected_revision': 0, 'policy': {'schema': 1,
        'features': {'feeding': {'read': {'mode': 'admin'}, 'execute': {'mode': 'admin'}}}}})
    reply = await client.receive_json()
    assert reply['success'] and reply['result']['revision'] == 1
    hass_admin_user.groups = [await hass.auth.async_get_group('system-users')]
    assert not hass_admin_user.is_admin
    for request_id, payload in ((2, {'type': f'{DOMAIN}/get_data', 'category': 'feeding'}),
                                (3, {'type': f'{DOMAIN}/add_entry', 'category': 'feeding', 'entry': {'amount': 20}}),
                                (4, {'type': f'{DOMAIN}/set_feature_access', 'policy': {'schema': 1, 'features': {}}, 'expected_revision': 1})):
        await client.send_json({'id': request_id, 'entry_id': entry.entry_id, **payload})
        denied = await client.receive_json()
        assert not denied['success'] and denied['error']['code'] == 'unauthorized'
    with pytest.raises((PermissionError, HomeAssistantError)):
        await hass.services.async_call(DOMAIN, 'log_feeding', {'entry_id': entry.entry_id,
            'type': 'bottle', 'amount': 20}, blocking=True, context=Context(user_id=hass_admin_user.id))
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    assert (await storage.async_get_state())['feeding'] == []


async def test_native_resource_permissions_cannot_be_expanded_by_child_policy(hass, hass_admin_user, hass_ws_client):
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    # Active identity with no native entity grants, even though the feature
    # default permits household read/execute.
    hass_admin_user.groups = []
    hass_admin_user.invalidate_cache()
    for request_id, payload in ((1, {'type': f'{DOMAIN}/get_data', 'category': 'feeding'}),
                                (2, {'type': f'{DOMAIN}/timer_start', 'kind': 'sleep'})):
        await client.send_json({'id': request_id, 'entry_id': entry.entry_id, **payload})
        denied = await client.receive_json()
        assert not denied['success'] and denied['error']['code'] == 'unauthorized'
    await client.send_json({'id': 3, 'type': f'{DOMAIN}/list_children'})
    assert (await client.receive_json())['result']['children'] == []


async def test_new_user_flow_creates_a_ready_panel_without_yaml(hass):
    from homeassistant.data_entry_flow import FlowResultType
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "QA new child"})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.options[CONF_SHOW_PANEL] is True
    await hass.async_block_till_done()
    assert hass.data[frontend.DATA_PANELS][PANEL_URL_PATH].require_admin is False


async def test_panel_discovery_respects_explicit_allowlist_even_for_admin(hass, hass_admin_user, hass_ws_client):
    from custom_components.ha_baby_tracker.commands import Actor, BabyCommands
    first = await _setup(hass, "Hidden in panel", panel=True)
    second = await _setup(hass, "Household panel", panel=True)
    parent = await hass.auth.async_create_user("QA parent", group_ids=["system-users"])
    admin = Actor(hass_admin_user.id)
    commands = [BabyCommands(hass, hass.data[DOMAIN]["stores"][entry.entry_id]) for entry in (first, second)]
    await commands[0].save_policy(admin, {"schema": 1, "features": {
        "panel": {"visible": {"mode": "selected_users", "user_ids": [parent.id]}}}}, expected_revision=0)
    await commands[1].save_policy(admin, {"schema": 1, "features": {
        "panel": {"visible": {"mode": "household"}}}}, expected_revision=0)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/list_children", "purpose": "panel"})
    response = await client.receive_json()
    assert response["success"]
    assert [child["entry_id"] for child in response["result"]["children"]] == [second.entry_id]
    await client.send_json({"id": 2, "type": f"{DOMAIN}/list_children"})
    response = await client.receive_json()
    assert {child["entry_id"] for child in response["result"]["children"]} == {first.entry_id, second.entry_id}
