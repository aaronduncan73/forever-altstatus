"""One to-do list for every character."""
import datetime as dt
import unittest
from unittest.mock import patch

from forever_altstatus import todo
from forever_altstatus.todo import BAGS, GOAL, HAND_IN, MAIL, RANK, RESTED, SEND, SPELLS, Task
from tests import realistic

DAY = dt.date(2026, 12, 24)


class Order(unittest.TestCase):
    def test_what_can_be_lost_comes_first(self):
        tasks = [Task(RESTED, "Ada", ""), Task(SPELLS, "Ada", "", pressing=-3), Task(SPELLS, "Bram", "", pressing=-8),
                 Task(MAIL, "Cora", "", pressing=2.5), Task(MAIL, "Dora", "", pressing=.5), Task(BAGS, "Bram", ""),
                 Task(RANK, "Ada", "", about="Mining"), Task(GOAL, "Ada", "", about="7")]
        self.assertEqual([(t.kind, t.who) for t in todo.in_order(tasks)], [
            (MAIL, "Dora"), (MAIL, "Cora"), (BAGS, "Bram"), (RANK, "Ada"), (GOAL, "Ada"), (SPELLS, "Bram"),
            (SPELLS, "Ada"), (RESTED, "Ada")])

    def test_who_to_log_in_on(self):
        self.assertIsNone(todo.suggestion([]))
        mail, full = Task(MAIL, "Cora", "mail", pressing=2), Task(BAGS, "Bram", "bags")
        spells = Task(SPELLS, "Bram", "spells", pressing=-9)
        self.assertEqual(todo.suggestion([spells, full, mail]), ("Cora", [mail]))
        self.assertEqual(todo.suggestion([spells, full, Task(RESTED, "Ada", "")]), ("Bram", [full, spells]))
        both = [Task(RANK, "Ada", "", about=p) for p in ("Mining", "Cooking", "Fishing")]
        self.assertEqual(len(todo.suggestion(both)[1]), 2)

    def test_what_goes_to_others_counts_once(self):
        """A bank character with something for everybody came before one with quests to hand in."""
        sends = [Task(SEND, "Bank", "send", about=str(n)) for n in range(5)]
        quests = [Task(HAND_IN, "Ada", "hand in"), Task(SPELLS, "Bank", "spells")]
        self.assertEqual(todo.suggestion([*sends, *quests, Task(SPELLS, "Ada", "spells")])[0], "Ada")
        self.assertEqual(todo.suggestion(sends), ("Bank", sends[:2]))


class Hidden(unittest.TestCase):
    def test_a_week_ends_and_for_good_does_not(self):
        hidden = todo.put_away(todo.put_away([], "a", SPELLS), "b", "rank:Mining", DAY)
        self.assertEqual(len(todo.still_hidden(hidden, DAY + dt.timedelta(6))), 2)
        self.assertEqual([h["char"] for h in todo.still_hidden(hidden, DAY + todo.WEEK)], ["a"])
        self.assertEqual(todo.brought_back(hidden, "a", SPELLS), hidden[1:])
        again = todo.put_away(hidden, "a", SPELLS, DAY)
        self.assertEqual(sum(h["char"] == "a" for h in again), 1)

    def test_mail_comes_back_tomorrow(self):
        """It is announced three days before it runs out, so a week would be too long."""
        hidden = todo.put_away([], "a", MAIL, DAY)
        self.assertTrue(todo.still_hidden(hidden, DAY))
        self.assertFalse(todo.still_hidden(hidden, DAY + dt.timedelta(1)))
        before = [{"char": "a", "task": MAIL, "until": (DAY + todo.WEEK).isoformat()}]     # hidden by an earlier version
        self.assertFalse(todo.still_hidden(before, DAY))

    def test_a_damaged_list_is_dropped(self):
        for saved in (None, "x", [1, {}, {"char": "a", "task": None, "until": "always"}]):
            self.assertEqual(todo.still_hidden(saved, DAY), [])


class Room(unittest.TestCase):
    def test_rows_are_shared(self):
        self.assertEqual(todo.share_rows(30, 11, 10), 11)
        self.assertEqual(todo.share_rows(20, 11, 24), 11)
        self.assertEqual(todo.share_rows(12, 11, 24), 7)
        self.assertEqual(todo.share_rows(20, 40, 3), 17)
        self.assertEqual(todo.share_rows(7, 11, 24), 4)

    def test_hardly_any_room_still_leaves_two_things_to_do(self):
        self.assertEqual(todo.share_rows(6, 11, 24), 4)
        self.assertEqual(todo.share_rows(4, 11, 24), 2)
        self.assertEqual(todo.share_rows(3, 11, 24), 2)
        self.assertEqual(todo.share_rows(4, 1, 24), 1)

    def test_reminders(self):
        now = dt.datetime(2026, 12, 24, 9)
        kept = todo.remind(todo.remind(None, "a", " buy \n bags ", now), "b", "buy bags", now)
        self.assertEqual([(r["char"], r["text"], r["added"]) for r in kept], [("a", "buy bags", "2026-12-24"), ("b", "buy bags", "2026-12-24")])
        self.assertEqual(todo.remind(kept, "a", "buy bags", now), [kept[1], kept[0]])
        self.assertEqual(todo.forget(kept, "a", "buy bags"), kept[1:])
        self.assertEqual(todo.remind(kept, "a", "  ", now), kept)
        self.assertEqual(todo.reminders([1, {"char": "a"}, {"char": "a", "text": " "}]), [])


class InTheWindow(unittest.TestCase):
    def test_a_reminder_of_your_own(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            box = ui.characters.todo
            with patch("forever_app.characters.reminderui.simpledialog.askstring", return_value="Buy a mount"):
                box.reminders.ask("Ada")
            task, = [t for t in box.tasks if t.kind == todo.NOTE]
            self.assertEqual((task.who, task.what), ("Ada", "Buy a mount"))
            iid = next(i for i, t in box.lines.items() if t is task)
            with patch.object(box.table, "popup") as menu:
                box.open(iid)
            menu.assert_called_once()
            with patch("forever_app.characters.reminderui.simpledialog.askstring", return_value="Buy a fast mount"):
                box.reminders.ask("Ada", task.about)
            task, = [t for t in box.tasks if t.kind == todo.NOTE]
            self.assertEqual(task.what, "Buy a fast mount")
            labels = [e[0] for e in box.menu(next(i for i, t in box.lines.items() if t is task)) if e]
            self.assertEqual(labels[:3], ["Done", "Change it", "Hide this reminder for Ada for a week"])
            box.reminders.done(task)
            self.assertFalse([t for t in box.tasks if t.kind == todo.NOTE])

    def test_hiding_bringing_back_and_opening(self):
        catalogue = {"now": [1, 2], "next": []}
        with patch("forever_app.quests.voidquest.training", return_value=catalogue), realistic.window(self) as ui, \
                patch.object(ui.app.saving, "persist_settings"):
            tab, box = ui.characters, ui.characters.todo
            ui.app.root.update()
            tree = box.table.tree
            self.assertTrue(tree.winfo_ismapped())
            self.assertEqual(len(tree.get_children()), len(box.tasks))
            self.assertIn("Log in on", box.advice.get("1.0", "end"))
            spells = next(t for t in box.tasks if t.kind == SPELLS)
            self.assertEqual(spells.what, "Learn 2 new spells")
            before = len(box.tasks)
            box.hide(spells, False)
            self.assertEqual(len(box.tasks), before - 1)
            self.assertTrue(box.put_away.winfo_manager())
            self.assertIn("2 to train", [a[1] for a in tab.alerts_for(spells.who)])
            box.keep([])
            self.assertEqual(len(box.tasks), before)
            self.assertFalse(box.put_away.winfo_manager())
            with patch.object(ui.app.panel, "open_training") as opened:
                tab.fill_characters()
                box.open(next(iid for iid, t in box.lines.items() if (t.key, t.who) == (spells.key, spells.who)))
            opened.assert_called_once_with(spells.who)
            self.assertEqual(ui.who.picked(), spells.who)

    def test_goals_and_folding(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            tab, box = ui.characters, ui.characters.todo
            ui.app.panel.set_goal("Ada", 900001, True)
            ui.app.panel.set_goal("Dora", 900001, True)             # she wears it
            tab.fill_characters()
            goals = [t for t in box.tasks if t.kind == GOAL]
            self.assertEqual([(t.who, t.link) for t in goals], [("Ada", ("item", 900001))])
            self.assertIn("Ladle of the Deep Shelf", goals[0].what)
            box.fold()
            ui.app.root.update()
            self.assertFalse(box.table.tree.winfo_ismapped())
            self.assertEqual(box.rows(), 0)
            box.fold()
            ui.app.root.update()
            self.assertTrue(box.table.tree.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
