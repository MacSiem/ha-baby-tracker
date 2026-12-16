"""5.4.4: the card stays under 450 KB without a build step."""

from __future__ import annotations

import pathlib
import unittest

CARD = pathlib.Path(__file__).resolve().parents[1] / "custom_components/ha_baby_tracker/www/ha-baby-tracker.js"


class CardSizeTests(unittest.TestCase):
    def test_card_is_below_450_kb(self) -> None:
        self.assertLess(CARD.stat().st_size, 450_000)

    def test_removed_dead_code_stays_removed(self) -> None:
        source = CARD.read_text(encoding="utf-8")
        for name in ("_renderPagination(", "_paginateItems(", "_setupPaginationListeners(",
                     "_fixCanvasSize(", "setActiveTab(", ".prereq-banner", ".intro-banner", ".leaderboard"):
            self.assertNotIn(name, source)


if __name__ == "__main__":
    unittest.main()
