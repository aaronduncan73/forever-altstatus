"""Offline schema-2 trail ingestion and street planning. No player data."""
import gc
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import weakref

from forever_app.maps import citystreets as streets
from tools import make_citystreets as make, streetfill
from forever_app.maps import travel
from forever_app.quests.questjourney import Walks


ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-21"
CITY = 1453


def pos(x, y, flags=64, mid=CITY):
    return mid, x, y, flags


def trail(*corners):
    """Subdivide a synthetic course in recorder units (0..10000)."""
    result = [pos(*corners[0])]
    for (x, y), (u, v) in zip(corners, corners[1:]):
        count = max(abs(x-u), abs(y-v))//10
        for i in range(1, count+1):
            result.append(pos(round(x+(u-x)*i/count), round(y+(v-y)*i/count)))
    return result


def rough(*corners, gap=20, flags=0):
    """What the recorder notes without a trail: a corner every `gap` tenths of a second."""
    return "\n".join(["chunk\t0\t1\t100\tAda", "session\t0\tBram"] + [
        f"pos\t{i*gap}\t{CITY}\t{x}\t{y}\t{flags}\t70" for i, (x, y) in enumerate(corners)])


def save(path, *chunks):
    path.write_text("PolestarRecorderDB = {schema=2, chunks={" + ",".join(map(json.dumps, chunks)) + "}}")
    return path


def recorder(path, *walks):
    chunks = []
    for walk in walks:
        lines = ["chunk\t0\t1\t100\tAda", "session\t0\tBram"]
        lines.extend(f"pos\t{i*3}\t{m}\t{x}\t{y}\t{flags}\t70"
                     for i, (m, x, y, flags) in enumerate(walk))
        chunks.append("\n".join(lines))
    return save(path, *chunks)


def world(x, y):
    return travel.to_world(CITY, x/10000, y/10000)


def road(a, b):
    return travel.WalkNet([None, a[0], b[0]], [None, a[1], b[1]], [(1, 2, 400, 400, 15)])


class CityStreets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home / "graphs"
        self.folder.mkdir()
        self.raw = self.home / "sample.lua"
        root = patch.object(streets, "ROOT", self.folder)
        root.start()
        self.addCleanup(root.stop)

    def install(self, files):
        data = make.build(files, DAY)[CITY]
        text = json.dumps(data)
        self.assertNotIn("Ada", text)
        self.assertNotIn("Bram", text)
        (self.folder / "1453.json").write_text(text)
        make.check(self.folder)
        return data

    def test_crossing_files_share_a_junction(self):
        a = recorder(self.raw, trail((4800, 5000), (5200, 5000)))
        b = recorder(self.home/"other.lua", trail((5010, 4800), (5010, 5200)))
        doc = self.install([a, b])
        degrees = [0]*len(doc["nodes"])
        for x, y, _ in doc["edges"]:
            degrees[x] += 1
            degrees[y] += 1
        self.assertIn(4, degrees)
        self.assertLess(len(degrees), 20)
        net = travel.walknets(None)[0]
        self.assertIsNotNone(net.route(1, world(4800, 5000)[1:], world(5010, 5200)[1:]))

    def test_drops_interruptions_teleports_and_short_strays(self):
        for flags in (1, 2, 8, 16, 32, 65, 66, 72, 80, 96):
            self.assertIsNone(make.sample(["pos", "0", "1453", "40", "50", str(flags)]))
        self.assertIsNotNone(make.sample(["pos", "0", "1453", "40", "50", "68"]))
        points = trail((4800, 5000), (4900, 5000)) + [pos(4910, 5000, 65)]
        points += trail((4920, 5000), (5020, 5000)) + trail((9000, 5000), (9100, 5000))
        data = self.install([recorder(self.raw, points, [pos(5010, 5000), pos(5020, 5000)])])
        self.assertEqual(len(data["edges"]), 3)
        self.assertEqual(len(data["nodes"]), 6)
        data["edges"][0][2] = 0
        with self.assertRaises(ValueError):
            streets.validate(data, CITY)

    def test_positions_without_a_trail_make_streets_too(self):
        # 80 units are 14 yards across the map, which takes two seconds.
        line = [(4800+80*i, 5000) for i in range(6)]
        doc = self.install([save(self.raw, rough(*line))])
        self.assertAlmostEqual(sum(e[2] for e in doc["edges"]), 5*.8*17.375, delta=.1)
        for flags in (1, 2, 8, 16, 32):
            with self.assertRaises(ValueError):
                make.build([save(self.raw, rough(*line, flags=flags))], DAY)
        with self.assertRaises(ValueError):         # further than anyone walks in two seconds
            make.build([save(self.raw, rough((4800, 5000), (5000, 5000), (5200, 5000)))], DAY)

    def test_a_trail_is_kept_and_only_added_to(self):
        course = trail((4800, 5000), (5200, 5000))
        alone = make.build([recorder(self.raw, course)], DAY)[CITY]
        beside = save(self.home/"beside.lua", rough(*[(4810+80*i, 5010) for i in range(5)]))
        self.assertEqual(make.build([self.raw, beside], DAY)[CITY], alone)
        turning = save(self.home/"turning.lua", rough((4920, 5010), (5000, 5010), (5000, 5130), (5000, 5250)))
        doc = make.build([self.raw, turning], DAY)[CITY]
        self.assertLessEqual({tuple(p) for p in alone["nodes"]}, {tuple(p) for p in doc["nodes"]})
        (self.folder/"1453.json").write_text(json.dumps(doc))
        yards, _ = travel.walknets(None)[0].route(1, world(5200, 5000)[1:], world(5000, 5250)[1:])
        self.assertAlmostEqual(yards, 2*17.375 + 2.5*11.583, delta=3)

    def test_a_better_walk_replaces_a_cut_corner(self):
        # One walk was noted only before and after the corner, the other at the corner too.
        def step(a, b, tenths):
            return streetfill.step((0, CITY, a), (tenths, CITY, b), 7)
        before, corner, after = (0, 0), (20, 0), (20, 10)
        cut = step(before, after, 43)
        around = [step(before, corner, 29), step(corner, after, 15)]
        self.assertEqual(streetfill.fill([], set(), [cut])[0][0], before)
        self.assertNotIn(corner, streetfill.fill([], set(), [cut])[0])
        points, edges = streetfill.fill([], set(), [cut, *around])
        length = sum(math.dist(points[a], points[b]) for a, b in edges)
        self.assertAlmostEqual(length, 30)      # round the corner, without the short cut

    def test_an_area_without_a_map_ends_a_walk(self):
        line = rough(*[(4800+80*i, 5000) for i in range(6)]).splitlines()
        whole = list(make.background(["\n".join(line)]))
        cut = list(make.background(["\n".join([*line[:5], "zone\t45\t\t\t\tDeeprun Tram", *line[5:]])]))
        self.assertEqual((len(whole), len(cut)), (5, 4))
        same = list(make.background(["\n".join([*line[:5], f"zone\t45\t{CITY}\t1\t1\tHere", *line[5:]])]))
        self.assertEqual(same, whole)

    def test_copies_of_a_recording_count_once(self):
        line = rough(*[(4800+80*i, 5000) for i in range(6)])
        files = [save(self.raw, line), save(self.home/"copy.lua", line, rough((5000, 5000), (5000, 5100)))]
        self.assertEqual(len(make.chunks_of(make.saved(files)[0])), 2)

    def test_stormwind_walk_around_a_block(self):
        self.install([recorder(self.raw, trail((4800, 5400), (4800, 4800), (5200, 4800), (5200, 5400)))])
        a, b = world(4800, 5400), world(5200, 5400)
        base = road(a[1:], b[1:])
        nets = streets.attach({0: base}, travel.WalkNet)
        om = travel.OpenMap(None)
        om.docks[1] = []
        om.nodes, om.paths = {}, []
        journey = travel.plan(om, a, b, 1, 10, nets)
        leg = journey["legs"][0]
        self.assertEqual(leg["kind"], "walk")
        self.assertAlmostEqual(leg["yards"], 208.5, delta=1)
        self.assertAlmostEqual(journey["seconds"], leg["yards"]/journey["speed"])
        path = [travel.to_zone(CITY, 0, *p) for p in leg["path"]]
        for (x, y), (u, v) in zip(path, path[1:]):
            self.assertTrue(max(x, u) <= .485 or min(x, u) >= .515 or max(y, v) <= .485)
        uncovered = world(1000, 1000)[1:]
        yards, path = nets[0].route(1, a[1:], uncovered)
        known, straight = base.route(1, a[1:], uncovered)
        self.assertAlmostEqual(yards, known)
        self.assertEqual(list(dict.fromkeys(path)), list(dict.fromkeys(straight)))

    def test_a_walk_goes_on_through_the_recorders_chunks(self):
        walk = trail((4800, 5000), (5000, 5000))
        parts = [walk[:12], walk[12:]]
        chunks = []
        for number, session in ((2, "Bram"), (3, "Bram"), (2, "Cato")):
            chunks.append("\n".join([
                f"chunk\t0\t{number}\t100\tAda", f"session\t0\t{session}",
                *(f"pos\t{i*3}\t{m}\t{x}\t{y}\t{flags}\t70"
                  for i, (m, x, y, flags) in enumerate(parts[number-2]))]))
        self.assertEqual(len(list(make.trails(chunks[:2]))), 1)
        self.assertEqual(len(list(make.trails(chunks[1::-1]))), 2)
        self.assertEqual(len(list(make.trails([chunks[2], chunks[1]]))), 2)

    def test_a_jump_stays_on_the_street_and_a_drop_ends_it(self):
        def pieces(airborne):
            walk = trail((4800, 5000), (5000, 5000))
            for i in range(8, 8+airborne):
                walk[i] = (*walk[i][:3], 80)
            recorder(self.raw, walk)
            return make.recordings(make.chunks_of(make.saved([self.raw])[0]))[CITY]
        self.assertEqual([len(p) for p in pieces(1)], [20])
        self.assertEqual(len(pieces(3)), 1)
        self.assertEqual(len(pieces(4)), 2)

    def test_a_shop_beside_a_street_and_a_stop_off_it(self):
        self.install([recorder(self.raw, trail((4800, 5000), (5200, 5000)))])
        start, shop = world(4800, 5000)[1:], world(5000, 5250)[1:]
        far = road(world(1000, 1000)[1:], world(1000, 1100)[1:])
        net = streets.attach({0: far}, travel.WalkNet)[0]
        self.assertEqual(net.vicinity(shop)[0], CITY)
        self.assertTrue(net.vicinity(shop)[1])
        beside = road(world(4900, 5260)[1:], world(5100, 5260)[1:])
        self.assertFalse(streets.attach({0: beside}, travel.WalkNet)[0].vicinity(shop)[1])
        # One end on the street, the other on a Journal path that meets it.
        meeting, away = world(5200, 5000)[1:], world(5200, 5600)[1:]
        yards, path = streets.attach({0: road(meeting, away)}, travel.WalkNet)[0].route(1, start, away)
        self.assertIn(meeting, path)
        self.assertGreater(len(set(path)), 2)

    def test_stormwind_flight_master_to_grimand_elmore(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        flight, smith = world(7162, 7226)[1:], world(5976, 3457)[1:]
        for a, b in ((flight, smith), (smith, flight)):
            yards, path = net.route(1, a, b)
            self.assertLess(yards, 850)
            # Between Old Town and the canal, not round by the Mage Quarter.
            spots = [travel.to_zone(CITY, 0, *p) for p in path]
            self.assertTrue(any(.66 < x < .71 and .52 < y < .62 for x, y in spots))
            self.assertTrue(all(x > .58 for x, _ in spots))
        _, path = net.route(1, flight, world(7570, 5980)[1:])
        near = [travel.to_zone(CITY, 0, *p) for p in path[-6:-1]]
        self.assertTrue(all(.70 < x < .80 and .52 < y < .65 for x, y in near))     # Old Town's own streets

    def test_gate_both_ways(self):
        self.install([recorder(self.raw, trail((5000, 8000), (5000, 9500)))])
        outside, gate, centre = [world(5000, y)[1:] for y in (13000, 9500, 8000)]
        base = road(gate, outside)
        net = streets.attach({0: base}, travel.WalkNet)[0]
        for a, b in ((centre, outside), (outside, centre)):
            yards, path = net.route(1, a, b)
            self.assertIn(gate, path)
            self.assertAlmostEqual(yards, 1158.34*.5, delta=1)      # the road's 400 yards are rounded: its ends are 405 apart

    def test_a_known_gap_on_open_ground_is_joined(self):
        walks = trail((4800, 5000), (4900, 5000)), trail((5000, 5000), (5100, 5000))
        ends = [([.49, .5], [.5, .5])], [([.49, .5], [.5, .6])]      # the second leads nowhere recorded
        for links, pieces in zip(ends, (1, 2)):
            with patch.dict(make.LINKS, {CITY: links}):
                data = self.install([recorder(self.raw, *walks)])
            # Two separate straight walks have two more nodes than streets, a joined one has one.
            self.assertEqual(len(data["nodes"])-len(data["edges"]), pieces)

    def test_the_cathedral_is_entered_from_its_square(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        square, inside = world(5460, 5495)[1:], world(5020, 4650)[1:]
        direct = math.dist(square, inside)
        self.assertLess(net.route(1, square, inside)[0], 1.5*direct)

    def test_the_tram_is_reached_from_the_dwarven_district_not_the_keep(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        tram, smith = (-8346.46, 514.031), world(5976, 3457)[1:]
        for a, b in ((smith, tram), (tram, smith)):
            yards, path = net.route(1, a, b)
            self.assertLess(yards, 260)
            self.assertEqual((path[0], path[-1]), (a, b))
        self.assertGreater(net.route(1, smith, world(8330, 3300)[1:])[0], 500)     # the Keep goes round

    def test_the_auberdine_boat_is_reached_along_the_harbour(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        boat, flight = world(2180, 5690)[1:], world(7160, 7220)[1:]
        for a, b in ((flight, boat), (boat, flight)):
            self.assertLess(net.route(1, a, b)[0], 1400)

    def test_the_harbour_wall_is_walked_end_to_end(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        north, south = world(3178, 1819)[1:], world(3159, 4179)[1:]
        self.assertLess(net.route(1, north, south)[0], 1.1*math.dist(north, south))

    def test_ironforge_is_walked_along_its_streets(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            net = streets.attach({}, travel.WalkNet)[0]
        flight, tram = (-4821.8, -1155.4), (-4840.26, -1330.46)
        gate, priest = streets.world(1455, .15, .86), streets.world(1455, .247, .082)
        for a, b, low, high in ((flight, tram, 300, 400), (gate, flight, 450, 600), (gate, priest, 430, 560)):
            for start, end in ((a, b), (b, a)):
                yards, path = net.route(1, start, end)
                self.assertTrue(low < yards < high, yards)
                self.assertTrue(all(streets.inside(1455, p) for p in path))

    def test_walks_between_stops_are_weighed_by_the_streets(self):
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            nets = streets.attach({}, travel.WalkNet)
        om = travel.OpenMap(None)
        stormwind, ironforge = (next(spot for _, name, spot, _ in om.flight_points(1) if name == city) for city in ("Stormwind", "Ironforge"))
        # On foot the tram looks half a minute quicker than the flight by straight lines, and takes 14 seconds longer by the streets.
        kinds = [leg["kind"] for leg in travel.plan(om, stormwind, ironforge, 1, 10, nets)["legs"]]
        self.assertIn("fly", kinds)
        self.assertNotIn("tram", kinds)

    def test_what_one_route_remembers_goes_with_it(self):
        """Each search takes megabytes. The walks between flight points and docks are kept for the next route, and nothing else."""
        with patch.object(streets, "ROOT", ROOT/"data/citystreets"):
            nets = streets.attach({}, travel.WalkNet)
        om, square, inside = travel.OpenMap(None), world(5460, 5495), world(5020, 4650)

        def route():
            walks = Walks(nets[0])
            travel.plan(om, square, inside, 1, 10, {0: walks})
            self.assertTrue(walks.fields)
            stops, = om.stops.values()
            return weakref.ref(walks), stops.edges[1]
        (first, kept), (second, again) = route(), route()
        gc.collect()
        self.assertEqual((first(), second()), (None, None))
        self.assertIs(kept, again)

    def test_streets_cost_nothing_extra_for_creatures(self):
        self.install([recorder(self.raw, trail((5000, 8000), (5000, 9500)))])
        gate, outside = world(5000, 9500)[1:], world(5000, 13000)[1:]
        net = streets.attach({0: road(gate, outside)}, travel.WalkNet)[0]
        wary = net.wary(SimpleNamespace(tolls=lambda paths: [900]*len(paths.L)))
        self.assertIs(wary.local, net.local)
        self.assertEqual((wary.base.T, wary.through.T), ([900], [900] + [0]*(len(net.through.A)-1)))
        centre = world(5000, 8000)[1:]
        plain, feared = (n.join(n.field(1, outside), centre) for n in (net, wary))
        self.assertEqual((plain[1], plain[4]), (feared[1], 0))      # as long as before
        self.assertAlmostEqual(feared[4], 900, delta=1)

    def test_no_data_or_broken_graph_preserves_original_network(self):
        base = {0: road((0, 0), (1, 1))}
        with patch.object(streets, "ROOT", self.home/"missing"):
            self.assertIs(streets.attach(base, travel.WalkNet), base)
        (self.folder/"1453.json").write_text("{}")
        with self.assertRaises(ValueError):
            make.check(self.folder)
        self.assertIs(streets.attach(base, travel.WalkNet)[0], base[0])
