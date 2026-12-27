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

    def test_sparse(self):
        self.assertFalse(companion_data.levels({}))
        self.assertIn("No level-ups", levelling.summary(None, 30))
        self.assertIn("not enough", levelling.summary(
            dict(level=21, elapsed=0, rows={21: {"took": 321}}), 21))
