import unittest
from unittest.mock import Mock

from forever_altstatus.saved import companion as companion_data
from forever_app.saved import whereabouts


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.pos = dict(map=1453, x=.25, y=.75, at=101)
        self.events = [dict(Event="Quest", Timestamp=100), dict(Event="Level", Timestamp=110)]
        self.names = {"Stormwind City": 1519}

    def resolve(self):
        return whereabouts.saved_origin(self.pos, self.events, self.names, None)

    def test_new_city_observation_and_older_or_equal(self):
        self.assertEqual(self.resolve(), ((1519, 25, 75), "Stormwind City"))
        for stamp in (99, 100):
            self.pos["at"] = stamp
            self.assertIsNone(self.resolve())

    def test_quest_in_another_zone_beats_stale_logout_only(self):
        spot = (17, 12, 24, "Ada")
        stale = dict(self.pos, at=99)
        self.assertEqual(whereabouts.estimated_origin(stale, self.events, 1519, spot), spot[:3])
        self.assertEqual(whereabouts.estimated_origin(None, self.events, 1519, spot), (1519, None, None))
        self.assertEqual(whereabouts.middle((1519, None, None)), (1519, 50.0, 50.0))
        self.assertEqual((whereabouts.middle(spot[:3]), whereabouts.middle(None)), (spot[:3], None))

    def test_instance_and_missing_coordinates(self):
        zx = Mock()
        zx.entrance.return_value = [(17, 46, 36.5)]
        chars = {"Ada": dict(pos=dict(instance="Wailing Caverns", map=99, at=102),
                             posOutside=self.pos),
                 "Bram": dict(pos=dict(self.pos, x=False))}
        data = companion_data.positions({"chars": chars})
        self.assertEqual(list(data), ["Ada"])
        self.assertEqual(data["Ada"]["outside"], self.pos)
        self.assertEqual(whereabouts.saved_origin(data["Ada"], [], self.names, zx)[0],
                         (17, 46, 36.5))
        zx.entrance.return_value = []
        self.assertIsNone(whereabouts.saved_origin(data["Ada"], [], self.names, zx))

    def test_bad_data_and_no_position(self):
        self.assertIsNone(whereabouts.saved_origin(None, [], {}, None))
        for bad in ({}, dict(self.pos, y=1.2), dict(self.pos, x=float("nan")),
                    dict(self.pos, at="bad"), dict(self.pos, x=0, y=0)):
            self.assertFalse(companion_data.positions({"chars": {"Ada": {"pos": bad}}}))

    def test_subzone_alias_and_unrecognised_map(self):
        self.pos["map"] = 1432
        self.names = {"Stonewrought Dam": 146}
        self.assertEqual(self.resolve()[0], (146, 25, 75))
        self.pos["map"] = 999999
        self.assertIsNone(self.resolve())
