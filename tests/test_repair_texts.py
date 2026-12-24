"""5.4.4: the storage Repairs notice says why, what happens and what to do."""

from __future__ import annotations

import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TRANSLATIONS = ROOT / "custom_components/ha_baby_tracker/translations"
STORAGE = (ROOT / "custom_components/ha_baby_tracker/storage.py").read_text(encoding="utf-8")


class StorageRepairTextTests(unittest.TestCase):
    def _issue(self, language: str) -> dict[str, str]:
        strings = json.loads((TRANSLATIONS / f"{language}.json").read_text(encoding="utf-8"))
        return strings["issues"]["storage_near_limit"]

    def test_cause_consequence_and_action_in_both_languages(self) -> None:
        en, pl = self._issue("en"), self._issue("pl")
        for marker in ("**Why you see this:**", "**What happens if you do nothing:**", "**What to do:**",
                       "**Export data (JSON)**"):
            self.assertIn(marker, en["description"])
        for marker in ("**Dlaczego to widzisz:**", "**Co się stanie, jeśli nic nie zrobisz:**",
                       "**Co zrobić:**", "**Eksport danych (JSON)**"):
            self.assertIn(marker, pl["description"])
        # HA drops a translation whose placeholders differ from en, so both
        # languages use the same {categories} (labelled in the HA language).
        self.assertIn("{categories}", en["description"])
        self.assertIn("{categories}", pl["description"])

    def test_every_placeholder_is_supplied_by_the_backend(self) -> None:
        supplied = set(re.findall(r'"(\w+)": ', STORAGE[STORAGE.index("translation_placeholders={"):
                                                         STORAGE.index("learn_more_url=EXPORT_HELP_URL")]))
        for language in ("en", "pl"):
            issue = self._issue(language)
            used = set(re.findall(r"\{(\w+)\}", issue["title"] + issue["description"]))
            self.assertLessEqual(used, supplied, language)

    def test_polish_texts_use_the_menu_names_of_polish_home_assistant(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("**Ustawienia → System → Problemy**", readme)
        texts = [readme, (TRANSLATIONS / "pl.json").read_text(encoding="utf-8"),
                 (ROOT / "custom_components/ha_baby_tracker/www/ha-baby-tracker.js").read_text(encoding="utf-8")]
        for text in texts:
            self.assertNotRegex(text, r"Napraw(y|ach)\b|Urządzenia i usługi")


class RetainedRepairTextTests(unittest.TestCase):
    def test_polish_words_for_the_record_count_and_a_short_title(self) -> None:
        issues = json.loads((TRANSLATIONS / "pl.json").read_text(encoding="utf-8"))["issues"]
        for key, word in (("retained_diary_one", "wpis"), ("retained_diary_few", "wpisy"), ("retained_diary", "wpisów")):
            self.assertIn(f"({{entries}} {word})", issues[key]["fix_flow"]["step"]["confirm"]["description"])
            self.assertEqual("{name}: dziennik do {until}", issues[key]["title"])

if __name__ == "__main__":
    unittest.main()
