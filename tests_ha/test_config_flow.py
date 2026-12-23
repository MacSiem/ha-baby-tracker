"""Child config entries: opaque unique IDs, name duplicates and reconfigure."""

from __future__ import annotations

import re

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import DOMAIN


async def _add(hass: HomeAssistant, name: str, date_of_birth: str | None = None):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] == FlowResultType.FORM
    payload = {CONF_NAME: name, **({"date_of_birth": date_of_birth} if date_of_birth else {})}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], payload)
    await hass.async_block_till_done()
    return result


async def _http(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})


async def test_non_latin_names_are_distinct_children_with_opaque_ids(hass: HomeAssistant) -> None:
    await _http(hass)
    first = await _add(hass, "Аня")
    second = await _add(hass, "Оля")
    third = await _add(hass, "Łucja")
    for result in (first, second, third):
        assert result["type"] == FlowResultType.CREATE_ENTRY
    entries = hass.config_entries.async_entries(DOMAIN)
    assert sorted(entry.title for entry in entries) == sorted(["Аня", "Оля", "Łucja"])
    unique_ids = [entry.unique_id for entry in entries]
    assert len(set(unique_ids)) == 3
    assert all(re.fullmatch(r"[0-9a-f]{32}", value) for value in unique_ids)


async def test_duplicate_name_is_rejected_case_insensitively(hass: HomeAssistant) -> None:
    await _http(hass)
    assert (await _add(hass, "Ola"))["type"] == FlowResultType.CREATE_ENTRY
    for duplicate in ("ola", "  OLA ", "Ola"):
        result = await _add(hass, duplicate)
        assert result["type"] == FlowResultType.ABORT
        assert result["reason"] == "name_exists"
        assert result["description_placeholders"] == {"name": duplicate.strip()}
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_legacy_slug_entry_is_kept_and_still_blocks_its_name(hass: HomeAssistant) -> None:
    await _http(hass)
    legacy = MockConfigEntry(domain=DOMAIN, title="Ola", data={CONF_NAME: "Ola"}, unique_id="ola")
    legacy.add_to_hass(hass)
    assert (await _add(hass, "OLA"))["reason"] == "name_exists"
    assert legacy.unique_id == "ola"
    assert (await _add(hass, "Ola B"))["type"] == FlowResultType.CREATE_ENTRY


async def test_reconfigure_renames_title_and_device_but_keeps_entity_ids(hass: HomeAssistant) -> None:
    await _http(hass)
    created = await _add(hass, "Ola", "2025-03-01")
    entry = created["result"]
    await _add(hass, "Ewa")
    entities = er.async_get(hass)
    before = sorted(item.entity_id for item in er.async_entries_for_config_entry(entities, entry.entry_id))
    assert before

    result = await entry.start_reconfigure_flow(hass) if hasattr(entry, "start_reconfigure_flow") else \
        await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    # Another child's name (any case) is refused without changing anything.
    refused = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "ewa"})
    assert refused["type"] == FlowResultType.FORM
    assert refused["errors"] == {CONF_NAME: "name_exists"}

    done = await hass.config_entries.flow.async_configure(
        refused["flow_id"], {CONF_NAME: "Aleksandra", "date_of_birth": "2025-03-02"})
    await hass.async_block_till_done()
    assert done["type"] == FlowResultType.ABORT
    assert done["reason"] == "reconfigure_successful"

    entry = hass.config_entries.async_get_entry(entry.entry_id)
    assert entry.title == "Aleksandra"
    assert entry.data[CONF_NAME] == "Aleksandra"
    assert entry.data["date_of_birth"] == "2025-03-02"
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [device.name for device in devices] == ["Aleksandra"]
    after = sorted(item.entity_id for item in er.async_entries_for_config_entry(entities, entry.entry_id))
    assert after == before


async def test_reconfigure_keeps_own_name_with_new_case(hass: HomeAssistant) -> None:
    await _http(hass)
    entry = (await _add(hass, "ola"))["result"]
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    done = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "Ola"})
    await hass.async_block_till_done()
    assert done["reason"] == "reconfigure_successful"
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    assert entry.title == "Ola"
    assert entry.data.get("date_of_birth") is None


async def test_reconfigure_reloads_the_entry_exactly_once_without_warning(
    hass: HomeAssistant, caplog, monkeypatch
) -> None:
    """The update listener is the single reload (HA 2026.12 warns on a second one)."""
    import custom_components.ha_baby_tracker as integration

    await _http(hass)
    entry = (await _add(hass, "Ola", "2025-03-01"))["result"]
    assert entry.update_listeners, "the entry reloads through its update listener"

    reloads: list[str] = []
    setups: list[str] = []
    original_reload = hass.config_entries.async_reload
    original_setup = integration.async_setup_entry

    async def counting_reload(entry_id: str) -> bool:
        reloads.append(entry_id)
        return await original_reload(entry_id)

    async def counting_setup(hass_: HomeAssistant, entry_) -> bool:
        setups.append(entry_.entry_id)
        return await original_setup(hass_, entry_)

    monkeypatch.setattr(hass.config_entries, "async_reload", counting_reload)
    monkeypatch.setattr(integration, "async_setup_entry", counting_setup)
    caplog.clear()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    done = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Ola B", "date_of_birth": "2025-03-02"})
    await hass.async_block_till_done()

    assert done["type"] == FlowResultType.ABORT
    assert done["reason"] == "reconfigure_successful"
    assert reloads == [entry.entry_id]
    assert setups == [entry.entry_id]
    assert entry.state.value == "loaded"
    assert hass.config_entries.async_get_entry(entry.entry_id).title == "Ola B"
    # Without asyncio's note about a slow task, which names the listener on a busy machine.
    logged = "\n".join(record.getMessage() for record in caplog.records if record.name != "asyncio")
    assert "update listener" not in logged
    assert "should use it for scheduling a reload" not in logged

    # Submitting the same details again changes nothing and does not reload.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    again = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Ola B", "date_of_birth": "2025-03-02"})
    await hass.async_block_till_done()
    assert again["reason"] == "reconfigure_successful"
    assert reloads == [entry.entry_id]
