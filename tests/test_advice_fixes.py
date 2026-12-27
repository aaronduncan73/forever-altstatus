"""What the advice went wrong on once: what a place is worth now, new dungeons' XP, keys, vendors with a few, practice."""
import unittest
from unittest import mock

from forever_altstatus.equipment import places
from forever_altstatus.professions import practice, training
from forever_altstatus.professions.practice import Craft
from forever_altstatus.quests import dungeonxp, eligibility, zoneworth
from forever_altstatus.quests.dungeonworth import GO, WAIT, Case, Prize, Work, judge
from forever_app.professions import profplan
from tests.realistic import window


def upgrade(item, slot, gain, req=1):
    return {"item": item, "slot_id": slot, "gain": gain, "info": {"req": req}}


def quest(number, name="A Task", **more):
    return {"kind": "quest", "id": number, "name": name, "level": 20, **more}


CAVE = {"kind": "dungeon", "name": "The Cave", "boss": "Old Grub", "levels": (15, 20, 28)}


class WhereToGo(unittest.TestCase):
    def test_a_quest_gives_one_of_its_rewards(self):
        self.assertEqual(places.together([(upgrade(1, 5, 9), quest(7)), (upgrade(2, 6, 12), quest(7)),
                                          (upgrade(3, 7, 4), quest(8)), (upgrade(4, 5, 3), CAVE)]), {6: 12, 7: 4, 5: 3})

    def test_what_helps_today_comes_first(self):
        far = {"hits": [(upgrade(1, 5, 90, req=25), CAVE)]}
        near = {"hits": [(upgrade(2, 5, 10, req=20), CAVE), (upgrade(3, 6, 30, req=24), CAVE)]}
        self.assertEqual(places.ranked([far, near], 21), [near, far])
        self.assertEqual((near["now"], near["total"], near["count"], far["now"]), (10, 40, 2, 0))

    def test_today_means_no_quests_or_levels_first(self):
        row = upgrade(1, 5, 9)
        self.assertTrue(places.today(row, quest(7), 20))
        self.assertFalse(places.today(row, quest(7, after=9), 20))
        self.assertFalse(places.today(row, quest(7, needs=22), 20))
        self.assertFalse(places.today(row, CAVE, 19))

    def test_quests_of_one_name_stay_apart(self):
        self.assertNotEqual(places.identity(quest(65, "The Brotherhood")), places.identity(quest(132, "The Brotherhood")))

    def test_the_other_sides_rewards(self):
        self.assertTrue(places.quest_list("Quest Rewards (Horde)"))
        self.assertFalse(places.quest_list("Old Grub"))
        self.assertFalse(places.for_side("Quest Rewards (Horde)", horde=False))
        self.assertTrue(places.for_side("Quest Rewards (Horde)", horde=True))
        self.assertTrue(places.for_side("Quest Rewards", horde=False))

    def test_the_shortest_chain_counts(self):
        records = {1: {}, 2: {"pre_all": [1]}, 3: {"pre_all": [2]}, 4: {}, 5: {"pre_any": [3, 4]}}
        self.assertEqual(eligibility.steps_before(records, 3, set(), lambda _: True), 2)
        self.assertEqual(eligibility.steps_before(records, 3, {1}, lambda _: True), 1)
        self.assertEqual(eligibility.steps_before(records, 5, set(), lambda _: True), 1)
        self.assertEqual(eligibility.steps_before(records, 5, set(), lambda i: i != 4), 3)
        self.assertEqual(eligibility.steps_before(records, 5, {3}, lambda _: True), 0)


class Zones(unittest.TestCase):
    def test_another_races_start(self):
        self.assertTrue(zoneworth.foreign("Zephras Isle", "Human"))
        self.assertFalse(zoneworth.foreign("Zephras Isle", "Skyborne"))
        self.assertFalse(zoneworth.foreign("Westfall", "Gnome"))

    def test_the_way_takes_from_the_worth(self):
        near, far = zoneworth.worth(9000, 60, 5), zoneworth.worth(10000, 60, 40)
        self.assertGreater(near, far)
        self.assertGreater(far, zoneworth.worth(90000, 60, 5, last=True))
        self.assertGreater(far, zoneworth.worth(90000, 60, None))


class DungeonQuests(unittest.TestCase):
    def test_known_and_guessed_xp(self):
        def record(level, zone=5, **more):
            return {"level": level, "zone": zone, "repeatable": False, "special": False, **more}
        records = {96393: record(14), 90001: record(14), 90002: record(14, repeatable=True), 90003: record(40),
                   90004: record(14, zone=9), 300: record(14), 301: record(15)}
        base = {301: (15, 1000)}
        guesses = dungeonxp.fill(records, base, lambda zone: zone == 5)
        self.assertEqual(base[96393], (14, 3200))
        self.assertEqual(guesses, {90001: (14, 2100)})      # not repeated, not without a like, not outside, not an old one

    def test_an_estimate_is_said(self):
        verdict = judge(Case(22, (15, 20, 28), (), 100, Work(ready=3, ready_levels=.6, guessed=2)))
        self.assertIn("(The XP of 2 quests is an estimate.)", verdict.reasons)


class Keys(unittest.TestCase):
    PRIZES = (Prize(1, 40, 16, .5),)

    def test_the_key_comes_first(self):
        locked = judge(Case(22, (15, 20, 28), self.PRIZES, 100, key="Iron Key", key_note="from the smith"))
        self.assertEqual((locked.kind, locked.text, locked.short), (GO, "Get the Iron Key first", "Needs key"))
        self.assertEqual(locked.reasons[0], "Somebody in the group needs the Iron Key: from the smith.")
        self.assertGreater(locked.order, judge(Case(22, (15, 20, 28), self.PRIZES, 100)).order)
        early = judge(Case(17, (15, 20, 28), self.PRIZES, 100, key="Iron Key"))
        self.assertEqual((early.kind, early.text), (WAIT, "Wait until level 20"))

    def test_loot_too_far_ahead_is_not_judged(self):
        self.assertIn("Its loot is looked at from level 14 on.", judge(Case(10, (15, 20, 28), (), 100, checked_to=16)).reasons)
        self.assertIn("Nothing in there beats what they wear.", judge(Case(14, (15, 20, 28), (), 100, checked_to=20)).reasons)

    def test_trash_without_a_rate_is_rare(self):
        self.assertFalse(Prize(1, 40, 16, trash=True).likely)
        self.assertLess(Prize(1, 40, 16, trash=True).odds, Prize(1, 40, 16).odds)
        self.assertEqual(Prize(1, 40, 16, .3, trash=True).odds, .3)


class Professions(unittest.TestCase):
    def test_vendors_with_a_few_are_no_supply(self):
        route = profplan.Route("alchemy", to=130)
        route.vendors({"mageroyal": 785, "stranglekelp": 3820}, {785}, lambda _: [66])
        self.assertNotIn("mageroyal", route.bought)
        self.assertIn("Mageroyal", route.scarce({"mageroyal": 9}))
        self.assertEqual(route.scarce({"empty vial": 9}), "")

    def test_the_whole_way_is_compared(self):
        cheap = Craft("Broth", 1, (1, 10, 20, 90), ((1, 1, 4),))
        good = Craft("Stew", 1, (1, 80, 90, 99), ((2, 1, 12),))
        way = practice.way_up([cheap, good], 1, 60, {})
        self.assertEqual(way[-1].craft, good)
        self.assertLess(sum(s.crafts for s in way), 75)

    def test_a_lesson_must_pay_for_itself(self):
        known = Craft("Broth", 1, (1, 100, 110, 120), ((1, 1, 20),))
        lesson = Craft("Stew", 1, (1, 100, 110, 120), ((2, 1, 10),), learn=5000)
        self.assertEqual([s.craft for s in practice.way_up([known, lesson], 1, 60, {})], [known])

    def test_expert_from_125(self):
        self.assertEqual(training.rank_after("Cooking", 150, 30),
                         "Expert can be learned from 125 on (buy the book). Without it, skill stops at 150.")
        self.assertIn("from 125 on (buy the book), at level 20.", training.rank_after("First Aid", 150, 12))
        self.assertEqual(training.rank_after("Cooking", 300, 60), "")


class InTheWindow(unittest.TestCase):
    def test_market_and_equipment(self):
        with window(self) as ui:
            app = ui.app
            market = app.market_tab
            self.assertTrue(market.market_hide_white.get())
            market.market_view.set("Crafting profit")
            market.fill_market()
            self.assertIn("Selling?", market.market_tab.columns)
            for item, record, plain in ((1, {"class": 4}, True), (2, {"class": 7}, False), (900001, {"class": 2}, False)):
                with mock.patch.object(type(app.reference.quest_db()[0]), "item", return_value=record):
                    self.assertEqual(market._plain(item), plain)
            self.assertIn("Now", app.gear_tab.places_tab.columns)


if __name__ == "__main__":
    unittest.main()
