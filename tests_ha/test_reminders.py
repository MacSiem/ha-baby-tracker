"""5.4.4: optional feeding/diaper reminders inside a real Home Assistant core."""

from __future__ import annotations

import logging

from homeassistant.components.persistent_notification import _async_get_or_create_notifications
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_baby_tracker.const import (
    CONF_DIAPER_REMINDER,
    CONF_FEEDING_REMINDER,
    CONF_NOTIFY_SERVICES,
    CONF_SHOW_PANEL,
    DOMAIN,
)
from custom_components.ha_baby_tracker.notifications import notification_id

HOUR = 3_600_000


def _now_ms() -> int:
    return int(dt_util.utcnow().timestamp() * 1000)


async def _setup(hass: HomeAssistant, hass_storage, options: dict, *, feeding_ago_h: float | None = 4,
                 diaper_ago_h: float | None = None) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    assert await async_setup_component(hass, "persistent_notification", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Ola", data={CONF_NAME: "Ola"}, unique_id="ola",
                            options={CONF_SHOW_PANEL: False, **options})
    data = {}
    if feeding_ago_h is not None:
        data["feeding"] = [{"id": "f1", "type": "bottle", "amount": "90", "timestamp": _now_ms() - int(feeding_ago_h * HOUR)}]
    if diaper_ago_h is not None:
        data["diapers"] = [{"id": "d1", "type": "wet", "timestamp": _now_ms() - int(diaper_ago_h * HOUR)}]
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {"version": 1, "minor_version": 1,
                                                    "key": f"{DOMAIN}.{entry.entry_id}", "data": data}
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _notes(hass: HomeAssistant) -> dict:
    return {key: value for key, value in _async_get_or_create_notifications(hass).items() if key.startswith(DOMAIN)}


def _notifier(hass: HomeAssistant, entry):
    return hass.data[DOMAIN]["reminders"][entry.entry_id]


async def test_reminders_are_off_by_default(hass: HomeAssistant, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, {}, feeding_ago_h=30, diaper_ago_h=30)
    await _notifier(hass, entry).async_evaluate()
    assert _notes(hass) == {}
    assert f"{DOMAIN}.{entry.entry_id}.reminders" not in hass_storage


async def test_one_notification_replaced_not_duplicated_and_dismissed_by_a_new_feeding(hass, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, {CONF_FEEDING_REMINDER: 3})
    key = notification_id(entry.entry_id, "feeding")
    assert list(_notes(hass)) == [key]
    assert "Ola" in _notes(hass)[key]["title"]
    for _ in range(3):
        await _notifier(hass, entry).async_evaluate()
    assert list(_notes(hass)) == [key]

    storage = hass.data[DOMAIN]["stores"][entry.entry_id]
    await storage.async_add_entry("feeding", {"type": "bottle", "amount": "60", "timestamp": _now_ms()})
    await _notifier(hass, entry).async_evaluate()
    assert _notes(hass) == {}


async def test_no_repeat_after_restart_for_an_already_notified_period(hass, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, {CONF_FEEDING_REMINDER: 3})
    key = notification_id(entry.entry_id, "feeding")
    assert key in _notes(hass)
    from homeassistant.components import persistent_notification
    persistent_notification.async_dismiss(hass, key)  # the parent read it

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _notifier(hass, entry).async_evaluate()
    assert _notes(hass) == {}


async def test_diaper_reminder_and_phones_with_a_missing_service(hass, hass_storage, caplog) -> None:
    calls: list[ServiceCall] = []

    async def phone(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("notify", "mobile_app_phone", phone)
    entry = await _setup(hass, hass_storage, {CONF_DIAPER_REMINDER: 2,
                                              CONF_NOTIFY_SERVICES: ["mobile_app_phone", "ghost"]},
                         feeding_ago_h=1, diaper_ago_h=3)
    key = notification_id(entry.entry_id, "diapers")
    assert list(_notes(hass)) == [key]
    assert len(calls) == 1
    assert calls[0].data["data"] == {"tag": key}
    assert "notify.ghost is not available" in caplog.text


async def test_admin_test_notification_from_options(hass, hass_storage) -> None:
    calls: list[ServiceCall] = []

    async def phone(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("notify", "mobile_app_phone", phone)
    entry = await _setup(hass, hass_storage, {})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM and result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        CONF_SHOW_PANEL: False, CONF_FEEDING_REMINDER: 3, CONF_DIAPER_REMINDER: 0,
        CONF_NOTIFY_SERVICES: ["mobile_app_phone"], "send_test": True})
    assert result["type"] == FlowResultType.FORM and result["step_id"] == "test_sent"
    assert "notify.mobile_app_phone" in result["description_placeholders"]["sent"]
    assert len(calls) == 1
    assert any(key.endswith("_test") for key in _notes(hass))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_FEEDING_REMINDER] == 3
    assert "send_test" not in entry.options


async def test_removing_the_child_dismisses_its_reminder(hass, hass_storage) -> None:
    entry = await _setup(hass, hass_storage, {CONF_FEEDING_REMINDER: 3})
    assert _notes(hass)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _notes(hass) == {}
    assert f"{DOMAIN}.{entry.entry_id}.reminders" not in hass_storage
