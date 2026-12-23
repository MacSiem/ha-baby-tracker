"""5.4.4: a removed child's diary is kept for 30 days (pure helpers)."""

from __future__ import annotations

import pathlib
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from tests.test_model import _load_model

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/ha_baby_tracker"


class RetainedDiaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.model = _load_model()

    def test_thirty_days(self) -> None:
        self.assertEqual(30, self.model.RETAINED_DAYS)

    def test_counts_every_category_and_keeps_timers_apart(self) -> None:
        state = {"feeding": [{"id": "f"}], "diapers": [{"id": "d1"}, {"id": "d2"}],
                 "bf_sessions": [{"id": "b"}], "running_timers": {"sleep": {"startTime": 1}}}
        self.assertEqual(4, self.model.diary_entry_count(state))
        self.assertFalse(self.model.diary_is_empty(state))
        self.assertFalse(self.model.diary_is_empty({"running_timers": {"sleep": {"startTime": 1}}}))
        self.assertTrue(self.model.diary_is_empty({}))
        self.assertTrue(self.model.diary_is_empty(None))

    def test_expiry_after_thirty_days(self) -> None:
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        fresh = {"removed_at": (now - timedelta(days=29, hours=23)).isoformat()}
        old = {"removed_at": (now - timedelta(days=30, minutes=1)).isoformat()}
        self.assertFalse(self.model.retained_is_expired(fresh, now))
        self.assertTrue(self.model.retained_is_expired(old, now))
        for broken in (None, "x", {}, {"removed_at": "not a date"}):
            self.assertTrue(self.model.retained_is_expired(broken, now))

    def test_labels_name_count_and_removal_date(self) -> None:
        item = {"name": "Ola", "entries": 12, "removed_at": "2026-12-15T23:30:00+00:00"}
        warsaw = ZoneInfo("Europe/Warsaw")
        self.assertEqual("Ola (12 wpisów, usunięty 16.12.2026)", self.model.retained_label(item, "pl", tz=warsaw))
        self.assertEqual("Ola (12 records, removed 2026-12-15)", self.model.retained_label(item, "en"))
        for count, word in ((1, "wpis"), (2, "wpisy"), (5, "wpisów"), (12, "wpisów"), (22, "wpisy"), (112, "wpisów")):
            self.assertIn(f"({count} {word},", self.model.retained_label({**item, "entries": count}, "pl"))
        self.assertIn("(1 record,", self.model.retained_label({**item, "entries": 1}, "en"))

    def test_restore_option_label_is_language_neutral(self) -> None:
        item = {"name": "Ola", "entries": 12, "removed_at": "2026-12-15T23:30:00+00:00"}
        self.assertEqual("Ola · 12 · 2026-12-15", self.model.retained_option_label(item))
        self.assertEqual("Ola · 0 · ?", self.model.retained_option_label({"name": "Ola", "removed_at": "x"}))

    def test_removal_keeps_the_copy_before_deleting_files(self) -> None:
        source = (COMPONENT / "__init__.py").read_text(encoding="utf-8")
        remove = source[source.index("async def async_remove_entry"):source.index("async def _async_options_updated")]
        self.assertLess(remove.index("async_retain_diary("), remove.index("await storage.async_remove()"))
        # The copy failing keeps the files: the removal sits in the else branch.
        self.assertIn("else:\n        try:\n            await storage.async_remove()", remove)
        retained = (COMPONENT / "retained.py").read_text(encoding="utf-8")
        self.assertIn("private=True, atomic_writes=True", retained)


if __name__ == "__main__":
    unittest.main()
