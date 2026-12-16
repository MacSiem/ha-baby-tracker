"""5.4.4: optional reminders, one notification per overdue period."""

from __future__ import annotations

import json
import pathlib
import unittest

from tests.test_model import _load_model

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/ha_baby_tracker"
HOUR = 3_600_000


class ReminderStepTests(unittest.TestCase):
    def setUp(self) -> None:
        self.step = _load_model().reminder_step

    def test_off_by_default_never_notifies(self) -> None:
        for hours in (None, 0, 0.0, -1):
            self.assertEqual((None, None), self.step(last_ms=0, hours=hours, now_ms=10 * HOUR, notified_for=None))

    def test_one_notification_per_overdue_period(self) -> None:
        self.assertEqual((None, None), self.step(last_ms=0, hours=3, now_ms=2 * HOUR, notified_for=None))
        self.assertEqual(("notify", 0), self.step(last_ms=0, hours=3, now_ms=3 * HOUR, notified_for=None))
        # Remembered (also after a restart): no repeat however long it stays overdue.
        self.assertEqual((None, 0), self.step(last_ms=0, hours=3, now_ms=30 * HOUR, notified_for=0))

    def test_new_record_dismisses_and_starts_a_new_period(self) -> None:
        self.assertEqual(("dismiss", None), self.step(last_ms=4 * HOUR, hours=3, now_ms=5 * HOUR, notified_for=0))
        self.assertEqual(("notify", 4 * HOUR), self.step(last_ms=4 * HOUR, hours=3, now_ms=7 * HOUR, notified_for=None))
        # Still overdue after the new record: the new period replaces the old notification.
        self.assertEqual(("notify", 4 * HOUR), self.step(last_ms=4 * HOUR, hours=3, now_ms=8 * HOUR, notified_for=0))

    def test_turning_off_or_losing_records_dismisses(self) -> None:
        self.assertEqual(("dismiss", None), self.step(last_ms=0, hours=0, now_ms=9 * HOUR, notified_for=0))
        self.assertEqual(("dismiss", None), self.step(last_ms=None, hours=3, now_ms=9 * HOUR, notified_for=0))
        self.assertEqual((None, None), self.step(last_ms=None, hours=3, now_ms=9 * HOUR, notified_for=None))


class ReminderTextTests(unittest.TestCase):
    def test_options_are_translated_in_both_languages(self) -> None:
        keys = None
        for language in ("en", "pl"):
            strings = json.loads((COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8"))
            step = strings["options"]["step"]
            data = set(step["init"]["data"])
            self.assertEqual({"show_panel", "feeding_reminder_hours", "diaper_reminder_hours",
                              "notify_services", "send_test"}, data, language)
            self.assertIn("{sent}", step["test_sent"]["description"])
            keys = keys or data
        pl = json.loads((COMPONENT / "translations/pl.json").read_text(encoding="utf-8"))
        self.assertIn("od ostatniego karmienia", pl["options"]["step"]["init"]["data"]["feeding_reminder_hours"])

    def test_default_options_keep_reminders_off(self) -> None:
        flow = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
        create = flow[flow.index("async def async_step_user"):flow.index("async def async_step_restore")]
        self.assertIn("options={CONF_SHOW_PANEL: True}", create)
        notifications = (COMPONENT / "notifications.py").read_text(encoding="utf-8")
        self.assertIn('value = float(options.get(key) or 0)', notifications)


if __name__ == "__main__":
    unittest.main()
