"""The first page for somebody with one character or a few: the next quest stops, and nothing that only makes sense for many."""
import unittest
from unittest.mock import patch

from forever_app.start.addonhelp import Fix
from forever_app.program import background
from forever_altstatus import ingame, todo
from forever_altstatus.todo import HAND_IN, NEXT, RANK, Task
from forever_app.characters import nextsteps
from tests import realistic
from tests.window_fixture import route_shown, until


def hub(zone, *names, travel=0, ready=False, xp=900, legs=()):
    return {"zone": zone, "x": 41.6, "y": 65.2, "travel": travel, "xp": xp, "journey": {"legs": [{"kind": k} for k in legs]},
            "quests": [{"id": n, "name": name, "ready": ready} for n, name in enumerate(names, 1)]}


class Rules(unittest.TestCase):
    STOPS = [Task(NEXT, who, "Do 2 quests", pressing=place, about="stop %d" % place) for who in ("Ada", "Bram") for place in range(3)]

    def test_everybody_has_a_first_stop_while_they_are_few(self):
        self.assertEqual([(t.who, t.about) for t in todo.lines(self.STOPS, ("Ada", "Bram"))], [("Ada", "stop 0"), ("Bram", "stop 0")])
        self.assertEqual(todo.lines(self.STOPS, ("Ada", "Bram", "Cora", "Dora")), [])
        self.assertEqual(todo.lines(self.STOPS, ("Ada", "Bram", "Cora", "Dora"), "Bram"), self.STOPS[3:])

    def test_quests_are_no_reason_to_log_in_on_somebody(self):
        self.assertIsNone(todo.suggestion(self.STOPS))
        who, reasons = todo.suggestion([*self.STOPS, Task(RANK, "Bram", "Learn Expert Mining", about="Mining")])
        self.assertEqual((who, [t.kind for t in reasons]), ("Bram", [RANK]))

    def test_putting_one_away_puts_them_all_away(self):
        self.assertEqual({t.group for t in self.STOPS}, {NEXT})
        self.assertEqual(len({t.key for t in self.STOPS[:3]}), 3)               # ticked one by one in the game
        self.assertEqual(Task(RANK, "Ada", "", about="Mining").group, "rank:Mining")

    def test_the_words(self):
        def words(*args, **more):
            return nextsteps.line("Ada", 0, hub(*args, **more), None)[2:4]
        self.assertEqual(words("Westfall", "Red Leather Bandanas", "The Forgotten Heirloom", "Poor Old Blanchy", "The Killing Fields"),
                         ("Do 4 quests: 900 XP", "Westfall 42,65  ·  close by  ·  "
                          "Red Leather Bandanas, The Forgotten Heirloom, Poor Old Blanchy and 1 more"))
        self.assertEqual(words("Duskwood", "Return to Jitters", ready=True, xp=1250, travel=7.6, legs=("walk", "fly")),
                         ("Hand in 1 quest: 1,250 XP", "Duskwood 42,65  ·  8 min by flight  ·  Return to Jitters"))
        self.assertEqual(words("Tanaris", "Gadgetzan Water Survey", xp=0, travel=None), ("Do 1 quest", "Tanaris 42,65  ·  across the sea  ·  "
                                                                                       "Gadgetzan Water Survey"))
        self.assertIn("about 12 min away", words("Westfall", "Poor Old Blanchy", travel=12.2)[1])

    def test_in_the_game_the_ones_with_something_pressing_come_first(self):
        people = [ingame.Person(who, who, "", "Mage", 20, 0) for who in ("Ada", "Bram", "Cora")]
        found = ingame.listing(people, todo.in_order([*self.STOPS[:3], Task(RANK, "Cora", "Learn"), Task(HAND_IN, "Bram", "Hand in")]), 5)
        self.assertEqual(found["order"], ["Bram", "Cora", "Ada"])
        self.assertEqual(len(found["chars"]["Ada"]["todo"]), 3)


class InTheWindow(unittest.TestCase):
    def setUp(self):
        opened = realistic.window(self)
        self.ui = opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)
        self.app, self.box, self.plans = self.ui.app, self.ui.characters.todo, self.ui.routeui.plans
        self.enterContext(patch.object(self.app.saving, "persist_settings"))

    def show(self, *names):
        """List only these characters."""
        self.enterContext(patch.object(self.app.who, "visible", return_value=list(names)))
        self.ui.characters.fill_characters()
        until(self.ui, lambda: not self.plans.wanted)

    def stops(self):
        return [t for t in self.box.lines.values() if t.kind == NEXT]

    def test_one_character(self):
        self.show("Dora")
        first, *others = self.stops()
        self.assertEqual(len(others), nextsteps.STOPS - 1)
        self.assertIn("Do ", first.what)
        self.assertEqual(self.box.table.hidden, ("Character",))
        self.assertFalse(self.box.switch.winfo_manager())
        self.assertFalse(self.ui.characters.alert_text.winfo_manager())         # the list below has the same in full
        self.assertEqual(self.box.advice.get("1.0", "end").strip(), "")
        self.box.fold()
        self.assertTrue(self.ui.characters.alert_text.winfo_manager())

    def test_without_a_record_of_what_is_done(self):
        """A route may lead to finished quests then. Its page and the Zones tab say so, and the first page leaves it out."""
        self.show("Dora")
        self.assertTrue(self.stops())
        del self.app.reference.plan.completed["Dora"]
        self.ui.characters.fill_characters()
        self.assertEqual(self.stops(), [])
        self.app.routes.open_next("Dora")
        page = self.ui.details.drawer_text
        until(self.ui, lambda: "Time to play" in page.get("1.0", "end"))
        self.assertIn("Which quests Dora has finished isn't recorded", page.get("1.0", "end"))
        self.ui.zones.show_zones("Dora")
        self.assertIn("some may be done already", self.ui.zones.zone_note.cget("text"))

    def test_a_few_and_many(self):
        self.show("Dora", "Ada")
        self.assertEqual({(t.who, t.pressing) for t in self.stops()}, {("Dora", 0), ("Ada", 0)})
        self.assertEqual((self.box.table.hidden, self.box.switch.winfo_manager()), ((), "pack"))
        self.app.who.visible.return_value = ["Ada", "Bram", "Cora", "Dora"]
        self.ui.characters.fill_characters()
        self.assertEqual(self.stops(), [])
        self.app.who.choose_character("Dora")
        self.box.just_one.invoke()
        until(self.ui, self.stops)
        self.assertEqual({t.who for t in self.stops()}, {"Dora"})
        self.app.who.choose_character("Ada")
        until(self.ui, self.stops)
        self.assertEqual({t.who for t in self.stops()}, {"Ada"})

    def test_a_few_of_many(self):
        """One account's characters, when the table shows only those."""
        tab, few = self.ui.characters, ["Dora", "Ada"]
        found = {who: tab.found_for(who) for who in few}
        with patch.object(tab, "fill_characters"):
            self.box.fill(few, found)
            until(self.ui, lambda: not self.plans.wanted)
        self.assertEqual({t.who for t in self.stops()}, set(few))

    def test_the_page_and_the_list_share_one_route(self):
        with patch.object(self.plans, "prepare", wraps=self.plans.prepare) as prepare:
            self.show("Dora")
            row = next(iid for iid, t in self.box.lines.items() if t.kind == NEXT)
            where = self.box.lines[row].about
            self.box.open(row)
            self.assertIn("1. " + where, self.ui.details.drawer_text.get("1.0", "end"))      # at once, without waiting
            self.assertEqual(prepare.call_count, 1)

    def test_done_and_skip(self):
        self.show("Dora")
        app, plans = self.app, self.plans

        def quests():
            """Of each stop of the route. Two of them can be at the same place, one after the other."""
            return [{q["id"] for q in stop["quests"]} for stop in plans.get("Dora").route["stops"]]
        first, second = quests()[:2]

        def choose(words):
            row = next(iid for iid, t in self.box.lines.items() if t.kind == NEXT)
            dict(filter(None, self.box.menu(row)))[words]()
            until(self.ui, lambda: not self.plans.wanted)
        choose("Done, on to the next stop")
        self.assertFalse(first & set().union(*quests()))
        self.assertEqual(app.settings["route_sittings"][app.who.char_key("Dora")]["stops"], 1)
        self.assertEqual(quests()[0], second)
        choose("Skip this stop for a week")
        self.assertFalse(second & set().union(*quests()))
        choose("Hide the next stops for Dora for a week")
        self.assertEqual(self.stops(), [])
        self.assertEqual(self.box.put_away.cget("text"), "Hidden (1)")
        self.assertIsNone(self.app.panel.showing())                             # nothing of it opened a page

    def test_what_is_chosen_while_a_route_is_worked_out_counts(self):
        started = []
        self.show("Dora")
        with patch.object(background, "start", lambda _calls, work, done, failed=None, rests=False: started.append((work, done, rests))):
            self.plans.forget()
            answers = []
            self.plans.ask("Dora", answers.append)
            self.app.settings["route_minutes"] = 30
            work, done, rests = started.pop()
            self.assertTrue(rests)                                              # the window has its turn meanwhile
            done(work())
            self.assertEqual((answers, len(started)), ([], 1))                  # it is out of date, so once more
            work, done, _rests = started.pop()
            self.app.snapshot.view_changed()
            done(work())
            self.assertEqual((len(answers), started), (1, []))
            self.plans.want(["Ada"])
            work, done, _rests = started.pop()
            self.plans.forget()                                                 # the saved files were read again
            done(work())
            self.assertIsNone(self.plans.get("Ada"))

    def test_a_route_that_cannot_be_planned(self):
        with patch.object(self.plans, "prepare", side_effect=KeyError("zone")), patch("forever_app.program.errlog.note"):
            self.show("Dora")
            self.assertEqual(self.stops(), [])
            self.app.routes.open_next("Dora")
            route_shown(self.ui)
            self.assertIn("Could not plan a route", self.ui.details.drawer_text.get("1.0", "end"))


class Tabs(unittest.TestCase):
    def setUp(self):
        opened = realistic.window(self)
        self.ui = opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)
        self.app, self.book, self.choice = self.ui.app, self.ui.notebook, self.ui.app.tab_choice
        self.enterContext(patch.object(self.app.saving, "persist_settings"))
        self.enterContext(patch("forever_app.window.widgets.show_menu"))

    def shown(self):
        self.app.root.update()
        return [self.book.tab(t, "text") for t in self.book.tabs() if str(self.book.tab(t, "state")) == "normal"]

    def test_hiding_one_and_opening_it_all_the_same(self):
        everything = self.shown()
        self.choice.hide("Raids")
        self.choice.hide("Legacy")
        self.assertEqual(self.shown(), [n for n in everything if n not in ("Raids", "Legacy")])
        self.assertEqual(self.app.settings["hidden_tabs"], ["Raids", "Legacy"])
        self.app.commands.run("tab:Legacy")                                     # the search, a link or a key
        self.assertIn("Legacy", self.shown())
        self.assertEqual(self.book.tab(self.book.select(), "text"), "Legacy")
        self.app.commands.run("tab:Zones")
        self.assertNotIn("Legacy", self.shown())
        self.choice.hide("Zones")                                               # the one in view
        self.assertEqual(self.book.tab(self.book.select(), "text"), "Characters")

    def test_the_ticks(self):
        menu = self.choice.fill(self.ui.view_menu.nametowidget(self.ui.view_menu.entrycget("Tabs", "menu")))
        self.assertEqual([menu.entrycget(i, "label") for i in range(menu.index("end") + 1)], self.shown()[1:])
        menu.invoke("Market")
        self.assertNotIn("Market", self.shown())
        menu.invoke("Market")
        self.assertIn("Market", self.shown())
        self.assertEqual(self.app.settings["hidden_tabs"], [])

    def test_from_the_line_that_says_what_a_tab_is_for(self):
        self.app.commands.run("tab:Raids")
        self.app.root.update()
        bar = self.app.tab_notes.bars["Raids"]
        next(w for w in bar.winfo_children() if w.winfo_class() == "TButton" and w.cget("text") == "Hide this tab").invoke()
        self.assertNotIn("Raids", self.shown())
        self.assertIn("View > Tabs", self.ui.status.cget("text"))
        self.assertNotIn("Hide this tab", [w.cget("text") for w in self.app.tab_notes.bars["Characters"].winfo_children()])

    def test_damaged_settings_hide_nothing(self):
        for kept in (None, "Raids", {"Raids": 1}, ["Characters", 5, "Gone"]):
            self.app.settings["hidden_tabs"] = kept
            self.choice.tidy()
            self.assertEqual(len(self.shown()), 11)


class Newcomers(unittest.TestCase):
    def test_the_welcome_page_is_short(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"), \
                patch("forever_app.start.setupcheck.fix", return_value=Fix("It isn't installed.", "Install addon")):
            ui.app.settings.pop("setup_shown")
            ui.app.welcome()
            said = ui.details.drawer_text.get("1.0", "end")
            self.assertIn("Install addon", said)
            self.assertNotIn("Missing", said)
            self.assertLess(len(said.split()), 90)
            self.assertTrue(ui.app.settings["setup_shown"])
            self.assertEqual(ui.app.settings["update_offers"], "weekly")       # a newcomer isn't offered every version

    def test_the_zone_a_new_character_is_in_comes_first(self):
        with realistic.window(self) as ui:
            zones, tree = ui.zones, ui.zones.zone_tab.tree
            ui.app.positions.pop("Cora", None)
            ui.app.by_name["Cora"].update(zone="Dun Morogh", parent_zone="Dun Morogh")

            def rows(level):
                ui.app.by_name["Cora"]["level"] = level
                zones.show_zones("Cora")
                return [(tree.set(iid, "Zone"), zones.zone_rows[iid][0]["xp"]) for iid in tree.get_children()]
            (first, theirs), (second, most), *_others = rows(8)
            self.assertEqual(first, "Dun Morogh · where they are")
            self.assertGreater(most, theirs, second)
            grown = rows(12)
            worth = zones.zone_worth("Cora", {z["zone"]: z for z, *_ in zones.zone_rows.values()})
            order = [worth[zones.zone_rows[iid][0]["zone"]] for iid in tree.get_children()]
            self.assertEqual(order, sorted(order, reverse=True))
            self.assertNotIn("where they are", " ".join(name for name, _xp in grown))


if __name__ == "__main__":
    unittest.main()
