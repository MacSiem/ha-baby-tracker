"""Pure behavior tests for HA Baby Tracker model helpers."""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import unittest
from datetime import date, datetime, time, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo


def _load_model():
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components/ha_baby_tracker/model.py"
    )
    if not path.exists():
        raise AssertionError("custom_components/ha_baby_tracker/model.py should exist")
    spec = importlib.util.spec_from_file_location("ha_baby_tracker_model", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class ServiceHourTest(unittest.TestCase):
    """An hour without a date means the last time it was on Home Assistant's clock."""

    def test_last_occurrence(self) -> None:
        zone = ZoneInfo("Europe/Warsaw")
        model = _load_model()
        for label, now, clock, expected in (
            ("earlier today", "2026-12-23T22:07+01:00", "07:15", "2026-12-23T06:15Z"),
            ("last evening", "2026-12-23T00:20+01:00", "23:40", "2026-12-22T22:40Z"),
            ("5 minutes ahead is a clock difference", "2026-12-23T10:00+01:00", "10:05", "2026-12-23T09:05Z"),
            ("6 minutes ahead is yesterday", "2026-12-23T10:00+01:00", "10:06", "2026-12-22T09:06Z"),
            ("autumn, the second 02:30", "2026-10-25T03:30+01:00", "02:30", "2026-10-25T01:30Z"),
            ("autumn, still the first 02:30", "2026-10-25T02:40+02:00", "02:30", "2026-10-25T00:30Z"),
            ("spring, a skipped 02:30", "2026-03-29T05:00+02:00", "02:30", "2026-03-29T01:30Z"),
            ("just after midnight is tomorrow", "2026-12-23T23:59+01:00", "00:02", "2026-12-23T23:02Z"),
            ("6 minutes past midnight is this morning", "2026-12-23T23:57+01:00", "00:03", "2026-12-22T23:03Z"),
            ("yesterday across the change", "2026-10-25T08:00+01:00", "23:00", "2026-10-24T21:00Z"),
        ):
            with self.subTest(label):
                local = datetime.fromisoformat(now).astimezone(zone)
                got = model.last_occurrence(time.fromisoformat(clock), local)
                self.assertEqual(got.timestamp(), datetime.fromisoformat(expected.replace("Z", "+00:00")).timestamp())

    def test_actions_use_it(self) -> None:
        """log_sleep with start=22:00 and end=06:00 is the night that has just ended."""
        model = _load_model()
        now = datetime(2026, 12, 23, 7, 0, tzinfo=ZoneInfo("Europe/Warsaw"))
        tree = ast.parse((Path(__file__).resolve().parents[1] / "custom_components/ha_baby_tracker/__init__.py").read_text())
        names = ("_parse_service_time", "_datetime_ms", "_handle_log_sleep")
        found = [node for node in ast.walk(tree) if getattr(node, "name", None) in names]
        self.assertEqual(len(names), len(found))
        saved = []

        async def run(call, command):
            return await command

        async def add_entry(actor, category, entry):
            saved.append(entry)

        scope = {
            "Any": Any, "datetime": datetime, "time": time, "timezone": timezone,
            "dt_util": SimpleNamespace(now=lambda: now), "last_occurrence": model.last_occurrence,
            "build_sleep_entry_from_timer": model.build_sleep_entry_from_timer,
            "CATEGORY_SLEEP": "sleep", "hass": None, "_run": run, "_notify_entry_added": lambda *args: None,
            "_call_commands": lambda call: ("a", SimpleNamespace(add_entry=add_entry), None),
        }
        future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[future, *found], type_ignores=[])), "__init__", "exec"), scope)
        scope["_service_time"] = scope["_parse_service_time"]
        asyncio.run(scope["_handle_log_sleep"](SimpleNamespace(data={"start": "22:00", "end": "06:00"})))
        (entry,) = saved
        self.assertEqual(datetime(2026, 12, 22, 21, 0, tzinfo=timezone.utc).timestamp() * 1000, entry["startTime"])
        self.assertEqual(datetime(2026, 12, 23, 5, 0, tzinfo=timezone.utc).timestamp() * 1000, entry["endTime"])


class StorageCapTest(unittest.TestCase):
    """Verify Store category trimming behavior."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_trim_entries_removes_oldest_by_timestamp_without_reordering_survivors(self) -> None:
        entries = [
            {"id": "newest", "timestamp": 4000},
            {"id": "oldest", "timestamp": 1000},
            {"id": "middle", "timestamp": 3000},
            {"id": "older", "timestamp": 2000},
        ]

        trimmed, removed = self.model.trim_entries(entries, cap=2)

        self.assertEqual(2, removed)
        self.assertEqual(["newest", "middle"], [item["id"] for item in trimmed])


class MigrationMappingTest(unittest.TestCase):
    """Verify localStorage migration plan behavior."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_build_migration_plan_maps_index_to_exact_child_name_and_returns_unmatched(self) -> None:
        payload = {
            "children": ["Ala", "Ben", "Unmatched"],
            "data_by_index": {
                "0": {
                    "feeding": {"Ala": [{"timestamp": 1000, "type": "bottle"}]},
                    "diapers": {"Ala": [{"timestamp": 2000, "type": "wet"}]},
                    "_runningTimers": {
                        "sleep": {"startTime": 3000, "baby": 0},
                        "bf": {"startTime": 4000, "side": "left", "sessions": []},
                    },
                },
                "1": {
                    "breastfeeding": [
                        {"side": "right", "duration": 45, "timestamp": 5000}
                    ],
                    "growth": {"Ben": [{"date": "2026-06-12", "value": 8.1}]},
                },
                "2": {
                    "feeding": {"Unmatched": [{"timestamp": 6000, "type": "solid"}]}
                },
            },
        }

        plan = self.model.build_migration_plan(
            payload,
            entries_by_name={"Ala": "entry_ala", "Ben": "entry_ben"},
            existing_states={
                "entry_ala": self.model.default_state(),
                "entry_ben": self.model.default_state(),
            },
        )

        self.assertEqual(["Unmatched"], plan["unmigrated"])
        self.assertEqual(["diapers", "feeding"], sorted(plan["migrate"]["entry_ala"]["categories"]))
        self.assertEqual(
            {"startTime": 3000, "baby": 0},
            plan["migrate"]["entry_ala"]["running_timers"]["sleep"],
        )
        bf_session = plan["migrate"]["entry_ben"]["categories"]["bf_sessions"][0]
        self.assertEqual("right", bf_session["side"])
        self.assertEqual(45, bf_session["duration"])
        self.assertEqual(5000, bf_session["timestamp"])
        self.assertTrue(bf_session["id"])

    def test_empty_unmatched_child_does_not_make_successful_migration_partial(self) -> None:
        payload = {
            "children": ["Empty unmatched", "QA child"],
            "data_by_index": {
                "1": {
                    "feeding": {"QA child": [{"id": "qa", "amount": 175}]},
                    "_runningTimers": {"sleep": {"startTime": 1000, "baby": 1}},
                }
            },
        }
        plan = self.model.build_migration_plan(
            payload,
            entries_by_name={"QA child": "entry_qa"},
            existing_states={"entry_qa": self.model.default_state()},
        )
        preview = self.model.summarize_migration_plan(plan)
        self.assertEqual([], preview["unmigrated"])
        self.assertEqual([], preview["ambiguous"])
        self.assertEqual((1, 1, 1), (preview["entries"], preview["timers"], preview["targets"]))

    def test_unmatched_timer_only_child_remains_available_for_retry(self) -> None:
        plan = self.model.build_migration_plan(
            {"children": ["Unmatched"], "data_by_index": {"0": {
                "_runningTimers": {"sleep": {"startTime": 1000, "baby": 0}}
            }}},
            entries_by_name={},
            existing_states={},
        )
        self.assertEqual(["Unmatched"], plan["unmigrated"])
        self.assertEqual({}, plan["migrate"])

    def test_empty_duplicate_names_do_not_require_migration(self) -> None:
        plan = self.model.build_migration_plan(
            {"children": ["Empty", "Empty"], "data_by_index": {"0": {"feeding": {"Empty": []}}}},
            entries_by_name={},
            existing_states={},
        )
        self.assertEqual({}, plan["migrate"])
        self.assertEqual([], plan["unmigrated"])
        self.assertEqual([], plan["ambiguous"])

    def test_build_migration_plan_skips_non_empty_target_categories(self) -> None:
        existing = self.model.default_state()
        existing["feeding"] = [{"timestamp": 1, "type": "bottle"}]
        payload = {
            "children": ["Ala"],
            "data_by_index": {
                "0": {
                    "feeding": {"Ala": [{"timestamp": 1000, "type": "breast"}]},
                    "diapers": {"Ala": [{"timestamp": 2000, "type": "wet"}]},
                }
            },
        }

        plan = self.model.build_migration_plan(
            payload,
            entries_by_name={"Ala": "entry_ala"},
            existing_states={"entry_ala": existing},
        )

        self.assertEqual({"entry_ala": ["feeding"]}, plan["skipped_non_empty"])
        self.assertNotIn("feeding", plan["migrate"]["entry_ala"]["categories"])
        self.assertIn("diapers", plan["migrate"]["entry_ala"]["categories"])

    def test_duplicate_local_child_names_never_merge_into_one_target(self) -> None:
        payload = {
            "children": ["Ala", "Ala"],
            "data_by_index": {
                "0": {"feeding": {"Ala": [{"timestamp": 1000}]}},
                "1": {"feeding": {"Ala": [{"timestamp": 2000}]}},
            },
        }
        plan = self.model.build_migration_plan(
            payload,
            entries_by_name={"Ala": "entry_ala"},
            existing_states={"entry_ala": self.model.default_state()},
        )
        self.assertEqual({}, plan["migrate"])
        self.assertEqual([{"name": "Ala", "reason": "duplicate_local_name"}], plan["ambiguous"])

    def test_duplicate_backend_titles_never_pick_an_arbitrary_target(self) -> None:
        payload = {"children": ["Ala"], "data_by_index": {"0": {"feeding": {"Ala": [{"timestamp": 1000}]}}}}
        plan = self.model.build_migration_plan(
            payload,
            entries_by_name={"Ala": ["entry_1", "entry_2"]},
            existing_states={"entry_1": self.model.default_state(), "entry_2": self.model.default_state()},
        )
        self.assertEqual({}, plan["migrate"])
        self.assertEqual([{"name": "Ala", "reason": "duplicate_target_name"}], plan["ambiguous"])

    def test_migration_preview_counts_only_records_that_would_be_written(self) -> None:
        plan = {
            "migrate": {
                "entry_1": {"name": "Ala", "categories": {"feeding": [{"id": "a"}, {"id": "b"}]}, "running_timers": {"sleep": {"startTime": 1}}},
                "entry_2": {"name": "Ben", "categories": {}, "running_timers": {}},
            },
            "unmigrated": ["Unknown"],
            "ambiguous": [{"name": "Twin", "reason": "duplicate_local_name"}],
            "skipped_non_empty": {"entry_1": ["diapers"]},
        }
        self.assertEqual(
            {"entries": 2, "timers": 1, "targets": 1, "unmigrated": ["Unknown"],
             "ambiguous": [{"name": "Twin", "reason": "duplicate_local_name"}],
             "skipped_non_empty": {"entry_1": ["diapers"]}},
            self.model.summarize_migration_plan(plan),
        )

    def test_apply_rechecks_target_after_preview_and_never_overwrites_new_record(self) -> None:
        current = self.model.default_state()
        current["feeding"] = [{"id": "new", "timestamp": 3000}]
        current["running_timers"]["sleep"] = {"startTime": 4000}
        merged, outcome = self.model.merge_migration_slice(
            current,
            {"feeding": [{"id": "old", "timestamp": 1000}], "diapers": [{"id": "diaper", "timestamp": 2000}]},
            {"sleep": {"startTime": 1000}},
        )
        self.assertEqual([{"id": "new", "timestamp": 3000}], merged["feeding"])
        self.assertEqual({"startTime": 4000}, merged["running_timers"]["sleep"])
        self.assertEqual([{"id": "diaper", "timestamp": 2000}], merged["diapers"])
        self.assertEqual({"diapers": 1}, outcome["migrated"])
        self.assertEqual([], outcome["migrated_timers"])
        self.assertEqual(["feeding", "running_timers.sleep"], outcome["skipped_non_empty"])


class DailyCounterTest(unittest.TestCase):
    """Verify sensor counter date bucketing."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_count_entries_on_date_uses_timestamp_ts_and_date_fields(self) -> None:
        entries = [
            {"timestamp": int(datetime(2026, 6, 12, 8, tzinfo=timezone.utc).timestamp() * 1000)},
            {"ts": int(datetime(2026, 6, 12, 9, tzinfo=timezone.utc).timestamp() * 1000)},
            {"date": "2026-06-12"},
            {"timestamp": int(datetime(2026, 6, 11, 23, tzinfo=timezone.utc).timestamp() * 1000)},
            {"date": "2026-06-13"},
        ]

        result = self.model.count_entries_on_date(
            entries, date(2026, 6, 12), tz=timezone.utc
        )

        self.assertEqual(3, result)


class TimerMathTest(unittest.TestCase):
    """Verify timer start/stop duration math."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_stop_sleep_timer_rounds_duration_minutes(self) -> None:
        entry = self.model.build_sleep_entry_from_timer(
            start_ms=1_780_000_000_000,
            end_ms=1_780_000_389_000,
            tz=timezone.utc,
        )

        self.assertEqual(6, entry["duration"])
        self.assertEqual(1_780_000_000_000, entry["startTime"])
        self.assertEqual(1_780_000_389_000, entry["endTime"])
        self.assertEqual("2026-05-28", entry["date"])

    def test_stop_bf_timer_records_seconds_and_side(self) -> None:
        session = self.model.build_bf_session_from_timer(
            {"startTime": 1_780_000_000_000, "side": "right"},
            end_ms=1_780_000_075_000,
        )

        self.assertEqual("right", session["side"])
        self.assertEqual(75, session["duration"])
        self.assertEqual(1_780_000_075_000, session["timestamp"])


class TimerClockSkewTest(unittest.TestCase):
    """5.4.2: a start up to 300 s after HA's stop time (browser clock ahead) is zero length."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_start_within_skew_is_the_stop_instant(self) -> None:
        end = 1_780_000_000_000
        for ahead_ms in (6, 299_000, 300_000):
            with self.subTest(ahead_ms=ahead_ms):
                entry = self.model.build_sleep_entry_from_timer(start_ms=end + ahead_ms, end_ms=end, tz=timezone.utc)
                self.assertEqual((end, end, 0), (entry["startTime"], entry["endTime"], entry["duration"]))
                session = self.model.build_bf_session_from_timer({"startTime": end + ahead_ms}, end_ms=end)
                self.assertEqual(0, session["duration"])

    def test_start_beyond_skew_is_kept_as_recorded(self) -> None:
        end = 1_780_000_000_000
        entry = self.model.build_sleep_entry_from_timer(start_ms=end + 301_000, end_ms=end, tz=timezone.utc)
        self.assertEqual(end + 301_000, entry["startTime"])
        self.assertEqual(-5, entry["duration"])
        self.assertEqual(-301, self.model.build_bf_session_from_timer({"startTime": end + 301_000}, end_ms=end)["duration"])


class CopyEntryDefaultsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model = _load_model()

    def test_copy_entry_defaults_timestamp_to_now_ms(self) -> None:
        before = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
        clean = self.model.copy_entry_with_id({"type": "bottle", "amount": "90 ml"})
        after = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
        self.assertTrue(before <= clean["timestamp"] <= after)
        self.assertTrue(clean["id"])

    def test_copy_entry_preserves_existing_timestamp(self) -> None:
        clean = self.model.copy_entry_with_id(
            {"type": "wet", "timestamp": 1234567890123}
        )
        self.assertEqual(1234567890123, clean["timestamp"])

    def test_copy_entry_rejects_container_values(self) -> None:
        for value in (["<img src=x onerror=alert(1)>"], {"nested": "value"}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "scalar"):
                    self.model.copy_entry_with_id({"time": value})


class TimestampSafetyTest(unittest.TestCase):
    """Malformed persisted dates cannot disable timestamp sensors."""

    def setUp(self) -> None:
        self.model = _load_model()

    def test_new_records_reject_unrepresentable_known_timestamps(self) -> None:
        for field in ("timestamp", "ts", "startTime", "endTime"):
            for value in (10**20, -(10**20), float("inf"), float("nan"), True):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        self.model.copy_entry_with_id({field: value})

    def test_old_invalid_records_do_not_break_daily_or_latest_sensors(self) -> None:
        valid = {"timestamp": 1_780_000_000_000}
        for value in (10**20, -(10**20), float("inf"), float("nan"), True):
            with self.subTest(value=value):
                invalid = {"timestamp": value}
                self.assertIsNone(self.model.entry_date(invalid))
                self.assertEqual(1, self.model.count_entries_on_date(
                    [invalid, valid], date(2026, 5, 28)))
                self.assertEqual(datetime(2026, 5, 28, 20, 26, 40, tzinfo=timezone.utc),
                    self.model.last_entry_datetime([valid, invalid]))

    def test_historical_seconds_and_milliseconds_remain_supported(self) -> None:
        for value in (1_780_000_000, 1_780_000_000_000):
            with self.subTest(value=value):
                saved = self.model.copy_entry_with_id({"timestamp": value})
                self.assertEqual(value, saved["timestamp"])
                self.assertEqual(date(2026, 5, 28), self.model.entry_date(saved))

    def test_latest_record_uses_elapsed_time_during_autumn_clock_change(self) -> None:
        result = self.model.last_entry_datetime(
            [{"timestamp": 1792889400000}, {"timestamp": 1792890600000}],
            tz=ZoneInfo("Europe/Warsaw"))
        self.assertEqual("2026-10-25T02:10:00+01:00", result.isoformat())
        self.assertEqual(1, result.fold)

    def test_latest_record_ignores_a_phone_clock_ahead_of_home_assistant(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        now_ms = int(now.timestamp() * 1000)
        past = {"timestamp": now_ms - 7_200_000}
        for ahead, expected in ((6, now_ms + 6), (299_000, now_ms + 299_000),
                                (301_000, now_ms - 7_200_000), (86_400_000, now_ms - 7_200_000)):
            with self.subTest(ahead=ahead):
                result = self.model.last_entry_datetime(
                    [past, {"timestamp": now_ms + ahead}], now=now)
                self.assertEqual(expected, int(result.timestamp() * 1000))
        self.assertIsNone(self.model.last_entry_datetime(
            [{"timestamp": now_ms + 3_600_000}], now=now))


if __name__ == "__main__":
    unittest.main()
