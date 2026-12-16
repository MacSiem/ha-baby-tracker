"""Repairs reminder to export when a category nears the 10 000-record cap."""

from __future__ import annotations

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import DOMAIN
from custom_components.ha_baby_tracker.model import MAX_CATEGORY_ENTRIES
from custom_components.ha_baby_tracker.storage import (
    CAPACITY_WARNING_ENTRIES,
    EXPORT_HELP_URL,
    ISSUE_STORAGE_NEAR_LIMIT,
    storage_issue_id,
)


def _diapers(count: int) -> list[dict]:
    base = 1_700_000_000_000
    return [{"id": f"d{i}", "type": "wet", "time": "08:00", "notes": "", "timestamp": base + i * 60_000}
            for i in range(count)]


async def _setup(hass: HomeAssistant, hass_storage, count: int) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Ola", data={CONF_NAME: "Ola"}, unique_id="ola")
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1, "minor_version": 1, "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {"diapers": _diapers(count)},
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _issue(hass: HomeAssistant, entry: MockConfigEntry):
    return ir.async_get(hass).async_get_issue(DOMAIN, storage_issue_id(entry.entry_id))


async def test_threshold_is_ninety_percent_of_the_cap() -> None:
    assert MAX_CATEGORY_ENTRIES == 10_000
    assert CAPACITY_WARNING_ENTRIES == 9_000


async def test_reaching_ninety_percent_raises_export_reminder_and_clears_below(hass, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, CAPACITY_WARNING_ENTRIES - 1)
    assert _issue(hass, entry) is None
    storage = hass.data[DOMAIN]["stores"][entry.entry_id]

    saved = await storage.async_add_entry("diapers", {"type": "dirty", "time": "09:00", "notes": "",
                                                      "timestamp": 1_800_000_000_000})
    issue = _issue(hass, entry)
    assert issue is not None and issue.active
    assert issue.translation_key == ISSUE_STORAGE_NEAR_LIMIT
    assert issue.learn_more_url == EXPORT_HELP_URL
    assert issue.translation_placeholders["child"] == "Ola"
    assert issue.translation_placeholders["categories"] == f"diapers ({CAPACITY_WARNING_ENTRIES})"
    assert "categories_pl" not in issue.translation_placeholders
    assert issue.translation_placeholders["limit"] == "10000"

    assert await storage.async_delete_entry("diapers", saved["id"])
    assert _issue(hass, entry) is None


async def test_existing_near_full_store_raises_reminder_on_startup(hass, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, CAPACITY_WARNING_ENTRIES + 5)
    assert _issue(hass, entry) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None


async def test_categories_use_polish_labels_when_ha_language_is_polish(hass, hass_storage) -> None:
    hass.config.language = "pl"
    entry = await _setup(hass, hass_storage, CAPACITY_WARNING_ENTRIES - 1)
    storage = hass.data[DOMAIN]["stores"][entry.entry_id]
    await storage.async_add_entry("diapers", {"type": "dirty", "time": "09:00", "notes": "",
                                              "timestamp": 1_800_000_000_000})
    issue = _issue(hass, entry)
    assert issue.translation_placeholders["categories"] == f"pieluchy ({CAPACITY_WARNING_ENTRIES})"
