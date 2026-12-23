"""What next goes by the levels of the mobs, for quests in the log too."""
from types import SimpleNamespace
import unittest

import routeui
from forever_altstatus.quests import danger, routes

NPCS = {1: {4: 43, 5: 44, 13: None}, 2: {4: 41, 13: None}, 3: {4: 55, 13: "A"}, 4: {4: 60, 13: "H"}, 5: {1: "No level"}}
ITEMS = {10: ([1, 2], [], []), 11: ([1], [77], []), 12: ([1], [], [9])}
GOALS = {100: [None, None, [[10]]], 101: [[[1], [2]]], 102: [[[3]]], 103: [[[4]]], 104: [None, None, [[11]]],
         105: [None, None, [[12]]], 106: [None, None, None, None, [[[1, 2], 1]]], 107: [[[5]]], 108: None}


class Data:
    def _safe(self, key):
        return GOALS.get(int(key.split("-")[1]))

    def npc(self, number):
        return NPCS.get(number, {})

    def item_sources(self, item):
        drops, objects, vendors = ITEMS[item]
        return {"drops": drops, "objects": objects, "vendors": vendors, "quests": []}


class FoesTests(unittest.TestCase):
    def test_the_hardest_target_by_its_easiest_source(self):
        for quest, level in ((100, 41), (101, 43), (106, 41), (107, None), (108, None),
                             (104, None), (105, None)):        # those two needn't come from a mob
            self.assertEqual(danger.foes(Data(), quest, "A"), level, quest)

    def test_your_own_side_is_there_to_talk_to(self):
        self.assertIsNone(danger.foes(Data(), 102, "A"))
        self.assertEqual(danger.foes(Data(), 102, "H"), 55)
        self.assertEqual(danger.foes(Data(), 103, "A"), 60)


class Source:
    STOP_MINUTES, HUB_RADIUS, NEAR_HAND_IN = 45, 15, 5
    instances, instance_names, db = set(), {}, Data()

    def __init__(self, do=(33, 50, 50)):
        self.do = do

    def instance_of(self, _zone):
        return None

    def quest_places(self, _qid):
        return {"start": (33, 40, 40, "Giver"), "end": (33, 40, 40, "Taker"), "do": self.do}

    def top_zone(self, zone):
        return zone

    def zone_name(self, _zone):
        return "Stranglethorn Vale"

    def xp_at(self, _qid, _level):
        return 3000

    def conflict(self, _one, _other):
        return False


def plan(quest, level, quest_level=44, finished=(), source=None, active=True, reach=3):
    record = {"name": "Zanzil's Secret", "level": quest_level, "zone": 33, "req": 35}
    options = routes.RouteOptions(level, None, {}, routes.Time(), None, reach)
    quests = routes.RouteQuests({quest: record}, {}, set() if active else {quest}, set(),
                                {quest} if active else set(), set(finished))
    journey = SimpleNamespace(estimate=lambda *_: 5, accept=lambda hub, _pos: (33, hub["x"], hub["y"]))
    return routes.QuestRoute(source or Source(), options, quests, journey).plan((33, 1, 1), [])


class RouteTests(unittest.TestCase):
    def test_a_log_quest_far_above_is_listed_not_routed(self):
        route = plan(100, 36)
        self.assertEqual(route["stops"], [])
        self.assertEqual(route["tough"], [(100, "Zanzil's Secret", 44, 41)])

    def test_the_edge_and_the_chosen_reach(self):
        for level, reach, kept in ((37, 3, False), (38, 3, True), (36, 5, True), (36, 4, False)):
            self.assertEqual(bool(plan(100, level, reach=reach)["stops"]), kept, (level, reach))
        entry, = plan(100, 38)["stops"][0]["quests"]
        self.assertTrue(entry["hard"])
        self.assertEqual(entry["mobs"], 41)

    def test_a_finished_one_is_still_handed_in(self):
        route = plan(100, 36, finished={100})
        self.assertTrue(route["stops"][0]["quests"][0]["ready"])
        self.assertEqual(route["tough"], [])

    def test_the_quest_level_stands_in_for_unknown_mobs(self):
        self.assertEqual(plan(107, 36)["tough"], [(107, "Zanzil's Secret", 44, None)])
        self.assertTrue(plan(107, 36, source=Source(do=None))["stops"])     # a delivery

    def test_easy_mobs_make_a_high_quest_possible(self):
        self.assertTrue(plan(100, 39, quest_level=47)["stops"])

    def test_the_page_says_why(self):
        parts = []
        routeui.too_hard(parts, plan(100, 36)["tough"], "Ada", 3)
        text = "".join(p[0] for p in parts)
        self.assertIn("too hard for now", text)
        self.assertIn("Zanzil's Secret  (level 44, mobs from level 41)", text)
        routeui.too_hard(parts := [], [], "Ada", 3)
        self.assertEqual(parts, [])


if __name__ == "__main__":
    unittest.main()
