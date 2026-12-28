"""The level guide, the cheapest way to a skill, and who can help with a quest: the rules one by one (invented quests and prices)."""
import unittest

from forever_altstatus.professions import practice
from forever_altstatus.professions.practice import Craft
from forever_altstatus.quests import headway, itinerary
from forever_altstatus.quests.destination import Place
from forever_altstatus.quests.headway import Headway, Need, Stock
from forever_altstatus.quests.levelling import Evaluation, PathChoice, Progress
from forever_altstatus.quests.paths import decode
from forever_app.professions import profplan


def player(level=20, xp=0, maximum=1000, done=(), active=(), ready=()):
    return Progress(level, xp, maximum, frozenset(done), frozenset(active), frozenset(ready))


def quest(level):
    return {"name": "Quest", "req": 1, "level": level, "exclusive": (), "breadcrumb_for": None}


def visits(who, records, *steps, role="damage"):
    choice = PathChoice("test", tuple(map(decode, steps)), "", role, "")
    return Evaluation(choice, who, records, lambda _: True).resolve(True)[1]


class Guide(unittest.TestCase):
    def test_a_quest_gives_nothing_from_a_few_levels_on(self):
        """How far below them it may be: 4 levels, one more for each ten, and a fifth of the level from 40 on."""
        for level, below in ((10, 5), (20, 6), (39, 7), (40, 8), (59, 11)):
            for lower, word in ((below, "pick up"), (below + 1, "out-levelled")):
                with self.subTest(level=level, lower=lower):
                    if level - lower < 1:
                        continue
                    found, = visits(player(level), {1: quest(level - lower)}, f"q|{level}|1")
                    self.assertEqual(found.actions, ((1, word, word == "pick up"),))
        self.assertEqual(visits(player(5), {1: quest(1)}, "q|5|1")[0].actions, ((1, "pick up", True),))

    def test_too_hard_for_now(self):
        for role, most in (("damage", 22), ("tank", 21)):
            found = [visits(player(), {1: quest(level)}, "q|20|1", role=role)[0].actions[0][1] for level in (most, most + 1)]
            self.assertEqual(found, ["pick up", f"quest level {most + 1}"], role)

    def test_what_to_pick_up_on_the_way(self):
        """A step names the quests to take along. Ones that are done or in the log aren't named again."""
        records = {n: quest(20) for n in (1, 7, 8, 9)}
        found, = visits(player(done=[8], active=[9]), records, "q|20|1|p:7,8,9")
        self.assertEqual([(qid, word) for qid, word, _ in found.actions], [(1, "pick up"), (7, "pick up")])

    def test_a_hand_in_brings_levels(self):
        table = [100] * 60
        who = player(20, 90, 100, active=[1, 2], ready=[1])
        after = who.hand_in(1, 215, table)
        self.assertEqual((after.level, after.xp, after.maximum, after.done, after.active, after.ready), (23, 5, 100, {1}, {2}, frozenset()))
        self.assertEqual((who.hand_in(1, 9, table).level, who.hand_in(1, 10, table).level), (20, 21))
        last = player(59, 90, 100, active=[1], ready=[1]).hand_in(1, 500, table)
        self.assertEqual((last.level, last.maximum), (60, 0))
        for other in (player(ready=[1]), player(active=[1]), player(xp=None, active=[1], ready=[1])):
            self.assertIsNone(other.hand_in(1, 9, table))

    def test_a_camp(self):
        """g|level|target.percent: done at that share of the level's experience, skipped three levels above, later three below."""
        for who, state in ((player(20, 499), "Open"), (player(20, 500), "Done"), (player(21), "Done"), (player(22), "Done"), (player(23), "Skippable"),
                           (player(18), "Open"), (player(17), "Later"), (player(20, None), "Check XP"), (player(19, None), "Open")):
            with self.subTest(level=who.level, xp=who.xp):
                found, = visits(who, {}, "g|20|20.50|101|1411|300|300|2|Bear")
                self.assertEqual(found.state, state)


class Target(unittest.TestCase):
    def test_how_far_a_plan_goes_is_no_decision_about_learning_it(self):
        data = {}
        profplan.set_target(data, "Ada", "Alchemy", 225)
        plan = data["plans"]["Ada"]["Alchemy"]
        self.assertEqual(plan, {"status": None, "history": [], "target": 225})
        profplan.set_status(data, "Ada", "Alchemy", "confirmed")
        profplan.set_target(data, "Ada", "Alchemy", 300)
        self.assertEqual((plan["status"], plan["target"]), ("confirmed", 300))


class Skill(unittest.TestCase):
    def test_the_cheapest_of_the_whole_ways(self):
        """Keeping to the soup costs 71 bowls for 19 points. Two bowls and then the dear pie, which never fails, cost less."""
        soup = Craft("Soup", 1, (1, 2, 3, 37), ((1, 1, 10),))
        pie = Craft("Pie", 1, (1, 20, 29, 39), ((2, 1, 30),))
        way = practice.way_up([soup, pie], 1, 20, {})
        self.assertEqual([(s.start, s.end, s.craft.name, s.crafts) for s in way], [(1, 3, "Soup", 3), (3, 20, "Pie", 17)])


class Help(unittest.TestCase):
    def test_the_one_who_has_the_most(self):
        fang = Need("Fang", 5, 8, bags=1, others=(Stock("Bram", "bags", 2, 2), Stock("Cora", "bank", 4, 4), Stock("Dora", "bags", 3, 3)))
        self.assertEqual(Headway(0, (fang,)).summary(), "1 of 8 Fang, Cora has 4 more (+2 others)")
        self.assertEqual(fang.missing, 7)

    def test_the_same_thing_in_other_words(self):
        for a, b, same in (("Crystal Fang", "Crystal Fangs", True), ("Wolf", "Wolves", True), ("Wolf", "Bear", False), ("Page 1", "Page 2", False),
                           ("Page 1", "page 1", True)):
            with self.subTest(a=a, b=b):
                self.assertEqual(headway.same_name(a, b), same)

    def test_of_many_places_the_nearest_are_kept(self):
        many = [Place(f"Spot {n}", 1, n, 0., "Questie", ("item", "x")) for n in range(1, 41)]
        giver = Place("Giver", 1, 99., 0., "Questie", ("npc", 1))
        objectives = itinerary.outstanding("do", {"do": many, "end": [giver]})
        plan = itinerary.plan(objectives, lambda a, b, state: [(60 * abs((a.x if a else 0) - b.x), state, None)], None, None, itinerary.Wishes())
        self.assertLessEqual(plan.trip.stops[0].place.x, 15)


if __name__ == "__main__":
    unittest.main()
