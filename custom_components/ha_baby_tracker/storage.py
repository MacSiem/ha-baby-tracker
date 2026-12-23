"""Store-backed persistence for HA Baby Tracker."""

from __future__ import annotations

import asyncio
import logging
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, STORAGE_VERSION
from .feature_access import admin_only_feature_access, default_feature_access, validate_feature_access
from .safe_store import SafeStore, StoreUnreadableError
from .model import (
    CATEGORIES,
    CATEGORY_BF_SESSIONS,
    CATEGORY_LACTATION,
    CATEGORY_SLEEP,
    MAX_CATEGORY_ENTRIES,
    TIMER_BF,
    TIMER_SLEEP,
    build_bf_session_from_timer,
    build_migration_plan,
    build_sleep_entry_from_timer,
    category_or_raise,
    copy_entry_with_id,
    diary_is_empty,
    entry_timestamp_ms,
    merge_migration_slice,
    normalize_state,
    trim_entries,
    validate_entry_payload,
)

_LOGGER = logging.getLogger(__name__)

ISSUE_STORAGE_NEAR_LIMIT = "storage_near_limit"
# Warn at 90 % of the per-category cap; beyond the cap the oldest records
# of that category are trimmed on the next save.
CAPACITY_WARNING_ENTRIES = MAX_CATEGORY_ENTRIES * 9 // 10
EXPORT_HELP_URL = "https://github.com/MacSiem/ha-baby-tracker#reviewed-json-export"
# Category names in the Repairs text (English, Polish).
CATEGORY_LABELS = {
    "feeding": ("feeding", "karmienie"),
    "lactation": ("lactation", "laktacja"),
    "diapers": ("diapers", "pieluchy"),
    "sleep": ("sleep", "sen"),
    "growth": ("growth", "wzrost"),
    "bf_sessions": ("breastfeeding sessions", "sesje karmienia piersią"),
}
# How many recent saves ``undo_last`` can step back through (in memory only).
RECENT_SAVES_LIMIT = 20


def _is_diary(data: Any) -> bool:
    return isinstance(data, dict) and all(
        isinstance(data.get(category), (list, type(None))) for category in CATEGORIES)


def _diary_loses(data: dict[str, Any]) -> bool:
    """Whether ``normalize_state`` leaves out something that this file holds."""
    timers = data.get("running_timers") or data.get("_runningTimers")
    if timers and (not isinstance(timers, dict) or set(timers) - {TIMER_SLEEP, TIMER_BF}):
        return True
    if data.get("running_timers") and data.get("_runningTimers"):
        return True
    return bool(set(data) - {*CATEGORIES, "running_timers", "_runningTimers"})


def _access_loses(data: Any) -> bool:
    try:
        validate_feature_access(data["policy"])
    except (KeyError, TypeError, ValueError):
        return True
    return bool(set(data) - {"policy", "revision"})


def storage_issue_id(entry_id: str) -> str:
    """Return the Repairs issue ID for one child's storage capacity."""
    return f"{ISSUE_STORAGE_NEAR_LIMIT}_{entry_id}"


class EntryIdInUseError(ValueError):
    """Another record already has this id; nothing was saved."""


class BabyTrackerStorage:
    """Thin async wrapper around Home Assistant Store for one child entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Bind storage to a Home Assistant instance and config entry."""
        self.hass = hass
        self.entry_id = entry_id
        self._store = SafeStore(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", valid=_is_diary, loses=_diary_loses)
        self._lock = asyncio.Lock()
        self.command_lock = asyncio.Lock()
        self._policy_lock = asyncio.Lock()
        self._policy_store = SafeStore(hass, 1, f"{DOMAIN}.{entry_id}.access", what="access", loses=_access_loses)
        # Called once when a loaded child's file can no longer be read.
        self.on_unreadable = None
        self._policy_data = None
        self._keep_access_file = False
        self._data: dict[str, Any] | None = None
        self._capacity_key: tuple | None = None
        # Saves confirmed since Home Assistant started, newest last. Each item
        # is one transaction: a tuple of (category, record id) pairs.
        self._recent_saves: list[tuple[tuple[str, str], ...]] = []

    async def async_load(self) -> dict[str, Any]:
        """Load persisted state, creating defaults when absent."""
        async with self._lock:
            data = await self._ensure_loaded_locked()
            return deepcopy(data)

    async def async_get_state(self) -> dict[str, Any]:
        """Return the complete persisted state."""
        return await self.async_load()

    async def async_read_state(self) -> dict[str, Any]:
        """Return the saved state itself, for reading only.

        Copying a full diary (up to 10 000 records per category) blocks the
        event loop. Every write replaces the saved state instead of editing it,
        so a reader keeps a consistent snapshot. Callers must not change it.
        """
        async with self._lock:
            return await self._ensure_loaded_locked()

    async def async_get_category(
        self, category: str, *, since: str | None = None
    ) -> list[dict[str, Any]]:
        """Return one category, optionally filtered by an epoch-ms or ISO since value."""
        category = category_or_raise(category)
        data = await self.async_load()
        entries = data[category]
        since_ms = _parse_since_ms(since)
        if since_ms is None:
            return entries
        return [
            deepcopy(entry)
            for entry in entries
            if (entry_timestamp_ms(entry) or 0) >= since_ms
        ]

    async def async_add_entry(
        self, category: str, entry: dict[str, Any], *, before_save=None
    ) -> dict[str, Any]:
        """Append one card-compatible entry."""
        saved = await self.async_add_entries([{"category": category, "entry": entry}], before_save=before_save)
        return saved[0]["entry"]

    async def async_add_entries(
        self, entries: list[dict[str, Any]], *, before_save=None
    ) -> list[dict[str, Any]]:
        """Save one form and its optional linked record in a single transaction.

        A caller that names an ``id`` can repeat a save whose reply was lost: a
        record that is already there is returned with ``existing`` and not added
        again. The same id with other content is refused, so a corrected text is
        neither dropped nor written over the saved record. A record deleted in the
        meantime is added again, because the user asked to save it once more.
        """
        if not 1 <= len(entries) <= 3:
            raise ValueError("one to three entries are required")
        clean = [
            {"category": category_or_raise(item["category"]),
             "entry": copy_entry_with_id(item["entry"])}
            for item in entries
        ]
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            for item, asked in zip(clean, entries):
                category, entry = item["category"], item["entry"]
                stored = next((row for row in data[category] if isinstance(row, dict)
                               and row.get("id") == entry["id"]), None) if asked["entry"].get("id") else None
                if stored is not None:
                    if any(key not in stored or stored[key] != value for key, value in asked["entry"].items()):
                        raise EntryIdInUseError("another record already has this id; use update_entry to change it")
                    item.update(entry=deepcopy(stored), existing=True)
                    continue
                if category == CATEGORY_LACTATION:
                    data[category].insert(0, entry)
                else:
                    data[category].append(entry)
                self._apply_cap_locked(data, category)
            added = [(item["category"], str(item["entry"]["id"])) for item in clean if not item.get("existing")]
            if not added:
                return clean
            if before_save is not None:
                await before_save()
            await self._async_save_locked(data)
            self._remember_save_locked(added)
            return deepcopy(clean)

    async def async_update_entry(
        self, category: str, entry_id: str, patch: dict[str, Any], *, before_save=None
    ) -> dict[str, Any]:
        """Update one entry by id."""
        category = category_or_raise(category)
        if not entry_id:
            raise ValueError("entry_id is required")
        clean_patch = validate_entry_payload(patch)
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            for idx, existing in enumerate(data[category]):
                if str(existing.get("id")) == entry_id:
                    updated = deepcopy(existing)
                    updated.update(clean_patch)
                    updated["id"] = entry_id
                    updated = validate_entry_payload(updated)
                    data[category][idx] = updated
                    if before_save is not None:
                        await before_save()
                    await self._async_save_locked(data)
                    return deepcopy(updated)
        raise ValueError("entry not found")

    async def async_delete_entry(self, category: str, entry_id: str, *, before_save=None) -> bool:
        """Delete one entry by id."""
        category = category_or_raise(category)
        if not entry_id:
            raise ValueError("entry_id is required")
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            before = len(data[category])
            data[category] = [
                entry for entry in data[category] if str(entry.get("id")) != entry_id
            ]
            deleted = len(data[category]) != before
            if deleted:
                if before_save is not None:
                    await before_save()
                await self._async_save_locked(data)
            return deleted

    async def async_start_timer(
        self, kind: str, *, start_ms: int, side: str | None = None, before_save=None
    ) -> dict[str, Any]:
        """Persist a running timer."""
        if kind == TIMER_SLEEP:
            timer = {"startTime": start_ms}
        elif kind == TIMER_BF:
            timer = {"startTime": start_ms, "side": side or "left", "sessions": []}
        else:
            raise ValueError("kind must be sleep or bf")

        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            if existing := data["running_timers"].get(kind):
                return deepcopy(existing)
            data["running_timers"][kind] = timer
            if before_save is not None:
                await before_save()
            await self._async_save_locked(data)
            return deepcopy(timer)

    async def async_stop_timer(self, kind: str, *, end_ms: int, before_save=None, only_if_running=False) -> dict[str, Any]:
        """Stop a running timer and write the resulting entry."""
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            timer = data["running_timers"].get(kind)
            if not isinstance(timer, dict) or not timer.get("startTime"):
                if only_if_running and kind in (TIMER_SLEEP, TIMER_BF):
                    return {"category": CATEGORY_SLEEP if kind == TIMER_SLEEP else CATEGORY_BF_SESSIONS,
                            "entry": None}
                raise ValueError(f"{kind} timer is not running")

            if kind == TIMER_SLEEP:
                entry = copy_entry_with_id(
                    build_sleep_entry_from_timer(
                        start_ms=int(timer["startTime"]),
                        end_ms=end_ms,
                        tz=timezone.utc,
                    )
                )
                data[CATEGORY_SLEEP].append(entry)
                self._apply_cap_locked(data, CATEGORY_SLEEP)
                category = CATEGORY_SLEEP
            elif kind == TIMER_BF:
                entry = copy_entry_with_id(
                    build_bf_session_from_timer(timer, end_ms=end_ms)
                )
                data[CATEGORY_BF_SESSIONS].append(entry)
                self._apply_cap_locked(data, CATEGORY_BF_SESSIONS)
                category = CATEGORY_BF_SESSIONS
            else:
                raise ValueError("kind must be sleep or bf")

            data["running_timers"][kind] = None
            if before_save is not None:
                await before_save()
            await self._async_save_locked(data)
            self._remember_save_locked([(category, str(entry["id"]))])
            return {"category": category, "entry": deepcopy(entry)}

    async def async_last_saved(
        self, category: str | None = None
    ) -> tuple[tuple[str, str], ...] | None:
        """Return the newest remembered save whose records still exist.

        With ``category`` only saves that contain a record of that category
        qualify. Records removed in the meantime are skipped.
        """
        if category is not None:
            category = category_or_raise(category)
        async with self._lock:
            data = await self._ensure_loaded_locked()
            present_ids = {
                (name, str(entry.get("id")))
                for name in CATEGORIES
                for entry in data[name]
                if isinstance(entry, dict)
            }
            for save in reversed(self._recent_saves):
                present = tuple(record for record in save if record in present_ids)
                if present and (category is None
                                or any(name == category for name, _ in present)):
                    return present
            return None

    async def async_delete_records(
        self, records, *, before_save=None
    ) -> list[tuple[str, str]]:
        """Delete several records by (category, id) in one confirmed save."""
        wanted = {(category_or_raise(name), str(record_id)) for name, record_id in records}
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
            removed: list[tuple[str, str]] = []
            for name in sorted({name for name, _ in wanted}):
                kept = []
                for entry in data[name]:
                    key = (name, str(entry.get("id")) if isinstance(entry, dict) else None)
                    if key in wanted:
                        removed.append(key)
                    else:
                        kept.append(entry)
                data[name] = kept
            if not removed:
                return []
            if before_save is not None:
                await before_save()
            await self._async_save_locked(data)
            gone = set(removed)
            self._recent_saves = [
                save for save in (
                    tuple(record for record in item if record not in gone)
                    for item in self._recent_saves
                ) if save
            ]
            return removed

    def _remember_save_locked(self, records: list[tuple[str, str]]) -> None:
        """Remember one confirmed save for ``undo_last``; caller holds the lock."""
        self._recent_saves.append(tuple(records))
        del self._recent_saves[:-RECENT_SAVES_LIMIT]

    async def async_apply_migration(
        self, categories: dict[str, list[dict[str, Any]]], running_timers: dict[str, Any], *, before_save=None
    ) -> dict[str, Any]:
        """Merge a pre-validated localStorage migration slice into this store."""
        async with self._lock:
            data = await self._ensure_loaded_locked()
            merged, outcome = merge_migration_slice(data, categories, running_timers)
            for category in outcome["migrated"]:
                self._apply_cap_locked(merged, category)
                outcome["migrated"][category] = len(merged[category])
            if before_save is not None:
                await before_save()
            await self._async_save_locked(merged)
            return {**outcome, "running_timers": deepcopy(merged["running_timers"])}

    async def async_snapshot(self) -> tuple[dict[str, Any], Any]:
        """Records and the raw access rules, read from disk, for a retained copy.

        Rules that cannot be read must not cost the diary, nor open it to the
        household: the copy is then for administrators until new rules are saved.
        """
        async with self._lock:
            data = deepcopy(await self._ensure_loaded_locked())
        async with self._policy_lock:
            try:
                access = await self._policy_store.async_load()
            except StoreUnreadableError:
                self._keep_access_file = True
                access = {}
        if access is not None and not (isinstance(access, dict) and access):
            access = {"policy": admin_only_feature_access(), "revision": 0}
        return data, deepcopy(access)

    async def async_restore_retained(self, state: Any, access: Any) -> bool:
        """Write a retained diary into this (still empty) child; never overwrite records."""
        async with self._lock:
            current = await self._ensure_loaded_locked()
            if not diary_is_empty(current):
                return False
            # The access rules first: a restore that stops halfway is repeated
            # only while the child has no records.
            if isinstance(access, dict):
                async with self._policy_lock:
                    self._policy_data = None
                    await self._policy_store.async_save_confirmed(deepcopy(access))
            await self._async_save_locked(normalize_state(state))
        return True

    async def async_remove(self) -> None:
        """Remove this child's Store files, except one that could not be read."""
        async with self._lock:
            for store in (self._store, self._policy_store):
                await store.async_keep_copy()
            await self._store.async_remove()
            if not self._keep_access_file:
                await self._policy_store.async_remove()
            self._policy_data = None
            self._data = None
            self._recent_saves = []

    async def async_get_feature_access(self):
        """Independent per-child policy; unreadable/invalid data never grants defaults."""
        async with self._policy_lock:
            try:
                if self._policy_data is not None and await self._policy_store.async_replaced():
                    self._policy_data = None
                raw = await self._policy_store.async_load() if self._policy_data is None else None
            except StoreUnreadableError:
                self._report_unreadable()
                raise
            if self._policy_data is None:
                self._policy_data = deepcopy(raw) if raw is not None else {"policy": default_feature_access(), "revision": 0}
            raw = self._policy_data
            try:
                if not isinstance(raw, dict) or type(raw.get("revision")) is not int or raw["revision"] < 0:
                    raise ValueError("invalid policy revision")
                return {"status": "ready", "revision": raw["revision"],
                        "policy": validate_feature_access(raw["policy"])}
            except (ValueError, KeyError, TypeError):
                revision = raw.get("revision", 0) if isinstance(raw, dict) else 0
                revision = revision if type(revision) is int and revision >= 0 else 0
                return {"status": "invalid_configuration", "revision": revision, "policy": {"schema": 0}}

    async def async_save_feature_access(self, policy, *, expected_revision, before_save):
        """Caller holds command_lock, serializing revocation with child commits."""
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("Invalid policy revision")
        clean = validate_feature_access(policy)
        state = await self.async_get_feature_access()
        async with self._policy_lock:
            if state["revision"] != expected_revision:
                raise ValueError("Policy revision conflict")
            await before_save()
            if self.hass.state is CoreState.stopping:
                raise ValueError("Cannot save while Home Assistant is stopping")
            candidate = {"policy": clean, "revision": expected_revision + 1}
            try:
                await self._policy_store.async_save_confirmed(candidate)
            except (HomeAssistantError, OSError, ValueError) as err:
                self._policy_data = None
                raise ValueError("Policy save failed; reload before retry") from err
            self._policy_data = deepcopy(candidate)
        await before_save()
        return {"status": "ready", **deepcopy(candidate)}

    async def _ensure_loaded_locked(self) -> dict[str, Any]:
        """Load storage while the caller holds the lock."""
        try:
            if self._data is not None and await self._store.async_replaced():
                # A copy from a backup was put back while Home Assistant runs.
                self._data = None
            loaded = await self._store.async_load() if self._data is None else None
        except StoreUnreadableError:
            self._report_unreadable()
            raise
        if self._data is None:
            self._data = normalize_state(loaded)
            self._sync_capacity_issue(self._data)
        return self._data

    def _report_unreadable(self) -> None:
        report, self.on_unreadable = self.on_unreadable, None
        if report is not None:
            report()

    async def _async_save_locked(self, data: dict[str, Any]) -> None:
        """Acknowledge a mutation only after Store can read back the saved state."""
        # Store defers writes during shutdown and logs some write errors without
        # raising. Neither case is a durable acknowledgement to the card.
        if self.hass.state is CoreState.stopping:
            raise ValueError("Cannot save while Home Assistant is stopping")
        try:
            await self._store.async_save_confirmed(data)
        except (HomeAssistantError, OSError, ValueError) as err:
            self._data = None
            raise ValueError("Storage save failed; retry after checking Home Assistant storage") from err
        self._data = deepcopy(data)
        self._sync_capacity_issue(self._data)

    def _sync_capacity_issue(self, data: dict[str, Any]) -> None:
        """Show a Repairs reminder to export while a category is near the cap."""
        near = tuple(
            (category, len(data.get(category) or []))
            for category in CATEGORIES
            if len(data.get(category) or []) >= CAPACITY_WARNING_ENTRIES
        )
        key = tuple(category for category, _count in near)
        if key == self._capacity_key:
            return
        self._capacity_key = key
        issue_id = storage_issue_id(self.entry_id)
        try:
            if not near:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                return
            entry = self.hass.config_entries.async_get_entry(self.entry_id)
            language = str(getattr(self.hass.config, "language", "") or "")
            label_index = 1 if language.lower().startswith("pl") else 0
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_STORAGE_NEAR_LIMIT,
                translation_placeholders={
                    "child": entry.title if entry else self.entry_id,
                    # One placeholder set for every language (HA rejects
                    # translations whose placeholders differ from en).
                    "categories": ", ".join(
                        f"{CATEGORY_LABELS[category][label_index]} ({count})"
                        for category, count in near),
                    "limit": str(MAX_CATEGORY_ENTRIES),
                    "threshold": str(CAPACITY_WARNING_ENTRIES),
                },
                learn_more_url=EXPORT_HELP_URL,
            )
        except Exception:  # noqa: BLE001 - a reminder must never fail a save
            self._capacity_key = None
            _LOGGER.debug("Could not update the storage capacity issue", exc_info=True)

    def _apply_cap_locked(self, data: dict[str, Any], category: str) -> None:
        """Apply the soft cap to one category while the caller holds the lock."""
        entries = data.get(category) or []
        trimmed, removed = trim_entries(entries, MAX_CATEGORY_ENTRIES)
        if removed:
            _LOGGER.info(
                "Trimmed %s oldest %s entries for child entry %s",
                removed,
                category,
                self.entry_id,
            )
            data[category] = trimmed


def plan_local_migration(
    payload: dict[str, Any],
    *,
    entries_by_name: dict[str, str | list[str]],
    existing_states: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Expose migration planning from the pure model to HA-facing modules."""
    return build_migration_plan(
        payload,
        entries_by_name=entries_by_name,
        existing_states=existing_states,
    )


def _parse_since_ms(since: str | None) -> int | None:
    if not since:
        return None
    try:
        return int(float(since))
    except (TypeError, ValueError):
        pass
    try:
        value = since.replace("Z", "+00:00")
        return int(datetime.fromisoformat(value).timestamp() * 1000)
    except (AttributeError, ValueError):
        return None
