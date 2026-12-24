"""Pure data helpers for HA Baby Tracker.

This module intentionally has no Home Assistant imports so it can be tested with
``python3 tests`` outside a Home Assistant runtime.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from uuid import uuid4


CATEGORY_FEEDING = "feeding"
CATEGORY_LACTATION = "lactation"
CATEGORY_DIAPERS = "diapers"
CATEGORY_SLEEP = "sleep"
CATEGORY_GROWTH = "growth"
CATEGORY_BF_SESSIONS = "bf_sessions"
CATEGORIES = (
    CATEGORY_FEEDING,
    CATEGORY_LACTATION,
    CATEGORY_DIAPERS,
    CATEGORY_SLEEP,
    CATEGORY_GROWTH,
    CATEGORY_BF_SESSIONS,
)
LOCAL_CATEGORY_KEYS = {
    CATEGORY_FEEDING: ("feeding",),
    CATEGORY_LACTATION: ("lactation",),
    CATEGORY_DIAPERS: ("diapers",),
    CATEGORY_SLEEP: ("sleep",),
    CATEGORY_GROWTH: ("growth",),
    CATEGORY_BF_SESSIONS: ("bf_sessions", "breastfeeding"),
}
MAX_CATEGORY_ENTRIES = 10_000
TIMER_SLEEP = "sleep"
TIMER_BF = "bf"
TIMESTAMP_FIELDS = ("timestamp", "ts", "startTime", "endTime")
# The browser's clock and Home Assistant's may differ. A time up to this far
# ahead of the clock that reads it is normal clock skew and counts as now;
# further ahead it is a future time.
CLOCK_SKEW_MS = 300_000


def default_state() -> dict[str, Any]:
    """Return the default persisted Store shape for one child."""
    return {
        CATEGORY_FEEDING: [],
        CATEGORY_LACTATION: [],
        CATEGORY_DIAPERS: [],
        CATEGORY_SLEEP: [],
        CATEGORY_GROWTH: [],
        CATEGORY_BF_SESSIONS: [],
        "running_timers": {TIMER_SLEEP: None, TIMER_BF: None},
    }


def normalize_state(raw: Any, *, copy: bool = True) -> dict[str, Any]:
    """Merge arbitrary stored data into the supported Store shape.

    ``copy=False`` keeps references to the given records, for callers that only
    read them.
    """
    state = default_state()
    own = deepcopy if copy else (lambda value: value)
    if not isinstance(raw, dict):
        return state
    for category in CATEGORIES:
        value = raw.get(category)
        state[category] = own(value) if isinstance(value, list) else []
    timers = raw.get("running_timers") or raw.get("_runningTimers")
    if isinstance(timers, dict):
        state["running_timers"] = {
            TIMER_SLEEP: own(timers.get(TIMER_SLEEP)),
            TIMER_BF: own(timers.get(TIMER_BF)),
        }
    return state


def category_or_raise(category: str) -> str:
    """Return a valid category or raise a ValueError."""
    if category not in CATEGORIES:
        raise ValueError(f"invalid category: {category}")
    return category


def validate_entry_payload(entry: dict[str, Any]) -> dict[str, Any]:
    """Return an entry copy containing only JSON scalar values."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be an object")
    clean: dict[str, Any] = {}
    for key, value in entry.items():
        if not isinstance(key, str):
            raise ValueError("entry keys must be strings")
        if value is not None and not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"entry field '{key}' must be a scalar value")
        if key in TIMESTAMP_FIELDS and isinstance(value, (int, float)):
            if _normalize_epoch_ms(value) is None:
                raise ValueError(f"entry field '{key}' must be a representable timestamp")
        clean[key] = deepcopy(value)
    return clean


def copy_entry_with_id(entry: dict[str, Any]) -> dict[str, Any]:
    """Return a clean entry copy, preserving the card shape and adding id if absent.

    Also defaults ``timestamp`` (JS-style epoch milliseconds, matching the
    card's ``Date.now()``) when the caller omitted it, so today-counters and
    timestamp sensors always see new entries.
    """
    clean = validate_entry_payload(entry)
    if clean.get("id") in (None, ""):
        clean["id"] = uuid4().hex
    if not clean.get("timestamp"):
        clean["timestamp"] = int(
            datetime.now(tz=timezone.utc).timestamp() * 1000
        )
    return clean


def trim_entries(
    entries: list[dict[str, Any]], cap: int = MAX_CATEGORY_ENTRIES
) -> tuple[list[dict[str, Any]], int]:
    """Trim oldest entries over cap while preserving survivor order."""
    if cap < 0:
        raise ValueError("cap must be >= 0")
    count = len(entries)
    if count <= cap:
        return deepcopy(entries), 0
    remove_count = count - cap
    oldest_indices = {
        idx
        for idx, _entry in sorted(
            enumerate(entries), key=lambda item: (_entry_sort_ms(item[1], item[0]), item[0])
        )[:remove_count]
    }
    return [deepcopy(entry) for idx, entry in enumerate(entries) if idx not in oldest_indices], remove_count


def build_migration_plan(
    payload: dict[str, Any],
    *,
    entries_by_name: dict[str, str | list[str]],
    existing_states: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Plan localStorage migration by child index -> exact child name -> entry id."""
    children = payload.get("children") or []
    data_by_index = payload.get("data_by_index") or {}
    plan: dict[str, Any] = {
        "migrate": {},
        "unmigrated": [],
        "ambiguous": [],
        "skipped_non_empty": {},
    }
    if not isinstance(children, list) or not isinstance(data_by_index, dict):
        raise ValueError("payload must contain children list and data_by_index object")

    local_name_counts = Counter(str(name) for name in children)
    reported_ambiguity: set[str] = set()

    for index, child_name_raw in enumerate(children):
        child_name = str(child_name_raw)
        raw = data_by_index.get(str(index)) or data_by_index.get(index) or {}
        if not isinstance(raw, dict):
            raw = {}
        has_records = any(
            _extract_local_category(raw, category, child_name) for category in CATEGORIES
        )
        local_timers = raw.get("running_timers") or raw.get("_runningTimers") or {}
        has_timer = isinstance(local_timers, dict) and any(
            isinstance(local_timers.get(kind), dict)
            and local_timers[kind].get("startTime")
            for kind in (TIMER_SLEEP, TIMER_BF)
        )
        # An empty legacy profile has nothing to migrate or report as unresolved.
        if not has_records and not has_timer:
            continue
        if local_name_counts[child_name] > 1:
            if child_name not in reported_ambiguity:
                plan["ambiguous"].append({"name": child_name, "reason": "duplicate_local_name"})
                reported_ambiguity.add(child_name)
            continue
        targets = entries_by_name.get(child_name)
        if isinstance(targets, list):
            if len(targets) != 1:
                plan["ambiguous"].append({"name": child_name, "reason": "duplicate_target_name"})
                continue
            entry_id = targets[0]
        else:
            entry_id = targets
        if not entry_id:
            plan["unmigrated"].append(child_name)
            continue

        existing = normalize_state(existing_states.get(entry_id))
        migrate_item = plan["migrate"].setdefault(
            entry_id, {"name": child_name, "categories": {}, "running_timers": {}}
        )

        for category in CATEGORIES:
            entries = _extract_local_category(raw, category, child_name)
            if not entries:
                continue
            if existing.get(category):
                plan["skipped_non_empty"].setdefault(entry_id, []).append(category)
                continue
            migrate_item["categories"][category] = [
                copy_entry_with_id(entry) for entry in entries if isinstance(entry, dict)
            ]

        timers = _extract_local_timers(raw, index)
        for kind, timer in timers.items():
            if not timer:
                continue
            if existing.get("running_timers", {}).get(kind):
                key = f"running_timers.{kind}"
                plan["skipped_non_empty"].setdefault(entry_id, []).append(key)
                continue
            migrate_item["running_timers"][kind] = deepcopy(timer)

    plan["skipped_non_empty"] = {
        entry_id: sorted(categories)
        for entry_id, categories in plan["skipped_non_empty"].items()
    }
    return plan


def summarize_migration_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Return an actionable preview without exposing migrated records."""
    active = [
        item for item in plan["migrate"].values()
        if any(item["categories"].values()) or any(item["running_timers"].values())
    ]
    return {
        "entries": sum(len(entries) for item in active for entries in item["categories"].values()),
        "timers": sum(bool(timer) for item in active for timer in item["running_timers"].values()),
        "targets": len(active),
        "unmigrated": plan["unmigrated"],
        "ambiguous": plan["ambiguous"],
        "skipped_non_empty": plan["skipped_non_empty"],
    }


def merge_migration_slice(
    current: dict[str, Any], categories: dict[str, list[dict[str, Any]]], running_timers: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply a migration only to slots still empty at commit time."""
    merged = normalize_state(current)
    migrated: dict[str, int] = {}
    migrated_timers: list[str] = []
    skipped: list[str] = []
    for category, entries in categories.items():
        category_or_raise(category)
        if merged[category]:
            skipped.append(category)
            continue
        clean = [copy_entry_with_id(entry) for entry in entries if isinstance(entry, dict)]
        if clean:
            merged[category] = clean
            migrated[category] = len(clean)
    for kind in (TIMER_SLEEP, TIMER_BF):
        if not running_timers.get(kind):
            continue
        if merged["running_timers"].get(kind):
            skipped.append(f"running_timers.{kind}")
            continue
        merged["running_timers"][kind] = deepcopy(running_timers[kind])
        migrated_timers.append(kind)
    return merged, {"migrated": migrated, "migrated_timers": migrated_timers, "skipped_non_empty": sorted(skipped)}


def count_entries_on_date(
    entries: list[dict[str, Any]], target_date: date, *, tz: tzinfo = timezone.utc
) -> int:
    """Count entries that belong to a local date."""
    return sum(1 for entry in entries if entry_date(entry, tz=tz) == target_date)


def entry_date(entry: dict[str, Any], *, tz: tzinfo = timezone.utc) -> date | None:
    """Return the date represented by an entry, if known."""
    for field in ("date",):
        value = entry.get(field)
        if isinstance(value, str) and len(value) >= 10:
            try:
                return date.fromisoformat(value[:10])
            except ValueError:
                pass
    ms = entry_timestamp_ms(entry)
    if ms is None:
        return None
    dt = _datetime_from_epoch_ms(ms, tz)
    return dt.date() if dt is not None else None


def entry_timestamp_ms(entry: dict[str, Any]) -> int | None:
    """Return an epoch-ms timestamp from the card's known timestamp fields."""
    for key in TIMESTAMP_FIELDS:
        value = entry.get(key)
        if isinstance(value, (int, float)):
            normalized = _normalize_epoch_ms(value)
            if normalized is not None:
                return normalized
    time_value = entry.get("time")
    if isinstance(time_value, str) and "T" in time_value:
        try:
            dt = datetime.fromisoformat(time_value.replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except (ValueError, OverflowError, OSError):
            return None
    return None


def last_entry_datetime(
    entries: list[dict[str, Any]], *, tz: tzinfo = timezone.utc, now: datetime | None = None
) -> datetime | None:
    """Return the newest past timestamp as a datetime.

    A record further than CLOCK_SKEW_MS ahead of ``now`` (for example saved by
    a phone whose clock runs ahead) is a future record, not the latest one,
    exactly as in the daily summary. Within the skew it is kept as recorded.
    """
    current = now if now is not None else datetime.now(tz=timezone.utc)
    now_ms = int(current.timestamp() * 1000)
    timestamps = [entry_timestamp_ms(entry) for entry in entries]
    known = [value for value in timestamps if value is not None
             if value <= now_ms + CLOCK_SKEW_MS
             if _datetime_from_epoch_ms(value, tz) is not None]
    if not known:
        return None
    return _datetime_from_epoch_ms(max(known), tz)


def last_occurrence(clock: time, now: datetime) -> datetime:
    """The last time Home Assistant's clock showed this hour, as in the card.

    Up to CLOCK_SKEW_MS ahead of now still counts, also across midnight; more
    than that means the day before. Of an hour that comes twice (autumn) the
    latest one counts; a skipped one (spring) moves on.
    """
    limit = now.timestamp() + CLOCK_SKEW_MS / 1000
    for day in (now.date() + timedelta(days=offset) for offset in (1, 0, -1)):
        both = [datetime.combine(day, clock.replace(fold=fold), tzinfo=now.tzinfo) for fold in (0, 1)]
        real = [item for item in both if item.astimezone(timezone.utc).astimezone(now.tzinfo).replace(tzinfo=None, fold=0)
                == item.replace(tzinfo=None, fold=0)] or both[:1]
        past = [item for item in real if item.timestamp() <= limit]
        if past:
            return max(past, key=datetime.timestamp)
    return both[0]


def build_sleep_entry_from_timer(
    *, start_ms: int, end_ms: int, tz: tzinfo = timezone.utc
) -> dict[str, Any]:
    """Return the card-compatible sleep entry for a stopped timer."""
    start_ms = _start_within_skew(start_ms, end_ms)
    duration_minutes = round((end_ms - start_ms) / 60_000)
    return {
        "startTime": start_ms,
        "endTime": end_ms,
        "duration": duration_minutes,
        "date": datetime.fromtimestamp(start_ms / 1000, tz).date().isoformat(),
        "timestamp": end_ms,
    }


def build_bf_session_from_timer(timer: dict[str, Any], *, end_ms: int) -> dict[str, Any]:
    """Return the card-compatible breastfeeding session for a stopped timer."""
    start_ms = _start_within_skew(int(timer.get("startTime") or end_ms), end_ms)
    return {
        "side": str(timer.get("side") or "left"),
        "duration": round((end_ms - start_ms) / 1000),
        "timestamp": end_ms,
    }


def _start_within_skew(start_ms: int, end_ms: int) -> int:
    """A start (for example a browser-clock start of a migrated timer) up to
    CLOCK_SKEW_MS after HA's stop time is the same instant: zero length, never
    a negative one."""
    return end_ms if end_ms < start_ms <= end_ms + CLOCK_SKEW_MS else start_ms


def _extract_local_category(
    raw: dict[str, Any], category: str, child_name: str
) -> list[dict[str, Any]]:
    for key in LOCAL_CATEGORY_KEYS[category]:
        value = raw.get(key)
        if isinstance(value, list):
            return deepcopy(value)
        if isinstance(value, dict):
            exact = value.get(child_name)
            if isinstance(exact, list):
                return deepcopy(exact)
    return []


def _extract_local_timers(raw: dict[str, Any], index: int) -> dict[str, Any]:
    timers = raw.get("running_timers") or raw.get("_runningTimers") or {}
    result = {TIMER_SLEEP: None, TIMER_BF: None}
    if not isinstance(timers, dict):
        return result
    sleep = timers.get(TIMER_SLEEP)
    if isinstance(sleep, dict) and sleep.get("startTime"):
        timer_baby = sleep.get("baby")
        if timer_baby is None or int(timer_baby) == index:
            result[TIMER_SLEEP] = deepcopy(sleep)
    bf = timers.get(TIMER_BF)
    if isinstance(bf, dict) and bf.get("startTime"):
        result[TIMER_BF] = deepcopy(bf)
    return result


def _entry_sort_ms(entry: dict[str, Any], fallback_index: int) -> int:
    value = entry_timestamp_ms(entry)
    if value is not None:
        return value
    return fallback_index


def _normalize_epoch_ms(value: int | float) -> int | None:
    """Accept epoch seconds or milliseconds and return milliseconds."""
    if isinstance(value, bool):
        return None
    try:
        numeric = int(value)
    except (ValueError, OverflowError):
        return None
    if numeric < 10_000_000_000:
        numeric *= 1000
    return numeric if _datetime_from_epoch_ms(numeric, timezone.utc) is not None else None


def _datetime_from_epoch_ms(value: int, tz: tzinfo) -> datetime | None:
    """Ignore old corrupt dates, including overflow at local timezone boundaries."""
    try:
        return datetime.fromtimestamp(value / 1000, tz)
    except (ValueError, OverflowError, OSError):
        return None


# Removing a child keeps its diary as a retained copy for this many days, so
# removing and adding the child again (for example while troubleshooting) can
# bring every record back.
RETAINED_DAYS = 30


def diary_entry_count(state: Any) -> int:
    """Count the saved records of one child's Store (running timers excluded)."""
    saved = normalize_state(state)
    return sum(len(saved[category]) for category in CATEGORIES)


def diary_is_empty(state: Any) -> bool:
    """True when a Store holds no records and no running timer."""
    saved = normalize_state(state)
    return diary_entry_count(saved) == 0 and not any(saved["running_timers"].values())


def retained_is_expired(item: Any, now: datetime, *, days: int = RETAINED_DAYS) -> bool:
    """A retained copy older than ``days`` (or unreadable) is expired."""
    if not isinstance(item, dict):
        return True
    try:
        removed = datetime.fromisoformat(str(item.get("removed_at")))
    except ValueError:
        return True
    if removed.tzinfo is None:
        removed = removed.replace(tzinfo=timezone.utc)
    return (now - removed).total_seconds() > days * 86_400


def retained_label(item: dict[str, Any], language: str, *, tz: tzinfo = timezone.utc) -> str:
    """'Ola (12 wpisów, usunięty 16.12.2026)' / 'Ola (12 records, removed 2026-12-16)'."""
    count = int(item.get("entries") or 0)
    try:
        removed = datetime.fromisoformat(str(item.get("removed_at"))).astimezone(tz).date()
    except ValueError:
        removed = None
    name = str(item.get("name") or "?")
    if str(language or "").lower().startswith("pl"):
        if count == 1:
            word = "wpis"
        elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
            word = "wpisy"
        else:
            word = "wpisów"
        when = removed.strftime("%d.%m.%Y") if removed else "?"
        return f"{name} ({count} {word}, usunięty {when})"
    word = "record" if count == 1 else "records"
    when = removed.isoformat() if removed else "?"
    return f"{name} ({count} {word}, removed {when})"


def retained_option_label(item: dict[str, Any], *, tz: tzinfo = timezone.utc) -> str:
    """Language-neutral restore option: 'Ola · 12 · 2026-12-16'.

    Config-flow option labels are built once on the server, so they cannot
    follow each user's UI language; the step text explains the three parts.
    """
    count = int(item.get("entries") or 0)
    try:
        removed = datetime.fromisoformat(str(item.get("removed_at"))).astimezone(tz).date().isoformat()
    except ValueError:
        removed = "?"
    return f"{item.get('name') or '?'} · {count} · {removed}"


def reminder_step(
    *, last_ms: int | None, hours: float | None, now_ms: int, notified_for: int | None
) -> tuple[str | None, int | None]:
    """Decide one reminder: (action, remembered period).

    A period starts at the latest matching record (``last_ms``). Once it is
    ``hours`` old one notification is sent and the period is remembered, so it
    is never repeated (not even after a restart) until a newer record starts a
    new period; that newer record also dismisses the notification. Off (no
    hours) or no record at all: nothing to remind, an old notification goes.
    Actions: None, "notify" (replaces an older one) or "dismiss".
    """
    if not hours or hours <= 0 or last_ms is None:
        return ("dismiss" if notified_for is not None else None), None
    if notified_for == last_ms:
        return None, notified_for
    if now_ms - last_ms >= hours * 3_600_000:
        return "notify", last_ms
    return ("dismiss" if notified_for is not None else None), None
