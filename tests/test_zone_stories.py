"""Zone stories, the reasons a zone fits, and camp levels, on a small made-up quest book."""
import unittest

from forever_app.equipment import gearplan
from forever_app.quests import questiedb, zonestory
from forever_altstatus.quests import stories


def quest(name, level, **extra):
    return dict(dict(name=name, req=1, level=level, races=0, classes=0, zone=1, pre_all=None, pre_any=None,
                     exclusive=None, next=0, parent=0, breadcrumb_for=0, max_level=0, until=0, start_with=0,
                     special=False, repeatable=False, starter=True, zone_ok=True), **extra)


BOOK = {1: quest("The Lost Map", 10, next=2), 2: quest("The Torn Half", 10, pre_all=[1], next=3),
        3: quest("The Buried Chest", 12, pre_all=[2]), 4: quest("Rats!", 5), 5: quest("More Rats!", 5),
        6: quest("Go to Ada", 10, breadcrumb_for=1)}
GIVERS = {1: (20, 20, "Ada"), 2: (21, 20, "Ada"), 3: (60, 60, "Bram"), 4: (20, 21, "Cleo"), 5: (22, 20, "Ada")}


class Data(questiedb.QuestieDB):
    NPCS = {50: {1: "Rat", 4: 5, 5: 6}, 51: {1: "Rat King", 4: 11, 5: 11, 6: 1}, 52: {1: "Ghost"}}
    WHERE = {50: {1: [[10, 10], [11, 11], [12, 10], [80, 80]], 2: [[50, 50]]}, 51: {1: [[-1, -1], [40, 40]]}, 52: {1: [[5, 5]]}}

    def __init__(self):
        self.starts = {}

    def npc(self, npc_id):
        return self.NPCS.get(npc_id, {})

    def _small(self, key):
        return self.WHERE.get(int(key.split("-")[1]), {})

    def _safe(self, key):
        return {"Quest-1-10": [None, None, [[900, None]]], "Quest-4-10": {1: [[50, "Rats"], [52, None]], 5: [[51, None]]},
                "Quest-5-10": [[[51, None], [50, None]]]}.get(key)

    def item_sources(self, item_id):
        return {"drops": [51]}

    def other_faction(self, quest_id, horde):
        return False


class Reader(gearplan.ZoneXP):
    def __init__(self):
        self.db, self.records, self._quests = Data(), BOOK, BOOK
        self.zones, self.parent, self._followers = {1: "Vale", 2: "Hills"}, {}, None
        self.base_xp = {qid: (q["level"], 1000) for qid, q in BOOK.items()}

    def quest_places(self, qid):
        return {"start": (1, *GIVERS[qid]) if qid in GIVERS else None}


ZONE = {"zone": "Vale", "quests": [(qid, q["name"], q["level"], 100) for qid, q in BOOK.items()]}


def visit(level=10, done=(), active=(), ready=()):
    who = {"class": "Mage", "race": "Human", "level": level}
    return zonestory.ZoneStory(Reader(), ZONE, who, set(done), set(active), ready)


class Stories(unittest.TestCase):
    def test_a_story_starts_at_its_first_chapter(self):
        found = visit().stories
        self.assertEqual([(s.quest, s.chapter, s.total, s.started) for s in found], [(1, 1, 3, False)])
        self.assertIn("A story of 3 chapters begins with Ada", visit().reasons())

    def test_a_story_begun_moves_on(self):
        for active in ((), {2}):
            seen = visit(done={1}, active=active)
            self.assertEqual([(s.quest, s.chapter, s.total, s.started) for s in seen.stories], [(2, 2, 3, True)])
            self.assertEqual(seen.reasons()[0], "You have begun The Lost Map: chapter 2 of 3 is here")

    def test_a_chapter_with_the_one_before_missing_is_not_a_story(self):
        self.assertIsNone(stories.story(2, [(1, 1, ""), (2, 2, "")], set()))
        self.assertIsNone(stories.story(1, [(1, 1, "")], set()))
        self.assertIsNone(stories.story(9, [(1, 1, ""), (2, 2, "")], set()))

    def test_one_of_several_openings_is_enough(self):
        line = [(1, 1, "any"), (4, 1, "any"), (2, 2, "")]
        self.assertTrue(stories.story(2, line, {4}).started)

    def test_a_finished_zone_has_nothing_to_say(self):
        seen = visit(done=BOOK)
        self.assertEqual((seen.now, seen.stories, seen.reasons(), seen.camps()), ([], [], [], []))


class Reasons(unittest.TestCase):
    def test_level_town_and_fading_xp(self):
        found = visit(level=10).reasons()
        self.assertIn("2 quests are worth less XP after your next level", found)
        self.assertIn("3 quests start close together, around Ada", found)
        self.assertIn("2 quests are within 2 levels of you", found)

    def test_a_zone_above_the_character(self):
        self.assertEqual(stories.reasons(3, [(9, 100, 100)], [], (0, ""), None), ["Every quest here is above your level"])
        self.assertEqual(stories.reasons(60, [(20, 0, 0)], [], (0, ""), None), [])


class Camps(unittest.TestCase):
    def test_levels_elites_and_the_busiest_spot(self):
        rows = visit().camps()
        self.assertEqual([(r[1], r[2]) for r in rows], [("Rat", "5–6"), ("Rat King", "11 elite")])
        self.assertEqual((rows[0][4], rows[0][5]), (3, [4, 5]))
        self.assertEqual([round(v, 1) for v in rows[0][3]], [11.0, 10.3])
        self.assertEqual((rows[1][3], rows[1][5]), ((40, 40), [1, 5]))

    def test_finished_objectives_leave_the_list(self):
        rows = visit(active={4, 5}, ready={4, 5}).camps()
        self.assertEqual([(r[1], r[5]) for r in rows], [("Rat King", [1])])

    def test_page_text(self):
        seen = visit()
        shown = []
        parts = zonestory.chapters(seen) + zonestory.monsters(seen, lambda *a: shown.append(a))
        text = "".join(p[0] for p in parts)
        self.assertIn("The Lost Map  ·  chapter 1 of 3", text)
        self.assertIn("11 elite  Rat King", text)
        next(p[2][1] for p in parts if p[0] == "Map")()
        self.assertEqual(shown[0][1], "Rat")


if __name__ == "__main__":
    unittest.main()
