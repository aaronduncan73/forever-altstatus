import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forever_app.dungeons import defaultstrategies  # noqa: E402
from forever_app.dungeons import instanceref  # noqa: E402
from forever_app.dungeons import strategies  # noqa: E402


class DefaultStrategiesTest(unittest.TestCase):
    def test_written_sets_win_over_editorial_cards(self):
        data = instanceref.default_strategy("Onyxia's Lair")
        self.assertIn("Deep Breath", data["bosses"]["Onyxia"]["abilities"])
        self.assertIn("Method", data["source"]["label"])
        self.assertTrue(data["general"] and data["trash"])

    def test_cards_use_known_sections_and_one_line_summaries(self):
        for name in defaultstrategies.STRATEGIES:
            data = instanceref.default_strategy(name)
            strategies.source_credit(data["source"]["label"], data["source"]["url"])
            for boss, card in data["bosses"].items():
                self.assertLessEqual(set(card), set(strategies.SECTIONS), boss)
                self.assertTrue(card["summary"].isprintable(), boss)
                self.assertIn("Based on:", card["notes"])

    def test_fresh_copy_each_time(self):
        first = instanceref.default_strategy("Excavation Site: Wetlands")
        first["bosses"]["Saltspine"]["tank"] = "changed"
        again = instanceref.default_strategy("Excavation Site: Wetlands")
        self.assertNotEqual(again["bosses"]["Saltspine"]["tank"], "changed")

    def test_other_instances_keep_editorial_cards(self):
        data = instanceref.default_strategy("Hall of Thanes")
        self.assertIn("Magmatus", data["bosses"])


if __name__ == "__main__":
    unittest.main()
