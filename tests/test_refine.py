"""What next? takes nearby quests along before it sets off, and a new quest in the log never makes the route worse (invented quests)."""
import math
import unittest
from unittest.mock import patch

from forever_altstatus.quests import handins, refine
from forever_altstatus.quests.sitting import Sitting, read
from forever_app.characters import nextsteps
from forever_app.quests import routeui
from tests import test_route_rules
from tests.test_route_rules import Land, ids, plan

TOWN, MINE, CAMP = (1, 50, 50), (1, 90, 50), (1, 90, 80)


class Fields(Land):
    """One zone, where every five points of the map take a minute."""

    def estimate(self, pos, hub, journey=None):
        return math.dist(pos[1:3], (hub["x"], hub["y"])) / 5 if pos else 0


def errand(work, **more):
    return more, {"start": TOWN, "do": work, "end": TOWN}


def fields(places, log, **given):
    with patch.object(test_route_rules, "Land", Fields):
        return plan(places, active=set(log), counted=set(places) - set(log), **given)


def rate(route):
    return sum(stop["xp"] for stop in route["stops"]) / sum(stop["minutes"] + stop["travel"] for stop in route["stops"])


def taken(route):
    return [[q["id"] for q in stop["quests"] if handins.taken_along(q)] for stop in route["stops"]]


class TakenAlong(unittest.TestCase):
    PLACES = {1: errand(MINE), 2: errand(CAMP)}

    def test_it_is_picked_up_before_they_set_off(self):
        """Quest 2 is given where they stand, and its work is near that of quest 1."""
        route = fields(self.PLACES, {1}, budget=60)
        self.assertEqual(taken(route)[0], [2])
        self.assertEqual(ids(route)[0], [2])
        self.assertEqual(sorted(ids(route)[-1]), [1, 2])
        self.assertEqual(route["stops"][0]["xp"], 0)
        self.assertEqual(sum(stop["xp"] for stop in route["stops"]), 2000)

    def test_one_way_out_is_enough(self):
        with patch.object(refine.Refiner, "refine", lambda *_args: None):
            before = fields(self.PLACES, {1}, budget=60)
        self.assertGreater(rate(fields(self.PLACES, {1}, budget=60)), rate(before))

    def test_a_quest_in_the_log_is_never_worse(self):
        for budget in (40, 60, 120):
            with self.subTest(budget=budget):
                self.assertGreaterEqual(rate(fields(self.PLACES, {1, 2}, budget=budget)) * 1.001, rate(fields(self.PLACES, {1}, budget=budget)))

    def test_the_same_every_time(self):
        self.assertEqual(ids(fields(self.PLACES, {1}, budget=60)), ids(fields(self.PLACES, {1}, budget=60)))

    def test_no_time_to_hand_it_in(self):
        """What they can't bring back in time isn't picked up."""
        self.assertEqual(taken(fields(self.PLACES, {1}, budget=24)), [[] for _ in fields(self.PLACES, {1}, budget=24)["stops"]])


class Joined(unittest.TestCase):
    def test_hand_ins_at_one_place_are_one_stop(self):
        """Two deliveries to the same person, in a route that visits them twice in a row."""
        places = {n: ({}, {"do": spot, "end": (1, 20, 20)}) for n, spot in ((1, MINE), (2, CAMP))}
        with patch.object(refine.Refiner, "refine", lambda self, stops, offered, *_gain: self.draft(self.tidy(
                (refine.Stop(frozenset({1})), refine.Stop(frozenset({2})), refine.Stop(frozenset({1})), refine.Stop(frozenset({2})))))):
            self.assertEqual([sorted(stop) for stop in ids(fields(places, {1, 2}, budget=90))], [[1], [2], [1, 2]])


class Kept(unittest.TestCase):
    """Between two sittings, and after Done."""

    def test_a_stop_is_written_down_with_what_it_takes_along(self):
        stop = refine.Stop(frozenset({3, 1}), frozenset({2}))
        self.assertEqual(stop.ids(), (1, 3, -2))
        self.assertEqual(refine.stop_of(stop.ids()), stop)

    def test_done_at_a_pick_up_stop(self):
        route = fields(TakenAlong.PLACES, {1}, budget=60)
        first = route["stops"][0]
        now = Sitting(seen=5).ticked(first, 1000.0)
        self.assertEqual((now.taken, now.done, now.worked, now.gained), ((2,), (), (), 0))
        self.assertEqual(read(now.saved(), 5, 1060.0).taken, (2,))
        self.assertEqual(read(now.saved(), 6, 1060.0).taken, ())            # logged out: the game's own record has it
        for damaged in (None, 7, ["x"]):
            self.assertEqual(read({**now.saved(), "taken": damaged}, 5, 1060.0).taken, ())
        for stop in route["stops"][1:]:
            now = now.ticked(stop, 1000.0)
        self.assertEqual((now.taken, sorted(now.done)), ((), [1, 2]))

    def test_the_rest_goes_on_as_planned(self):
        planned = refine.outline(fields(TakenAlong.PLACES, {1}, budget=60)["stops"])
        left = fields(TakenAlong.PLACES, {1, 2}, budget=60, planned=tuple(stop.ids() for stop in planned[1:]))
        self.assertEqual([sorted(stop) for stop in ids(left)], [sorted(stop.quests) for stop in planned[1:]])


class OnThePage(unittest.TestCase):
    def setUp(self):
        self.route = fields(TakenAlong.PLACES, {1}, budget=60)

    def test_contents(self):
        self.assertEqual(routeui.contents(self.route["stops"][0]), "1 quest to pick up")
        both = {**self.route["stops"][1], "quests": [*self.route["stops"][1]["quests"], *self.route["stops"][0]["quests"]]}
        self.assertRegex(routeui.contents(both), r"^\d quests? and 1 to pick up · ")

    def test_where_it_is_done(self):
        stops = self.route["stops"]
        visits = routeui.Visits(stops)
        at = next(n for n, stop in enumerate(stops, 1) if n > 1 and 2 in [q["id"] for q in stop["quests"]])
        self.assertEqual((visits.taken, visits.done[2], visits.handed_in[2]), ({2: 1}, at, len(stops)))
        parts = []
        routeui.quests(parts, stops[0], None, visits)
        text = "".join(part[0] for part in parts)
        self.assertIn("Pick up Quest 2", text)
        self.assertIn(f"do it at stop {at}", text)

    def test_in_the_to_do_list(self):
        self.assertIn("Pick up 1 quest", str(nextsteps.line("Anna", 0, self.route["stops"][0], lambda *_args: None)))


if __name__ == "__main__":
    unittest.main()
