"""Questie's quests can't be read: the program's own ones take their place, and the window says so once."""
import tkinter as tk
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from forever_app.quests import questdata
from forever_app.saved import accounts
import realistic
from forever_app.saved.questlog import QuestLog
from tests.window_fixture import route_shown, until

BROKEN = ValueError("half a file")


@contextmanager
def broken(*names):
    with patch.multiple(questdata, **{name: lambda *_: (_ for _ in ()).throw(BROKEN) for name in names}), patch("forever_app.program.errlog.note"):
        yield


class Unreadable(unittest.TestCase):
    def notice(self, ui):
        """The line in the bar at the top, and its buttons."""
        bar = ui.app.update_bar
        row = bar.notices.get(bar.QUESTS)
        if not row:
            return None, {}
        found = list(row[0].winfo_children())
        found += [w for frame in found for w in frame.winfo_children()]
        buttons = {w.cget("text"): w for w in found if w.winfo_class() == "TButton"}
        return next(w.cget("text") for w in found if w.winfo_class() == "TLabel"), buttons

    def refresh(self, ui):
        """As the window does it, without the thread."""
        fresh = accounts.load(ui.app.folders, publish_roster=False)
        ui.apply(fresh, ui.app.reference.read_again(fresh, False))

    def test_the_own_quests_take_their_place(self):
        with broken("quest_reader"), realistic.window(self) as ui:
            reference = ui.app.reference
            self.assertIs(reference.failed, BROKEN)
            self.assertTrue(reference.plan.db.bundled)
            message, buttons = self.notice(ui)
            self.assertIn("Questie's quests can't be read", message)
            ui.routeui.open_next("Cora")
            route_shown(ui)
            self.assertNotIn("can't be read", ui.details.drawer_text.get("1.0", tk.END))
            buttons["Not now"].invoke()
            self.refresh(ui)                                    # read again, and still broken
            self.assertEqual(self.notice(ui), (None, {}))

    def test_trying_again(self):
        with realistic.window(self) as ui:
            self.assertEqual(self.notice(ui), (None, {}))
            db = ui.app.reference.plan.db
            with broken("quest_reader"):
                ui.reload()
                until(ui, lambda: not ui.busy["loading"])
                _message, buttons = self.notice(ui)
            buttons["Try again"].invoke()
            until(ui, lambda: not ui.busy["loading"])
            self.assertEqual(self.notice(ui), (None, {}))
            self.assertIsNone(ui.app.reference.failed)
            self.assertIsNot(ui.app.reference.plan.db, db)

    def test_a_refresh_tries_by_itself(self):
        with broken("quest_reader"), realistic.window(self) as ui:
            with patch.multiple(questdata, quest_reader=lambda _sv: questdata.BundledDB()):
                self.refresh(ui)
                self.assertIsNone(ui.app.reference.failed)
                self.assertEqual(self.notice(ui), (None, {}))

    def test_without_any_quest_data_the_rest_still_works(self):
        with broken("quest_reader", "BundledDB"), realistic.window(self) as ui:
            app = ui.app
            self.assertIn("pages about quests are empty", self.notice(ui)[0])
            ui.commands.run("tab:Zones")
            self.assertIn("quest data can't be read", ui.zones.zone_note.cget("text"))
            ui.routeui.open_next("Cora")
            self.assertIn("quest data can't be read", ui.details.drawer_text.get("1.0", tk.END))
            app.quest_logs["Cora"] = {2}
            self.assertIn("couldn't be read", "".join(p[0] for p in QuestLog(app, "Cora").parts()))
            self.assertTrue(ui.dungeons.index.dungeon_list())
            self.assertTrue(ui.search.results("Linen"))


if __name__ == "__main__":
    unittest.main()
