"""Walks between zones: the Dungeon Journal's paths, the names of the zones, and the words for a way."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.maps import outdoor, travel, walknet, zoneborders
from forever_app.quests import questiedb
from forever_altstatus.journeys.tracks import Track
from tests.test_hazards import planned

# Two continents, as the Dungeon Journal 3.0.15 writes them. The second has a field that older versions didn't have.
PATHS = '''FDJ.WALKNET = {
    [0] = {
        mesh = 3,
        nodes = {
            "0 0 0 500 ",
            "0 1000 ",
        },
        edges = {
            "1 2 500 500 15 2 3 500 500 15 ",
        },
    },
    [1] = {
        mesh = 14321, meshEnd = 15759,
        nodes = { "10 20 30 40 " },
        edges = { "1 2 28 28 15 " },
    },
}
FDJ.WALKGRIDS = {
}
FDJ.WALKNET_CLOSED = {
    [0] = { "3 2" },
}
'''

ELWYNN, DEADWIND, DUSKWOOD, SWAMP, RIVERGLADES = 1429, 1430, 1431, 1435, 2548


class Paths(unittest.TestCase):
    def test_every_continent_is_read_whatever_other_fields_it_has(self):
        nets = walknet.parse(PATHS)
        self.assertEqual(sorted(nets), [0, 1])
        self.assertEqual((nets[1].X, nets[1].Y), ([None, 10, 30], [None, 20, 40]))
        self.assertEqual([(net.A, net.B) for net in nets.values()], [([1], [2]), ([1], [2])])       # 2 to 3 is closed

    def test_no_path_is_shorter_than_the_straight_line(self):
        self.assertAlmostEqual(walknet.parse(PATHS)[1].L[0], 800 ** .5)     # the file says 28


RIVER = '''FDJ.WALKNET = {
    [0] = {
        nodes = { "0 0 0 -100 0 -200 0 -300 " },
        edges = { "1 2 100 80 15 2 3 100 250 15 3 4 100 100 15 " },
    },
}
FDJ.WALKGRIDS = {
}
FDJ.WALKWATER = {
    [0] = { x0 = -50.0000, y0 = -300.0000, rows = {
        "", "4",
    } },
}
'''


class Crossings(unittest.TestCase):
    """A road to the east, 100 yards of water, and open ground behind it."""

    def walk(self, net, border=-150):
        with patch.object(zoneborders, "zone_of", lambda spot: ELWYNN if spot[2] > border else DUSKWOOD):
            return planned({0: net}, (0, 0), (0, -300))["legs"][0]

    def test_the_map_of_the_water_is_read(self):
        water = walknet.parse(RIVER)[0].water
        self.assertEqual([water.wet(0, y) for y in (-50, -110, -150, -190, -210)], [False, True, True, True, False])
        self.assertFalse(water.wet(99999, -150) or water.wet(-99999, -150) or water.wet(0, -99999))
        self.assertIsNone(walknet.parse(PATHS)[0].water)            # an older version of the addon

    def test_water_between_two_zones_is_noted(self):
        net = walknet.parse(RIVER)[0]
        self.assertEqual(self.walk(net)["water"], [((0, -100), (0, -200))])
        self.assertNotIn("water", self.walk(net, border=-9999))     # a pier or a lake, and nobody leaves the zone

    def test_a_bridge_or_a_slope_is_no_crossing(self):
        for edges in (RIVER.replace("2 3 100 250", "2 3 100 80"), RIVER.replace('"", "4"', '"", "A"')):
            self.assertNotIn("water", self.walk(walknet.parse(edges)[0]))

    def test_the_ground_that_somebody_walked_can_be_water(self):
        """Their recording says that it is a way, and not how wet it was."""
        net = walknet.parse(RIVER.replace("2 3 100 250 15 ", ""))[0]
        track = Track("t", "Across", 0, ((0, -100), (0, -150), (0, -200)))
        self.assertEqual(self.walk(travel._tracked(net, (track,)))["water"], [((0, -100), (0, -200))])


class Believable(unittest.TestCase):
    """A way of 4,000 yards between two places that are 500 yards apart."""

    def walk(self, border):
        spots = {1: (0, 0), 2: (1750, 0), 3: (1750, 500), 4: (0, 500)}
        net = walknet.WalkNet([None, *(x for x, _ in spots.values())], [None, *(y for _, y in spots.values())],
                              [(1, 2, 1750, 1750, 15), (2, 3, 500, 500, 15), (3, 4, 1750, 1750, 15)])
        with patch.object(zoneborders, "zone_of", lambda spot: ELWYNN if spot[2] < border else DUSKWOOD):
            return planned({0: net}, (0, 0), (0, 500))["legs"][0]

    def test_between_two_zones_the_way_round_the_mountains_is_believed(self):
        leg = self.walk(border=250)
        self.assertEqual(leg["yards"], 4000)
        self.assertIn((1750, 250), [((ax+bx)/2, (ay+by)/2) for (ax, ay), (bx, by) in zip(leg["path"], leg["path"][1:])])

    def test_within_a_zone_it_means_that_a_path_is_missing(self):
        leg = self.walk(border=9999)
        self.assertEqual(leg["yards"], 500 * travel.DETOUR)
        self.assertNotIn("path", leg)


class Words(unittest.TestCase):
    """Zones side by side from west to east: Y grows to the west, X to the north."""
    BORDERS = (-1000, ELWYNN), (-2000, DEADWIND), (-3000, SWAMP), (-9999, RIVERGLADES)

    def heading(self, *path, goal=None, known=True):
        leg = dict(kind="walk", start=(0, *path[0]), end=(0, *path[-1]), **({"path": path} if known else {}))
        zone = patch.object(zoneborders, "zone_of", lambda spot: next(zone for edge, zone in self.BORDERS if spot[2] > edge))
        with zone:
            return travel.heading(leg, goal)

    def test_the_zones_on_the_way_are_named(self):
        self.assertEqual(self.heading((0, -100), (0, -2500), goal="Swamp of Sorrows"),
                         "east through Deadwind Pass to Swamp of Sorrows")
        self.assertEqual(self.heading((0, -1100), (0, -2100), (900, -2900), (1500, -3500), goal="Riverglades"),
                         "east to Swamp of Sorrows, then north-east to Riverglades")
        self.assertEqual(self.heading((0, -500), (0, -1100), (2000, -1200)), "east to Deadwind Pass, then north")

    def test_a_corner_that_the_way_only_touches_is_left_out(self):
        self.assertEqual(self.heading((0, -1500), (0, -950), (100, -950), (100, -1500), (100, -2500), goal="Swamp of Sorrows"),
                         "east to Swamp of Sorrows")

    def test_one_zone_needs_only_the_direction(self):
        self.assertEqual(self.heading((0, -100), (500, -100)), "north")
        self.assertEqual(self.heading((0, -100), (500, -100), goal="Elwynn Forest"), "north to Elwynn Forest")

    def test_a_stop_keeps_the_zone_it_names(self):
        """Flame Crest is in Burning Steppes, and the borders count it to Badlands."""
        self.assertEqual(self.heading((0, -100), (0, -1500), (300, -2100), goal="Deadwind Pass"), "east to Deadwind Pass")
        self.assertEqual(self.heading((0, -1100), (0, -2500), goal="Deadwind Pass"), "east to Deadwind Pass")

    def test_without_a_known_path_only_the_ends_are_named(self):
        self.assertEqual(self.heading((0, -100), (0, -2500), known=False), "east to Swamp of Sorrows")
        self.assertEqual(self.heading((0, -100), (0, -900), known=False), "east")

    def test_a_way_over_water_has_the_place_where_it_begins(self):
        """The road out of Swamp of Sorrows leads to Redridge, and somebody followed it."""
        spots = [travel.to_world(*spot) for spot in ((DUSKWOOD, .776, .444), (DEADWIND, .5, .4), (SWAMP, .3, .5), (SWAMP, .705, .11),
                                                     (SWAMP, .739, .034), (SWAMP, .732, -.012), (RIVERGLADES, .63, .78))]
        path = [spot[1:] for spot in spots]
        leg = dict(kind="walk", start=spots[0], end=spots[-1], path=path, water=[(path[4], path[5])], yards=5470, seconds=560,
                   src="S", dst="G", **{"from": "Darkshire"})
        om, journey = SimpleNamespace(subzones=(), place_name=lambda *_: ""), dict(legs=[leg], kinds={})
        self.assertEqual(travel.describe(om, journey, "Riverglades", compact=True),
                         ["Head east through Deadwind Pass to Swamp of Sorrows, north-east to 74,3, north across the water to "
                          "Riverglades, then north-east."])
        self.assertIn("(about 5,470 yards, crossing the water north of 74,3 in Swamp of Sorrows)",
                      travel.describe(om, journey, "Riverglades")[0])
        nearby = dict(leg, start=spots[3], path=path[3:])
        self.assertEqual(travel.heading(nearby, "Riverglades"),
                         "north-east to 74,3, north across the water to Riverglades, then north-east")
        self.assertEqual(travel.heading(dict(leg, start=spots[4], path=path[4:]), "Riverglades"),
                         "north across the water to Riverglades, then north-east")

    def test_the_place_joins_the_zone_when_the_direction_stays(self):
        spots = [travel.to_world(DEADWIND, .5, .4), travel.to_world(SWAMP, .3, .5), travel.to_world(SWAMP, .7, .5)]
        leg = dict(start=spots[0], end=(0, 0, 0), path=[spot[1:] for spot in spots] + [(0, 0)], water=[(spots[2][1:], (0, 0))])
        with patch.object(zoneborders, "zone_of", lambda spot: {spots[0]: DEADWIND}.get(spot, SWAMP) if spot[1] else RIVERGLADES):
            self.assertTrue(travel.heading(leg, "Riverglades").startswith("east to 70,50 in Swamp of Sorrows, then north"))

    def test_directions_use_them(self):
        path = [(0, -100), (0, -2500)]
        leg = dict(kind="walk", start=(0, *path[0]), end=(0, *path[1]), yards=2400, seconds=300, path=path, src="S", dst="G")
        flight = {**leg, "kind": "fly", "from": "Darkshire", "to": "Lakeshire", "dst": ("f", 1)}
        with patch.object(zoneborders, "zone_of", lambda spot: next(zone for edge, zone in self.BORDERS if spot[2] > edge)):
            lines = [travel.describe(SimpleNamespace(), dict(legs=legs, kinds={}), goal, compact=True) for legs, goal in (
                ([leg], "Swamp of Sorrows"), ([flight, leg], "Swamp of Sorrows"), ([flight, leg], "Riverglades"))]
        self.assertEqual(lines[0], ["Head east through Deadwind Pass to Swamp of Sorrows."])
        self.assertEqual(lines[1], ["Fly from Darkshire to Lakeshire.", "Head east through Deadwind Pass to Swamp of Sorrows."])
        self.assertEqual(lines[2][1], "Head east through Deadwind Pass to Riverglades.")


class Names(unittest.TestCase):
    def test_a_zone_is_found_without_its_apostrophe(self):
        self.assertEqual([outdoor.zone_id(name) for name in ("Un Goro Crater", "Un'Goro Crater", "Shen Dralas", "", None)],
                         [1449, 1449, 2652, None, None])
        self.assertEqual([outdoor.spelled(name) for name in ("Un Goro Crater", "Shen Dralas", "Stonewrought Dam", "Molten Core")],
                         ["Un'Goro Crater", "Shen'dralas", "Stonewrought Dam", "Molten Core"])

    def test_questies_zones_are_named_as_in_the_game(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "zones.lua"
            path.write_text("return {\n  UN_GORO_CRATER = 490,\n  SWAMP_OF_SORROWS = 8,\n  THE_BARRENS = 17,\n}\n")
            with patch.object(questiedb, "addon_file", lambda *_: path):
                self.assertEqual(questiedb.zone_names("saved"), {490: "Un'Goro Crater", 8: "Swamp of Sorrows", 17: "The Barrens"})


if __name__ == "__main__":
    unittest.main()
