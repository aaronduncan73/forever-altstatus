"""Which hand a new weapon goes in, what it is worth there, and what the worn one does then (invented items)."""
import unittest

from forever_altstatus.equipment import slots, upgrades


def item(slot, main=0, off=0, kind="Sword", **more):
    return {"slot": slot, "type": kind, "main": main, "off": off, "random": False, **more}


SWORD, KNIFE = item("onehand", 10, 5), item("onehand", 7, 4)
NEW = item("onehand", 12, 6)


class Hands(unittest.TestCase):
    """Somebody with a sword of 10 points in the main hand (5 in the other), and a knife of 4 in the off hand (7 in the main one)."""

    def compare(self, new, worn=((16, SWORD), (17, KNIFE)), dual=True, factor=lambda sid, info: 1, least=0.01, wearable=lambda info: True):
        things = {5: new, **{sid: info for sid, info in worn}}
        comparison = upgrades.Comparison({sid: sid for sid, _ in worn}, {}, lambda i, link: things[i],
                                         lambda info, key: info[key] if info else 0, wearable, factor, dual)
        rows, _places, current = comparison.evaluate({5: []}, least, None, 20)
        self.assertEqual(current, {sid: info["off" if sid == 17 else "main"] for sid, info in worn if info})
        return {row["slot_id"]: row for row in rows if row["item"] == 5}

    def test_a_new_main_hand_can_push_the_old_one_over(self):
        """12 + 5 with the sword moved, 12 + 4 with the knife kept, against 10 + 4 now."""
        rows = self.compare(NEW)
        self.assertEqual({sid: (row["gain"], row["direct_gain"], row["best"], row["not_preferred"]) for sid, row in rows.items()},
                         {16: (3, 2, True, False), 17: (2, 2, False, False)})
        self.assertEqual([(way["key"], way["main"], way["off"], way["total"], way["gain"]) for way in rows[16]["hands"]],
                         [("main+move", 12, 5, 17, 3), ("main", 12, 4, 16, 2), ("off", 10, 6, 16, 2), ("off+move", 7, 6, 13, -1)])

    def test_the_off_hand_weapon_can_be_the_better_main_one(self):
        rows = self.compare(item("onehand", 5, 9), worn=((16, item("onehand", 6, 1)), (17, item("onehand", 11, 3))))
        self.assertEqual(rows[17]["hands"][0]["key"], "off+move")
        self.assertEqual({sid: row["gain"] for sid, row in rows.items()}, {17: 11 + 9 - (6 + 3)})

    def test_a_percentage_only_for_a_plain_exchange(self):
        """A gain that needs the other weapon moved has nothing to be a share of, nor has one over next to nothing."""
        rows = self.compare(NEW)
        self.assertIsNone(rows[16]["pct"])
        self.assertEqual(rows[17]["pct"], 50)
        rows = self.compare(NEW, worn=((16, item("onehand", 2)),), dual=False)
        self.assertEqual((rows[16]["gain"], rows[16]["pct"]), (10, None))
        self.assertEqual(self.compare(NEW, worn=((16, item("onehand", 3)),), dual=False)[16]["pct"], 300)

    def test_moving_a_weapon_asks_both_slots(self):
        """They don't like a sword in the off hand: moving it there counts for less, and is marked."""
        rows = self.compare(NEW, factor=lambda sid, info: .5 if sid == 17 and info is SWORD else 1)
        self.assertEqual((rows[16]["gain"], rows[16]["not_preferred"]), (2, False))         # so the knife stays
        rows = self.compare(item("onehand", 10.5, 0), worn=((16, SWORD), (17, item("onehand", 1, 0))),
                            factor=lambda sid, info: .5 if sid == 17 and info is SWORD else 1)
        self.assertEqual((rows[16]["gain"], rows[16]["direct_gain"], rows[16]["not_preferred"]), (2.75, .5, True))

    def test_a_hand_that_is_ruled_out_is_never_offered(self):
        self.assertEqual(list(self.compare(NEW, factor=lambda sid, info: 0 if sid == 16 else 1)), [17])
        self.assertEqual(self.compare(NEW, factor=lambda sid, info: 0), {})
        self.assertEqual(self.compare(NEW, wearable=lambda info: False), {})
        rows = self.compare(NEW, factor=lambda sid, info: 0 if sid == 17 and info is SWORD else 1)
        self.assertNotIn("main+move", [way["key"] for way in rows[16]["hands"]])

    def test_one_who_cannot_use_two_weapons(self):
        rows = self.compare(NEW, dual=False)
        self.assertEqual([(sid, row["gain"], row["hands"]) for sid, row in rows.items()], [(16, 2, None)])
        self.assertEqual(self.compare(item("offhand", 0, 9), dual=False), {})
        for kind, slot in (("Shield", "offhand"), (None, "holdable")):
            self.assertEqual(self.compare(item(slot, 0, 9, kind), dual=False)[17]["gain"], 5)

    def test_a_staff_fills_both_hands(self):
        staff = item("twohand", 15)
        self.assertEqual(self.compare(staff)[16]["gain"], 15 - 10 - 4)
        self.assertEqual(self.compare(staff, worn=((16, item("twohand", 12)),))[16]["gain"], 3)
        rows = self.compare(NEW, worn=((16, item("twohand", 11)),))
        self.assertEqual([(sid, row["gain"], row["hands"]) for sid, row in rows.items()], [(16, 1, None)])
        self.assertEqual(self.compare(item("offhand", 0, 9), worn=((16, item("twohand", 11)),)), {})        # no hand free

    def test_an_item_nobody_can_read(self):
        self.assertEqual(self.compare(NEW, worn=((16, None), (17, KNIFE))), {})            # it could need both hands
        rows = self.compare(NEW, worn=((16, SWORD), (17, None)))
        self.assertEqual([(sid, row["gain"], row["hands"]) for sid, row in rows.items()], [(16, 2, None)])
        self.assertEqual(self.compare(item("twohand", 99), worn=((16, SWORD), (17, None))), {})

    def test_a_worn_weapon_in_the_other_hand(self):
        """Both are weighed for the other hand too, and say where they come from."""
        things = {16: item("onehand", 5, 5), 17: item("onehand", 11, 2)}
        rows, *_ = upgrades.Comparison({16: 16, 17: 17}, {}, lambda i, link: things[i], lambda info, key: info[key] if info else 0,
                                       lambda info: True, lambda sid, info: 1, True).evaluate({}, 0.01, None, 20)
        self.assertEqual([(row["item"], row["slot_id"], row["gain"], row["swap_from"], row["sources"]) for row in rows],
                         [(17, 16, 6, "Off Hand", [{"kind": "worn", "name": "Worn now", "slot": "Off Hand"}]),
                          (16, 17, 3, "Main Hand", [{"kind": "worn", "name": "Worn now", "slot": "Main Hand"}])])


class Twins(unittest.TestCase):
    """Rings and trinkets go in the place of the worse one."""

    def rows(self, new, worn):
        things = {5: new, 11: worn[0], 12: worn[1]}
        rows, *_ = upgrades.Comparison({11: 11, 12: 12}, {}, lambda i, link: things[i], lambda info, key: info["main"],
                                       lambda info: True, lambda sid, info: 1, False).evaluate({5: [], 11: []}, 0.01, None, 20)
        return [(row["item"], row["slot_id"], row["gain"], row["base"]) for row in rows]

    def test_the_worse_one_goes(self):
        for worn, place in (((8, 3), 12), ((3, 8), 11)):
            self.assertEqual(self.rows(item("finger", 9), [item("finger", points) for points in worn]), [(5, place, 6, 3)])


class Ways(unittest.TestCase):
    def test_only_when_there_is_a_choice(self):
        score = lambda info, key: info[key]                     # noqa: E731
        self.assertIsNone(slots.hand_scenarios(item("mainhand", 9), {16: item("mainhand", 5)}, {16: 5}, score))
        self.assertIsNone(slots.hand_scenarios(item("twohand", 9), {16: SWORD, 17: KNIFE}, {16: 10, 17: 4}, score))
        self.assertIsNone(slots.hand_scenarios(None, {}, {}, score))
        self.assertEqual([(way["key"], way["gain"]) for way in slots.hand_scenarios(NEW, {}, {}, score)], [("main", 12), ("off", 6)])
        fixed = {16: item("mainhand", 10), 17: item("offhand", 0, 4)}           # neither can change hands
        self.assertEqual([way["key"] for way in slots.hand_scenarios(NEW, fixed, {16: 10, 17: 4}, score)], ["main", "off"])


if __name__ == "__main__":
    unittest.main()
