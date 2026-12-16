"""Every translated string must use exactly the placeholders of its en source.

Home Assistant (helpers/translation.py) rejects a localized string whose
placeholder set differs from en, logs an ERROR and shows English instead.
"""
import json
import re
import unittest
from pathlib import Path

TRANSLATIONS = Path(__file__).resolve().parents[1] / "custom_components" / "ha_baby_tracker" / "translations"
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _strings(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value, f"{path}.{key}" if path else key)
    elif isinstance(node, str):
        yield path, node


class TranslationPlaceholderTest(unittest.TestCase):
    def test_placeholders_match_en_in_every_language(self) -> None:
        en = dict(_strings(json.loads((TRANSLATIONS / "en.json").read_text(encoding="utf-8"))))
        for file in TRANSLATIONS.glob("*.json"):
            if file.name == "en.json":
                continue
            for path, text in _strings(json.loads(file.read_text(encoding="utf-8"))):
                if path in en:
                    with self.subTest(language=file.stem, key=path):
                        self.assertEqual(set(PLACEHOLDER.findall(text)), set(PLACEHOLDER.findall(en[path])))

    def test_fixable_issues_put_their_text_in_the_fix_flow(self) -> None:
        # hassfest: "description" and "fix_flow" are mutually exclusive.
        for file in TRANSLATIONS.glob("*.json"):
            issues = json.loads(file.read_text(encoding="utf-8")).get("issues", {})
            for key, issue in issues.items():
                with self.subTest(language=file.stem, issue=key):
                    self.assertFalse("description" in issue and "fix_flow" in issue)


if __name__ == "__main__":
    unittest.main()
