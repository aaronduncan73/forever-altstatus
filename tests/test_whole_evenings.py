"""What next? weighs a whole evening, and remembers what the stops done have given (invented quests)."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_altstatus.quests import evenings, experience, refine, routes, sitting
from forever_altstatus.quests.sitting import Sitting, read
from forever_app.quests.routeplans import RoutePlans
from forever_app.quests.stopjourneys import QuestJourneys
from forever_app.quests.whatnext import Evening
from tests import realistic
from tests.test_route_rules import ids, plan, quest
from tests.window_fixture import route_shown

HUB = {"zone_id": 40, "x": 12.5, "y": 30.0, "minutes": 25, "travel": 5, "xp": 900, "quests": [{"id": 7}]}


class Weighing(unittest.TestCase):
    CHAIN = {1: quest(1, 50, 50, xp=100), 2: quest(1, 50, 50, xp=100, pre_any=[1]), 3: quest(1, 50, 50, xp=9000, pre_any=[2])}
    RICH = {zone: quest(zone, 50, 50, xp=1000) for zone in (4, 5)}

    def best(self, **given):
        return plan({**self.CHAIN, **self.RICH}, active={1, 4, 5}, counted={2, 3}, follow={1: [2], 2: [3]}, budget=35, **given)

    def test_a_poor_start_can_lead_to_the_best_evening(self):
        """Stop by stop, the two rich ones come first, and there is no time left for the end of the chain."""
        with patch.object(evenings, "TRIED", 1), patch.object(refine.Refiner, "refine", lambda *_args: None):
            self.assertEqual(ids(self.best()), [[4], [5], [1]])
        route = self.best()
        self.assertEqual(ids(route)[:3], [[1], [2], [3]])
        self.assertEqual(sum(stop["xp"] for stop in route["stops"]), 10200)
        self.assertEqual([stop["start"] for stop in route["stops"]], [0, 6, 12, 18])

    def test_the_start_they_chose_stays(self):
        with patch("forever_altstatus.quests.routes.RouteOptions.first", (4, (4,)), create=True), \
                patch("forever_altstatus.quests.routes.choose_start", side_effect=lambda ranked, _first: self.chosen(ranked)):
            route = self.best()
        self.assertTrue(route["chosen"])
        self.assertEqual(ids(route)[0], [4])
        self.assertNotIn([4], [[q["id"] for q in hub["quests"]] for hub in route["others"]])

    @staticmethod
    def chosen(ranked):
        for hub in ranked:
            hub["key"] = hub["zone_id"], tuple(q["id"] for q in hub["quests"])
        first = next(hub for hub in ranked if hub["zone_id"] == 4)
        return first, [hub for hub in ranked if hub is not first], True

    def test_other_starts_are_offered_without_the_one_it_takes(self):
        route = self.best()
        self.assertEqual(sorted(ids({"stops": route["others"]})), [[4], [5]])

    def test_what_is_finished_is_handed_in_on_the_way(self):
        """Three minutes off: before everything else. Farther away it has to be worth it."""
        places = {1: quest(2, 50, 50, do=False, xp=10), 2: quest(3, 50, 50, xp=9000)}
        for away, first in ((3, [1]), (4, [2])):
            self.assertEqual(ids(plan(places, {2: away, 3: 0}, finished={1}, budget=10))[0], first, away)

    def test_a_short_evening_is_not_better_for_its_good_hour(self):
        """One stop with 9,000 XP in 6 minutes, and nothing else that comes near: the time is still filled."""
        self.assertEqual(len(plan({1: quest(1, 50, 50, xp=9000), 2: quest(2, 50, 50, xp=100)}, {2: 40})["stops"]), 2)
        far = {1: ({"xp": 20000}, {"do": (1, 50, 50), "end": (2, 50, 50)}), 3: quest(3, 50, 50, xp=9000)}
        self.assertEqual(ids(plan(far, {2: 20}, budget=30)), [[1], [1]])     # 27 minutes, although the 11 for quest 3 give more an hour

    def test_the_same_for_less_time_is_better(self):
        """Stop by stop, quest 3 comes first, and then the way back to where they stand now."""
        places = {1: ({"xp": 20000}, {"do": (1, 50, 50), "end": (2, 50, 50)}), 3: quest(3, 50, 50, xp=9000)}
        with patch.object(evenings, "TRIED", 1):
            with patch.object(refine.Refiner, "refine", lambda *_args: None):
                self.assertEqual(ids(plan(places, {2: 20}, budget=43)), [[3], [1], [1]])
            self.assertEqual(ids(plan(places, {2: 20}, budget=43)), [[1], [3], [1]])     # one change makes it better
        self.assertEqual(ids(plan(places, {2: 20}, budget=43)), [[1], [3], [1]])

    def test_two_routes_never_share_what_they_cast(self):
        """A hearthstone used in one of them is still there for the other, and so are the reagents."""
        one = QuestJourneys(None, str, 1, 20, set(), {"bags": {17031: 1}})
        other = one.fork()
        other.accept({"journey": {"legs": [{"kind": "teleport", "reagents": [(17031, 1)], "cooldown": 3600, "spell": 8690}]}})
        self.assertEqual((one.character["bags"], one.character["used"]), ({17031: 1}, {}))
        self.assertEqual((other.character["bags"], [*other.character["used"]]), ({17031: 0}, [8690]))

    def test_what_is_known_of_the_ways_is_shared(self):
        """By all routes whose character can still cast the same."""
        one = QuestJourneys(None, str, 1, 20, set(), {"bags": {17031: 2}})
        rune, stone = ({"journey": {"legs": [{"kind": "teleport", "reagents": bag, "cooldown": rest, "spell": spell}]}}
                       for bag, rest, spell in (([(17031, 1)], 0, 3561), ([], 3600, 8690)))
        first, second, third = one.fork(), one.fork(), one.fork()
        for hub in (rune, stone):
            first.accept(hub)
        for hub in (stone, rune):
            second.accept(hub)
        self.assertIs(first.cache, second.cache)
        self.assertIsNot(first.cache, one.cache)
        self.assertIs(third.cache, one.cache)

    def test_a_way_by_road_is_looked_up_once(self):
        one = QuestJourneys(None, str, 1, 20, set(), nets={0: None})
        stops = [{"zone_id": 5, "x": 45, "y": y, "journey": {"legs": ()}} for y in (10, 10, 11)]
        with patch.object(QuestJourneys, "_spot", return_value=(0, 1, 2)), \
                patch("forever_app.maps.travel.plan", return_value={"seconds": 90, "legs": ()}) as search:
            for hub in stops:
                one.fork().refine((4, 50, 50, "Darkshire"), hub)
        self.assertEqual((search.call_count, [hub["travel"] for hub in stops]), (2, [1.5] * 3))

    def test_a_quest_is_worked_out_once_for_all_routes(self):
        made, entry = [], routes.QuestRoute.entry

        def spy(route, qid, q):
            made.append((qid, route.level, qid in route.log, qid in route.carried))
            return entry(route, qid, q)
        with patch.object(routes.QuestRoute, "entry", spy):
            self.best()
        self.assertEqual(len(made), len(set(made)))
        self.assertEqual({qid for qid, *_ in made}, {1, 2, 3, 4, 5})

    def test_new_quests_are_looked_up_where_a_route_goes_on(self):
        """Not for each of those that are dropped right after the stop that gave the level."""
        looked = []
        known = routes.RouteQuests({}, {}, set(), set(), set(), None, lambda level, _done: looked.append(level) or set())
        route = routes.QuestRoute(None, SimpleNamespace(level=5, time=routes.Time(into=2700)), known, None)
        route.gain(100)
        self.assertEqual((route.level, looked), (6, []))
        route.look_again()
        route.look_again()
        self.assertEqual(looked, [6])


class Steady(unittest.TestCase):
    """Once a stop is done, the rest of the evening stays as it was planned."""
    ALIKE = {zone: quest(zone, 50, 50, xp=1000 + 10 * zone) for zone in (2, 3, 4)}
    RICH = {**ALIKE, 5: quest(5, 50, 50, xp=9000)}

    def test_no_other_order_for_next_to_nothing(self):
        self.assertEqual(ids(plan(self.ALIKE)), [[4], [3], [2]])
        self.assertEqual(ids(plan(self.ALIKE, planned=((2,), (3,)))), [[2], [3], [4]])      # and then what else there is time for

    def test_what_is_gone_is_passed_over(self):
        self.assertEqual(ids(plan(self.ALIKE, planned=((9,), (3, 8), (2,)))), [[3], [2], [4]])

    def test_a_much_better_way_comes_first(self):
        self.assertEqual(ids(plan(self.RICH, planned=((2,), (3,)), budget=24)), [[5], [4]])
        self.assertEqual(ids(plan(self.RICH, planned=((2,), (3,)))), [[2], [3], [5], [4]])  # there is time for all of them

    def test_it_ends_with_the_time(self):
        self.assertEqual(ids(plan(self.ALIKE, planned=((2,), (3,)), budget=11)), [[2]])

    def test_how_long_it_is_kept(self):
        now = Sitting(seen=5, ahead=((8, 9), (10,))).ticked(HUB, 1000.0)
        self.assertEqual(now.time(120).planned, ((8, 9), (10,)))
        self.assertEqual(read(now.saved(), 6, 1060.0).ahead, ((8, 9), (10,)))               # after /reload as well
        self.assertEqual(read(now.saved(), 5, 1000.0 + sitting.PAUSE).ahead, ())
        self.assertEqual((now.again().ahead, now.restart().ahead, now.bring_back().ahead), ((), (), ()))
        for damaged in (None, 7, [None, ["x"], []]):
            self.assertEqual(read({**now.saved(), "ahead": damaged}, 5, 1060.0).ahead, ())


class Remembering(unittest.TestCase):
    """The game's files say what a character has gained only once they have logged out."""

    def test_levels_from_the_stops_done(self):
        self.assertEqual(experience.after(1, 55, 344), (1, 399))
        self.assertEqual(experience.after(1, 55, 345), (2, 0))
        self.assertEqual(experience.after(1, 0, 400 + 900 + 1), (3, 1))
        self.assertEqual(experience.after(59, 0, 10 ** 7)[0], 60)

    def test_it_is_kept_until_the_game_saves_them(self):
        done = Sitting(seen=5).ticked(HUB, 1000.0).ticked(HUB, 1000.0)
        now = done.reached({"level": 2, "xp": 100})
        self.assertEqual((now["level"], now["xp"]), (3, 1000))                          # 900 of the 1,900 were for level 3
        self.assertEqual(read(done.saved(), 5, 1060.0).gained, 1800)
        self.assertEqual(read(done.saved(), 6, 1060.0).gained, 0)                       # logged out: it is in their own XP now
        self.assertEqual(done.restart().gained, 0)
        self.assertEqual(read({**done.saved(), "gained": "much"}, 5, 1060.0).gained, 0)
        self.assertEqual(read({k: v for k, v in done.saved().items() if k != "gained"}, 5, 1060.0).gained, 0)      # ticked with 1.91

    def test_the_plan_goes_on_from_the_level_they_have_by_now(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app = ui.app
            ui.notebook.select(ui.zones.zone_frame)
            app.root.update()
            app.routes.open_next("Dora")
            route_shown(ui)
            row = app.by_name["Dora"]
            need = experience.XP_TO_LEVEL[row["level"] - 1] - (row.get("xp") or 0)
            evening = Evening(app.routes, "Dora", row)
            asked = []
            original = type(app.reference.zones).plan_route

            def spy(view, cls, race, level, *args, **more):
                asked.append((level, more["time"].into))
                return original(view, cls, race, level, *args, **more)
            with patch.object(type(app.reference.zones), "plan_route", spy):
                evening.keep(evening.sitting.ticked({**HUB, "xp": need + 7}, sitting.dt.datetime.now().timestamp()))
                route_shown(ui)
            self.assertEqual(asked[-1], (row["level"] + 1, 7))
            self.assertIn("Level %d. Starting from" % (row["level"] + 1), app.panel.drawer_text.get("1.0", "end"))
            self.assertIsInstance(app.routes.plans, RoutePlans)
            planned = app.routes.plans.get("Dora")          # what it took to find the ways is let go of, and the directions stay
            self.assertEqual((planned.journeys.nets, planned.journeys.cache, planned.journeys.caches), (None, {}, {}))
            self.assertTrue(any(planned.journeys.directions(stop) for stop in planned.route["stops"]))


if __name__ == "__main__":
    unittest.main()
