"""Known flight points: the companion addon's record, journeys that land only
at learned flight points, hollow rings on the map, and What next timing."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forever_altstatus.saved import companion as companion_data
from forever_app.maps import outdoor, travel
from tests.drawn import draw_map
from tests.test_travel import EXPLORE, FLIGHTS, PLACES, WALKNET, ZONES


class KnownFlightsTest(unittest.TestCase):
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

    def test_known_ids_by_name_or_id(self):
        self.assertIsNone(self.om.known_ids({}))
        self.assertEqual(self.om.known_ids({"capital, westland": True}), {2})
        self.assertEqual(self.om.known_ids({"Somewhere": 1}), {1})

    def test_flights_land_only_at_known_points(self):
        start, goal = (0, 3000.0, 0.0), (0, 0.0, 0.0)
        every = travel.plan(self.om, start, goal, side=1, level=60)
        self.assertEqual(every["legs"][0]["kind"], "fly")
        self.assertNotIn("learn", every["legs"][0])
        # The harbour isn't learned: no flight can land there, so walk.
        walk = travel.plan(self.om, start, goal, side=1, level=60, known={2})
        self.assertEqual([leg["kind"] for leg in walk["legs"]], ["walk"])
        self.assertGreater(walk["seconds"], every["seconds"])

    def test_unknown_point_can_be_learned_and_left(self):
        journey = travel.plan(self.om, (0, 0.0, 0.0), (0, 3000.0, 0.0), side=1, level=60,
                              known={2})
        fly = [leg for leg in journey["legs"] if leg["kind"] == "fly"]
        self.assertTrue(fly and fly[0].get("learn"))
        lines = travel.describe(self.om, journey, "the capital")
        self.assertTrue(any(line.startswith("Learn the Harbour flight path, then fly to Capital")
                            for line in lines))

    def test_unknown_points_are_hollow(self):
        drawn = draw_map(self.dir.name, self.om, 9001, 400, side=1, known={2})
        self.assertTrue(drawn.info.get("unknown_fp"))
        plain = draw_map(self.dir.name, self.om, 9001, 400, side=1)
        self.assertFalse(plain.info.get("unknown_fp"))

    def test_collect_taxi(self):
        fas = {"chars": {"Bram": {"taxi": {"Capital, Westland": 2, "Harbour, Westland": True,
                                            "bad": "x", "zzOLDHarbour, Westland": 9}, "taxiAt": 1000},
                         "Ada": {"level": 3}}}
        found = companion_data.taxi(fas)
        self.assertEqual(found, {"Bram": ({"Capital, Westland": 2, "Harbour, Westland": True},
                                           1000)})


class WhatNextJourneyTest(unittest.TestCase):
    def test_journey_times_zone_changes(self):
        from forever_app.equipment import gearplan
        zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        hub = {"zone_id": 2, "x": 50.0, "y": 50.0}
        zx.zones, zx._journey = {1: "Elwynn Forest", 2: "Westfall"}, None
        self.assertEqual(zx.travel_minutes((1, 10.0, 10.0), hub), zx.ZONE_CHANGE)
        zx._journey = lambda pos, h: 4.5
        self.assertEqual(zx.travel_minutes((1, 10.0, 10.0), hub), 4.5)
        zx._journey = lambda pos, h: None
        self.assertEqual(zx.travel_minutes((1, 10.0, 10.0), hub), zx.ZONE_CHANGE)
        self.assertEqual(zx.travel_minutes((2, 50.0, 60.0), hub), 10 * zx.TRAVEL_PER_UNIT)


if __name__ == "__main__":
    unittest.main()
