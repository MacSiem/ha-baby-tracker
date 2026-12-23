"""HA Baby Tracker integration entry points."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time, timezone
from functools import partial
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv, device_registry as dr, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import (
    DATA_FRONTEND_REGISTERED,
    DATA_PANEL_REGISTERED,
    DATA_PANEL_REQUESTERS,
    DATA_REMINDERS,
    DATA_SERVICES_REGISTERED,
    DATA_STORES,
    DATA_UNREADABLE,
    DATA_WS_REGISTERED,
    DOMAIN,
    EVENT_ENTRY_ADDED,
    MANUFACTURER,
    MODEL,
    SERVICE_LOG_DIAPER,
    SERVICE_LOG_FEEDING,
    SERVICE_LOG_GROWTH,
    SERVICE_LOG_SLEEP,
    SERVICE_START_TIMER,
    SERVICE_STOP_TIMER,
    SERVICE_UNDO_LAST,
    CONF_SHOW_PANEL,
    DEFAULT_SHOW_PANEL,
    SIGNAL_CHILDREN_CHANGED,
    signal_child_updated,
)
from .model import (
    CATEGORIES,
    CATEGORY_DIAPERS,
    CATEGORY_FEEDING,
    CATEGORY_GROWTH,
    CATEGORY_SLEEP,
    TIMER_BF,
    TIMER_SLEEP,
    build_sleep_entry_from_timer,
)
from .frontend import (
    async_register_card,
    async_register_panel,
    async_register_static,
    async_remove_card_resources,
    async_remove_ownership_if_empty,
    async_unregister_card,
    async_unregister_panel,
)
from .safe_store import StoreUnreadableError
from .storage import BabyTrackerStorage, storage_issue_id
from .notifications import ReminderNotifier, async_remove_reminders
from .retained import (
    CONF_RESTORE_DIARY,
    async_discard_retained,
    async_get_retained,
    async_purge_expired,
    async_retain_diary,
    async_sync_retained_issues,
)
from .commands import Actor, BabyCommands, NothingToUndo, notify_update
from .websocket_api import async_register_commands

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SWITCH, Platform.EVENT]
DATA_LIFECYCLE_LOCK = "ha_baby_tracker_lifecycle_lock"
DATA_FRONTEND_CLEANUP_PENDING = "_frontend_cleanup_pending"
# Repair of 5.3-5.4.1. The card source is now settled automatically, so the
# issue is removed on start-up after an update instead of staying in Repairs.
_RETIRED_ISSUES = ("legacy_card_resource",)


def _delete_retired_issues(hass: HomeAssistant) -> None:
    for issue_id in _RETIRED_ISSUES:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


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
# Service field -> growth record type the card stores and charts.
GROWTH_FIELDS = {
    "weight": ("weight", 100.0),            # kg
    "length": ("height", 250.0),            # cm
    "head_circumference": ("headCirc", 100.0),  # cm
}
# Public timer names -> stored running timer keys.
TIMER_KINDS = {"sleep": TIMER_SLEEP, "breastfeeding": TIMER_BF}


def _measurement(maximum: float):
    return vol.All(vol.Coerce(float), vol.Range(min=0, max=maximum, min_included=False))


_SERVICE_LOG_GROWTH_SCHEMA = vol.All(
    vol.Schema(
        {
            **_CHILD_REF_SCHEMA,
            **{vol.Optional(field): _measurement(limit) for field, (_, limit) in GROWTH_FIELDS.items()},
            vol.Optional("date"): cv.date,
        }
    ),
    cv.has_at_least_one_key(*GROWTH_FIELDS),
)
_SERVICE_START_TIMER_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Required("timer"): vol.In(list(TIMER_KINDS)),
        vol.Optional("side"): vol.In(["left", "right"]),
    }
)
_SERVICE_STOP_TIMER_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Required("timer"): vol.In(list(TIMER_KINDS)),
    }
)
_SERVICE_UNDO_LAST_SCHEMA = vol.Schema(
    {
        **_CHILD_REF_SCHEMA,
        vol.Optional("category"): vol.In(list(CATEGORIES)),
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up HA Baby Tracker from a child config entry."""
    async with _lifecycle_lock(hass):
        return await _async_setup_entry_locked(hass, entry)


async def _async_setup_entry_locked(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Serialize active children with last-child frontend cleanup."""
    _delete_retired_issues(hass)
    bucket = hass.data.setdefault(DOMAIN, {})
    stores = bucket.setdefault(DATA_STORES, {})

    if not bucket.get(DATA_WS_REGISTERED):
        async_register_commands(hass)
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, partial(_unreadable_child_disabled, hass))
        bucket[DATA_WS_REGISTERED] = True

    if not bucket.get(DATA_FRONTEND_REGISTERED) or bucket.get(DATA_FRONTEND_CLEANUP_PENDING):
        await async_register_static(hass)
        # One card source, settled now and after every resource change: the newer of
        # the integration's copy and a Dashboard (HACS plugin) download serves it.
        await async_register_card(hass)
        bucket[DATA_FRONTEND_REGISTERED] = True
        bucket.pop(DATA_FRONTEND_CLEANUP_PENDING, None)
    if entry.options.get(CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL):
        bucket.setdefault(DATA_PANEL_REQUESTERS, set()).add(entry.entry_id)
        if not bucket.get(DATA_PANEL_REGISTERED):
            bucket[DATA_PANEL_REGISTERED] = await async_register_panel(hass)
    _async_register_services(hass)

    # The card is served by now, so it can say what is wrong with the files.
    storage = BabyTrackerStorage(hass, entry.entry_id)
    unreadable = bucket.setdefault(DATA_UNREADABLE, {})
    try:
        await storage.async_load()
        await storage.async_get_feature_access()
        await _async_retained_on_setup(hass, entry, storage)
    except StoreUnreadableError as err:
        found = (err.reason, err.what, await _known_access_rules(storage))
        if unreadable.get(entry.entry_id) != found:
            unreadable[entry.entry_id] = found
            _notify_children_changed(hass)
        raise ConfigEntryNotReady(
            str(err), translation_domain=DOMAIN, translation_key=f"{err.what}_{err.reason}") from err
    except ValueError as err:
        raise ConfigEntryNotReady(str(err)) from err
    unreadable.pop(entry.entry_id, None)
    stores[entry.entry_id] = storage
    # A file that becomes unreadable later: the reload ends in the error above.
    storage.on_unreadable = lambda: hass.config_entries.async_schedule_reload(entry.entry_id)

    _async_register_child_device(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    # Optional reminders; with both off (the default) nothing is read or sent.
    notifier = ReminderNotifier(hass, entry, storage)
    bucket.setdefault(DATA_REMINDERS, {})[entry.entry_id] = notifier

    @callback
    def _stop_reminders() -> None:
        notifier.async_stop()
        bucket.get(DATA_REMINDERS, {}).pop(entry.entry_id, None)

    entry.async_on_unload(_stop_reminders)
    await notifier.async_start()

    _notify_children_changed(hass)
    _LOGGER.debug("HA Baby Tracker set up child %s (%s)", entry.title, entry.entry_id)
    return True


async def _known_access_rules(storage: BabyTrackerStorage) -> dict[str, Any] | None:
    """The rules that say which household members may hear about this child; None: administrators only."""
    try:
        access = await storage.async_get_feature_access()
    except ValueError:
        return None
    return access["policy"] if access["status"] == "ready" else None


@callback
def _unreadable_child_disabled(hass: HomeAssistant, _change: Any, entry: ConfigEntry) -> None:
    """Home Assistant does not unload a child that never got set up, so open cards hear about it here."""
    if entry.domain == DOMAIN and entry.disabled_by is not None \
            and hass.data.get(DOMAIN, {}).get(DATA_UNREADABLE, {}).pop(entry.entry_id, None):
        _notify_children_changed(hass)


async def _async_retained_on_setup(hass: HomeAssistant, entry: ConfigEntry, storage: BabyTrackerStorage) -> None:
    """Delete expired retained diaries and finish a restore chosen when adding the child."""
    try:
        await async_purge_expired(hass)
        await async_sync_retained_issues(hass)
    except Exception:  # noqa: BLE001 - housekeeping must not stop the child
        _LOGGER.warning("Baby Tracker could not check retained diaries", exc_info=True)
    diary_id = entry.data.get(CONF_RESTORE_DIARY)
    if not diary_id:
        return
    item = await async_get_retained(hass, diary_id)
    if item is not None:
        # Written first, discarded second: a restart in between restores nothing
        # twice (the child is no longer empty) and only drops the copy.
        if await storage.async_restore_retained(item.get("data"), item.get("access")):
            _LOGGER.info("Baby Tracker restored %s records for %s", item.get("entries"), entry.title)
        await async_discard_retained(hass, diary_id)
    hass.config_entries.async_update_entry(
        entry, data={key: value for key, value in entry.data.items() if key != CONF_RESTORE_DIARY})


@callback
def _notify_children_changed(hass: HomeAssistant) -> None:
    """Tell open cards to ask again which children they may show.

    Not sent when a child only unloads to reload: it would vanish from open
    cards for a moment. An internal signal: the public event is for records.
    """
    async_dispatcher_send(hass, SIGNAL_CHILDREN_CHANGED)


@callback
def _release_panel(hass: HomeAssistant, entry: ConfigEntry) -> None:
    bucket = hass.data.get(DOMAIN, {})
    bucket.get(DATA_PANEL_REQUESTERS, set()).discard(entry.entry_id)
    if not bucket.get(DATA_PANEL_REQUESTERS) and bucket.get(DATA_PANEL_REGISTERED):
        async_unregister_panel(hass)
        bucket[DATA_PANEL_REGISTERED] = False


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
                # The last child disabled: hand the card back to the Dashboard
                # download (if any), as on removal.
                await async_unregister_card(hass, hand_back=entry.disabled_by is not None)
            except Exception:
                bucket[DATA_FRONTEND_CLEANUP_PENDING] = True
                _LOGGER.warning("Baby Tracker resource cleanup deferred until next setup", exc_info=True)
            else:
                bucket[DATA_FRONTEND_REGISTERED] = False
                bucket.pop(DATA_FRONTEND_CLEANUP_PENDING, None)
        stores.pop(entry.entry_id, None)
        _release_panel(hass, entry)
        if entry.disabled_by is not None:
            _notify_children_changed(hass)
        _LOGGER.debug("HA Baby Tracker unloaded child %s (%s)", entry.title, entry.entry_id)
        return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Keep the child's diary as a retained copy, then remove its Store files.

    The copy can be restored by adding the child again within RETAINED_DAYS.
    If the copy cannot be saved, the child's files stay on disk untouched.
    """
    hass.data.get(DOMAIN, {}).get(DATA_UNREADABLE, {}).pop(entry.entry_id, None)
    _release_panel(hass, entry)
    _notify_children_changed(hass)
    storage = BabyTrackerStorage(hass, entry.entry_id)
    try:
        state, access = await storage.async_snapshot()
        await async_retain_diary(
            hass, name=entry.title, date_of_birth=entry.data.get("date_of_birth"),
            source_entry_id=entry.entry_id, state=state, access=access)
    except Exception:  # noqa: BLE001 - never lose a diary because the copy failed
        _LOGGER.warning("Baby Tracker kept the files of %s because its diary could not be retained",
                        entry.title, exc_info=True)
    else:
        try:
            await storage.async_remove()
        except Exception:  # noqa: BLE001 - the copy is safe; leftovers must not stop the removal
            _LOGGER.warning("Baby Tracker could not delete the old files of %s", entry.title, exc_info=True)
    try:
        await async_remove_reminders(hass, entry.entry_id)
    except Exception:  # noqa: BLE001 - leftovers must not stop the removal
        _LOGGER.debug("Baby Tracker reminders of %s could not be cleaned up", entry.title, exc_info=True)
    ir.async_delete_issue(hass, DOMAIN, storage_issue_id(entry.entry_id))
    if any(other.entry_id != entry.entry_id and other.disabled_by is None
           for other in hass.config_entries.async_entries(DOMAIN)):
        return
    _delete_retired_issues(hass)
    try:
        # The last child removed: with the Dashboard download on disk its resource
        # takes over in place; otherwise the integration's resource goes, since
        # its path is gone after a restart.
        await async_remove_card_resources(hass)
    except Exception:
        _LOGGER.warning("Baby Tracker resource could not be handed back", exc_info=True)
    await async_remove_ownership_if_empty(hass)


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

    def _call_commands(call: ServiceCall) -> tuple[str, BabyCommands, Actor]:
        try:
            entry_id = _resolve_entry_id(hass, call.data)
            storage = _storage(hass, entry_id)
        except (KeyError, ValueError) as err:
            message = str(err) if isinstance(err, ValueError) else "child is not loaded"
            raise ServiceValidationError(
                message, translation_domain=DOMAIN, translation_key="invalid_request",
                translation_placeholders={"error": message},
            ) from err
        actor = Actor(user_id=call.context.user_id, system=call.context.user_id is None)
        return entry_id, BabyCommands(hass, storage), actor

    async def _run(call: ServiceCall, command):
        """Map the shared command errors to Home Assistant service errors."""
        try:
            return await command
        except PermissionError as err:
            raise Unauthorized(context=call.context) from err
        except ValueError as err:
            raise ServiceValidationError(
                str(err), translation_domain=DOMAIN, translation_key="invalid_request",
                translation_placeholders={"error": str(err)},
            ) from err

    def _service_time(value: Any = None) -> datetime:
        """Parse an optional service time, reporting bad input in the user's language."""
        try:
            return _parse_service_time(value)
        except (TypeError, ValueError, OverflowError, OSError) as err:
            raise ServiceValidationError(
                f"invalid time: {value}", translation_domain=DOMAIN, translation_key="invalid_time",
                translation_placeholders={"value": str(value)},
            ) from err

    async def _handle_log_feeding(call: ServiceCall) -> None:
        entry_id, commands, actor = _call_commands(call)
        entry_time = _service_time(call.data.get("time"))
        entry: dict[str, Any] = {
            "type": call.data["type"],
            "time": entry_time.strftime("%H:%M"),
            "amount": str(call.data.get("amount", "")),
            "notes": call.data.get("notes", ""),
            "timestamp": _datetime_ms(entry_time),
        }
        if side := call.data.get("side"):
            entry["side"] = side
        await _run(call, commands.add_entry(actor, CATEGORY_FEEDING, entry))
        _notify_entry_added(hass, entry_id, CATEGORY_FEEDING)

    async def _handle_log_diaper(call: ServiceCall) -> None:
        entry_id, commands, actor = _call_commands(call)
        entry_time = _service_time(call.data.get("time"))
        entry = {
            "type": call.data["type"],
            "time": entry_time.strftime("%H:%M"),
            "notes": call.data.get("notes", ""),
            "timestamp": _datetime_ms(entry_time),
        }
        await _run(call, commands.add_entry(actor, CATEGORY_DIAPERS, entry))
        _notify_entry_added(hass, entry_id, CATEGORY_DIAPERS)

    async def _handle_log_sleep(call: ServiceCall) -> None:
        entry_id, commands, actor = _call_commands(call)
        action = call.data.get("action")
        start = call.data.get("start")
        end = call.data.get("end")

        if start is not None and end is not None:
            start_ms = _datetime_ms(_service_time(start))
            end_ms = _datetime_ms(_service_time(end))
            if end_ms <= start_ms:
                raise ServiceValidationError(
                    "end must be after start", translation_domain=DOMAIN,
                    translation_key="end_before_start",
                )
            await _run(call, commands.add_entry(
                actor, CATEGORY_SLEEP,
                build_sleep_entry_from_timer(
                    start_ms=start_ms,
                    end_ms=end_ms,
                    tz=timezone.utc,
                ),
            ))
            _notify_entry_added(hass, entry_id, CATEGORY_SLEEP)
            return

        if action == "start":
            start_ms = _datetime_ms(_service_time(start))
            await _run(call, commands.timer_start(actor, TIMER_SLEEP, start_ms=start_ms))
            _notify_entry_added(hass, entry_id, "running_timers", operation="timer_started")
            return

        if action == "stop":
            end_ms = _datetime_ms(_service_time(end))
            result = await _run(call, commands.timer_stop(
                actor, TIMER_SLEEP, end_ms=end_ms, only_if_running=True))
            if result.get("entry") is None:
                raise ServiceValidationError(
                    "sleep timer is not running", translation_domain=DOMAIN,
                    translation_key="timer_not_running",
                )
            _notify_entry_added(hass, entry_id, result["category"])
            return

        raise ServiceValidationError(
            "log_sleep requires action start/stop or explicit start+end", translation_domain=DOMAIN,
            translation_key="sleep_action_required",
        )

    async def _handle_log_growth(call: ServiceCall) -> ServiceResponse:
        entry_id, commands, actor = _call_commands(call)
        today = dt_util.now().date()
        day: date = call.data.get("date") or today
        if day > today:
            raise ServiceValidationError(
                "date cannot be in the future", translation_domain=DOMAIN,
                translation_key="future_date",
            )
        stamp = _datetime_ms(dt_util.now())
        entries = [
            {"category": CATEGORY_GROWTH, "entry": {
                "type": kind, "value": float(call.data[field]),
                "date": day.isoformat(), "timestamp": stamp}}
            for field, (kind, _) in GROWTH_FIELDS.items() if field in call.data
        ]
        saved = await _run(call, commands.add_entries(actor, entries))
        _notify_entry_added(hass, entry_id, CATEGORY_GROWTH)
        return {"entry_id": entry_id, "records": [
            {"category": item["category"], "record_id": item["entry"]["id"], "type": request["entry"]["type"]}
            for item, request in zip(saved, entries)
        ]}

    async def _handle_start_timer(call: ServiceCall) -> None:
        entry_id, commands, actor = _call_commands(call)
        kind = TIMER_KINDS[call.data["timer"]]
        side = call.data.get("side")
        if side and kind != TIMER_BF:
            raise ServiceValidationError(
                "side is only used by the breastfeeding timer", translation_domain=DOMAIN,
                translation_key="side_without_breastfeeding",
            )
        await _run(call, commands.timer_start(actor, kind, start_ms=_datetime_ms(dt_util.now()), side=side))
        _notify_entry_added(hass, entry_id, "running_timers", operation="timer_started")

    async def _handle_stop_timer(call: ServiceCall) -> ServiceResponse:
        entry_id, commands, actor = _call_commands(call)
        kind = TIMER_KINDS[call.data["timer"]]
        result = await _run(call, commands.timer_stop(
            actor, kind, end_ms=_datetime_ms(dt_util.now()), only_if_running=True))
        if result.get("entry") is None:
            raise ServiceValidationError(
                f"{call.data['timer']} timer is not running", translation_domain=DOMAIN,
                translation_key="timer_not_running",
            )
        _notify_entry_added(hass, entry_id, result["category"])
        return {"entry_id": entry_id, "category": result["category"],
                "record_id": result["entry"]["id"]}

    async def _handle_undo_last(call: ServiceCall) -> ServiceResponse:
        entry_id, commands, actor = _call_commands(call)
        try:
            removed = await _run(call, commands.undo_last(actor, call.data.get("category")))
        except NothingToUndo as err:
            raise ServiceValidationError(
                "nothing to undo", translation_domain=DOMAIN, translation_key="nothing_to_undo",
            ) from err
        for category in dict.fromkeys(item["category"] for item in removed):
            _notify_entry_added(hass, entry_id, category, operation="deleted")
        return {"entry_id": entry_id, "removed": [
            {"category": item["category"], "record_id": item["id"]} for item in removed]}

    hass.services.async_register(
        DOMAIN, SERVICE_LOG_GROWTH, _handle_log_growth,
        schema=_SERVICE_LOG_GROWTH_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_START_TIMER, _handle_start_timer, schema=_SERVICE_START_TIMER_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_STOP_TIMER, _handle_stop_timer,
        schema=_SERVICE_STOP_TIMER_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UNDO_LAST, _handle_undo_last,
        schema=_SERVICE_UNDO_LAST_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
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
