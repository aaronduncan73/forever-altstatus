"""The to-do list for everyone or for one character, with everybody's full rested XP on one line."""
import datetime as dt
import unittest
from unittest.mock import patch

from forever_altstatus import todo
from forever_altstatus.todo import BAGS, MAIL, RANK, RESTED, Task
from tests import realistic

TASKS = [Task(MAIL, "Cora", "Collect 1 mail item"), Task(BAGS, "Ada", "Make room"), Task(RANK, "Bram", "Learn Journeyman Cooking", about="Cooking"),
         Task(RESTED, "Ada", "Play them: rested XP is full"), Task(RESTED, "Bram", "Play them: rested XP is full")]
ORDER = "Bram", "Dora", "Ada", "Cora"


class Lines(unittest.TestCase):
    def test_full_rested_xp_is_one_line(self):
        *others, rested = todo.lines(TASKS, ORDER)
        self.assertEqual(others, TASKS[:3])
        self.assertEqual((rested.kind, rested.who, rested.what, rested.where, rested.people),
                         (RESTED, "2 characters", "Play any of them: rested XP is full", "Bram, Ada", ("Bram", "Ada")))

    def test_one_who_is_rested_has_a_line_of_their_own(self):
        self.assertEqual(todo.lines(TASKS[:4], ORDER), TASKS[:4])
        self.assertEqual(todo.lines([], ORDER), [])

    def test_one_character_and_mail_that_somebody_else_would_lose(self):
        self.assertEqual(todo.lines(TASKS, ORDER, "Bram"), [TASKS[0], TASKS[2], TASKS[4]])
        self.assertEqual(todo.lines(TASKS, ORDER, "Dora"), [TASKS[0]])


class InTheWindow(unittest.TestCase):
    def setUp(self):
        opened = realistic.window(self)
        self.ui = opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)
        self.app, self.box = self.ui.app, self.ui.characters.todo
        self.enterContext(patch.object(self.app.saving, "persist_settings"))
        for who in ("Ada", "Bram", "Cora"):
            self.app.by_name[who]["rest_full_seconds"] = 0
        self.app.mail.clear()
        self.app.mail["Cora"] = [{"id": 2589, "name": "Linen Cloth", "count": 1, "left": 1.0, "money": 0, "returned": False, "sender": "Ada"}]
        self.ui.characters.fill_characters()

    def listed(self):
        tree = self.box.table.tree
        return [tree.item(iid, "values")[:2] for iid in tree.get_children()]

    def test_everyone_or_only_the_picked_one(self):
        self.assertEqual({who for who, _what in self.listed()}, {"Ada", "Bram", "Cora", "Dora", "3 characters"})
        self.assertEqual(self.box.title.cget("text"), "To do  ·  6")
        self.app.who.choose_character("Ada")
        self.box.just_one.invoke()
        mail, cooking, rested = self.listed()
        self.assertEqual((mail[0], cooking[0], rested), ("Cora", "Ada", ("Ada", "Play them: rested XP is full")))
        self.assertEqual((self.box.just_one.cget("text"), self.box.title.cget("text")), ("Only Ada", "To do  ·  3"))
        self.app.who.step(1)                                    # Cora
        self.assertEqual([who for who, _what in self.listed()], ["Cora"] * 3)
        self.assertEqual(self.box.just_one.cget("text"), "Only Cora")
        self.box.everyone.invoke()
        self.assertEqual(len(self.listed()), 6)

    def test_nothing_to_do_and_the_table_above_keeps_its_height(self):
        self.app.mail["Cora"] = []
        self.box.hide(next(t for t in self.box.tasks if t.who == "Dora"), False)
        self.box.just_one.invoke()
        rows = self.box.rows()
        self.app.who.choose_character("Dora")
        self.assertEqual(self.listed(), [("Dora", "Nothing needs doing")])
        self.assertEqual((self.box.rows(), rows), (2, 2))
        with patch.object(self.app.panel, "follow_alert") as opened:
            iid, = self.box.table.tree.get_children()
            self.box.open(iid)
            self.assertEqual(self.box.menu(iid), [])
        opened.assert_not_called()

    def test_somebody_left_out_before_the_list_is_filled_again(self):
        """Behind another tab it is filled once it is opened, and a route can arrive before that."""
        together = "Play any of them: rested XP is full"
        self.app.who.shown["Bram"].set(False)
        self.box.replace("Ada", todo.NEXT, [])
        self.ui.characters.fit_rows()
        self.assertIn(("3 characters", together), self.listed())
        self.ui.characters.fill_characters()
        self.assertIn(("2 characters", together), self.listed())

    def test_the_name_to_log_in_on_shows_their_list(self):
        self.app.who.choose_character("Ada")
        who = self.box.advice.get("1.0", "end").split("Log in on ")[1].split()[0]
        self.assertEqual(who, "Cora")                           # with mail about to run out
        self.box.theirs(who)
        self.assertEqual((self.app.who.picked(), self.box.only.get(), {w for w, _ in self.listed()}), ("Cora", True, {"Cora"}))

    def test_a_narrow_line_says_less_and_never_stops_halfway(self):
        reasons = [Task(MAIL, "Cora", "Collect 1 mail item"), Task(BAGS, "Cora", "Make room")]
        with patch.object(todo, "suggestion", return_value=("Cora", reasons)):
            for width, said in ((900, "Log in on Cora next:  collect 1 mail item,  then make room"), (260, "Log in on Cora next:  collect 1 mail item"), (50, "")):
                with self.subTest(width), patch.object(self.box.advice, "winfo_width", return_value=width):
                    self.box.advise()
                    self.assertEqual(self.box.advice.get("1.0", "end").strip(), said)

    def test_the_line_for_all_opens_and_hides_for_all(self):
        iid = next(iid for iid, task in self.box.lines.items() if task.people)
        self.box.open(iid)
        page = self.ui.details.drawer_text.get("1.0", "end")
        for who in ("Ada", "Bram", "Cora"):
            self.assertIn(who, page)
        self.assertNotIn("Dora", page)
        labels = [entry[0] for entry in self.box.menu(iid) if entry]
        self.assertEqual(labels, ["Open", "Hide full rested XP for all 3 for a week", "Never show full rested XP for all 3"])
        self.box.hide(self.box.lines[iid], True)
        self.assertEqual([t for t in self.box.tasks if t.kind == RESTED], [])
        self.assertEqual({h["until"] for h in self.box.hidden}, {(dt.date.today() + todo.WEEK).isoformat()})
        self.assertEqual(len(self.box.hidden), 3)


if __name__ == "__main__":
    unittest.main()
