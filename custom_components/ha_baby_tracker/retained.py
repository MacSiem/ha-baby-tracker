"""Diaries kept after a child is removed (5.4.4).

Removing a child's config entry used to delete its Store at once, so removing
the integration entry while troubleshooting destroyed the diary for good. Now
the records and the child's access rules are kept as a retained copy in one
private Store for ``RETAINED_DAYS`` days. Adding a child offers to restore a
retained diary; copies older than that are deleted when Baby Tracker starts.
"""
from __future__ import annotations

import asyncio
import logging
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .model import RETAINED_DAYS, diary_entry_count, diary_is_empty, normalize_state, retained_is_expired

_LOGGER = logging.getLogger(__name__)

RETAINED_STORE_KEY = f"{DOMAIN}.retained"
RETAINED_STORE_VERSION = 1
CONF_RESTORE_DIARY = "restore_diary"
_LOCK = "ha_baby_tracker_retained_lock"


def _lock(hass: HomeAssistant) -> asyncio.Lock:
    if _LOCK not in hass.data:
        hass.data[_LOCK] = asyncio.Lock()
    return hass.data[_LOCK]


def _store(hass: HomeAssistant) -> Store:
    return Store(hass, RETAINED_STORE_VERSION, RETAINED_STORE_KEY, private=True, atomic_writes=True)


def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


async def _load(hass: HomeAssistant) -> dict[str, Any]:
    raw = await _store(hass).async_load()
    diaries = raw.get("diaries") if isinstance(raw, dict) else None
    return {"diaries": {str(key): value for key, value in diaries.items() if isinstance(value, dict)}
            if isinstance(diaries, dict) else {}}


async def _save(hass: HomeAssistant, data: dict[str, Any]) -> None:
    store = _store(hass)
    if not data["diaries"]:
        await store.async_remove()
        return
    await store.async_save(data)
    # Confirm with a fresh Store, as for the child's own records.
    if await _store(hass).async_load() != data:
        raise ValueError("Retained diary save could not be confirmed")


async def async_retain_diary(hass: HomeAssistant, *, name: str, date_of_birth: Any,
                             source_entry_id: str, state: Any, access: Any) -> str | None:
    """Keep a removed child's records and access rules; None when there is nothing to keep."""
    if diary_is_empty(state):
        return None
    item = {
        "name": str(name),
        "date_of_birth": date_of_birth,
        "removed_at": _utcnow().isoformat(),
        "entries": diary_entry_count(state),
        "source_entry_id": source_entry_id,
        "data": normalize_state(state),
        "access": deepcopy(access) if isinstance(access, dict) else None,
    }
    diary_id = uuid4().hex
    async with _lock(hass):
        data = await _load(hass)
        data["diaries"][diary_id] = item
        await _save(hass, data)
    return diary_id


async def async_list_retained(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Return retained diaries (without their records), newest first, after expiry."""
    await async_purge_expired(hass)
    async with _lock(hass):
        data = await _load(hass)
    ordered = sorted(data["diaries"].items(), key=lambda item: str(item[1].get("removed_at")), reverse=True)
    return {key: {field: value for field, value in item.items() if field not in ("data", "access")}
            for key, item in ordered}


async def async_get_retained(hass: HomeAssistant, diary_id: str) -> dict[str, Any] | None:
    async with _lock(hass):
        item = (await _load(hass))["diaries"].get(str(diary_id))
    return deepcopy(item) if item is not None else None


async def async_discard_retained(hass: HomeAssistant, diary_id: str) -> None:
    async with _lock(hass):
        data = await _load(hass)
        if data["diaries"].pop(str(diary_id), None) is not None:
            await _save(hass, data)


async def async_purge_expired(hass: HomeAssistant, now: datetime | None = None) -> int:
    """Delete retained copies older than RETAINED_DAYS; return how many went."""
    current = now or _utcnow()
    async with _lock(hass):
        data = await _load(hass)
        expired = [key for key, item in data["diaries"].items()
                   if retained_is_expired(item, current, days=RETAINED_DAYS)]
        for key in expired:
            data["diaries"].pop(key)
        if expired:
            await _save(hass, data)
            _LOGGER.info("Deleted %s Baby Tracker diaries removed more than %s days ago",
                         len(expired), RETAINED_DAYS)
    return len(expired)
