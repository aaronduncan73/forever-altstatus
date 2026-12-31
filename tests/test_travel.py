"""travel.py: journeys over flights, boats and the walking network, with
made-up addon files in OpenMap's and the Dungeon Journal's formats."""
from collections import defaultdict
import tempfile
from types import SimpleNamespace
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch

from forever_app.maps import outdoor, travel
from forever_altstatus.journeys import search
from tests.drawn import draw_map

FLIGHTS = '''ns.MapFlights = {
	nodes = {
		[1] = { "Harbour, Westland", 0, 0.0, 0.0, 1 },
		[2] = { "Capital, Westland", 0, 3000.0, 0.0, 1 },
		[3] = { "Fort, Westland", 0, 0.0, -400.0, 2 },
		[4] = { "Isle, Eastland", 1, 0.0, 0.0, 3 },
	},
	paths = {
		{ 2, 1, 3000, 50, { 3000, 0, 0, 0 } },
		{ 1, 2, 3000, 50, { 0, 0, 3000, 0 } },
	},
}
'''

PLACES = '''ns.MapPlaces = {
	instances = {
		{ 1, -1500.0, 0.0, { { 900, "Dragon Den", true, 60, 60 } } },
		{ nil, 0.5, 0.5, { { 901, "Middle Hole", false, 10, 20 } }, map = 9001 },
	},
	unplaced = {
	},
	transports = {
		{ "boat", "Harbour - Isle", 0, 100.0, 0.0, 1, 100.0, 0.0 },
		{ "boat", "Harbour - Isle", 1, 100.0, 0.0, 0, 100.0, 0.0 },
		{ "zeppelin", "Fort - Isle", 0, 0.0, -450.0, 1, 0.0, -100.0 },
	},
}
'''

EXPLORE = '''ns.MapExplore = {
	achievements = {
		[1] = { 9001, 77 },   -- Explore Westland
	},
	pieces = {
		[77] = {
			["1:1:1:1"] = { 1, { 5 }, 0.5000, 0.2500, "AAAA" },   -- Old Mill
		},
	},
}
'''

# Continent 1: a straight road of three nodes from the isle south to the den.
WALKNET = '''local FDJ = _G.ForeverDungeonJournal_NS
FDJ.WALKNET = {
    [1] = {
        mesh = 3,
        nodes = {
            "100 0 -700 0 -1500 0 ",
        },
        edges = {
            "1 2 800 800 15 2 3 800 800 15 ",
        },
    },
}
FDJ.WALKGRIDS = {
}
FDJ.WALKNET_CLOSED = {
}
'''

ZONES = {9001: ("Westland", (0, -2000.0, -2000.0, 4000.0, 2000.0)),
         9002: ("Eastland", (1, -2000.0, -1000.0, 1000.0, 1000.0))}


class TravelTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        for patcher in (patch.dict(outdoor.ZONES, ZONES),
                        patch.object(outdoor, "TERRAIN", Path(self.dir.name) / "no-terrain")):
            patcher.start()
            self.addCleanup(patcher.stop)
        travel._cache.clear()
        base = Path(self.dir.name) / "OpenMap/Data/Forever"
        base.mkdir(parents=True)
        (base / "FlightData.lua").write_text(FLIGHTS)
        (base / "Places.lua").write_text(PLACES)
        (base / "Explore.lua").write_text(EXPLORE)
        fdj = Path(self.dir.name) / "ForeverDungeonJournal/Data"
        fdj.mkdir(parents=True)
        (fdj / "WalkNet.lua").write_text(WALKNET)
        self.om = travel.OpenMap(self.dir.name)
        self.nets = travel.walknets(self.dir.name)

    def test_reads_openmap(self):
        self.assertEqual(len(self.om.nodes), 4)
        self.assertEqual(len(self.om.paths), 2)
        self.assertEqual(self.om.paths[0][3], [(3000.0, 0.0), (0.0, 0.0)])
        self.assertEqual(len(self.om.transports), 3)
        self.assertEqual([i[0] for i in self.om.instances], ["Dragon Den", "Middle Hole"])
        self.assertEqual(self.om.instances[1][1], (0, 1000.0, 0.0))
        self.assertEqual(self.om.subzones, [("Old Mill", 9001, (0, 2500.0, 0.0))])
        self.assertEqual(self.om.find("old mill"), (0, 2500.0, 0.0))
        self.assertEqual(self.om.find("Capital"), (0, 3000.0, 0.0))
        self.assertEqual(self.om.place_name((0, 50.0, 0.0)), "Harbour")
        self.assertFalse(travel.OpenMap(None, bundled=self.dir.name + "/none"))

    def test_bundled_copy_is_used_without_the_addon(self):
        travel._cache.clear()
        om = travel.OpenMap(None)
        self.assertEqual(om.source, travel.BUNDLED)
        self.assertGreater(len(om.nodes), 50)
        self.assertGreater(len(om.transports), 10)
        self.assertTrue(any(name == "Onyxia's Lair" for name, *_ in om.instances))

    def test_positions(self):
        self.assertEqual(travel.to_world(9001, 0.5, 0.5), (0, 1000.0, 0.0))
        self.assertEqual(travel.to_zone(9001, 0, 1000.0, 0.0), (0.5, 0.5))
        self.assertEqual(travel.zone_at(1, 0, 0), 9002)
        self.assertEqual(travel.compass((0, 0, 0), (0, 100, -100)), "north-east")
        self.assertEqual(travel.compass((0, 0, 0), (0, -100, 0)), "south")

    def test_walknet_route(self):
        net = self.nets[1]
        found = net.route(3, (100, 0), (-1500, 0))
        self.assertIsNotNone(found)
        total, line = found
        self.assertAlmostEqual(total, 1600, delta=1)
        self.assertEqual(line[0], (100, 0))
        self.assertEqual(line[-1], (-1500, 0))
        self.assertIsNone(net.route(3, (100, 0), (9000, 9000)))

    def test_alliance_flies_then_sails_then_walks(self):
        start = (0, 3000.0, 0.0)
        goal = (1, -1500.0, 0.0)
        journey = travel.plan(self.om, start, goal, side=1, level=60, nets=self.nets,
                              start_label="Capital")
        kinds = [leg["kind"] for leg in journey["legs"]]
        self.assertEqual(kinds[0], "fly")
        self.assertIn("boat", kinds)
        self.assertNotIn("zeppelin", kinds)       # its dock is the Horde fort's
        last = journey["legs"][-1]
        self.assertEqual(last["kind"], "walk")
        self.assertIn("path", last)
        self.assertAlmostEqual(last["yards"], 1600, delta=1)
        lines = travel.describe(self.om, journey, "Dragon Den")
        self.assertTrue(lines[0].startswith("Fly from Capital to Harbour."))
        self.assertTrue(any("Take the boat" in line for line in lines))
        self.assertIn("south to Dragon Den", lines[-1])

    def test_flying_through_beats_an_earlier_arrival_on_foot(self):
        """Reaching B on foot first must not hide the cheaper flight that carries on through it."""
        points = {"S": (0, 0, 0), "G": (0, 9, 0), ("f", 1): (0, 1, 0), ("f", 2): (0, 2, 0), ("f", 3): (0, 3, 0)}

        def fly(seconds):
            return seconds + 20, dict(kind="fly", yards=1, seconds=seconds + 20, estimated=False)

        def walk(seconds):
            return seconds, dict(kind="walk", yards=100 * seconds)

        def journey(*edges, reach=None):
            graph = SimpleNamespace(points=points, labels=dict.fromkeys(points, ""), speed=100, fields={}, nets={},
                                    rules=SimpleNamespace(take_off=20), edges=defaultdict(list), guesses={})
            for src, dst, (seconds, leg) in edges:
                graph.edges[src].append((dst, seconds, leg))
            return search.result(graph, None, [], reach)

        a, b, c = ("f", 1), ("f", 2), ("f", 3)
        through = [("S", a, walk(1)), (a, b, fly(50)), (b, c, fly(60)), (c, "G", walk(0))]
        found = journey(*through, ("S", b, walk(65)))
        self.assertEqual((found["seconds"], found["legs"][1]["src"]), (131, a))
        self.assertEqual(journey(*through, ("S", b, walk(40)))["legs"][1]["src"], b)    # 120 s: walking still wins
        reach = {}
        journey(*through, ("S", b, walk(65)), reach=reach)
        self.assertEqual(sorted(cost for _spot, cost, _worth in reach[0]), [0, 1, 65, 131])

    def test_horde_takes_zeppelin(self):
        journey = travel.plan(self.om, (0, -10.0, -400.0), (1, -1500.0, 0.0), side=2, level=20,
                              nets=self.nets)
        kinds = [leg["kind"] for leg in journey["legs"]]
        self.assertIn("zeppelin", kinds)
        self.assertNotIn("fly", kinds)            # both flight points are Alliance-only or too far

    def test_no_way(self):
        self.assertIsNone(travel.plan(self.om, None, (1, 0, 0)))
        self.assertIsNone(travel.plan(travel.OpenMap(None, bundled=self.dir.name + "/none"),
                                      (0, 0, 0), (1, 0, 0)))

    def test_focus_narrows_big_zones_only(self):
        small = (0, 0, 0, 5000, 5000)
        self.assertEqual(travel.focus(small, [(0, 100, 100)]), small)
        big = (0, 0, 0, 10000, 10000)
        c, s, e, n, w = travel.focus(big, [(0, 9900, 9900)])
        self.assertEqual((n, w), (10000, 10000))
        self.assertEqual((n - s, w - e), (4500, 4500))

    def test_clean_map_needs_no_terrain(self):
        try:
            import_module("PIL")
        except ImportError:
            self.skipTest("Pillow unavailable")
        clean = draw_map(self.dir.name, self.om, 9001, 300)
        self.assertEqual(clean.size, (300, 450))
        # Asking for terrain without OpenMap's tiles falls back to the clean map.
        self.assertEqual(draw_map(self.dir.name, self.om, 9001, 300, style="terrain").size,
                         (300, 450))
        empty = travel.OpenMap(None, bundled=self.dir.name + "/none")
        self.assertIsNone(draw_map(self.dir.name, empty, 9001, 300))

    def test_game_fallback_and_entrance_position(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        maps = Mock()
        maps.render_bounds.return_value = Image.new("RGBA", (300, 450), "white")
        goal = travel.to_world(9001, 0.25, 0.6)
        image = draw_map(self.dir.name, self.om, 9001, 300, goal=goal, goal_name="Cave",
                                style="game", game_maps=maps)
        self.assertEqual(image.info["map_style"], "game")
        self.assertEqual(image.getpixel((75, 270))[:3], (255, 220, 82))
        maps.render_bounds.side_effect = ValueError("Unknown layout")
        with patch("forever_app.program.errlog.note") as note:
            fallback = draw_map(self.dir.name, self.om, 9001, 300,
                                       style="game", game_maps=maps)
        self.assertEqual(fallback.info["map_style"], "clean")
        note.assert_called_once()

    def test_bundled_terrain(self):
        try:
            import_module("PIL")
        except ImportError:
            self.skipTest("Pillow unavailable")
        with patch.object(outdoor, "TERRAIN", outdoor._terrain()):
            self.assertTrue(outdoor.terrain_available(None))
            image = outdoor.render(None, 1445, 200)       # Dustwallow Marsh, no addon
            self.assertIsNotNone(image)
            self.assertEqual(image.width, 200)

    def test_outline_decoding(self):
        loops = travel.outline(9001, "AAAA//// AAAA////")
        self.assertEqual(len(loops), 0)          # two-point loops are dropped
        loops = travel.outline(9001, "AAAA//AA////")
        self.assertEqual(len(loops), 1)
        (c, X, Y) = loops[0][0]
        self.assertEqual(c, 0)
        self.assertAlmostEqual(Y, 2000 - (-0.125) * 4000)   # x = -0.125 of the zone

    def test_draw_labels_on_terrain(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        base = Path(self.dir.name) / "OpenMap/Media/Textures/Forever/MapMiniLOD"
        base.mkdir(parents=True)
        for col in range(5, 12):
            for row in range(5, 12):
                Image.new("RGB", (256, 256), (60, 90, 40)).save(base / f"1_4_{col}_{row}.tga")
        journey = travel.plan(self.om, (0, 3000.0, 0.0), (1, -1500.0, 0.0), side=1,
                              nets=self.nets)
        image = draw_map(self.dir.name, self.om, 9002, 400, goal=(1, -1500.0, 0.0),
                                goal_name="Dragon Den", journey=journey, side=1, style="terrain")
        self.assertEqual(image.width, 400)
        colours = {image.getpixel((x, y))[:3] for x in range(0, 400, 3) for y in range(0, image.height, 3)}
        self.assertIn((56, 232, 255), colours)   # the cyan walk
        self.assertIn((255, 220, 82), colours)   # the gold entrance


class InnNames(unittest.TestCase):
    def test_a_hearthstone_that_names_its_inn_leads_to_the_town(self):
        om = travel.OpenMap(None)
        self.assertIsNotNone(om.find("Kharanos"))
        self.assertEqual(om.find("Thunderbrew Distillery"), om.find("Kharanos"))


if __name__ == "__main__":
    unittest.main()
