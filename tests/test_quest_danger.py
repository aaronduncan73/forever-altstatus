"""What next goes by the levels of the mobs, for quests in the log too."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.saved.questlog import QuestLog
from forever_app.quests import routeui
from forever_altstatus.quests import danger, routes
from tests import realistic

NPCS = {1: {4: 43, 5: 44, 13: None}, 2: {4: 41, 13: None}, 3: {4: 55, 13: "A"}, 4: {4: 60, 13: "H"}, 5: {1: "No level"},
        6: {1: "Hogger", 4: 11, 6: 1}, 7: {1: "Gnoll", 4: 9}, 8: {1: "Narg", 4: 10, 6: 4}, 9: {1: "Florius", 4: 9999, 6: 1},
        10: {1: "Ayessa", 4: 9999, 6: 1, 13: "H"}, 11: {1: "Vagash", 4: 12, 6: 2}}
ITEMS = {10: ([1, 2], [], []), 11: ([1], [77], []), 12: ([1], [], [9]), 13: ([11, 6], [], []), 14: ([6, 7], [], [])}
GOALS = {100: [None, None, [[10]]], 101: [[[1], [2]]], 102: [[[3]]], 103: [[[4]]], 104: [None, None, [[11]]],
         105: [None, None, [[12]]], 106: [None, None, None, None, [[[1, 2], 1]]], 107: [[[5]]], 108: None,
         110: [[[6], [7]]], 111: [None, None, [[13]]], 112: [None, None, [[14]]], 113: [[[8]]], 114: [[[9]]],
         115: [[[10]]]}


class Data:
    def _safe(self, key):
        return GOALS.get(int(key.split("-")[1]))

    def npc(self, number):
        return NPCS.get(number, {})

    def item_sources(self, item):
        drops, objects, vendors = ITEMS[item]
        return {"drops": drops, "objects": objects, "vendors": vendors, "quests": []}

    def elites(self, quest, friends):
        return danger.elites(self, quest, friends)

    def work(self, _quest, _friends):
        """Not described: the times are guessed."""


class FoesTests(unittest.TestCase):
    def test_the_hardest_target_by_its_easiest_source(self):
        for quest, level in ((100, 41), (101, 43), (106, 41), (107, None), (108, None),
                             (104, None), (105, None)):        # those two needn't come from a mob
            self.assertEqual(danger.foes(Data(), quest, "A"), level, quest)

    def test_your_own_side_is_there_to_talk_to(self):
        self.assertIsNone(danger.foes(Data(), 102, "A"))
        self.assertEqual(danger.foes(Data(), 102, "H"), 55)
        self.assertEqual(danger.foes(Data(), 103, "A"), 60)


class ElitesTests(unittest.TestCase):
    def test_only_when_nobody_weaker_will_do(self):
        for quest, found in ((110, [("Hogger", 11)]),
                             (111, [("Hogger", 11)]),       # the easier of the two that drop it
                             (112, []),                     # a plain gnoll drops it too
                             (113, []),                     # rare, and no stronger than others
                             (100, []), (108, [])):
            self.assertEqual(danger.elites(Data(), quest, "A"), found, quest)

    def test_a_level_nobody_knows(self):
        self.assertEqual(danger.elites(Data(), 114, "A"), [("Florius", None)])
        self.assertIsNone(danger.foes(Data(), 114, "A"))
        self.assertEqual(danger.elites(Data(), 115, "A"), [])      # a leader of the other side, there to talk to

    def test_far_enough_above_to_go_alone(self):
        for level, alone in ((11, False), (14, False), (15, True)):
            self.assertEqual(danger.alone(level, [("Hogger", 11)], 11), alone, level)
        self.assertFalse(danger.alone(30, [("Hogger", 11), ("Florius", None)], 27))     # the quest's own level stands in
        self.assertTrue(danger.alone(31, [("Florius", None)], 27))
        self.assertTrue(danger.alone(1, [], 60))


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
    record = {"name": "Zanzil's Secret", "level": quest_level, "zone": 33, "req": min(35, quest_level)}
    options = routes.RouteOptions(level, None, {}, routes.Time(), None, reach)
    quests = routes.RouteQuests({quest: record}, {}, set() if active else {quest}, set(),
                                {quest} if active else set(), set(finished))
    return routes.QuestRoute(source or Source(), options, quests, routes.Journey.bind(lambda *_, journey: 5, None)).plan((33, 1, 1), [])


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

    def test_an_elite_waits_for_a_group(self):
        for active, status in ((True, "log"), (False, "take")):
            route = plan(110, 12, quest_level=11, active=active)
            self.assertEqual(route["stops"], [])
            entry, = route["group"]
            self.assertEqual((entry["id"], entry["status"], entry["elites"]), (110, status, [("Hogger", 11)]))
        self.assertTrue(plan(110, 12, quest_level=11, finished={110})["stops"][0]["quests"][0]["ready"])

    def test_an_elite_far_below_is_offered_and_marked(self):
        route = plan(110, 15, quest_level=11)
        self.assertEqual(route["group"], [])
        self.assertEqual(route["stops"][0]["quests"][0]["elites"], [("Hogger", 11)])
        parts = []
        routeui.quests(parts, route["stops"][0], SimpleNamespace(quest=lambda _qid: SimpleNamespace(summary=str)))
        self.assertIn("  elite", [p[0] for p in parts])

    def test_too_hard_even_with_a_group(self):
        route = plan(110, 7, quest_level=11)
        self.assertEqual((route["group"], len(route["tough"])), ([], 1))

    def test_the_page_lists_what_is_worth_a_group(self):
        parts = []
        routeui.worth_a_group(parts, plan(110, 12, quest_level=11)["group"], "Ada")
        text = "".join(p[0] for p in parts)
        self.assertIn("Worth a group", text)
        self.assertIn("Zanzil's Secret  (11, in the log, Stranglethorn Vale)  3,000 XP  Hogger, level 11 elite\n", text)
        parts = []
        many = [dict(plan(110, 12, quest_level=11, active=False)["group"][0], id=n, name="Quest %d" % n) for n in range(9)]
        routeui.worth_a_group(parts, many, "Ada")
        self.assertIn("and 3 more", "".join(p[0] for p in parts))
        routeui.worth_a_group(parts := [], [], "Ada")
        self.assertEqual(parts, [])

    def test_elites_in_words(self):
        for elites, words in (([("Yip", 7), ("Fang", 7)], "Yip and Fang, level 7 elites"),
                              ([("Ogre", 18), ("Brute", 19), ("Boss", None)], "Ogre, Brute and 1 more, level 18 to 19 elites"),
                              ([("Florius", None)], "Florius, elite")):
            self.assertEqual(routeui.elite_words(elites), words)

    def test_the_page_says_why(self):
        parts = []
        routeui.too_hard(parts, plan(100, 36)["tough"], "Ada", 3)
        text = "".join(p[0] for p in parts)
        self.assertIn("too hard for now", text)
        self.assertIn("Zanzil's Secret  (level 44, mobs from level 41)", text)
        routeui.too_hard(parts := [], [], "Ada", 3)
        self.assertEqual(parts, [])


class PageTests(unittest.TestCase):
    """The invented characters have no Questie, so this reads the list that comes with the program."""

    def test_an_elite_is_marked_wherever_the_quest_is_listed(self):
        with realistic.window(self) as ui:
            app, hogger = ui.app, 176
            app.quest_logs["Cora"], app.quest_progress["Cora"] = {hogger}, {hogger: 0}

            def page(who, quest=hogger):
                app.panel.open_quest(quest, who=who)
                return app.panel.drawer_text.get("1.0", "end")
            self.assertIn("Bring a group: Hogger, level 11 elite.\n", page("Cora"))
            self.assertIn("Hogger, level 11 elite. Ada is far enough above to try it alone.\n", page("Ada"))
            self.assertNotIn(" elite", page("Cora", 2))
            log = "".join(p[0] for p in QuestLog(app, "Cora").parts())
            self.assertIn("[11+]", log)
            self.assertIn("elite, bring a group", log)
            app.quest_progress["Cora"] = {hogger: 1}
            self.assertNotIn(" elite", page("Cora"))        # done: only the walk back is left

            app.who.choose_character("Cora")
            ui.notebook.select(ui.zones.zone_frame)
            app.root.update()
            zone = {"zone": "Elwynn Forest", "quests": [(hogger, 'WANTED: "Hogger"', 11, 875), (2, "Plain", 12, 900)]}
            with patch.object(ui.zones, "selected_zone_row", return_value=(zone, {"quests": {}})):
                ui.zones.show_zone_quests()
            rows = [ui.zones.zone_quests.tree.item(i, "values") for i in ui.zones.zone_quests.tree.get_children("")]
            self.assertEqual({r[0]: r[1] for r in rows}, {'WANTED: "Hogger"': "11+", "Plain": "12"})


if __name__ == "__main__":
    unittest.main()
