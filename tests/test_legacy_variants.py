import unittest

from forever_app.legacy import legacy


class Variants(unittest.TestCase):
    def test_deduplication_and_totals(self):
        data = dict(rewards=[64030, 684], feeds={}, places=[], factions={})
        name = "Conqueror of the Lair"
        saved = dict(achievements={64030: dict(name=name, done=False, points=10),
                                   684: dict(name=name, done=True, points=10)})
        rows = legacy.challenges(data, saved)
        self.assertEqual([r.id for r in rows], [684])
        saved["listed"] = {684: True}
        rows = legacy.challenges(data, saved)
        self.assertEqual([r.id for r in rows if r.listed], [684])
        self.assertEqual(len(rows), 2)
        self.assertIn("10 / 10", legacy.totals(rows))

    def test_inferred_and_recorded_credit(self):
        data = dict(rewards=[1], feeds={}, factions={}, places=[
            dict(achievement=1, dungeon="Wailing Caverns", id=2, zone=1413, kind="instance")])
        saved = dict(achievements={1: dict(name="Dungeon", done=True, criteria={1: dict(id=2, done=True)})})

        def criterion(completed):
            rows = legacy.challenges(data, saved)
            legacy.dungeon_evidence(rows, {"Ada": dict(level=20), "Bram": dict(level=50)}, completed,
                                    lambda _: "Wailing Caverns", {"Wailing Caverns": (17, 24)})
            return rows[0].criteria[0]

        self.assertEqual(criterion({})["evidence"], "unknown")
        self.assertEqual(criterion({"Bram": {1, 2}, "Ada": {1}})["evidence"], "probably Bram")
        self.assertEqual(criterion({"Bram": {1}, "Ada": {2}})["evidence"], "probably Ada")
        saved["credit"] = {1: {1: {"Ada": 1}}}
        self.assertEqual(criterion({"Bram": {1}})["evidence"], "Recorded · Ada +1")
