"""5.4.2: the card source is settled automatically, so there is no migration repair.

The 5.3-5.4.1 issue ``legacy_card_resource`` is deleted when a child is set up
and when the last child is removed; no translation for it remains. The storage
reminder (``storage_near_limit``) is a different repair and stays, as does the
5.4.4 notice for a kept diary (``retained_diary``).
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/ha_baby_tracker"


class NoMigrationRepairTest(unittest.TestCase):
    def test_no_migration_issue_or_translations(self):
        # 5.4.4: repairs.py only deletes kept diaries; no card migration fix.
        repairs = (COMPONENT / "repairs.py").read_text(encoding="utf-8")
        self.assertNotIn("legacy_card_resource", repairs)
        self.assertIn("ISSUE_PREFIX", repairs)
        for language in ("en", "pl"):
            strings = json.loads((COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8"))
            self.assertEqual(set(strings["issues"]), {"storage_near_limit", "retained_diary", "retained_diary_one", "retained_diary_few"}, language)
        frontend = (COMPONENT / "frontend.py").read_text(encoding="utf-8")
        for retired in ("issue_registry", "async_create_issue", "legacy_card_resource", "_is_foreign_copy"):
            self.assertNotIn(retired, frontend)

    def test_the_retired_issue_is_deleted_on_setup_and_removal(self):
        source = (COMPONENT / "__init__.py").read_text(encoding="utf-8")
        self.assertRegex(source, r'_RETIRED_ISSUES = \("legacy_card_resource",\)')
        setup = source[source.index("async def _async_setup_entry_locked"):]
        self.assertEqual(re.search(r'"""\n    (.+)\n', setup).group(1), "_delete_retired_issues(hass)")
        remove = source[source.index("async def async_remove_entry"):source.index("async def _async_options_updated")]
        self.assertIn("_delete_retired_issues(hass)", remove)
        self.assertIn("async_remove_card_resources(hass)", remove)


if __name__ == "__main__":
    unittest.main()
