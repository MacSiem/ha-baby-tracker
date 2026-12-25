"""Diaries kept after a child is removed (5.4.4).

Removing a child's config entry used to delete its Store at once, so removing
the integration entry while troubleshooting destroyed the diary for good. Now
the records and the child's access rules are kept as a retained copy in one
private Store for ``RETAINED_DAYS`` days. Adding a child offers to restore a
retained diary; copies older than that are deleted when Baby Tracker starts.

Each kept diary is visible in Repairs (a persistent issue, so it survives a
restart even when no child is left) with a fix flow that deletes it now.
Without any child Home Assistant does not load Baby Tracker after a restart,
so Repairs then offers only its generic confirmation, which removes the issue
but cannot reach this module; the copy is deleted the next time Baby Tracker
starts, because its issue was shown and is gone.
"""
from __future__ import annotations

import asyncio
import logging
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .safe_store import DAMAGED, SafeStore, StoreUnreadableError
from .model import RETAINED_DAYS, diary_entry_count, diary_is_empty, normalize_state, retained_is_expired

_LOGGER = logging.getLogger(__name__)

RETAINED_STORE_KEY = f"{DOMAIN}.retained"
RETAINED_STORE_VERSION = 1
CONF_RESTORE_DIARY = "restore_diary"
_LOCK = "ha_baby_tracker_retained_lock"
ISSUE_RETAINED = "retained_diary"
ISSUE_PREFIX = f"{ISSUE_RETAINED}_"


def retained_issue_id(diary_id: str) -> str:
    return f"{ISSUE_PREFIX}{diary_id}"


def _issue_key(item: dict[str, Any]) -> str:
    """Pick the text whose word for "record" agrees with the count (1, 2-4, 5+).

    Home Assistant accepts only plain placeholders, so each form is a key.
    """
    count = int(item.get("entries") or 0)
    if count == 1:
        return f"{ISSUE_RETAINED}_one"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return f"{ISSUE_RETAINED}_few"
    return ISSUE_RETAINED


@callback
def _create_issue(hass: HomeAssistant, diary_id: str, item: dict[str, Any]) -> None:
    try:
        removed = datetime.fromisoformat(str(item.get("removed_at")))
    except ValueError:
        removed = _utcnow()
    if removed.tzinfo is None:
        removed = removed.replace(tzinfo=timezone.utc)
    until = dt_util.as_local(removed + timedelta(days=RETAINED_DAYS)).date()
    ir.async_create_issue(
        hass, DOMAIN, retained_issue_id(diary_id),
        is_fixable=True, is_persistent=True, severity=ir.IssueSeverity.WARNING,
        translation_key=_issue_key(item),
        translation_placeholders={
            "name": str(item.get("name") or "?"), "entries": str(int(item.get("entries") or 0)),
            "until": until.isoformat(),
        },
        data={"diary_id": diary_id},
    )


@callback
def _delete_issue(hass: HomeAssistant, diary_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, retained_issue_id(diary_id))


def _lock(hass: HomeAssistant) -> asyncio.Lock:
    if _LOCK not in hass.data:
        hass.data[_LOCK] = asyncio.Lock()
    return hass.data[_LOCK]


def _is_retained(data: Any) -> bool:
    return isinstance(data, dict) and isinstance(data.get("diaries"), dict) \
        and all(isinstance(item, dict) for item in data["diaries"].values())


def _store(hass: HomeAssistant) -> SafeStore:
    return SafeStore(hass, RETAINED_STORE_VERSION, RETAINED_STORE_KEY, valid=_is_retained)


def _mark_store(hass: HomeAssistant) -> Store:
    """Which file this module wrote last, so that one put back from a backup is recognized."""
    return Store(hass, 1, f"{RETAINED_STORE_KEY}_mark", private=True, atomic_writes=True)


def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


async def _load(store: SafeStore) -> dict[str, Any]:
    raw = await store.async_load() or {}
    return {**raw, "diaries": dict(raw.get("diaries") or {})}


async def _save(hass: HomeAssistant, store: SafeStore, data: dict[str, Any]) -> None:
    """Save with the Store that read the file: it refuses when another file was put there since."""
    if not data["diaries"]:
        await store.async_remove()
        return
    # Confirmed with a fresh Store, as for the child's own records.
    await store.async_save_confirmed(data)
    await _mark_store(hass).async_save({"file": store.mark})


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
        # Shown in Repairs; an issue gone while the copy remains was confirmed for deletion.
        "issue": True,
    }
    diary_id = uuid4().hex
    async with _lock(hass):
        store = _store(hass)
        try:
            data = await _load(store)
        except StoreUnreadableError as err:
            if err.reason != DAMAGED:
                raise
            data = {"diaries": {}}  # Home Assistant keeps the damaged file under another name
        data["diaries"][diary_id] = item
        await _save(hass, store, data)
    _create_issue(hass, diary_id, item)
    return diary_id


async def async_list_retained(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Return retained diaries (without their records), newest first, after expiry."""
    await async_purge_expired(hass)
    async with _lock(hass):
        store = _store(hass)
        data = await _load(store)
    ordered = sorted(data["diaries"].items(), key=lambda item: str(item[1].get("removed_at")), reverse=True)
    return {key: {field: value for field, value in item.items() if field not in ("data", "access")}
            for key, item in ordered}


async def async_get_retained(hass: HomeAssistant, diary_id: str) -> dict[str, Any] | None:
    async with _lock(hass):
        item = (await _load(_store(hass)))["diaries"].get(str(diary_id))
    return deepcopy(item) if item is not None else None


async def async_discard_retained(hass: HomeAssistant, diary_id: str) -> None:
    async with _lock(hass):
        store = _store(hass)
        data = await _load(store)
        if data["diaries"].pop(str(diary_id), None) is not None:
            await _save(hass, store, data)
    _delete_issue(hass, str(diary_id))


async def async_purge_expired(hass: HomeAssistant, now: datetime | None = None) -> int:
    """Delete retained copies older than RETAINED_DAYS; return how many went."""
    current = now or _utcnow()
    async with _lock(hass):
        store = _store(hass)
        data = await _load(store)
        expired = [key for key, item in data["diaries"].items()
                   if retained_is_expired(item, current, days=RETAINED_DAYS)]
        for key in expired:
            data["diaries"].pop(key)
            _delete_issue(hass, key)
        if expired:
            await _save(hass, store, data)
            _LOGGER.info("Deleted %s Baby Tracker diaries removed more than %s days ago",
                         len(expired), RETAINED_DAYS)
    return len(expired)


async def async_sync_retained_issues(hass: HomeAssistant) -> None:
    """At start-up: one Repairs issue per kept diary, none for a copy that is gone.

    A copy whose issue was shown but no longer exists was confirmed for deletion
    in Repairs while Baby Tracker was not loaded (no child left), so it goes now.
    A file that Baby Tracker did not write itself was put back by the user: its
    copies get their issue again instead.
    """
    registry = ir.async_get(hass)
    async with _lock(hass):
        store = _store(hass)
        data = await _load(store)
        mark = await _mark_store(hass).async_load()
        own = isinstance(mark, dict) and mark.get("file") == store.mark
        confirmed, created = [], False
        for diary_id, item in data["diaries"].items():
            current = registry.async_get_issue(DOMAIN, retained_issue_id(diary_id))
            if current is not None:
                if current.translation_key != _issue_key(item):
                    _create_issue(hass, diary_id, item)
                continue
            if item.get("issue") and own:
                confirmed.append(diary_id)
            else:
                item["issue"] = created = True
                _create_issue(hass, diary_id, item)
        for diary_id in confirmed:
            data["diaries"].pop(diary_id)
        if confirmed or created:
            await _save(hass, store, data)
        elif not own and data["diaries"]:
            # First start after an update from 5.4.4 or with a restored backup: every
            # diary has its notice, so one that goes missing later was confirmed.
            await _mark_store(hass).async_save({"file": store.mark})
        if confirmed:
            _LOGGER.info("Deleted %s kept Baby Tracker diaries confirmed in Repairs", len(confirmed))
    for domain, issue_id in list(registry.issues):
        if domain == DOMAIN and issue_id.startswith(ISSUE_PREFIX) \
                and issue_id[len(ISSUE_PREFIX):] not in data["diaries"]:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
