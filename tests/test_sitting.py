"""What next? for the time there is, with stops done or skipped."""
import datetime as dt
import time
import unittest
from unittest.mock import patch

from forever_altstatus.quests import ranking, routes, sitting
from forever_altstatus.quests.parts import part_name
from forever_altstatus.quests.sitting import Sitting, read
from tests import realistic
from tests.window_fixture import route_shown
from tests.test_planning_catalogue import catalogue
from forever_app.quests.whatnext import Evening

NOW = 1797930000.0
HUB = {"zone_id": 40, "x": 12.5, "y": 30.0, "minutes": 25, "travel": 5, "quests": [{"id": 7}, {"id": 8}]}


class Keeping(unittest.TestCase):
    def test_a_tick_is_kept_until_the_game_saves_the_character(self):
        saved = Sitting(seen=5).ticked(HUB, NOW).saved()
        again = read(saved, 5, NOW + 60)
        self.assertEqual((again.done, again.at, again.used, again.stops), ((7, 8), (40, 12.5, 30.0), 30, 1))
        later = read(saved, 6, NOW + 60)                    # logged out or /reload: the game's own record counts
        self.assertEqual((later.done, later.at, later.used), ((), None, 30))
        tomorrow = read(saved, 5, NOW + sitting.PAUSE)
        self.assertEqual((tomorrow.used, tomorrow.stops, tomorrow.done), (0, 0, (7, 8)))

    def test_time_left(self):
        now = Sitting().ticked(HUB, NOW)
        self.assertEqual(now.time(60).budget, 30)
        self.assertFalse(now.over(60))
        self.assertTrue(now.over(30))
        self.assertEqual(now.time(30).stops, 0)
        self.assertEqual(now.again().time(30).budget, 30)
        self.assertEqual(now.again().done, (7, 8))
        self.assertEqual(now.restart().done, ())
        self.assertEqual([sitting.chosen(m) for m in (30, 45, None, [])], [30, 120, 120, 120])

    def test_a_skipped_stop_returns_after_a_week(self):
        day = dt.date.fromtimestamp(NOW)
        saved = Sitting().skip(HUB, "Westfall 12,30", day).saved()
        self.assertEqual(read(saved, 1, NOW).time(60).skipped, {7, 8})
        self.assertEqual(read(saved, 1, NOW + 8 * 86400).time(60).skipped, set())
        self.assertEqual(read(saved, 1, NOW).bring_back().skipped, ())

    def test_damaged_settings_start_afresh(self):
        for saved in (None, [], {"used": "x"}, {"skipped": [1, ["a", ["b"], 3]]},
                      {"seen": 1, "when": NOW, "used": 5, "stops": 1, "done": ["x"], "at": [1]}):
            self.assertEqual((read(saved, 1, NOW).done, read(saved, 1, NOW).at, read(saved, 1, NOW).skipped), ((), None, ()))


class Fitting(unittest.TestCase):
    def plan(self, **time):
        args = ("Mage", "Human", 20, set(), {9})
        return catalogue().plan_route(*args, where=(1, 10, 20), time=routes.Time(**time))["stops"]

    def test_the_route_fits(self):
        whole = self.plan()
        for budget in (30, 60, 120):
            stops = self.plan(budget=budget)
            self.assertTrue(stops)
            self.assertLessEqual(len(stops), len(whole))
            if len(stops) > 1:
                self.assertLessEqual(sum(h["minutes"] + h["travel"] for h in stops), budget * 1.1)
        self.assertEqual(self.plan(stops=0), [])

    def test_skipped_quests_are_left_out(self):
        first = self.plan()[0]
        ids = {q["id"] for q in first["quests"]}
        left = {q["id"] for h in self.plan(skipped=frozenset(ids)) for q in h["quests"]}
        self.assertFalse(ids & left)

    def test_a_long_stop_is_cut_to_the_time(self):
        quests = [{"id": n, "status": "log", "xp": 100, "minutes": 20} for n in range(4)]
        self.assertEqual(len(ranking.select_quests(quests, 45, lambda *_: False)), 4)
        self.assertEqual(len(ranking.select_quests(quests, 45, lambda *_: False, 45)), 2)
        self.assertEqual(len(ranking.select_quests(quests, 45, lambda *_: False, 0)), 1)


class Names(unittest.TestCase):
    def test_parts_of_a_chain(self):
        records = {1: {"name": "Stars"}, 2: {"name": "Stars"}, 3: {"name": "Return"}, 4: {"name": "Stars"}}
        chain = [(1, 1), (2, 1), (3, 2), (4, 3)]
        self.assertEqual([part_name(records[q]["name"], q, chain, records) for q in records],
                         ["Stars (part 1 of 2)", "Stars (part 1 of 2)", "Return", "Stars (part 2 of 2)"])
        self.assertEqual(part_name("Stars", 9, chain, records), "Stars")


class InTheWindow(unittest.TestCase):
    def test_choosing_ticking_and_skipping(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app, text = ui.app, ui.app.panel.drawer_text
            ui.notebook.select(ui.zones.zone_frame)
            ui.app.root.update()
            app.routes.open_next("Dora")

            def evening():
                return Evening(app.routes, "Dora", app.by_name["Dora"])

            def shown():
                route_shown(ui)
                return text.get("1.0", "end")
            self.assertIn("30 min  ·  1 hour  ·  2 hours  ·  4 hours", shown())
            evening().choose(30)
            self.assertEqual(app.settings["route_minutes"], 30)
            self.assertIn("  Done  Skip", shown())
            hub = {**HUB, "zone": "Westfall", "zone_id": 40}
            evening().keep(evening().sitting.skip(hub, "Westfall 12,30", dt.date.today()))
            self.assertIn("Skipped: Westfall 12,30. Bring back", shown())
            evening().choose(120)
            evening().keep(evening().sitting.ticked(hub, time.time()))
            self.assertIn("1 stop done, about 1.5 hours left.", shown())
            self.assertIn("the last stop you ticked", shown())
            evening().choose(30)
            self.assertIn("your time is up", shown())
            self.assertNotIn("Your route", shown())


if __name__ == "__main__":
    unittest.main()
