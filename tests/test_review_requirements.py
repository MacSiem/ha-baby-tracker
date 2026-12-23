"""Regression checks for the HACS frontend review."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CARD_PATH = ROOT / "custom_components/ha_baby_tracker/www/ha-baby-tracker.js"
INIT_PATH = ROOT / "custom_components/ha_baby_tracker/__init__.py"
BRAND_PATH = ROOT / "custom_components/ha_baby_tracker/brand"
AGENT_REPORT_PATH = ROOT / "codex-runs/baby-tracker-migration-report.md"


class ReviewRequirementTests(unittest.TestCase):
    def test_all_reviewed_runtime_values_are_escaped_at_html_sinks(self) -> None:
        source = CARD_PATH.read_text(encoding="utf-8")

        self.assertIn("String(s ?? '')", source)

        for expression in (
            "${_esc(title)}",
            "${_esc(this._recentWhenV545(f))}",
            "${_esc(this._recentWhenV545(d))}",
            "${_esc(this._recentDayV53(s))}",
            "${_esc(this._formatV53().calendarDate(row.day) || undated)}",
            "${_esc(this._recordTypeLabel(g.type))}",
            "${_esc(this._recentDayV53(g, true))}",
            "${_esc(valueText(row))}",
            "${_esc(e.duration)}",
            "${_esc(e.amount)}",
            "${_esc(this._recentWhenV545(e))}",
        ):
            with self.subTest(expression=expression):
                self.assertTrue(expression in source, f"Missing escaped HTML sink: {expression}")

        self.assertIn("${_esc(this._generatedYaml || '')}", source)

    def test_every_recent_entry_time_is_escaped_wherever_it_is_shown(self) -> None:
        source = CARD_PATH.read_text(encoding="utf-8")
        # The one call outside HTML: _recentWhenV545 builds its text from the clock.
        helper = re.search(r"\n  _recentWhenV545\(entry\) \{\n.*?\n  \}\n", source, re.S)
        self.assertIsNotNone(helper)
        shown = source.replace(helper.group(0), "\n" * helper.group(0).count("\n"))

        calls = list(re.finditer(r"this\._recent(?:WhenV545|ClockV53|DayV53)\(", shown))
        self.assertGreaterEqual(len(calls), 5)
        for call in calls:
            line = shown.count("\n", 0, call.start()) + 1
            with self.subTest(call=call.group(0), line=line):
                self.assertTrue(shown[: call.start()].endswith("${_esc("), "Entry time shown without _esc")

    def test_frontend_stat_is_off_event_loop(self) -> None:
        source = (ROOT / "custom_components/ha_baby_tracker/frontend.py").read_text(encoding="utf-8")
        self.assertIn(
            "await hass.async_add_executor_job((www / CARD_FILENAME).is_file)", source
        )

    def test_floor_and_duplicate_assets_match_review(self) -> None:
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["homeassistant"], "2025.2.0")
        self.assertFalse((ROOT / "ha-baby-tracker.js").exists())
        self.assertFalse((BRAND_PATH / "logo.png").exists())
        self.assertFalse((BRAND_PATH / "logo@2x.png").exists())
        self.assertFalse(AGENT_REPORT_PATH.exists())

    def test_card_cannot_inject_into_other_custom_cards(self) -> None:
        source = CARD_PATH.read_text(encoding="utf-8")

        self.assertIn("const _esc = (s) => _escBase(_asText(s));", source)
        self.assertIn('data-source="own-card"', source)
        self.assertIn("buymeacoffee.com/macsiem", source)
        self.assertIn("this.shadowRoot.innerHTML = html + support;", source)
        self.assertIn("this._hass?.user?.is_admin && this.config?.show_support !== false", source)
        for marker in ("SPLIT_TAGS", "deepFindAll", "injectAll", "__haToolsSplitDonateInjector", "window._haToolsEsc"):
            with self.subTest(marker=marker):
                self.assertNotIn(marker, source)


if __name__ == "__main__":
    unittest.main()
