"""What a quest still asks for, and what the counts say is finished."""
from types import SimpleNamespace
import unittest

from forever_app.panel import questchecklist
from forever_altstatus.quests import checklist
from forever_altstatus.quests.headway import Goal, Headway, Need, Stock

TARGETS = [("kill", 9, "Grey Wolf"), ("object", 8, "Old Lever"), ("item", 5, "Crystal Fang")]
FANGS = Need("Crystal Fang", 5, 8, bags=2, bank=1, others=(Stock("Bram", "bags", 4, 4),))


class Rows(unittest.TestCase):
    def test_only_what_the_game_names_is_finished(self):
        goals = (Goal("monster", "Grey Wolf slain", 6, 6), Goal("object", "Lever pulled", 1, 1))
        found = Headway(0, (FANGS,), goals)
        self.assertEqual(checklist.finished(found, TARGETS), {("kill", 9)})
        self.assertEqual([r.count for r in checklist.rows(found, TARGETS)], ["3 of 8", "6 of 6", "1 of 1"])

    def test_no_count_is_not_a_finish(self):
        rows = checklist.rows(Headway(0, (FANGS,)), TARGETS)
        self.assertEqual([(r.name, r.count, r.met) for r in rows[1:]],
                         [("Kill Grey Wolf", "", False), ("Use Old Lever", "", False)])

    def test_the_quests_own_words(self):
        text = ["Bring:", "A Red Fish from the Long Lake.", "Blue Fish."]
        self.assertEqual([checklist.hint(n, text) for n in ("Red Fish", "Blue Fish")], ["from the Long Lake", ""])


class Words(unittest.TestCase):
    def read(self, found, text=()):
        db = SimpleNamespace(item_sources=lambda i: {"drops": [1, 2, 3]}, npc=lambda n: {1: f"Wolf {n}"})
        progress = SimpleNamespace(db=db, quest=lambda qid, record: found)
        return questchecklist.read(progress, 1, dict(targets=TARGETS, text=text, ends=[("npc", 1, "Ada", "")]))

    def test_where_the_rest_comes_from(self):
        lines = self.read(Headway(0, (FANGS,))).lines()
        self.assertEqual(lines[0].detail, "dropped by Wolf 1, Wolf 2 and others · 1 in the bank · Bram has 4")
        self.assertEqual(lines[-1].text, "Hand in to Ada")

    def test_nothing_to_list_once_the_game_says_it_is_done(self):
        self.assertIsNone(self.read(Headway(1, (FANGS,))))


if __name__ == "__main__":
    unittest.main()
