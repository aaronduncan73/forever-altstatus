"""The XP of the creatures a quest asks for, how long its work takes, and what a stop says about both (invented quests, and the shipped list)."""
from types import SimpleNamespace
import unittest

from forever_altstatus.quests import danger, effort, handins, headway, kills, routes
from forever_altstatus.quests.experience import Took
from forever_altstatus.quests.kills import Foes, Work
from forever_app.quests import killwords, routeui
from forever_app.quests.questdata import BundledDB
from forever_app.quests.questwork import QuestWork
from tests.test_route_rules import Land, quest

# ID: name, level, highest level, rank, sides it is friendly to, the places it stands
NPCS = {1: ("Wolf", 9, 10, 0, "", 5), 2: ("Old Wolf", 16, 16, 0, "", 5), 3: ("Hogger", 11, 11, 1, "", 1), 4: ("Boar", 8, 8, 0, "AH", 9),
        5: ("Guard", 30, 30, 0, "A", 3), 6: ("Totem", 1, 1, 0, "", 4), 7: ("Wolf King", 10, 10, 0, "", 3), 8: ("Ghost", 9999, 9999, 0, "", 5),
        9: ("Brute", 10, 10, 1, "", 5)}
ITEMS = {20: ([1, 2, 9], [], []), 21: ([1], [70], []), 22: ([1], [], [90]), 23: ([7], [], []), 24: ([9], [], []), 25: ([], [71], [])}
# ID: its words, what it asks for
QUESTS = {1: ("Kill 10 Wolves.", [("kill", 1, "Wolf")]), 2: ("Kill Hogger.", [("kill", 3, "Hogger")]), 3: ("Kill 12 Boars.", [("kill", 4, "Boar")]),
          4: ("Show the letter to the Guard.", [("kill", 5, "Guard")]), 5: ("Place 3 Totems.", [("kill", 6, "Totem")]),
          6: ("Bring 9 Wolf Teeth.", [("item", 20, "Wolf Tooth")]), 7: ("Bring 4 Blue Weeds.", [("item", 21, "Blue Weed")]),
          8: ("Bring 5 Ropes.", [("item", 22, "Rope")]), 9: ("Bring the Crown of the Wolf King.", [("item", 23, "Crown")]),
          10: ("Bring 200 Brute Bones.", [("item", 24, "Brute Bone")]), 11: ("Explore the cave.", []), 12: ("Kill the Ghosts.", [("kill", 8, "Ghost")]),
          13: ("Take it to Bram.", []), 14: ("Bring 6 Shells.", [("item", 25, "Shell")])}


class Data:
    """What an installed QuestieDB answers. Quest 5 puts something down where the creature stands."""

    def quest_details(self, quest_id):
        said = QUESTS.get(quest_id)
        return said and {"level": 10, "text": [said[0]], "targets": said[1]}

    def delivery(self, quest_id):
        return quest_id == 13

    def npc(self, number):
        name, low, high, rank, sides, _places = NPCS[number]
        return {1: name, 4: low, 5: high, 6: rank, 13: sides or None}

    def npc_spawns(self, number):
        return [(12, 50, 50)] * NPCS[number][5]

    def item_sources(self, item):
        return dict(zip(("drops", "objects", "vendors"), ITEMS[item]))

    def _safe(self, key):
        if key == "Quest-5-10":
            return [[[6, None, 17]]]
        return [[[number, None, 0] for kind, number, _name in QUESTS[int(key.split("-")[1])][1] if kind == "kill"]]

    work = kills.work


class ByLevel(unittest.TestCase):
    def test_xp_follows_from_the_two_levels(self):
        for level, foe, xp in ((10, 10, 95), (10, 12, 104.5), (10, 15, 114), (10, 14, 114), (10, 8, 60.71), (10, 5, 20),
                               (31, 30, 178.75), (45, 42, 200.36)):
            self.assertAlmostEqual(kills.kill_xp(level, foe), xp, 2, (level, foe))
        self.assertEqual(kills.kill_xp(10, 10, elite=True), 190)

    def test_far_below_or_at_the_top_there_is_none(self):
        for level, last in ((5, 0), (6, 1), (10, 4), (39, 31), (40, 31), (59, 47)):
            self.assertEqual(kills.grey(level), last)
            self.assertEqual((kills.kill_xp(level, last), kills.kill_xp(level, last + 1) > 0), (0, True), level)
        self.assertEqual(kills.kill_xp(60, 60), 0)


class Asked(unittest.TestCase):
    def work(self, quest_id, friends="A"):
        return Data().work(quest_id, friends)

    def test_creatures(self):
        self.assertEqual(self.work(1), Work((Foes(10, 9.5, False, frozenset({1})),)))
        self.assertEqual(self.work(1).minutes, kills.QUEST + 10 * kills.KILL)
        self.assertEqual((self.work(1).kills, self.work(1).xp(10)), (10, round(10 * kills.kill_xp(10, 9.5))))

    def test_one_with_a_name_has_to_be_found_first(self):
        alone = self.work(2)
        self.assertEqual((alone.foes, alone.more), ((Foes(1, 11, True, frozenset({3})),), kills.FIND))
        self.assertAlmostEqual(alone.minutes, kills.QUEST + kills.FIND + kills.STRONG * kills.KILL)

    def test_whom_to_fight(self):
        """A boar lets everybody be, and still has to die. A guard of their own side is there to talk to, and a totem to be placed."""
        self.assertEqual(self.work(3).foes, (Foes(12, 8, False, frozenset({4})),))
        self.assertEqual((self.work(4), self.work(5)), (Work(things=1), Work(things=3)))
        self.assertEqual(self.work(4, "H").foes, (Foes(1, 30, False, frozenset({5})),))

    def test_what_they_drop(self):
        """Not every one has it. The ones near the quest's level will do, and no elites as long as there are others."""
        self.assertEqual(self.work(6).foes, (Foes(9 / kills.LOOT, 9.5, False, frozenset({1, 2, 9})),))
        self.assertEqual(self.work(9), Work((Foes(1, 10, False, frozenset({7})),), more=kills.FIND))      # the King always has his crown
        self.assertEqual(self.work(10).foes, (Foes(kills.MOST, 10, True, frozenset({9})),))

    def test_what_lies_around_or_is_for_sale(self):
        self.assertEqual([self.work(quest_id) for quest_id in (7, 14, 8)], [Work(things=4), Work(things=6), Work(things=1)])

    def test_when_the_data_does_not_say(self):
        self.assertEqual((self.work(11), self.work(13), self.work(99)), (Work(more=kills.UNSAID), Work(), None))
        self.assertEqual(self.work(12).foes, (Foes(kills.SOME, 10, False, frozenset({8})),))       # neither how many nor their level

    def test_half_of_it(self):
        half = Work((Foes(10, 9),), 4, 1).part(.5)
        self.assertEqual(half, Work((Foes(5, 9),), 2, .5))
        self.assertEqual(half.minutes, kills.QUEST + 5 * kills.KILL + 2 * kills.THING + .5)


class Together(unittest.TestCase):
    WOLVES, OLD = frozenset({1}), frozenset({2})

    def test_a_creature_counts_for_every_quest_that_asks_for_it(self):
        ten, bears = Work((Foes(10, 9, who=self.WOLVES),)), Work((Foes(5, 9, who=frozenset({3})),))
        teeth = Work((Foes(20, 9, who=self.WOLVES | self.OLD),))
        for order in ((teeth, ten, bears), (ten, teeth, bears)):
            left = {id(work): need.kills for work, need in zip(order, kills.share(order))}
            self.assertEqual([left[id(work)] for work in (ten, teeth, bears)], [10, 10, 5])

    def test_nothing_in_common(self):
        works = [Work((Foes(10, 9, who=self.WOLVES),)), Work((Foes(5, 9, who=self.OLD),)), Work()]
        self.assertIs(kills.share(works), works)

    def test_the_second_quest_takes_less_time_and_gives_less(self):
        ask = Work((Foes(10, 9, who=self.WOLVES),))
        quests = [dict(asks=work, work=9, minutes=11, kills=work.xp(10)) for work in (ask, Work((Foes(15, 9, who=self.WOLVES),)))]
        effort.share(quests, 10)
        self.assertEqual([quest["needs"].kills for quest in quests], [0, 15])
        self.assertEqual((quests[0]["kills"], quests[1]["kills"]), (0, round(15 * kills.kill_xp(10, 9))))
        self.assertAlmostEqual(quests[0]["minutes"], 2 + 9 * kills.QUEST / ask.minutes)       # the way to another zone stays
        self.assertEqual(quests[1]["minutes"], 11)


class Walks(unittest.TestCase):
    HERE, NEAR, OFF, AWAY = (1, 10, 10, "Ada"), (1, 20, 10, "Bram"), (1, 90, 10, "Cora"), (2, 10, 10, "Dan")

    def walk(self, start, do, end, **more):
        return handins.walk({"start": start, "do": do, "end": end}, lambda a, b: abs(a[1] - b["x"]) / 10, **more)

    def test_half_of_the_ways_between_its_places(self):
        self.assertEqual(self.walk(self.HERE, self.NEAR, self.HERE), 1)
        self.assertEqual(self.walk(self.HERE, None, self.NEAR), .5)                 # a letter
        self.assertEqual(self.walk(self.HERE, self.NEAR, self.HERE, logged=True), .5)       # they have it already
        self.assertEqual(self.walk(self.HERE, None, self.NEAR, logged=True), 0)
        self.assertEqual(self.walk(None, None, None), 0)

    def test_a_far_hand_in_is_a_way_of_its_own(self):
        for end in self.OFF, self.AWAY:
            self.assertEqual(self.walk(self.HERE, self.NEAR, end), .5)
            self.assertEqual(self.walk(self.HERE, self.NEAR, end, far=handins.FAR), .5 + handins.FAR)


class Wolves(Land):
    """The invented quests above, at the places the test gives them."""

    def __init__(self, places):
        super().__init__(places, {})
        self.db = SimpleNamespace(work=Data().work, elites=lambda *_: [])


class Planned(unittest.TestCase):
    def route(self, *numbers, rested=0, level=10, left=None):
        land = Wolves({number: quest(1, 50, 50, level=10, xp=1000) for number in numbers})
        known = routes.RouteQuests(land.records, {}, set(), set(), set(numbers), routes.Finished(left=left))
        options = routes.RouteOptions(level, None, {}, routes.Time(rested=rested), None)
        self.addCleanup(setattr, danger, "foes", danger.foes)
        danger.foes = lambda *_: None
        return routes.QuestRoute(land, options, known, routes.Journey.bind(land.estimate, None)).plan((1, 50, 50), {})["stops"]

    def test_kills_count_beside_the_quests(self):
        stop, = self.route(1)
        xp = round(10 * kills.kill_xp(10, 9.5))
        self.assertEqual((stop["xp"], stop["kills"], stop["rested"]), (1000, xp, 0))
        self.assertAlmostEqual(stop["minutes"], routes.OVERHEAD + kills.QUEST + 10 * kills.KILL)

    def test_the_ones_that_two_quests_want_are_killed_once(self):
        stop, = self.route(1, 6)
        self.assertAlmostEqual(sum(entry["needs"].kills for entry in stop["quests"]), 9 / kills.LOOT)

    def test_what_is_done_already(self):
        """Seven of ten wolves are dead."""
        stop, = self.route(1, left={1: .3})
        self.assertEqual(stop["kills"], round(3 * kills.kill_xp(10, 9.5)))
        self.assertAlmostEqual(stop["quests"][0]["minutes"], kills.QUEST + 3 * kills.KILL)

    def test_rested(self):
        """Kills give twice as much, until the pool is empty: it goes down by all that a kill gives."""
        xp = round(10 * kills.kill_xp(10, 9.5))
        self.assertEqual([self.route(1, rested=pool)[0]["rested"] for pool in (10000, 2 * xp, 500, 0)], [xp, xp, 250, 0])

    def test_too_easy_to_give_any(self):
        stop, = self.route(1, level=20)
        self.assertEqual((stop["kills"], stop["xp"]), (0, 1000))
        self.assertIn("10 kills too low to give XP", killwords.fights(stop["quests"][0]))


class Words(unittest.TestCase):
    def test_no_more_figures_than_an_estimate_has(self):
        self.assertEqual([killwords.figures(xp) for xp in (0, 7, 456, 1888, 28327, 103456)], ["0", "7", "456", "1,890", "28,300", "103,000"])

    def test_a_stop(self):
        for hub, said in (({"xp": 1250}, "1,250 XP"), ({"xp": 1250, "kills": 1888}, "1,250 XP and about 1,890 XP from kills"),
                          ({"xp": 0}, "0 XP"), ({"xp": 0, "kills": 456}, "about 456 XP from kills"), ({"xp": 0, "later": 900}, "900 XP when handed in"),
                          ({"xp": 100, "later": 900, "kills": 456}, "100 XP here, 900 XP when handed in and about 456 XP from kills")):
            self.assertEqual(killwords.worth(hub), said)
        self.assertEqual(killwords.in_all({"xp": 100, "later": 900, "kills": 456}), "about 1,460 XP")
        self.assertEqual(killwords.in_all({"xp": 1250, "later": 0, "kills": 0}), "1,250 XP")

    def test_a_quest(self):
        ten, some = Work((Foes(10, 9),)), Work((Foes(4, 9),))
        for quest_, said in ((dict(asks=ten, needs=ten, kills=1888), "about 1,890 more from 10 kills"),
                             (dict(asks=ten, needs=some, kills=400), "about 400 more from 4 more kills"),
                             (dict(asks=ten, needs=Work((Foes(0, 9),)), kills=0), "its kills count for another quest here too"),
                             (dict(asks=Work(things=3), needs=Work(things=3), kills=0), ""), ({}, "")):
            self.assertEqual(killwords.fights(quest_), said)

    def test_the_whole_route(self):
        stops = [dict(minutes=50, travel=10, xp=2000, kills=1500, rested=500), dict(minutes=60, travel=0, xp=1000, kills=1000, rested=0)]
        said = killwords.route(stops, {"level": 10, "xp": 0})
        self.assertIn("6,000 XP", said)
        self.assertIn("or 3,000 XP an hour: 3,000 from the quests, 2,500 from the kills and 500 more for being rested.", said)
        self.assertNotIn(":", killwords.route([dict(minutes=5, travel=0, xp=900, kills=0, rested=0)], {"level": 10}))

    def test_on_the_page_of_a_stop(self):
        ten = Work((Foes(10, 9),))
        entry = dict(id=1, name="Wolves", label="Wolves", level=10, xp=1000, status="log", ready=False, upgrade=0, hard=False, elites=[], mobs=None,
                     asks=ten, needs=ten, kills=930, to="Ada", **{"from": "Ada"})
        parts = []
        progress = SimpleNamespace(uncertain=False, quest=lambda _quest: SimpleNamespace(hand_in=None, state=0, summary=lambda: ""))
        routeui.quests(parts, {"quests": [entry], "unlocks": []}, progress)
        self.assertIn("1,000 XP, about 930 more from 10 kills", "".join(part[0] for part in parts))


class Amounts(unittest.TestCase):
    def test_one_of_each(self):
        for names in (["Moon Stone (North)", "Moon Stone (Old Mill)"], ["Torn Page IV", "Torn Page V"]):
            self.assertEqual(headway.amounts(names, "Bring 2 of them to Ada."), [1, 1])

    def test_plurals(self):
        self.assertEqual(headway.amounts(["Bent Knife", "Stone Axe", "Wolf Calf"], "Bring 6 Bent Knives, 4 Stone Axes and 3 Wolf Calves."), [6, 4, 3])

    def test_a_number_for_something_else(self):
        """The number belongs to the raiders, and only a word of theirs is in the name of the banner."""
        self.assertEqual(headway.amounts(["Raider Banner", "Raider Mask"], "Kill 12 Raiders. Bring the Raider Banner and 5 Raider Masks."), [1, 5])

    def test_how_much_is_left(self):
        wolf, fangs = headway.Goal("monster", "Wolf", 7, 10), headway.Need(5, "Fang", 4, 1)
        self.assertAlmostEqual(headway.Headway(0, goals=(wolf,)).left, .3)
        self.assertAlmostEqual(headway.Headway(0, items=(fangs,), goals=(wolf,)).left, 1 - (.7 + .25) / 2)
        self.assertEqual(headway.Headway(0).left, 1)


class Shipped(unittest.TestCase):
    """data/elites/work.json, for whoever has no Questie."""
    TIGERS, PANTHERS, RAPTORS = range(185, 189), range(190, 194), range(194, 198)

    @classmethod
    def setUpClass(cls):
        cls.db = BundledDB()

    def test_the_mastery_chains_of_stranglethorn(self):
        for chain in self.TIGERS, self.PANTHERS, self.RAPTORS:
            self.assertEqual([self.db.work(number, "A").kills for number in chain], [10, 10, 10, 1])
        first = self.db.work(185, "A")
        self.assertEqual((first.foes[0].who, first.xp(31)), (frozenset({681}), 1893))         # its reward is 1,250 XP
        self.assertEqual([self.db.work(number, "A").foes[0].elite for number in (188, 193, 197)], [False, True, True])

    def test_boars_that_leave_people_alone(self):
        self.assertEqual((self.db.work(183, "A").kills, self.db.work(788, "H").kills), (12, 10))

    def test_every_quest_says_something(self):
        asked = self.db.asked
        self.assertGreater(len(asked), 5000)
        self.assertGreater(sum(self.db.work(int(number), "A").kills > 0 for number in asked), 1500)
        self.assertTrue(all(.5 < self.db.work(int(number), "A").minutes < 200 for number in asked))
        self.assertIsNone(self.db.work(99999999, "A"))


class Zones(unittest.TestCase):
    def tab(self, pace):
        """Three quests of Elwynn: two want wolves, and nobody knows anything of the third."""
        places = {"start": (1, 50, 50, "Ada"), "do": None, "end": None}
        source = SimpleNamespace(db=Data(), quest_places=lambda _quest: places, travel_minutes=lambda _a, _b: 0)
        app = SimpleNamespace(by_name={"Ada": {"race": "Human", "level": 10, "xp": 0}}, reference=SimpleNamespace(zones=source),
                              snapshot=SimpleNamespace(register_cache=lambda _cache: None))
        return QuestWork(SimpleNamespace(app=app, zone_pace=lambda: pace))

    def test_a_whole_zone(self):
        work = self.tab(None)
        minutes, xp = work.together("Ada", {"zone": "Elwynn", "quests": [(1,), (6,), (99,)]})
        wolves = 9 / kills.LOOT
        self.assertAlmostEqual(minutes, (2 * kills.QUEST + wolves * kills.KILL) * 3 / 2)        # the third at the average of the others
        self.assertEqual(xp, round(10 * kills.kill_xp(10, 9.5)) + round((wolves - 10) * kills.kill_xp(10, 9.5)))
        self.assertEqual(work.together("Ada", {"zone": "Elwynn", "quests": [(99,)]}), (None, 0))

    def test_one_quest_keeps_its_own_time(self):
        found = self.tab({"quests": {1: [Took(600)] * 2}, "zones": {}, "count": 2, "secs": 1200}).of("Ada", 1, "Elwynn")
        self.assertEqual((found["how"], found["minutes"]), ("timed", (2 * 10 + 2 * (kills.QUEST + 10 * kills.KILL)) / 4))

    def test_a_quests_page_says_what_its_time_rests_on(self):
        pace = {"quests": {1: [Took(600)] * 3, 2: [Took(20)]}, "others": {6: effort.Others(300, 4), 7: effort.Others(300, 1)}}
        for quest_id, minutes, how, begun, words in (
                (1, 9.4, "timed", False, "Takes about 9 minutes: your characters did it 3 times.\n"),
                (2, .5, "timed", False, "Takes less than a minute: your characters did it once.\n"),
                (6, 100, "players", True, "From start to end it takes about 1.7 hours: 4 other players timed it.\n"),
                (7, 5, "players", False, "Takes about 5 minutes: another player timed it.\n"),
                (9, 5, "counted", False, "Takes about 5 minutes, counted from what it asks for.\n"),
                (9, 5, "zone", False, "Takes about 5 minutes, your average for a quest in Elwynn.\n"),
                (9, 5, "overall", False, "Takes about 5 minutes, your average for a quest.\n")):
            with self.subTest(words=words):
                self.assertEqual(killwords.takes({"minutes": minutes, "how": how}, pace, quest_id, "Elwynn", begun), words)


if __name__ == "__main__":
    unittest.main()
