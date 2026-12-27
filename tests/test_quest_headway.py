"""Quest progress: the game's word first, then items held in bags, bank, mail and on other characters."""
import unittest
from types import SimpleNamespace

from forever_altstatus.quests import headway, routes
from forever_altstatus.quests.headway import Goal
from forever_altstatus.saved import companion
from forever_app.saved.questheadway import Progress
from forever_app.quests.questiedb import QuestieDB
from forever_app.equipment.gearstate import GearState
from tests.reference_fixture import known

PAGES = {1: 11, 2: 12, 3: 13, 4: 14}


def chapter(n):
    return f"Green Hills - Chapter {'I' * n if n < 4 else 'IV'}"


RECORDS = {
    338: dict(id=338, name="The Green Hills", text=["Once all four chapters are complete, return them."],
              targets=[("item", n, chapter(n)) for n in PAGES]),
    339: dict(id=339, name="Chapter I", text=["Bring pages 1 and 4 of The Green Hills to Barnil."],
              targets=[("item", 21, "Green Hills - Page 1"), ("item", 24, "Green Hills - Page 4")]),
    50: dict(id=50, name="Fangs", text=["Bring 8 Crystal Fangs to Ada."], targets=[("item", 5, "Crystal Fang")]),
    51: dict(id=51, name="Debris", text=["Bring Dust Devil Debris to Ada."], targets=[("item", 6, "Dust Devil Debris")]),
    52: dict(id=52, name="Both", text=["Kill the wolf and bring 2 Crystal Fangs."],
             targets=[("kill", 9, "Wolf"), ("item", 5, "Crystal Fang")]),
    53: dict(id=53, name="Bare", text=[], targets=[]),
    54: dict(id=54, name="Letter", text=["Take the letter to Bram."], targets=[]),
    55: dict(id=55, name="Lost Miner", text=["Bring 2 Crystal Fangs and the miner to Ada."],
             targets=[("item", 5, "Crystal Fang")]),
}


class Data:
    def quest_details(self, qid, zones=None):
        return RECORDS.get(qid)

    def item(self, item):
        return {"class": 12, "quest_rewards": [339]} if item == 1 else {"class": 12, "quest_rewards": []}

    def delivery(self, qid):
        return qid == 54

    def scripted(self, qid):
        return qid == 55


def row(item, who, where, count=1, bound=0, name="x"):
    return dict(id=item, item=name, character=who, where=where, count=count, bound=bound)


def progress(states=(), items=(), goals=None, partial=False, log=()):
    races = {"Ada": "Human", "Bram": "Dwarf", "Grok": "Orc"}
    app = SimpleNamespace(
        quest_progress={"Ada": dict(states)}, quest_logs={"Ada": set(log)}, items=list(items),
        gear_tab=SimpleNamespace(planner=GearState()), reference=known(SimpleNamespace(db=Data(), zones={})),
        by_name={who: {"race": race} for who, race in races.items()},
        loaded={"quest_partial": {"Ada": 1} if partial else {}, "quest_goals": {"Ada": goals or {}}})
    return Progress(app, "Ada")


class Amounts(unittest.TestCase):
    def test_read_from_the_quest_text(self):
        self.assertEqual(headway.amounts(["Crystal Fang", "Lion Hide"], "Bring 8 Crystal Fangs and five Lion Hides."), [8, 5])
        self.assertEqual(headway.amounts(["Wooden Figurine"], "Retrieve the Wooden Figurine."), [1])

    def test_numbered_pages_are_one_each(self):
        names = ["Green Hills - Page 1", "Green Hills - Page 8"]
        self.assertEqual(headway.amounts(names, "Bring pages 1 and 8 of The Green Hills to Barnil."), [1, 1])

    def test_a_line_that_starts_with_the_item_means_one(self):
        text = "Catch these fish:\nRed Fish from the Long Lake.\nBlue Fish: 12 will do.\nOld Boots from anywhere."
        self.assertEqual(headway.amounts(["Red Fish", "Old Boots", "Long Lake"], text), [1, None, 1])
        self.assertEqual(headway.amounts(["Blue Fish"], "Blue Fish: 12 will do."), [None])

    def test_unknown_stays_unknown(self):
        self.assertEqual(headway.amounts(["Dust Devil Debris"], "Bring Dust Devil Debris."), [None])
        self.assertEqual(headway.amounts(["Lion Hide"], ""), [None])
        self.assertEqual(headway.amounts(["Red Shard"], "You have 5 hours to finish."), [None])

    def test_log_lines(self):
        for text in ("Crystal Fang: 3/8", "3/8 Crystal Fang"):
            self.assertEqual(headway.goal("item", text), Goal("item", "Crystal Fang", 3, 8))
        self.assertIsNone(headway.goal("event", "Speak to Ada"))


class Items(unittest.TestCase):
    def test_green_hills_counts_chapters_and_pages(self):
        found = progress({338: 0}, [row(1, "Bram", "bank", bound=1), row(2, "Ada", "bags"), row(3, "Ada", "bank"),
                                    row(21, "Ada", "bags"), row(24, "Bram", "bank")]).quest(338)
        self.assertEqual(found.summary(), "2 of 4 items, 1 of 2 parts for the rest, Bram has 1 more")
        self.assertTrue(found.short)
        qid, name, pages = found.items[0].made_by
        self.assertEqual((qid, name, [p.held for p in pages]), (339, "Chapter I", [1, 0]))
        self.assertEqual([(s.who, s.where, s.sendable) for s in pages[1].others], [("Bram", "bank", 1)])

    def test_an_alt_who_can_send_it(self):
        found = progress({50: 0}, [row(5, "Ada", "bags", 3), row(5, "Ada", "bank", 2), row(5, "Bram", "bags", 4, 1),
                                   row(5, "Grok", "bags", 9)]).quest(50)
        self.assertEqual(found.summary(), "5 of 8 Crystal Fang, Bram has 3 more")

    def test_everything_held(self):
        held = [row(5, "Ada", "bags", 6), row(5, "Ada", "bank", 5)]
        found = progress({50: 0}, held).quest(50)
        self.assertTrue(found.collected)
        self.assertEqual(found.summary(), "you have everything, 2 in the bank")
        for states in ({50: 0}, {}):
            found = progress(states, [row(5, "Ada", "bags", 8)]).quest(50)
            self.assertTrue(found.hand_in and not found.ready and not found.short)
            self.assertEqual(found.summary(), "looks ready, you have everything")
        self.assertFalse(progress({50: -1}, [row(5, "Ada", "bags", 8)]).quest(50).hand_in)

    def test_items_never_finish_a_quest_that_asks_for_more(self):
        self.assertFalse(progress({}, [row(5, "Ada", "bags", 2)]).quest(52).collected)
        goals = {52: (Goal("monster", "Wolf", 1, 1), Goal("item", "Crystal Fang", 0, 2))}
        self.assertTrue(progress({52: 0}, [row(5, "Ada", "bank", 2)], goals).quest(52).collected)
        # An escort is work that no objective names.
        self.assertFalse(progress({55: 0}, [row(5, "Ada", "bags", 2)]).quest(55).hand_in)

    def test_a_delivery_has_nothing_left_to_do(self):
        for states in ({54: 0}, {}):
            found = progress(states).quest(54)
            self.assertTrue(found.ready)
            self.assertEqual(found.summary(), "nothing left to do")
        self.assertEqual(progress({54: -1}).quest(54).summary(), "failed")
        # The game counts something for it after all.
        self.assertFalse(progress({54: 0}, goals={54: (Goal("event", "Letter read", 0, 1),)}).quest(54).ready)

    def test_every_finished_quest_in_the_log(self):
        states = {50: 0, 52: 1, 54: 0}
        self.assertEqual(progress(states, log=states).ready(), {52, 54})
        self.assertEqual(progress(states, log=states, partial=True).ready(), {52, 54})
        self.assertEqual(progress(states, log=states, partial=True).ready(sure=True), {54})
        self.assertEqual(progress({54: -1}, log={54}).ready(), set())

    def test_unknown_amounts_and_progress(self):
        self.assertEqual(progress({51: 0}, [row(6, "Ada", "bags", 3)]).quest(51).summary(), "3 Dust Devil Debris so far")
        self.assertEqual(progress().quest(53).summary(), "progress not known")
        self.assertEqual(progress({53: 0}).quest(53).summary(), "not finished yet")
        self.assertFalse(progress().quest(53).short)

    def test_the_game_supplies_items_the_quest_data_leaves_out(self):
        goals = {53: (Goal("item", "Odd Rock", 1, 4),)}
        found = progress({53: 0}, [row(7, "Ada", "bank", 2, name="Odd Rock")], goals).quest(53)
        self.assertEqual(found.summary(), "3 of 4 Odd Rock")

    def test_companion_counts(self):
        saved = {"Ada": {"objectives": {50: [dict(kind="item", text="Crystal Fang: 3/8", have=3, need=8)],
                                                  51: [dict(kind="event", text="Talk")]}}}
        self.assertEqual(headway.saved_goals(saved), {"Ada": {50: (Goal("item", "Crystal Fang", 3, 8),)}})

    def test_counts_outlast_the_answer_an_older_companion_lost_at_logout(self):
        def fangs(have):
            return [dict(kind="item", text=f"Crystal Fang: {have}/8", have=have, need=8)]
        saved = {"chars": {"Ada": {"quests": {50: 0, 51: 0, 52: -1, 53: 1}, "objectives": {50: fangs(8), 51: fangs(7), 52: fangs(8)}}}}
        self.assertEqual(companion.quest_progress(saved), {"Ada": {50: 1, 51: 0, 52: -1, 53: 1}})


class Rows(QuestieDB):
    """A few of Questie's rows: 1 is a letter to an NPC outdoors, each of the others has one thing more."""
    SPOTS = {30: {12: [[41.2, 65.5]]}, 31: {1581: [[-1, -1]]}}

    def __init__(self):
        self._quests = {}
        letter, bram = ["Take the letter to Bram in the Long Vale."], [[30]]
        self.rows = {1: {8: letter, 3: bram, 10: [[], [], []]}, 2: {8: letter, 3: bram, 9: ["Escort Bram", {}]},
                     3: {8: letter, 3: bram, 24: 3}, 4: {8: letter, 3: bram, 10: {3: [[5, None, 0]]}},
                     5: {8: letter, 3: bram, 21: [12]}, 6: {8: ["Kill two wolves for Bram."], 3: bram},
                     7: {8: ["Bring the letter and 15 gold coins to Bram."], 3: bram}, 8: {8: letter, 3: [[31]]},
                     9: {3: bram}, 10: {8: letter}}

    def _safe(self, key):
        _quest, number, field = key.split("-")
        row = self.rows.get(int(number))
        if field == "S":
            return row and {1: "Letter", 24: row.get(24)}
        return row and row.get(int(field))

    def _small(self, key):
        return self.SPOTS.get(int(key.split("-")[1]), {})


class Deliveries(unittest.TestCase):
    def test_only_a_quest_that_asks_for_nothing_else(self):
        db = Rows()
        self.assertEqual([qid for qid in range(12) if db.delivery(qid)], [1])
        self.assertEqual([qid for qid in range(12) if db.scripted(qid)], [2, 3])


class Route(unittest.TestCase):
    def test_no_hand_in_stop_while_items_are_missing(self):
        places = {"start": None, "do": None, "end": (1, 40, 40, "Barnil")}
        source = SimpleNamespace(quest_places=lambda q: places, top_zone=lambda z: z, instances=(),
                                 xp_at=lambda q, level: 100, zone_name=str)
        records = {q: dict(name=str(q), level=10, zone=1) for q in (50, 338)}
        done = progress({50: 0, 338: 0}, [row(5, "Ada", "bank", 8)]).finished((50, 338))
        self.assertEqual((set(done), set(done.short)), ({50}, {338}))
        options = routes.RouteOptions(20, None, {}, routes.Time(), None)
        route = routes.QuestRoute(source, options, routes.RouteQuests(records, {}, set(), set(), {50, 338}, done), None)
        self.assertIsNone(route.entry(338, records[338]))
        self.assertEqual(route.waiting, [(338, "338")])
        self.assertTrue(route.entry(50, records[50])["ready"])


if __name__ == "__main__":
    unittest.main()
