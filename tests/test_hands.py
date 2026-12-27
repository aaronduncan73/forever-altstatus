import unittest

from forever_app.equipment import gearplan


def weapon(slot, dps, stats=None):
    return {"slot": slot, "dps": dps, "speed": 2.0, "stats": stats or {}, "type": "Sword"}


class HandScenarioTests(unittest.TestCase):
    def sc(self, info, key):
        return gearplan.score(info, {"dps_main": 1.0, "dps_off": 0.5}, key)

    def test_new_weapon_in_main_and_old_main_moved(self):
        mh, oh, new = weapon("onehand", 10), weapon("onehand", 4), weapon("onehand", 12)
        cur = {16: mh, 17: oh}
        current = {16: self.sc(mh, "main"), 17: self.sc(oh, "off")}
        out = gearplan.hand_scenarios(new, cur, current, self.sc)
        self.assertEqual(out[0]["key"], "main+move")
        self.assertAlmostEqual(out[0]["total"], 12 + 5)
        self.assertAlmostEqual(out[0]["gain"], 17 - 12)
        self.assertEqual({o["key"] for o in out}, {"main", "main+move", "off", "off+move"})

    def test_main_hand_only_worn_weapon_cannot_move(self):
        mh, oh, new = weapon("mainhand", 10), weapon("onehand", 4), weapon("onehand", 12)
        out = gearplan.hand_scenarios(new, {16: mh, 17: oh},
                                      {16: 10, 17: 2}, self.sc)
        self.assertNotIn("main+move", {o["key"] for o in out})

    def test_empty_off_hand_takes_the_old_main_hand(self):
        mh, new = weapon("onehand", 10), weapon("onehand", 12)
        out = gearplan.hand_scenarios(new, {16: mh}, {16: 10}, self.sc)
        self.assertEqual(out[0]["key"], "main+move")
        self.assertAlmostEqual(out[0]["gain"], 7)

    def test_only_profitable_loadout_moves_the_old_main_hand(self):
        tips = {i: ["Sword", slot, "Sword", "(%s damage per second)" % dps]
                for i, slot, dps in [(1, "One-Hand", 10), (2, "One-Hand", 2),
                                     (3, "Main Hand", 9.9)]}
        planner = gearplan.Planner.__new__(gearplan.Planner)
        rows, _, _ = planner.upgrades("Warrior", 60, "Damage", {16: 1, 17: 2},
                                      tips, {3: []})
        item, = [r for r in rows if r["item"] == 3]
        self.assertAlmostEqual(item["gain"], 11.65)
        self.assertAlmostEqual(item["direct_gain"], -0.35)

    def test_not_for_two_handers(self):
        self.assertIsNone(gearplan.hand_scenarios(weapon("twohand", 20), {}, {}, self.sc))


if __name__ == "__main__":
    unittest.main()
