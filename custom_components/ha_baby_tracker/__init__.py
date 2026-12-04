"""HA Baby Tracker integration entry points."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timezone
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import (
    DATA_FRONTEND_REGISTERED,
    DATA_PANEL_REGISTERED,
    DATA_PANEL_REQUESTERS,
    DATA_SERVICES_REGISTERED,
    DATA_STORES,
    DATA_WS_REGISTERED,
    DOMAIN,
    EVENT_ENTRY_ADDED,
    MANUFACTURER,
    MODEL,
    SERVICE_LOG_DIAPER,
    SERVICE_LOG_FEEDING,
    SERVICE_LOG_SLEEP,
    CONF_SHOW_PANEL,
    DEFAULT_SHOW_PANEL,
    signal_child_updated,
)
from .model import (
    CATEGORY_DIAPERS,
    CATEGORY_FEEDING,
    CATEGORY_SLEEP,
    TIMER_SLEEP,
    build_sleep_entry_from_timer,
)
from .frontend import (
    async_register_card,
    async_register_panel,
    async_register_static,
    async_unregister_card,
    async_unregister_panel,
)
from .storage import BabyTrackerStorage, storage_issue_id
from .commands import Actor, BabyCommands, notify_update
from .websocket_api import async_register_commands

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SWITCH, Platform.EVENT]
DATA_LIFECYCLE_LOCK = "ha_baby_tracker_lifecycle_lock"
DATA_FRONTEND_CLEANUP_PENDING = "_frontend_cleanup_pending"


def _lifecycle_lock(hass: HomeAssistant) -> asyncio.Lock:
    if DATA_LIFECYCLE_LOCK not in hass.data:
        hass.data[DATA_LIFECYCLE_LOCK] = asyncio.Lock()
    return hass.data[DATA_LIFECYCLE_LOCK]

_CHILD_REF_SCHEMA = {
    vol.Optional("child"): str,
    vol.Optional("entry_id"): str,
    vol.Optional(CONF_DEVICE_ID): vol.Any(str, [str]),
}

_SERVICE_LOG_FEEDING_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Required("type"): vol.In(["breast", "bottle", "solid"]),
        vol.Optional("amount"): vol.Any(str, int, float),
        vol.Optional("side"): vol.In(["left", "right", "both"]),
        vol.Optional("notes"): str,
        vol.Optional("time"): vol.Any(str, int, float),
    }
)
_SERVICE_LOG_DIAPER_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Required("type"): vol.In(["wet", "dirty", "both"]),
        vol.Optional("notes"): str,
        vol.Optional("time"): vol.Any(str, int, float),
    }
)
_SERVICE_LOG_SLEEP_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Optional("action"): vol.In(["start", "stop"]),
        vol.Optional("start"): vol.Any(str, int, float),
        vol.Optional("end"): vol.Any(str, int, float),
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up HA Baby Tracker from a child config entry."""
    async with _lifecycle_lock(hass):
        return await _async_setup_entry_locked(hass, entry)


async def _async_setup_entry_locked(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Serialize active children with last-child frontend cleanup."""
    bucket = hass.data.setdefault(DOMAIN, {})
    stores = bucket.setdefault(DATA_STORES, {})

    storage = BabyTrackerStorage(hass, entry.entry_id)
    await storage.async_load()
    stores[entry.entry_id] = storage

    _async_register_child_device(hass, entry)

    if not bucket.get(DATA_WS_REGISTERED):
        async_register_commands(hass)
        bucket[DATA_WS_REGISTERED] = True

    if not bucket.get(DATA_FRONTEND_REGISTERED) or bucket.get(DATA_FRONTEND_CLEANUP_PENDING):
        await async_register_static(hass)
        await async_register_card(hass)
        bucket[DATA_FRONTEND_REGISTERED] = True
        bucket.pop(DATA_FRONTEND_CLEANUP_PENDING, None)
    if entry.options.get(CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL):
        bucket.setdefault(DATA_PANEL_REQUESTERS, set()).add(entry.entry_id)
        if not bucket.get(DATA_PANEL_REGISTERED):
            bucket[DATA_PANEL_REGISTERED] = await async_register_panel(hass)
    _async_register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    _LOGGER.debug("HA Baby Tracker set up child %s (%s)", entry.title, entry.entry_id)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a child, preserving shared state when platform unload fails."""
    async with _lifecycle_lock(hass):
        unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        if not unload_ok:
            return False
        bucket = hass.data.get(DOMAIN, {})
        stores = bucket.get(DATA_STORES, {})
        if not any(entry_id != entry.entry_id for entry_id in stores) and bucket.get(DATA_FRONTEND_REGISTERED):
            # Platforms have unloaded. A frontend cleanup failure must not put
            # the config entry into HA's non-recoverable FAILED_UNLOAD state.
            # Keep the receipt/registration flag and reconcile on next setup.
            try:
                await async_unregister_card(hass)
            except Exception:
                bucket[DATA_FRONTEND_CLEANUP_PENDING] = True
                _LOGGER.warning("Baby Tracker resource cleanup deferred until next setup", exc_info=True)
            else:
                bucket[DATA_FRONTEND_REGISTERED] = False
                bucket.pop(DATA_FRONTEND_CLEANUP_PENDING, None)
        stores.pop(entry.entry_id, None)
        bucket.get(DATA_PANEL_REQUESTERS, set()).discard(entry.entry_id)
        if not bucket.get(DATA_PANEL_REQUESTERS) and bucket.get(DATA_PANEL_REGISTERED):
            async_unregister_panel(hass)
            bucket[DATA_PANEL_REGISTERED] = False
        _LOGGER.debug("HA Baby Tracker unloaded child %s (%s)", entry.title, entry.entry_id)
        return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the child's Store file when the config entry is deleted."""
    storage = BabyTrackerStorage(hass, entry.entry_id)
    await storage.async_remove()
    ir.async_delete_issue(hass, DOMAIN, storage_issue_id(entry.entry_id))


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload only this child's entry when its options or details change.

    This is the only reload after Options and after Reconfigure.
    """
    await hass.config_entries.async_reload(entry.entry_id)


def _async_register_services(hass: HomeAssistant) -> None:
    """Register child logging services once per HA process."""
    bucket = hass.data.setdefault(DOMAIN, {})
    if bucket.get(DATA_SERVICES_REGISTERED):
        return

    async def _handle_log_feeding(call: ServiceCall) -> None:
        entry_id = _resolve_entry_id(hass, call.data)
        storage = _storage(hass, entry_id)
        commands = BabyCommands(hass, storage)
        actor = Actor(user_id=call.context.user_id, system=call.context.user_id is None)
        entry_time = _parse_service_time(call.data.get("time"))
        entry: dict[str, Any] = {
            "type": call.data["type"],
            "time": entry_time.strftime("%H:%M"),
            "amount": str(call.data.get("amount", "")),
            "notes": call.data.get("notes", ""),
            "timestamp": _datetime_ms(entry_time),
        }
        if side := call.data.get("side"):
            entry["side"] = side
        await commands.add_entry(actor, CATEGORY_FEEDING, entry)
        _notify_entry_added(hass, entry_id, CATEGORY_FEEDING)

    async def _handle_log_diaper(call: ServiceCall) -> None:
        entry_id = _resolve_entry_id(hass, call.data)
        storage = _storage(hass, entry_id)
        commands = BabyCommands(hass, storage)
        actor = Actor(user_id=call.context.user_id, system=call.context.user_id is None)
        entry_time = _parse_service_time(call.data.get("time"))
        entry = {
            "type": call.data["type"],
            "time": entry_time.strftime("%H:%M"),
            "notes": call.data.get("notes", ""),
            "timestamp": _datetime_ms(entry_time),
        }
        await commands.add_entry(actor, CATEGORY_DIAPERS, entry)
        _notify_entry_added(hass, entry_id, CATEGORY_DIAPERS)

    async def _handle_log_sleep(call: ServiceCall) -> None:
        entry_id = _resolve_entry_id(hass, call.data)
        storage = _storage(hass, entry_id)
        commands = BabyCommands(hass, storage)
        actor = Actor(user_id=call.context.user_id, system=call.context.user_id is None)
        action = call.data.get("action")
        start = call.data.get("start")
        end = call.data.get("end")

        if start is not None and end is not None:
            start_ms = _datetime_ms(_parse_service_time(start))
            end_ms = _datetime_ms(_parse_service_time(end))
            if end_ms <= start_ms:
                raise ValueError("end must be after start")
            await commands.add_entry(
                actor, CATEGORY_SLEEP,
                build_sleep_entry_from_timer(
                    start_ms=start_ms,
                    end_ms=end_ms,
                    tz=timezone.utc,
                ),
            )
            _notify_entry_added(hass, entry_id, CATEGORY_SLEEP)
            return

        if action == "start":
            start_ms = _datetime_ms(_parse_service_time(start))
            await commands.timer_start(actor, TIMER_SLEEP, start_ms=start_ms)
            _notify_entry_added(hass, entry_id, "running_timers", operation="timer_started")
            return

        if action == "stop":
            end_ms = _datetime_ms(_parse_service_time(end))
            result = await commands.timer_stop(actor, TIMER_SLEEP, end_ms=end_ms)
            _notify_entry_added(hass, entry_id, result["category"])
            return

        raise ValueError("log_sleep requires action start/stop or explicit start+end")

    hass.services.async_register(
        DOMAIN,
        SERVICE_LOG_FEEDING,
        _handle_log_feeding,
        schema=_SERVICE_LOG_FEEDING_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LOG_DIAPER,
        _handle_log_diaper,
        schema=_SERVICE_LOG_DIAPER_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LOG_SLEEP,
        _handle_log_sleep,
        schema=_SERVICE_LOG_SLEEP_SCHEMA,
    )
    bucket[DATA_SERVICES_REGISTERED] = True


def _async_register_child_device(hass: HomeAssistant, entry: ConfigEntry) -> None:
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer=MANUFACTURER,
        model=MODEL,
        name=entry.title,
    )


def _storage(hass: HomeAssistant, entry_id: str) -> BabyTrackerStorage:
    return hass.data[DOMAIN][DATA_STORES][entry_id]


def _resolve_entry_id(hass: HomeAssistant, data: dict[str, Any]) -> str:
    if entry_id := data.get("entry_id"):
        if entry_id in hass.data.get(DOMAIN, {}).get(DATA_STORES, {}):
            return str(entry_id)
        raise ValueError(f"unknown entry_id: {entry_id}")

    if child := data.get("child"):
        child_name = str(child)
        matches = [entry.entry_id for entry in hass.config_entries.async_entries(DOMAIN)
                   if entry.title == child_name and entry.entry_id in hass.data.get(DOMAIN, {}).get(DATA_STORES, {})]
        if len(matches) == 1:
            return matches[0]
        raise ValueError("Use entry_id for unknown or ambiguous child name")

    device_ids = data.get(CONF_DEVICE_ID)
    if isinstance(device_ids, str):
        device_ids = [device_ids]
    if device_ids:
        registry = dr.async_get(hass)
        for device_id in device_ids:
            device = registry.async_get(str(device_id))
            if not device:
                continue
            for domain, identifier in device.identifiers:
                if domain == DOMAIN:
                    return identifier
        raise ValueError("device_id does not belong to HA Baby Tracker")

    entries = hass.config_entries.async_entries(DOMAIN)
    if len(entries) == 1:
        return entries[0].entry_id
    raise ValueError("child, entry_id, or device_id is required")


def _notify_entry_added(hass: HomeAssistant, entry_id: str, category: str, *, operation='added') -> None:
    notify_update(hass, entry_id, category, operation=operation)


def _parse_service_time(value: Any = None) -> datetime:
    now = dt_util.now()
    if value is None or value == "":
        return now
    if isinstance(value, (int, float)):
        numeric = int(value)
        if numeric > 10_000_000_000:
            numeric = numeric // 1000
        return datetime.fromtimestamp(numeric, tz=timezone.utc)
    raw = str(value).strip()
    if "T" in raw:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=now.tzinfo)
    parsed_time = time.fromisoformat(raw)
    return datetime.combine(now.date(), parsed_time, tzinfo=now.tzinfo)


def _datetime_ms(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt_util.now().tzinfo)
    return int(value.timestamp() * 1000)
