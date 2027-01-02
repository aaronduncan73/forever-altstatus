"""The walk inside a stop of What next?, and the start of an evening (invented quests)."""
import math
import unittest
from unittest.mock import patch

from forever_altstatus.quests import evenings, handins, refine, rounds, routes
from tests.test_route_rules import Land, ids, plan, quest

GIVER, FIELD, TOWN = (10, 10), (10, 30), (12, 10)


def entry(number, where, do=None, end=None, *, zone=1, way=0.0, **more):
    places = {kind: spot and (zone, *spot) for kind, spot in (("do", do), ("end", end))}
    return {"id": number, "status": "take", "ready": False, "later": False, "where": where, "places": places, "way": way, "minutes": 5 + way, **more}


def stop(*quests):
    return {"zone_id": 1, "x": 10, "y": 10, "quests": list(quests)}


def straight(place, hub):
    return math.dist(place[1:3], (hub["x"], hub["y"]))


class Walk(unittest.TestCase):
    def test_there_and_back(self):
        self.assertEqual(rounds.walk(stop(entry(1, GIVER, FIELD, GIVER)), straight), 40)

    def test_quests_that_go_the_same_way_share_it(self):
        both = stop(entry(1, GIVER, FIELD, GIVER), entry(2, GIVER, FIELD, GIVER))
        self.assertEqual(rounds.walk(both, straight), 40)

    def test_everybody_at_the_stop_is_visited(self):
        """The second quest is given 12 off, on the other side."""
        self.assertEqual(rounds.walk(stop(entry(1, GIVER, FIELD, GIVER), entry(2, (10, -2))), straight), 52)

    def test_what_is_far_off_is_left_to_the_ways_that_lead_there(self):
        other = entry(1, GIVER, FIELD, GIVER, zone=2)
        self.assertEqual(rounds.places(other, stop(other)), [GIVER])
        later = entry(1, GIVER, FIELD, (90, 90), later=True)
        self.assertEqual(rounds.places(later, stop(later)), [GIVER, FIELD])

    def test_a_hand_in_and_an_unknown_place(self):
        self.assertEqual(rounds.walk(stop(dict(entry(1, GIVER), places=None, ready=True)), straight), 0)
        self.assertEqual(rounds.walk(stop(entry(1, None)), straight), 0)
        self.assertEqual(rounds.walk(stop(entry(1, None, FIELD, GIVER)), straight), 20)

    def test_a_round_is_short(self):
        """Four fields around a town: near the best round of 80, and not 160 for each by itself."""
        quests = [[TOWN, (12 + dx, 10 + dy), TOWN] for dx, dy in ((0, 20), (5, 20), (10, 20), (15, 20))]
        self.assertLessEqual(rounds.length(TOWN, quests, math.dist), 62)

    def test_each_step_comes_after_the_one_before(self):
        """The hand-in is on the way out, but there is nothing to hand in yet."""
        self.assertEqual(rounds.length((0, 0), [[(0, 0), (20, 0), (10, 0)]], math.dist), 30)


class Shares(unittest.TestCase):
    def test_it_takes_the_place_of_what_each_was_given(self):
        near, far = entry(1, GIVER, TOWN, GIVER, way=2.0), entry(2, GIVER, FIELD, GIVER, way=18.0)
        hub, known = stop(near, far), {}
        rounds.share(hub, straight, known)
        walk, = known.values()
        self.assertAlmostEqual(near["minutes"] + far["minutes"], 10 + walk)
        self.assertAlmostEqual(far["minutes"] - 5, walk * .9)

    def test_givers_without_a_way_of_their_own_share_it_evenly(self):
        one, two = entry(1, GIVER), entry(2, (10, 14))
        rounds.share(stop(one, two), straight, {})
        self.assertEqual((one["minutes"], two["minutes"]), (7, 7))

    def test_a_stop_is_walked_through_once(self):
        asked, known = [], {}

        def estimate(place, hub):
            asked.append(place)
            return straight(place, hub)
        for _ in range(2):
            rounds.share(stop(entry(1, GIVER, FIELD, GIVER)), estimate, known)
            asked, before = [], asked
        self.assertTrue(before == [] and len(known) == 1)
        rounds.share(stop(entry(1, GIVER, FIELD, GIVER, status="log")), estimate, known)
        self.assertEqual(len(known), 2)


class Evenings(unittest.TestCase):
    def test_a_scattered_stop_takes_longer(self):
        """The work of two quests is 10 minutes off, on opposite sides of the town."""
        class Wide(Land):
            def estimate(self, pos, hub, journey=None):
                return straight(pos, hub) if pos and pos[0] == hub["zone_id"] else 5
        land = Wide({1: ({}, {"start": (1, 50, 50), "do": (1, 50, 60), "end": (1, 50, 50)}),
                     2: ({}, {"start": (1, 50, 50), "do": (1, 50, 40), "end": (1, 50, 50)})}, {})
        known = routes.RouteQuests(land.records, {}, {1, 2}, set(), set(), set())
        options = routes.RouteOptions(20, None, {}, routes.Time(), None)
        with patch.object(refine.Refiner, "refine", lambda *_args: None):          # or they would be picked up first
            first, = routes.QuestRoute(land, options, known, routes.Journey.bind(land.estimate, None)).plan((1, 50, 50), {})["stops"]
        self.assertEqual(handins.walk(land.quest_places(1), land.estimate), 10)     # half of there and back, as if others went along
        self.assertAlmostEqual(first["minutes"], 1 + 40 + 2 * .2)

    def test_every_likely_start_is_followed_to_its_end(self):
        """Even where the search keeps one route at a time, and the better start looks worse until the next stop."""
        places = {1: quest(1, 50, 50, xp=100), 2: quest(6, 50, 50, xp=9000, zone=6, pre_any=[1]), 4: quest(4, 50, 50, xp=1000)}
        with patch.object(evenings, "KEPT", 1):
            self.assertEqual(ids(plan(places, {6: 1}, active={1, 4}, counted={2}, follow={1: [2]}, budget=14)), [[1], [2]])

    def test_the_others_are_tried_as_the_first_stop(self):
        stops = [{"quests": [{"id": 1}, {"id": 2}]}, {"quests": [{"id": 3}]}, {"quests": [{"id": 4}]}]
        self.assertEqual(evenings.other_starts(evenings.Draft(None, None, stops)), [[[3], [1, 2], [4]], [[4], [1, 2], [3]]])


if __name__ == "__main__":
    unittest.main()
