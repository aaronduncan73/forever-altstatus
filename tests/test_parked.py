import unittest
from forever_app.maps import travel


class Parked(unittest.TestCase):
    def test_places_and_order(self):
        zones = travel.OpenMap(None).subzones
        def locate(place, pos=None, parent=""):
            return travel.parked(dict(zone=place, subzone=place, parent_zone=parent, logout=10), pos, zones)

        inn = locate("Lion’s Pride Inn")
        self.assertEqual(inn[0], "Lion’s Pride Inn, Goldshire, Elwynn Forest")
        trade = locate("Trade District")
        self.assertEqual(trade[0], "Trade District, Stormwind")
        self.assertEqual(locate("Unknown nook")[0], "Unknown nook")
        self.assertEqual(locate("Elwynn Forest", parent="Elwynn Forest")[0], "Elwynn Forest")
        self.assertEqual(locate("Trade District", dict(at=12, map=1429))[0], "Elwynn Forest")
        self.assertLess(inn[1], trade[1])
        self.assertLess(locate("Goldshire")[1], inn[1])

    def test_ambiguous(self):
        places = [("Camp", mid, ()) for mid in (1429, 1453)]
        row = dict(zone="Camp", logout=100)
        self.assertEqual(travel.parked(row, None, places)[0], "Camp")
        self.assertEqual(travel.parked(row, dict(map=1453, at=12), places)[0], "Camp, Stormwind")
        row["parent_zone"] = "Elwynn Forest"
        self.assertEqual(travel.parked(row, dict(map=1453, at=12), places)[0], "Camp, Elwynn Forest")
