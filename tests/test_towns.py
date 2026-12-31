"""Dalaran, a city without a map of its own."""
import unittest

from forever_altstatus.maps import towns
from forever_app.maps import outdoor
from forever_app.window import search

CITY = "Dalaran, Alterac Mountains"
MAILBOXES = ((18.0, 64.8), (18.9, 66.3), (12.6, 68.0), (14.3, 66.8), (13.1, 63.9), (15.0, 69.5), (18.5, 61.7), (17.9, 71.4),
             (19.1, 73.8), (20.8, 65.9), (20.7, 64.5), (15.4, 63.1), (12.8, 52.7))


class Names(unittest.TestCase):
    def test_inside_and_outside(self):
        for spot in ((18.5, 62.4), (23.1, 65.1), (9.5, 62.4), *MAILBOXES):      # Linzy Blackbolt, a banker and the west end
            self.assertEqual(towns.named("Alterac Mountains", *spot), CITY, spot)
        # the summoners at the gate, the guards of the camp in the south, a yeti, and the ogres in the middle
        for spot in ((22.8, 57.2), (20.5, 81.1), (30.6, 64.5), (38.1, 49.1), (None, None)):
            self.assertEqual(towns.named("Alterac Mountains", *spot), "Alterac Mountains", spot)
        self.assertEqual(towns.named("Westfall", 18.5, 62.4), "Westfall")

    def test_its_map_is_the_zone_s(self):
        zone = outdoor.zone_id("Alterac Mountains")
        self.assertIsNotNone(zone)
        self.assertEqual(outdoor.zone_id(CITY), zone)
        self.assertEqual(outdoor.spelled(CITY), "Alterac Mountains")

    def test_search_finds_who_is_there(self):
        folk = {1: search.Person("Linzy", "Alchemist", "Alliance", CITY, (18.5, 62.4)),
                2: search.Person("Doc", "Alchemist", "", "Westfall", (50, 50))}
        self.assertEqual(search.rank_people("alchemist dalaran", folk, 5), [(1,)])
        self.assertEqual(search.rank_people("alchemist", folk, 5), [(1,), (2,)])


if __name__ == "__main__":
    unittest.main()
