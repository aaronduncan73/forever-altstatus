"""A refresh draws the tab in view, leaves the others for later, and reads other addons again only when they changed."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import accounts
import gearplan
import questiedb
import realistic
import tabfills
from tests.window_fixture import until


class Book:
    """A notebook as far as the filling goes."""

    def __init__(self, *pages):
        self.pages, self.at, self.opened = pages, pages[0], None

    def select(self, page=None):
        if page is None:
            return self.at
        self.at = page
        self.opened()

    def bind(self, *_event):
        pass


class Steps(unittest.TestCase):
    def setUp(self):
        self.book, self.drawn, self.timers = Book("a", "b", "c", "d"), [], {}
        callbacks = SimpleNamespace(after=lambda _ms, action, name: self.timers.update({name: action}))
        self.fills = tabfills.TabFills(SimpleNamespace(callbacks=callbacks), self.book)
        for page, ahead in (("a", True), ("b", True), ("c", True), ("d", False)):
            self.fills.add(page, lambda page=page: self.drawn.append(page), ahead=ahead)

    def spare_moment(self):
        action = self.timers.pop("tab-fills", None)
        if action:
            action()
        return bool(action)

    def test_the_tab_in_view_first_and_the_others_one_by_one(self):
        self.fills.again()
        self.assertEqual(self.drawn, ["a"])
        self.spare_moment()
        self.assertEqual(self.drawn, ["a", "b"])
        self.spare_moment()
        self.assertEqual(self.drawn, ["a", "b", "c"])
        while self.spare_moment():
            pass
        self.assertEqual(self.drawn, ["a", "b", "c"])       # d takes long, so it waits until somebody looks
        self.book.select("d")
        self.book.select("a")
        self.book.select("d")
        self.assertEqual(self.drawn, ["a", "b", "c", "d"])

    def test_opening_a_tab_draws_it_at_once_and_only_then(self):
        self.fills.again()
        self.book.select("c")
        self.assertEqual(self.drawn, ["a", "c"])
        while self.spare_moment():
            pass
        self.assertEqual(self.drawn, ["a", "c", "b"])

    def test_one_tab_that_is_out_of_date(self):
        self.fills.again("b")
        self.fills.again("b")
        self.assertEqual(self.drawn, [])
        self.book.select("b")
        self.assertEqual(self.drawn, ["b"])
        self.fills.again("b")                               # in view: at once
        self.assertEqual(self.drawn, ["b", "b"])


class Refresh(unittest.TestCase):
    def read(self, ui, *, everything=False):
        """As the window does it, without the thread."""
        fresh = accounts.load(ui.app.folders, publish_roster=False)
        ui.apply(fresh, ui.app.reference.read_again(fresh, everything))

    def test_a_link_never_lands_on_an_old_page(self):
        with realistic.window(self) as ui, patch.object(tabfills, "PAUSE", 60000):
            fresh = accounts.load(ui.app.folders, publish_roster=False)
            bags = fresh["bags"]["Ada"]["bag_slots"]
            next(slot for bag in bags for slot in bag if slot)["count"] = 77
            ui.apply(fresh)
            waiting = len(ui.app.fills.waiting)
            self.assertGreater(waiting, 5)
            ui.app.bags_tab.open_baganator("Ada")
            self.assertEqual(len(ui.app.fills.waiting), waiting - 1)
            words = [ui.bags.inv_canvas.itemcget(i, "text") for i in ui.bags.inv_canvas.find_all()
                     if ui.bags.inv_canvas.type(i) == "text"]
            self.assertIn("77", words)

    def test_what_other_addons_know_is_kept(self):
        with realistic.window(self) as ui:
            reference, book = ui.app.reference, ui.dungeons.book
            plan, journal = reference.planner(), book.the_journal()
            fresh = accounts.load(ui.app.folders, publish_roster=False)
            fresh["completed"]["Ada"] = {4242}
            with patch.object(gearplan, "Planner", side_effect=AssertionError("read again")):
                ui.apply(fresh, reference.read_again(fresh, False))
                self.assertIs(reference.plan.db, plan.db)
                self.assertEqual(reference.plan.completed["Ada"], {4242})       # what they did since is new
                self.assertIs(book.the_journal(), journal)
            self.assertNotEqual(plan.completed.get("Ada"), {4242})              # a search may still be using this one
            self.read(ui, everything=True)
            self.assertIsNot(reference.plan.db, plan.db)
            self.assertIsNot(book.the_journal(), journal)

    def test_an_updated_addon_is_read_again(self):
        with realistic.window(self) as ui:
            reference = ui.app.reference
            plan = reference.planner()
            toc = Path(ui.app.game_addons) / "ForeverDungeonJournal/ForeverDungeonJournal.toc"
            os.utime(toc, (1, 1))
            self.read(ui)
            self.assertIsNot(reference.plan.db, plan.db)
            db = reference.plan.db
            self.read(ui)
            self.assertIs(reference.plan.db, db)

    def test_a_failed_read_is_tried_once_for_each_refresh(self):
        with realistic.window(self) as ui:
            reference = ui.app.reference
            reference.plan = reference.zones = None
            with patch.object(gearplan, "Planner", side_effect=questiedb.DAMAGED[0]("half a file")) as read, patch("errlog.note"):
                told = []
                reference.when_read(lambda: told.append(reference.failed))
                until(ui, lambda: told)
                self.assertIsInstance(told[0], questiedb.DAMAGED[0])
                times = read.call_count
                self.assertIsNone(reference.planner())
                self.assertEqual(reference.quest_db(), (None, {}))
                reference.when_read(lambda: told.append("again"))
                self.assertEqual((read.call_count, told[-1]), (times, "again"))
            self.read(ui)
            self.assertIsNotNone(reference.planner())


if __name__ == "__main__":
    unittest.main()
