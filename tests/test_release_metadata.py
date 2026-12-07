"""One version and one product name across every shipped surface."""

from __future__ import annotations

import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/ha_baby_tracker"


class ReleaseMetadataTests(unittest.TestCase):
    def test_version_is_consistent_for_backend_card_panel_and_cache_bust(self) -> None:
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        const = (COMPONENT / "const.py").read_text(encoding="utf-8")
        card = (COMPONENT / "www/ha-baby-tracker.js").read_text(encoding="utf-8")
        frontend = (COMPONENT / "frontend.py").read_text(encoding="utf-8")
        version = manifest["version"]
        self.assertEqual(version, "5.4.2")
        self.assertRegex(const, rf'(?m)^VERSION = "{re.escape(version)}"$')
        self.assertIn(f"const HA_BABY_TRACKER_VERSION = '{version}';", card)
        self.assertIn(f"ha-baby-tracker v{version} ", card.splitlines()[0])
        # The resource URL derives its ?v= cache-bust from VERSION; the panel
        # imports the module the dashboards load (the winning copy).
        self.assertIn('return f"{CARD_URL}?v={VERSION}"', frontend)
        self.assertIn("module_url=card_url(hass)", frontend)
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, rf"(?m)^## {re.escape(version)} \((?:Unreleased|candidate|\d{{4}}-\d{{2}}-\d{{2}})\)$")
        self.assertNotIn("## 5.3.0 (candidate)", changelog)
        # Only the version being prepared may be unreleased.
        self.assertLessEqual(set(re.findall(r"(?m)^## (\S+) \(Unreleased\)$", changelog)), {version})

    def test_hacs_and_manifest_use_one_product_name(self) -> None:
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertEqual(manifest["name"], "Baby Tracker")


if __name__ == "__main__":
    unittest.main()
