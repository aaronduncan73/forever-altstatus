import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.maps import services, shortestpath as sp, travel, whoserves
from forever_app.quests import stopjourneys


class Snapshot(unittest.TestCase):
    def test_conversion(self):
        data = json.loads(sp.BUNDLE.read_text(encoding="utf8"))
        self.assertEqual([len(data[k]) for k in ("taxi", "routes", "portals", "teleports", "services")],
                         [288, 15, 3, 13, 845])
        self.assertEqual(sum(not p[3] for p in data["taxi"]), 266)
        self.assertIn([2, 6, 259, False], data["taxi"])
        self.assertIn([86458, 100], data["speeds"])
        self.assertEqual(next(s[1] for s in data["services"] if s[0] == 295), "Innkeeper Farley")
        self.assertEqual(next(r[3] for r in data["routes"] if r[0] == 292), 329313)
        self.assertEqual(next(t[4] for t in data["teleports"] if t[0] == 3561), [[17031, 1]])

    def test_indexed_tables_are_literals_only(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "Transports.lua"
            path.write_text("local _, ns = ...\nns.Routes[42] = { period = 90000 }\n")
            self.assertEqual(sp.tables(path.parent, path.stem)["Routes42"]["period"], 90000)
            path.write_text("local _, ns = ...\nns.Routes[42] = run()\n")
            with self.assertRaises(ValueError):
                sp.tables(path.parent, path.stem)

    def test_source_precedence_and_fallback(self):
        with tempfile.TemporaryDirectory() as home:
            addon = Path(home) / "ShortestPathForever"
            base = addon / "Data"
            base.mkdir(parents=True)
            for name in sp.FILES:
                (base / (name + ".lua")).touch()
            toc = addon / "ShortestPathForever.toc"
            with patch.object(sp, "convert", return_value={"food": [42]}) as convert:
                toc.write_text("## Version: 1.59.4")
                self.assertNotEqual(sp.load(home)["food"], [42])
                convert.assert_not_called()
                toc.write_text("## Version: v1.60.0")
                self.assertEqual(sp.load(home)["food"], [42])
                self.assertTrue(sp.load(home)["services"])
            (base / "Taxi.lua").write_text("broken")
            self.assertEqual(len(sp.load(home)["taxi"]), 288)
            with patch.object(sp, "BUNDLE", addon / "missing.json"):
                self.assertEqual(sp.load(home), {})


class Journeys(unittest.TestCase):
    def setUp(self):
        self.om = travel.OpenMap(None)

    def flight(self, a, b):
        return travel.plan(self.om, self.om.node_spot(a), self.om.node_spot(b), 1, 10)["seconds"]

    def test_directed_and_connecting_flights(self):
        self.om.transports = []  # Isolate flight pricing from competing tram.
        self.assertEqual(self.flight(2, 6), 259 + travel.TAKE_OFF)
        self.assertEqual(self.flight(6, 2), 210 + travel.TAKE_OFF)
        self.assertEqual(self.flight(2, 7), 259 + 128 + travel.TAKE_OFF)
        self.om.times[2, 6] = (170, True)
        self.om.stops.clear()
        self.assertEqual(self.flight(2, 6), 170 + travel.TAKE_OFF)
        del self.om.times[2, 6]
        self.om.stops.clear()
        length = next(d for a, b, d, _ in self.om.paths if (a, b) == (2, 6))
        self.assertAlmostEqual(self.flight(2, 6), length / travel.FLY + travel.TAKE_OFF)

    def test_expected_crossings(self):
        for number, side, kind, crossing, wait in [
                (292, 1, "boat", 103.642, 164.6565), (302, 2, "zeppelin", 130.913, 178.142),
                (176080, 1, "tram", 58.633, 71.6665)]:
            stops = next(r[4] for r in self.om.travel["routes"] if r[0] == number)
            a, b = [tuple(s[0]) for s in stops]
            trip = travel.plan(self.om, a, b, side)
            self.assertEqual(trip["legs"][0]["kind"], kind)
            self.assertAlmostEqual(trip["seconds"], crossing + wait)
            self.assertNotIn((a, b), [t[2:] for t in travel._usable_docks(self.om, 3 - side)])
        self.assertAlmostEqual(self.om.schedule[b, a]["seconds"], 130.2995)

    def test_no_snapshot(self):
        with patch.object(sp, "load", return_value={}):
            self.om = travel.OpenMap(None)
        self.assertFalse(self.om.times)
        self.assertFalse(self.om.schedule)
        a, b = next(t[2:] for t in self.om.transports if t[1] == "Menethil Ships")
        self.assertEqual(travel.plan(self.om, a, b, 1)["seconds"], travel.SAIL)

    @patch.object(travel, "WORTH_A_CAST", 0)
    def test_public_portal_and_casts(self):
        _, a, b, load, _ = self.om.travel["portals"][0]
        journey = travel.plan(self.om, tuple(a), tuple(b), 1)
        self.assertEqual(journey["legs"][0]["kind"], "portal")
        self.assertEqual(journey["seconds"], load)
        mage = {"class": "Mage", "known_spells": {3561}, "bags": {17031: 1}}
        goal = (0, -9003.46, 870.031)

        def route(row, level=20, side=1):
            return travel.plan(self.om, self.om.node_spot(6), goal, side, level, character=row)

        trip = route(mage)
        self.assertEqual(trip["seconds"], 10)
        self.assertIn("Teleport to Stormwind", travel.describe(self.om, trip, "Stormwind")[0])
        for other in (route(mage, 19), route(mage, side=2), route(dict(mage, bags={})),
                      route(dict(mage, known_spells=None)), route({**mage, "class": "Warrior"})):
            self.assertNotIn("teleport", [leg["kind"] for leg in other["legs"]])
        q = stopjourneys.QuestJourneys(self.om, str, 1, 20, None, mage)
        q.accept({"journey": trip})
        self.assertFalse(list(travel.teleports(self.om, q.character, 1, 20)))
        self.assertEqual(mage["bags"][17031], 1)

    def test_class_and_engineering_gates(self):
        def actions(row):
            return [leg["spell"] for _, leg in travel.teleports(self.om, row, 2, 40)]

        self.assertEqual(actions({"class": "Shaman", "bind": "Orgrimmar", "known_spells": {556}}), [556])
        self.assertEqual(actions({"class": "Druid", "known_spells": {18960}}), [18960])
        device = {"engineering": 260, "known_spells": {20222}, "bags": {18984: 1}}
        self.assertEqual(actions(device), [23442])
        self.assertFalse(actions(dict(device, engineering=259)))
        self.assertFalse(actions(dict(device, known_spells={20219})))
        self.assertFalse(actions(dict(device, bags={})))

    @patch.object(travel, "WORTH_A_CAST", 0)
    def test_hearth_requires_item_and_known_bind(self):
        row = dict(bind="Stormwind", bags={6948: 1})
        for other in (dict(row, bind=""), dict(row, bags={}), dict(row, used={8690})):
            self.assertFalse(list(travel.teleports(self.om, other, 1, 20)))
        trip = travel.plan(self.om, self.om.node_spot(6), self.om.find("Stormwind"), 1, character=row)
        self.assertEqual(trip["legs"][0]["spell"], 8690)

    @patch.object(travel, "WORTH_A_CAST", 0)
    def test_no_teleport_to_where_you_already_are(self):
        row = dict(bind="Stormwind", bags={6948: 1})
        inn = self.om.find("Stormwind")
        # 100 yards behind the landing point: hearthing would save a few
        # seconds of walking, but the character is already at the inn.
        behind = (inn[0], inn[1] - 100, inn[2])
        trip = travel.plan(self.om, behind, (inn[0], inn[1] + 2000, inn[2]), 1, character=row)
        self.assertNotIn("teleport", [leg["kind"] for leg in trip["legs"]])
        trip = travel.plan(self.om, self.om.node_spot(6), inn, 1, character=row)
        self.assertEqual(trip["legs"][0]["spell"], 8690)

    def test_fastest_learned_ability_not_stacked(self):
        for spells, speed in [(None, 11.2), (set(), 7), ({5118}, 9.1), ({2645}, 9.8),
                              ({86457}, 11.2), ({86458, 86457, 5118}, 14)]:
            trip = travel.plan(self.om, (0, 0, 0), (0, 70, 0), level=60,
                               character={"known_spells": spells})
            self.assertEqual(trip["speed"], speed)
            self.assertAlmostEqual(trip["seconds"], 70 * travel.DETOUR / speed)


class Services(unittest.TestCase):
    def test_nearest_by_time_without_questie(self):
        om = travel.OpenMap(None)
        for city, side, cls, expected in [
                ("Stormwind City", 1, "Mage", ["Innkeeper Allison", "Olivia Burnside", "Jennea Cannon"]),
                ("Orgrimmar", 2, "Warrior", ["Innkeeper Gryshka", "Soran", "Grezz Ragefist"])]:
            found = services.Access(om, om.find(city), side, {"class": cls, "level": 40}).nearest()
            self.assertEqual([found[k]["name"] for k in ("Innkeeper", "Banker", cls)], expected)
            for kind in (*whoserves.COMMON, cls, "Alchemy"):
                self.assertEqual(found[kind]["zone"], city)
                self.assertGreater(found[kind]["journey"]["seconds"], 0)
            self.assertNotIn(("Cooking", "Artisan"), found)
        self.assertFalse(services.Access(om, None, 1, {}).nearest())

    @patch.object(travel, "WORTH_A_CAST", 0)
    def test_teleport_changes_quickest_trainer(self):
        om = travel.OpenMap(None)
        row = {"class": "Mage", "known_spells": {3561}, "level": 45, "bags": {17031: 1}}
        start = om.find("Ironforge")
        near = services.Access(om, start, 1, row).nearest()
        self.assertEqual(near["Mage"]["zone"], "Stormwind City")
        self.assertEqual(near["Mage"]["journey"]["legs"][0]["kind"], "teleport")
        self.assertEqual(services.Access(om, start, 1, dict(row, bags={})).nearest()["Mage"]["zone"], "Ironforge")

    def test_a_hearthstone_that_saves_little_makes_nothing_nearer(self):
        """The order and the times are those of the ways that are shown, and none of them takes it for less than five minutes."""
        om, row = travel.OpenMap(None), {"class": "Warrior", "level": 20, "bind": "Stormwind", "bags": {6948: 1}}
        goldshire, bank = om.find("Goldshire"), om.find("Stormwind")
        near, on_foot = (services.Access(om, goldshire, 1, dict(row, bags=bags)) for bags in (row["bags"], {}))
        self.assertEqual([(p["name"], p["estimate"]) for p in near.serving("Banker")[:3]],
                         [(p["name"], p["estimate"]) for p in on_foot.serving("Banker")[:3]])
        self.assertEqual(near.seconds(goldshire, [bank]), on_foot.seconds(goldshire, [bank]))
        far = services.Access(om, om.find("Theramore"), 1, row)
        self.assertLess(far.serving("Banker")[0]["estimate"], 60)           # 10 seconds for the cast, and not what it has to save
        self.assertLess(far.seconds(far.start, [bank])[bank], 60)

    def test_faction_before_distance_and_questie_fallback(self):
        from types import SimpleNamespace
        om = travel.OpenMap(None)
        om.travel = {}
        db = SimpleNamespace(npc_meta={"Npc-1-S": "", "Npc-2-S": ""},
                             npc=lambda n: {1: "Bank", 13: "H" if n == 1 else "A", 15: 256},
                             npc_places=lambda n, most: [(1, 50 if n == 1 else 55, 50)])
        plan = SimpleNamespace(db=db, zones={1: "Stormwind City"})
        found = services.Access(om, om.find("Stormwind City"), 1, {}, plan=plan).nearest()
        self.assertEqual(found["Banker"]["source"], "Questie")
        self.assertAlmostEqual(found["Banker"]["x"], 0.55)
