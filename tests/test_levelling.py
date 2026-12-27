import unittest

from forever_altstatus.saved import companion as companion_data
from forever_app.saved import levelling


class Levels(unittest.TestCase):
    def test_history(self):
        history = companion_data.levels({"chars": {"Ada": {
            "level": 20, "playedLevel": 450,
            "levels": {17: {"at": 1800000000, "played": 5000},
                       18: {"took": 1200}, 19: {"took": 2400}, 20: {"took": 1500},
                       21: {}, 100: {"took": 10}}}}})["Ada"]
        self.assertEqual(levelling.detail(history)[-1][2:], ("—", "1:23:20"))
        self.assertEqual(levelling.remaining(history, 20), 1050)
        self.assertIsNone(levelling.remaining(history, 21))
        history["elapsed"] = None
        self.assertIsNone(levelling.remaining(history, 20))
        other = {"rows": {20: {"played": 3600}}}
        self.assertEqual(levelling.compare({"Ada": history, "Bram": other})[1], ("20", "—", "1:00:00"))

    def test_a_level_gained_just_before_logging_out(self):
        gained = {20: {"at": 900_000}, 21: {"at": 999_000}, 22: {"at": 999_900, "took": 900}}
        ada = {"level": 20, "seen": 1_000_000, "playedLevel": 100, "levels": gained}
        self.assertEqual(companion_data.level(ada), 22)
        self.assertEqual(companion_data.levels({"chars": {"Ada": ada}})["Ada"]["level"], 22)
        self.assertEqual(companion_data.level({**ada, "level": 22}), 22)
        # A new character with the name of a deleted one, a gap, and what can't be read.
        self.assertEqual(companion_data.level({**ada, "seen": 5_000_000}), 20)
        self.assertEqual(companion_data.level({**ada, "level": 19, "levels": {21: {"at": 999_000}}}), 19)
        for odd in ({"level": 20}, {"level": 20, "levels": [], "seen": 1}, {**ada, "levels": {21: 5}}, {**ada, "levels": {21: {"at": "x"}}}):
            self.assertEqual(companion_data.level(odd), 20)
        self.assertIsNone(companion_data.level({}))

    def test_sparse(self):
        self.assertFalse(companion_data.levels({}))
        self.assertIn("No level-ups", levelling.summary(None, 30))
        self.assertIn("not enough", levelling.summary(
            dict(level=21, elapsed=0, rows={21: {"took": 321}}), 21))
