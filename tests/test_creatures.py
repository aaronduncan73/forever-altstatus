"""Hostile creatures along a way: who notices whom, what that costs, and which creatures the maps are drawn from."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.maps import creatures, travel, walknet
from forever_altstatus.journeys.creatures import FARTHEST, noticed
from forever_altstatus.journeys.hazards import CIRCLE, Guard, Rule
from tests.test_hazards import planned, walked
from tests.test_route_edit import network
from tools import make_creatures

OGRE = 40, False, (0, 0, 500)               # on the straight path of network(), clear of the road round it
HILL = Rule("hill", "Ogres", CIRCLE, 0, ((0, 500),), 60)
STRAIGHT, ROUND = 1000, 1600


class Noticing(unittest.TestCase):
    def test_a_creature_notices_the_weaker_ones_from_further_away(self):
        # For each step: the highest level that is so much weaker and is still noticed.
        self.assertEqual(noticed(30, False, 3), (35, 27, 24, 20))
        self.assertEqual(noticed(30, False, 20), (30, 27, 24, 20))
        self.assertEqual(noticed(30, False, 30), (20, 20, 20, 20))
        self.assertEqual(noticed(30, False, FARTHEST + 1), (0, 0, 0, 0))

    def test_an_elite_counts_as_four_levels_stronger(self):
        self.assertEqual(noticed(30, True, 3), (39, 31, 28, 24))
        self.assertEqual(noticed(63, True, 3), (60, 60, 60, 57))
        self.assertEqual(noticed(3, False, 20), (3, 0, 0, 0))


class Ways(unittest.TestCase):
    """The network of the route editor, with ogres on its straight path."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = patch.object(creatures, "ROOT", Path(folder.name))
        root.start()
        self.addCleanup(root.stop)
        for kept in (creatures.picture, creatures._strength):       # other tests look at the real creatures
            kept.cache_clear()
            self.addCleanup(kept.cache_clear)
        self.nets = {0: network()}

    def stand(self, *found, friends=""):
        for group in ("", "A", "H"):
            make_creatures.painted(0, found if group == friends else ()).save(creatures.ROOT / f"0{group}.png", compress_level=1)

    def test_a_weak_character_goes_round_and_a_strong_one_straight_on(self):
        self.stand(OGRE)
        found = {level: walked(creatures.wary(self.nets, 1, level)) for level in (20, 30, 45, 60)}
        self.assertEqual(found, {20: ROUND, 30: ROUND, 45: STRAIGHT, 60: STRAIGHT})

    def test_without_a_level_or_a_map_the_ways_stay_as_they_are(self):
        self.stand(OGRE)
        self.assertIs(creatures.wary(self.nets, 1, None)[0], self.nets[0])
        beyond = {7: network()}
        self.assertIs(creatures.wary(beyond, 1, 20)[7], beyond[7])

    def test_only_the_other_side_fears_the_guards(self):
        self.stand(OGRE, friends="H")
        self.assertEqual([walked(creatures.wary(self.nets, side, 20)) for side in (1, 2, 3)], [ROUND, STRAIGHT, STRAIGHT])

    def test_danger_is_weighed_and_never_shown_as_time(self):
        self.stand(OGRE)
        only = {0: network(closed={(4, 5)})}            # no way round
        calm, feared = planned(only), planned(creatures.wary(only, 1, 20))
        self.assertGreater(feared["legs"][0]["toll"], 100)
        self.assertNotIn("toll", calm["legs"][0])
        for journey in (calm, feared):
            self.assertEqual((round(journey["legs"][0]["yards"]), journey["seconds"]), (STRAIGHT, STRAIGHT / journey["speed"]))

    def test_the_players_own_hazards_count_beside_the_creatures(self):
        self.stand(OGRE)
        guard = {0: Guard((HILL,))}
        for level, way in ((20, ROUND), (60, ROUND)):       # the hazard is for every level
            self.assertEqual(walked(creatures.wary(walknet.guarded(self.nets, guard), 1, level)), way)
        only = {0: network(closed={(4, 5)})}
        both, hazard = (planned(nets)["legs"][0]["toll"] for nets in (
            creatures.wary(walknet.guarded(only, guard), 1, 20), walknet.guarded(only, guard)))
        self.assertGreater(both, hazard + 100)


class Bundled(unittest.TestCase):
    """data/creatures as it is shipped."""

    def price(self, spot, side, level):
        image = creatures.picture(spot[0], side)
        assert image
        return sum(value >= level for value in image.getpixel(tuple(map(int, creatures.cell(*spot)))))

    def test_every_side_has_a_map_of_both_continents(self):
        for continent in (0, 1):
            for side in (1, 2, 3):
                found = creatures.picture(continent, side)
                self.assertEqual(found and found.size, creatures.size(continent))
        self.assertIsNone(creatures.picture(2991, 1))

    def test_flight_masters_stand_on_safe_ground(self):
        om = travel.OpenMap(None)
        feared = {(name, side) for side in (1, 2) for _, name, spot, _ in om.flight_points(side)
                  if spot[0] in (0, 1) and self.price(spot, side, 1)}
        self.assertEqual(feared, set())

    def test_stronger_ground_costs_a_weak_character_more(self):
        orcs = travel.to_world(1433, .685, .59)         # Stonewatch Keep in Redridge
        prices = [self.price(orcs, 1, level) for level in (10, 20, 30, 60)]
        self.assertEqual((prices[0], prices[-1]), (4, 0))
        self.assertEqual(prices, sorted(prices, reverse=True))


class Listed(unittest.TestCase):
    """Which creatures of Questie's lists count."""
    TOWN = 1, "Town", travel.to_world(1429, .10, .20), 1       # beside the first places

    def places(self, number, count=12, zones=(12,), town=(), **npc):
        fields = {5: 30, 6: 0, 12: 14, **{int(key[1:]): value for key, value in npc.items()}}
        db = SimpleNamespace(npc_meta=[f"Npc-{number}-S"], npc=lambda _: fields,
                             npc_spawns=lambda _: [(zone, 10 + n, 20) for zone in zones for n in range(count)],
                             zone_names=lambda: {12: "Elwynn Forest", 40: "Westfall", 10: "Duskwood", 44: "Redridge Mountains",
                                                 41: "Deadwind Pass"})
        om = SimpleNamespace(flight_points=lambda side: [self.TOWN] if side in town else [])
        return len(list(make_creatures.standing(db, om)))

    def test_friends_of_both_sides_and_unknown_levels_are_left_out(self):
        self.assertEqual(self.places(300), 12)
        self.assertEqual([self.places(300, f13="AH"), self.places(300, f5=9999), self.places(300, f5=None)], [0, 0, 0])
        self.assertEqual(self.places(300, f13="A"), 12)

    def test_one_of_unknown_side_counts_only_as_a_creature_of_forever_out_in_the_open(self):
        self.assertEqual(self.places(264079, f12=None), 12)
        self.assertEqual(self.places(30028, f12=None), 0)                               # from another version of the game
        self.assertEqual(self.places(264079, count=11, f12=None), 0)                    # somebody in a town
        self.assertEqual(self.places(264079, zones=(12, 40, 10, 44, 41), f12=None), 0)  # somebody's companion
        self.assertEqual(self.places(264079, f12=None, f15=2), 0)                       # has a quest
        self.assertEqual(self.places(264079, count=1, f12=None, f13="H"), 1)            # its side is known after all

    def test_a_town_is_safe_for_those_who_fly_there(self):
        every, own, foes = (self.places(300, town=(1,), f13=friends) for friends in ("", "H", "A"))
        self.assertLess(every, 12)
        self.assertEqual((own, foes), (every, 12))


if __name__ == "__main__":
    unittest.main()
