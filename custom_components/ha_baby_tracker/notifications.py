"""Optional feeding and diaper reminders (5.4.4), off by default.

Per child an administrator chooses in Options after how many hours without a
feeding (or a diaper change) Home Assistant should remind. One persistent
notification per child and kind is created for each overdue period and
replaced, never duplicated; a new matching record dismisses it. Optionally the
same text goes to chosen notify services (phones); a missing service is
skipped with a warning. The remembered period is kept in a private Store, so a
restart never repeats a reminder that was already sent.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DIAPER_REMINDER,
    CONF_FEEDING_REMINDER,
    CONF_NOTIFY_SERVICES,
    DOMAIN,
    signal_child_updated,
)
from .daily import feeding_records
from .model import CATEGORY_DIAPERS, CATEGORY_FEEDING, last_entry_datetime, reminder_step

_LOGGER = logging.getLogger(__name__)

KINDS = {CATEGORY_FEEDING: CONF_FEEDING_REMINDER, CATEGORY_DIAPERS: CONF_DIAPER_REMINDER}

TEXT = {
    "en": {
        CATEGORY_FEEDING: ("Feeding reminder: {name}",
                           "{name}: {elapsed} since the last feeding (at {clock}). This reminder goes away when the next feeding is saved."),
        CATEGORY_DIAPERS: ("Diaper reminder: {name}",
                           "{name}: {elapsed} since the last diaper change (at {clock}). This reminder goes away when the next diaper is saved."),
        "test": ("Baby Tracker: test", "Test notification for {name}. Feeding and diaper reminders will look like this."),
    },
    "pl": {
        CATEGORY_FEEDING: ("Przypomnienie o karmieniu: {name}",
                           "{name}: od ostatniego karmienia ({clock}) minęło {elapsed}. Przypomnienie zniknie po zapisaniu kolejnego karmienia."),
        CATEGORY_DIAPERS: ("Przypomnienie o pielusze: {name}",
                           "{name}: od ostatniej zmiany pieluchy ({clock}) minęło {elapsed}. Przypomnienie zniknie po zapisaniu kolejnej pieluchy."),
        "test": ("Baby Tracker: test", "Powiadomienie testowe dla: {name}. Tak będą wyglądać przypomnienia o karmieniu i pielusze."),
    },
}


def _lang(hass: HomeAssistant) -> str:
    return "pl" if str(getattr(hass.config, "language", "") or "").lower().startswith("pl") else "en"


def notification_id(entry_id: str, kind: str) -> str:
    """One Home Assistant notification per child and kind."""
    return f"{DOMAIN}_reminder_{entry_id}_{kind}"


def test_notification_id(entry_id: str) -> str:
    return f"{DOMAIN}_reminder_{entry_id}_test"


def reminder_settings(options: Any) -> dict[str, Any]:
    """Hours per kind (0 = off) and the chosen notify services."""
    options = options if isinstance(options, dict) else {}
    hours = {}
    for kind, key in KINDS.items():
        try:
            value = float(options.get(key) or 0)
        except (TypeError, ValueError):
            value = 0.0
        hours[kind] = value if value > 0 else 0.0
    services = options.get(CONF_NOTIFY_SERVICES)
    return {"hours": hours,
            "notify_services": [str(item) for item in services if isinstance(item, str) and item]
            if isinstance(services, list) else []}


def available_notify_services(hass: HomeAssistant) -> list[str]:
    """Existing notify.* services (for example mobile_app_ phones)."""
    services = hass.services.async_services().get("notify", {})
    return sorted(str(name) for name in services)


def _elapsed(minutes: int) -> str:
    hours, rest = divmod(max(0, minutes), 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


async def async_deliver(hass: HomeAssistant, title: str, message: str, services: list[str],
                        persistent_id: str) -> list[str]:
    """Create/replace the HA notification and send to the chosen notify services."""
    from homeassistant.components import persistent_notification
    from homeassistant.setup import async_setup_component

    await async_setup_component(hass, "persistent_notification", {})
    persistent_notification.async_create(hass, message, title=title, notification_id=persistent_id)
    delivered = ["persistent_notification"]
    for service in services:
        if not hass.services.has_service("notify", service):
            _LOGGER.warning("Baby Tracker reminder: notify.%s is not available and was skipped", service)
            continue
        payload: dict[str, Any] = {"title": title, "message": message}
        if service.startswith("mobile_app_"):
            # The phone replaces its previous reminder instead of stacking it.
            payload["data"] = {"tag": persistent_id}
        try:
            await hass.services.async_call("notify", service, payload, blocking=True)
            delivered.append(f"notify.{service}")
        except Exception as err:  # noqa: BLE001 - one phone must not stop the others
            _LOGGER.warning("Baby Tracker reminder could not be sent to notify.%s: %s", service, err)
    return delivered


async def async_send_test(hass: HomeAssistant, entry: ConfigEntry, options: dict[str, Any]) -> list[str]:
    """Send one test notification with the given (not yet saved) options."""
    title, message = TEXT[_lang(hass)]["test"]
    return await async_deliver(hass, title, message.format(name=entry.title),
                               reminder_settings(options)["notify_services"], test_notification_id(entry.entry_id))


class ReminderNotifier:
    """Evaluates one child's reminders after each save and once a minute."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, storage) -> None:
        self.hass = hass
        self.entry = entry
        self.storage = storage
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.reminders", private=True, atomic_writes=True)
        self._memory: dict[str, int] | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._again = False
        self._unsubs: list = []

    @property
    def settings(self) -> dict[str, Any]:
        return reminder_settings(dict(self.entry.options))

    async def async_start(self) -> None:
        self._unsubs.append(async_dispatcher_connect(
            self.hass, signal_child_updated(self.entry.entry_id), self.schedule))
        self._unsubs.append(async_track_time_interval(self.hass, self.schedule, timedelta(minutes=1)))
        self.schedule()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs = []
        if self._task is not None and not self._task.done():
            self._task.cancel()

    @callback
    def schedule(self, _payload: Any = None) -> None:
        if self._task is not None and not self._task.done():
            self._again = True
            return
        self._task = self.hass.async_create_task(self._run(), f"{DOMAIN}_reminders")

    async def _run(self) -> None:
        while True:
            self._again = False
            try:
                await self.async_evaluate()
            except Exception:  # noqa: BLE001 - a reminder must never break tracking
                _LOGGER.exception("Baby Tracker reminder check failed")
            if not self._again:
                return

    async def _load_memory(self) -> dict[str, int]:
        if self._memory is None:
            raw = await self._store.async_load()
            self._memory = {key: int(value) for key, value in (raw or {}).items()
                            if key in KINDS and isinstance(value, (int, float)) and not isinstance(value, bool)}
        return self._memory

    async def async_evaluate(self, now: datetime | None = None) -> None:
        async with self._lock:
            settings = self.settings
            memory = await self._load_memory()
            if not any(settings["hours"].values()) and not memory:
                return
            current = now or dt_util.utcnow()
            now_ms = int(current.timestamp() * 1000)
            state = await self.storage.async_read_state()
            updated = dict(memory)
            for kind in KINDS:
                entries = feeding_records(state) if kind == CATEGORY_FEEDING else state.get(kind) or []
                last = last_entry_datetime(entries, tz=timezone.utc, now=current)
                last_ms = int(last.timestamp() * 1000) if last is not None else None
                action, period = reminder_step(last_ms=last_ms, hours=settings["hours"][kind],
                                               now_ms=now_ms, notified_for=memory.get(kind))
                if period is None:
                    updated.pop(kind, None)
                else:
                    updated[kind] = period
                if action == "dismiss":
                    self._dismiss(kind)
                elif action == "notify":
                    await self._notify(kind, last, now_ms - last_ms, settings["notify_services"])
            if updated != memory:
                self._memory = updated
                await self._store.async_save(updated)

    async def _notify(self, kind: str, last: datetime, elapsed_ms: int, services: list[str]) -> None:
        lang = _lang(self.hass)
        title, message = TEXT[lang][kind]
        clock = dt_util.as_local(last).strftime("%H:%M")
        values = {"name": self.entry.title, "clock": clock, "elapsed": _elapsed(elapsed_ms // 60_000)}
        await async_deliver(self.hass, title.format(**values), message.format(**values), services,
                            notification_id(self.entry.entry_id, kind))

    def _dismiss(self, kind: str) -> None:
        from homeassistant.components import persistent_notification

        persistent_notification.async_dismiss(self.hass, notification_id(self.entry.entry_id, kind))


async def async_remove_reminders(hass: HomeAssistant, entry_id: str) -> None:
    """A removed child leaves no reminder or remembered period behind."""
    from homeassistant.components import persistent_notification

    for kind in KINDS:
        persistent_notification.async_dismiss(hass, notification_id(entry_id, kind))
    persistent_notification.async_dismiss(hass, test_notification_id(entry_id))
    await Store(hass, 1, f"{DOMAIN}.{entry_id}.reminders", private=True, atomic_writes=True).async_remove()
