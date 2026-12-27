"""Real outdoor frames and named Questie areas that share them."""
import unittest

from forever_app.maps import outdoor, travel
from tests.drawn import draw_map

try:
    from PIL import Image
except ImportError:
    Image = None


class OutdoorAreaTests(unittest.TestCase):
    def test_zone_identity_and_parent_frames(self):
        om = travel.OpenMap(None)
        for name, mid, spot in [
                ("Zephras Isle", 2521, (2991, 1848.3, 569.1)),
                ("Stonewrought Dam", 1432, om.find("Stonewrought Dam")),
                ("Ashenvale Instance", 1440, om.find("Raynewood Retreat"))]:
            # The third point tests the parent map, not an invented instance pin.
            self.assertEqual(outdoor.zone_id(name), mid)
            self.assertEqual(travel.zone_at(*spot), mid)
        self.assertNotIn(16169, outdoor.ZONES)
        self.assertNotIn(146, outdoor.ZONES)
        self.assertEqual(outdoor.extent(2991), (2991, 1247.917, -1331.25, 4956.25, 4231.25))
        self.assertIsNone(travel.zone_at(9999, 0, 0))
        with self.assertRaises(ValueError):
            outdoor.extent(9999)

    def test_island_airships(self):
        om = travel.OpenMap(None)
        island = travel.to_world(2521, .5, .5)
        for mainland, side in [((1, -802, 366), 2), ((0, 545, 424), 1)]:
            for start, end in [(island, mainland), (mainland, island)]:
                trip = travel.plan(om, start, end, side)
                self.assertIn("airship", [leg["kind"] for leg in trip["legs"]])

    @unittest.skipUnless(Image, "Pillow required for maps")
    def test_clean_and_missing_terrain(self):
        om = travel.OpenMap(None)
        for mid in (1432, 1440, 2521):
            for style in ("clean", "terrain"):
                image = draw_map(None, om, mid, 320, style=style)
                self.assertIsNotNone(image)
                if mid == 2521:
                    self.assertTrue(image.info.get("schematic"))
                    self.assertEqual(image.info["map_style"], "clean")
