import unittest

from forever_app.items import disenchant as de


def gear(item, quality=2, bound=False):
    return {"id": item, "quality": quality, "bound": bound, "count": 1, "name": "Spare"}


class Disenchant(unittest.TestCase):
    def test_off_and_uncertain(self):
        self.assertFalse(de.enabled({}))
        self.assertTrue(de.enabled({de.SETTING: True}))
        for bound in (True, None):
            self.assertFalse(de.outcomes(gear(727, bound=bound)))
        self.assertFalse(de.outcomes(gear(727, 3)))
        self.assertFalse(de.outcomes(gear(999999)))
        self.assertFalse(de.outcomes(dict(gear(727), item_level=40)))

    def test_level_edges_and_weapon_bias(self):
        for item, level, quality, group in ((15495, 15, 2, 1), (2970, 16, 2, 2),
                                            (15970, 15, 2, 21), (1219, 16, 2, 22),
                                            (12999, 25, 3, 41), (2011, 26, 3, 42),
                                            (18697, 55, 3, 47), (12532, 56, 3, 48)):
            self.assertEqual(de.outcomes(dict(gear(item, quality), item_level=level)),
                             de.tables()["groups"][str(group)])
        self.assertIn(["Lesser Magic Essence", 80, 1, 2], de.outcomes(gear(727)))
        for group in de.tables()["groups"].values():
            self.assertEqual(sum(row[1] for row in group), 100)

    def test_account_range_and_shortage_cap(self):
        bags = {"Ada": {"bag_slots": [[gear(727), gear(727, bound=True)]],
                        "bank_slots": [[gear(720, 3)]], "mail_slots": [[gear(727)]]},
                "Bram": {"bank_slots": [[gear(727), gear(727, bound=None)]]}}
        count, totals = de.estimate("Ada", bags, {})
        self.assertEqual(count, 3)
        low, high, mean = totals["Lesser Magic Essence"]
        self.assertEqual((low, high), (0, 4))
        self.assertAlmostEqual(mean, 2.4)
        self.assertEqual(totals["Large Glimmering Shard"][:2], [1, 1])
        steps = [dict(current=True, state="short", short={"lesser magic essence": 2})]
        self.assertIn("0–2 of 2", de.summary("Ada", bags, {}, steps))
        self.assertEqual(steps[0]["short"]["lesser magic essence"], 2)
        self.assertEqual(de.estimate("Ada", bags, {"Bram": {"Spare": 1}})[0], 0)
