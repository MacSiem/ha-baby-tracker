"""5.4.4: removing a child keeps its diary; adding it again can restore it."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.ha_baby_tracker.const import DOMAIN
from custom_components.ha_baby_tracker.retained import RETAINED_STORE_KEY, async_list_retained


async def _http(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})


async def _add(hass: HomeAssistant, name: str, *, diary: str | None = None, dob: str | None = None):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    if result["step_id"] == "restore":
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"diary": diary or "new"})
    assert result["type"] == FlowResultType.FORM and result["step_id"] == "user"
    payload = {CONF_NAME: name, **({"date_of_birth": dob} if dob else {})}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], payload)
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    return result["result"]


def _store(hass: HomeAssistant, entry_id: str):
    return hass.data[DOMAIN]["stores"][entry_id]


async def _log(hass: HomeAssistant, entry_id: str, count: int) -> None:
    for index in range(count):
        await _store(hass, entry_id).async_add_entry(
            "diapers", {"type": "wet", "time": "08:00", "notes": "", "timestamp": 1_800_000_000_000 + index})


async def _remove(hass: HomeAssistant, entry) -> None:
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def test_remove_then_add_again_restores_every_record(hass: HomeAssistant, hass_storage) -> None:
    await _http(hass)
    first = await _add(hass, "Ola", dob="2025-03-01")
    await _log(hass, first.entry_id, 3)
    await _remove(hass, first)
    assert f"{DOMAIN}.{first.entry_id}" not in hass_storage
    kept = await async_list_retained(hass)
    assert [(item["name"], item["entries"]) for item in kept.values()] == [("Ola", 3)]

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "restore"
    options = result["data_schema"].schema["diary"].config["options"]
    assert [option["value"] for option in options] == [*kept, "new"]
    assert options[0]["label"].startswith("Ola (3 records, removed ")
    chosen = await hass.config_entries.flow.async_configure(result["flow_id"], {"diary": next(iter(kept))})
    assert chosen["step_id"] == "user"
    done = await hass.config_entries.flow.async_configure(chosen["flow_id"], {CONF_NAME: "Ola"})
    await hass.async_block_till_done()
    restored = done["result"]

    assert restored.entry_id != first.entry_id
    assert "restore_diary" not in restored.data
    state = await _store(hass, restored.entry_id).async_get_state()
    assert len(state["diapers"]) == 3
    assert await async_list_retained(hass) == {}
    # Entities belong to the new entry.
    unique_ids = [item.unique_id for item in er.async_entries_for_config_entry(er.async_get(hass), restored.entry_id)]
    assert unique_ids and all(value.startswith(restored.entry_id) for value in unique_ids)


async def test_remove_then_add_again_as_a_new_empty_diary(hass: HomeAssistant) -> None:
    await _http(hass)
    first = await _add(hass, "Ola")
    await _log(hass, first.entry_id, 2)
    await _remove(hass, first)
    fresh = await _add(hass, "Ola", diary="new")
    assert (await _store(hass, fresh.entry_id).async_get_state())["diapers"] == []
    # The kept diary stays available for a later restore.
    assert [item["entries"] for item in (await async_list_retained(hass)).values()] == [2]


async def test_empty_child_leaves_nothing_to_restore(hass: HomeAssistant) -> None:
    await _http(hass)
    first = await _add(hass, "Ola")
    await _remove(hass, first)
    assert await async_list_retained(hass) == {}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"


async def test_copies_older_than_thirty_days_are_deleted_at_setup(hass: HomeAssistant, hass_storage) -> None:
    await _http(hass)
    first = await _add(hass, "Ola")
    await _log(hass, first.entry_id, 1)
    await _remove(hass, first)
    stored = hass_storage[RETAINED_STORE_KEY]["data"]["diaries"]
    for item in stored.values():
        item["removed_at"] = (datetime.now(tz=timezone.utc) - timedelta(days=31)).isoformat()
    other = await _add(hass, "Ewa")  # setup of any child deletes expired copies
    assert other is not None
    assert await async_list_retained(hass) == {}
    assert RETAINED_STORE_KEY not in hass_storage


async def test_two_removed_children_restore_independently(hass: HomeAssistant) -> None:
    await _http(hass)
    ola, ewa = await _add(hass, "Ola"), await _add(hass, "Ewa")
    await _log(hass, ola.entry_id, 1)
    await _log(hass, ewa.entry_id, 4)
    await _remove(hass, ola)
    await _remove(hass, ewa)
    kept = await async_list_retained(hass)
    by_name = {item["name"]: key for key, item in kept.items()}
    assert set(by_name) == {"Ola", "Ewa"}

    back = await _add(hass, "Ewa", diary=by_name["Ewa"])
    assert len((await _store(hass, back.entry_id).async_get_state())["diapers"]) == 4
    left = await async_list_retained(hass)
    assert [item["name"] for item in left.values()] == ["Ola"]


async def test_last_child_removal_still_cleans_up_frontend_and_repairs(hass: HomeAssistant) -> None:
    import custom_components.ha_baby_tracker as integration

    await _http(hass)
    calls: list[str] = []
    original = integration.async_remove_card_resources

    async def counting(hass_arg):
        calls.append("resources")
        return await original(hass_arg)

    integration.async_remove_card_resources = counting
    try:
        entry = await _add(hass, "Ola")
        await _log(hass, entry.entry_id, 1)
        await _remove(hass, entry)
    finally:
        integration.async_remove_card_resources = original
    assert calls == ["resources"]
