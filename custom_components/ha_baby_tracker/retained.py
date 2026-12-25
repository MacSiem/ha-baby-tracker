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

"Gone" means confirmed only for a notice that was proven to be written to the
issue registry's file of this installation: the registry is saved seconds (at
start-up minutes) later than the diary, so a hard restart may lose a notice.
That proof is kept in a mark beside the file. A deletion also needs that file to
be readable and to lack the notice, and the proof is void once Home Assistant
has set the registry aside as damaged.
"""
from __future__ import annotations

import asyncio
import json
import logging
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from homeassistant.core import HassJob, HomeAssistant, callback
from homeassistant.helpers import instance_id
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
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
_CHECK = "ha_baby_tracker_retained_check"
# Seconds between looks at the registry's file; it is written 10 s, at start-up 180 s, after a change.
_CHECK_AFTER = (15, 60, 120, 300)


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
    """Which file this module wrote last, where, and which notices are proven to be on disk.

    A file put back from a backup or copied from another installation is recognized by it.
    """
    return Store(hass, 1, f"{RETAINED_STORE_KEY}_mark", private=True, atomic_writes=True)


def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


async def _load(store: SafeStore) -> dict[str, Any]:
    raw = await store.async_load()
    if raw is None:
        # A file moved back later keeps its time and size; the proofs of before must not apply to it.
        await _mark_store(store.hass).async_remove()
        raw = {}
    return {**raw, "diaries": dict(raw.get("diaries") or {})}


def _registry_path(hass: HomeAssistant) -> str:
    return hass.config.path(".storage", ir.STORAGE_KEY)


def _registry_resets(path: str) -> list[str]:
    """Copies of the issue registry that Home Assistant set aside as damaged."""
    own = Path(path)
    return sorted(copy.name for copy in own.parent.glob(f"{own.name}.corrupt.*"))


async def _own_mark(hass: HomeAssistant, store: SafeStore) -> dict[str, Any] | None:
    """The mark, when it was written here for the very file that was read.

    Its proofs are dropped when the registry was reset since: the notices
    vanished then without anyone confirming anything.
    """
    mark = await _mark_store(hass).async_load()
    if isinstance(mark, dict) and mark.get("file") == store.mark \
            and mark.get("instance") == await instance_id.async_get(hass):
        resets = await hass.async_add_executor_job(_registry_resets, _registry_path(hass))
        if set(resets) - set(mark.get("reset") or ()):
            return {**mark, "shown": []}
        return mark
    return None


async def _new_mark(hass: HomeAssistant, store: SafeStore, data: dict[str, Any], shown: set[str]) -> dict[str, Any]:
    return {"file": store.mark, "instance": await instance_id.async_get(hass),
            "shown": sorted(shown & set(data["diaries"])),
            "reset": await hass.async_add_executor_job(_registry_resets, _registry_path(hass))}


def _read_notices(path: str) -> set[str] | None:
    """Our issues in the registry's file; None: it is missing or cannot be read, so it says nothing.

    The file, not the registry in memory: Home Assistant gives no signal when it
    has written the registry. A wrong or unknown answer only keeps a diary longer.
    """
    try:
        issues = json.loads(Path(path).read_bytes())["data"]["issues"]
        return {issue["issue_id"] for issue in issues if issue["domain"] == DOMAIN}
    except (OSError, ValueError, KeyError, TypeError):
        return None


async def _written_notices(hass: HomeAssistant) -> set[str] | None:
    return await hass.async_add_executor_job(_read_notices, _registry_path(hass))


@callback
def _proven(hass: HomeAssistant, written: set[str] | None, diaries: dict[str, Any]) -> set[str]:
    """The diaries whose notice is both shown now and written to disk."""
    registry = ir.async_get(hass)
    return {key for key in diaries if retained_issue_id(key) in (written or ())
            and registry.async_get_issue(DOMAIN, retained_issue_id(key)) is not None}


@callback
def _check_later(hass: HomeAssistant, attempt: int = 0) -> None:
    """Record new notices once they are on disk.

    Without this, a deletion confirmed after the last child was removed would be
    forgotten: Baby Tracker does not load then, so no start sees the notice.
    """
    async def check(_now: datetime) -> None:
        hass.data.pop(_CHECK, None)
        try:
            async with _lock(hass):
                store = _store(hass)
                data = await _load(store)
                mark = await _own_mark(hass, store)
                if mark is None:
                    return
                written = await _written_notices(hass)
                shown = set(mark.get("shown") or ()) | _proven(hass, written, data["diaries"])
                if (new := await _new_mark(hass, store, data, shown)) != mark:
                    await _mark_store(hass).async_save(new)
        except Exception:  # noqa: BLE001 - without the proof a diary is only kept longer
            _LOGGER.debug("Baby Tracker could not check the notices of kept diaries", exc_info=True)
            return
        # A notice created while this check ran has its own, fresh row of checks.
        if set(data["diaries"]) - shown and attempt + 1 < len(_CHECK_AFTER) and _CHECK not in hass.data:
            _check_later(hass, attempt + 1)

    if cancel := hass.data.pop(_CHECK, None):
        cancel()
    hass.data[_CHECK] = async_call_later(hass, _CHECK_AFTER[attempt], HassJob(check, cancel_on_shutdown=True))


async def _save(hass: HomeAssistant, store: SafeStore, data: dict[str, Any], shown: set[str] | None = None) -> None:
    """Save with the Store that read the file: it refuses when another file was put there since."""
    if not data["diaries"]:
        await store.async_remove()
        await _mark_store(hass).async_remove()
        return
    if shown is None:  # proofs hold only for the file they were recorded with
        shown = set((await _own_mark(hass, store) or {}).get("shown") or ())
    # Confirmed with a fresh Store, as for the child's own records.
    await store.async_save_confirmed(data)
    await _mark_store(hass).async_save(await _new_mark(hass, store, data, shown))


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
        # Shown in Repairs; a written issue gone while the copy remains was confirmed for deletion.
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
    _check_later(hass)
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

    A copy whose issue was on disk here but no longer exists, neither in memory
    nor in the registry's file, was confirmed for deletion in Repairs while Baby
    Tracker was not loaded (no child left), so it goes now. Every other copy
    without an issue gets one again: a file that was put back or copied, a notice
    that a hard restart lost, or a registry that was reset. A copy chosen for
    restoring when a child was added stays: that choice is the later one.
    """
    registry = ir.async_get(hass)
    restoring = {entry.data.get(CONF_RESTORE_DIARY) for entry in hass.config_entries.async_entries(DOMAIN)}
    async with _lock(hass):
        store = _store(hass)
        data = await _load(store)
        mark = await _own_mark(hass, store)
        shown = set((mark or {}).get("shown") or ())
        written = await _written_notices(hass)
        confirmed, created = [], False
        for diary_id, item in data["diaries"].items():
            current = registry.async_get_issue(DOMAIN, retained_issue_id(diary_id))
            if current is not None:
                if current.translation_key != _issue_key(item):
                    _create_issue(hass, diary_id, item)
                continue
            if item.get("issue") and diary_id in shown and diary_id not in restoring \
                    and written is not None and retained_issue_id(diary_id) not in written:
                confirmed.append(diary_id)
            else:
                item["issue"] = created = True
                _create_issue(hass, diary_id, item)
        for diary_id in confirmed:
            data["diaries"].pop(diary_id)
        shown |= _proven(hass, written, data["diaries"])
        if confirmed or created:
            await _save(hass, store, data, shown)
        elif data["diaries"] and (new := await _new_mark(hass, store, data, shown)) != mark:
            await _mark_store(hass).async_save(new)
        if confirmed:
            _LOGGER.info("Deleted %s kept Baby Tracker diaries: their notices were removed from Repairs",
                         len(confirmed))
    if set(data["diaries"]) - shown:
        _check_later(hass)
    for domain, issue_id in list(registry.issues):
        if domain == DOMAIN and issue_id.startswith(ISSUE_PREFIX) \
                and issue_id[len(ISSUE_PREFIX):] not in data["diaries"]:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
