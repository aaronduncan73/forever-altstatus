"""Offline tests for the World map browser, independent of saved variables."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import outdoor
import travel
import worldmap as wm

try:
    from PIL import Image
except ImportError:
    Image = None


def atlas():
    with patch.object(wm.gearplan, "Planner", side_effect=FileNotFoundError):
        return wm.Atlas("unused", None)


class QuestBands(unittest.TestCase):
    def test_rank_endpoints_tails_and_tiny_samples(self):
        self.assertIsNone(wm.percentiles([-1, 0, 61]))
        self.assertEqual(wm.percentiles([55]), (55, 55))
        self.assertEqual(wm.percentiles([42, 38]), (38, 42))
        self.assertEqual(wm.percentiles(reversed(range(1, 21))), (2, 18))
        self.assertEqual(wm.percentiles([1] + [35] * 18 + [60]), (35, 35))

    def test_small_or_invalid_sample_has_no_recommendation(self):
        self.assertIsNone(wm.recommended([]))
        self.assertIsNone(wm.recommended([-1, 0, 61] + [19]*9))
        self.assertEqual(wm.recommended([19]*10), (19, 19))
        self.assertEqual(wm.recommended(range(10, 21)), (11, 19))

    def test_dense_window_ignores_high_tail_and_is_deterministic(self):
        sample = [35]*10 + [38]*8 + [45]*6 + [53]*3 + [60]*5
        self.assertEqual(wm.percentiles(sample), (35, 60))
        self.assertEqual(wm.recommended(reversed(sample)), (35, 45))
        self.assertEqual(wm.recommended([15]*9 + [45]*9), (15, 15))

    def test_offline_full_and_recommended_bands(self):
        zones = atlas().zones(None, {}, 3)
        self.assertEqual(set(wm.OFFLINE), set(outdoor.ZONES))
        self.assertEqual(zones[1445].span, "35–45")
        self.assertIn("full 35–60", zones[1445].details())
        self.assertEqual(zones[1453].span, "City")
        self.assertEqual(zones[1450].span, "Sparse")
        for mid, (band, rec) in wm.OFFLINE.items():
            if rec:
                self.assertNotIn(mid, wm.CITIES)
                self.assertLessEqual(rec[1] - rec[0], 10)
                self.assertTrue(band[0] <= rec[0] <= rec[1] <= band[1])

    def test_faction_duplicates_and_exclusions(self):
        def quest(level, **kw):
            return dict(dict(name=str(level), level=level, zone=7, races=0,
                             classes=0, repeatable=False, special=False, starter=True), **kw)

        rows = [quest(i) for i in range(10, 20)] + [quest(44)] * 5
        rows.extend([quest(57, repeatable=True), quest(57, special=True),
                     quest(60, classes=8), quest(60, starter=False)])
        db = Mock()
        db.other_faction.return_value = False
        zx = SimpleNamespace(quests=lambda: dict(enumerate(rows)), base_xp={}, db=db,
                             top_zone=lambda k: k + 1, zone_name=lambda k: "Westfall" if k == 8 else "")
        self.assertEqual(wm.ranges(zx), {1436: (11, 19)})
        rows[:] = [quest(10, races=1), quest(30, races=2), quest(40), quest(60)]
        db.other_faction.side_effect = lambda qid, horde: qid == 2 and not horde
        zx.base_xp = {i: (0, 100 if i < 3 else 0) for i in range(4)}
        self.assertEqual(wm.ranges(zx, False), {1436: (10, 10)})
        self.assertEqual(wm.ranges(zx, True), {1436: (30, 40)})
        self.assertEqual(wm.ranges(zx), {1436: (10, 40)})

    def test_left_matches_zone_xp_and_everyone_is_static(self):
        a = atlas()
        a.zx = Mock()
        a.zx.quests.return_value = {}
        a.zx.for_character.return_value = [dict(zone="Shen Dralas", xp=1500, quests=[1, 2])]
        a.plan = SimpleNamespace(completed={"Ada": {9}}, instance_zones=set())
        row = {"class": "Mage", "race": "Human", "level": 43, "xp": 11}
        zone = a.zones("Ada", row, 5)[2652]
        self.assertEqual((zone.status, zone.count, zone.xp), ("In range", 2, 1500))
        self.assertNotIn("XP", a.zones("Everyone shown", {}, 5)[2652].details())
        a.zx.for_character.assert_called_once_with("Mage", "Human", 43, 11, {9}, above=5)

    def test_fit_respects_cap_and_reachable_outliers(self):
        self.assertEqual(wm.fit((10, 20), 8, 0, 1), "Too high")
        self.assertEqual(wm.fit((10, 20), 8, 0, 2), "No XP")
        self.assertEqual(wm.fit((10, 20), 20, 1), "In range")
        self.assertEqual(wm.fit((10, 20), 21, 1), "Can do")
        self.assertEqual(wm.fit((30, 60), 24, 3), "Can do")
        self.assertEqual(wm.fit((10, 20), 21, None), "All")

    def test_union_crops_both_full_frames(self):
        self.assertEqual(outdoor.extent(1), (1, -10475., -8347.916, 11831.25, 5441.667))
        self.assertEqual(outdoor.extent(0), (0, -15422.916, -6741.666, 3837.5, 3450.))
        for c in wm.NAMES:
            bounds = outdoor.extent(c)
            _, s, e, n, w = bounds
            self.assertEqual(wm.project(bounds, 500, 800, n, w), (0, 0))
            self.assertEqual(wm.project(bounds, 500, 800, s, e), (500, 800))


@unittest.skipUnless(Image, "Pillow required for raster tests")
class BrowserMaps(unittest.TestCase):
    def test_city_inside_polygon_and_empty_corner(self):
        shapes = {1453: [[(4, 4), (7, 4), (7, 7), (4, 7)]],
                  1429: [[(1, 1), (18, 1), (1, 18)]]}
        hits = wm.ownership((20, 20), shapes, {1429: 500, 1453: 10})
        page = wm.Page(hits, "clean", hits, {}, [])
        self.assertEqual(page.hit(5, 5), ("zone", 1453))
        self.assertEqual(page.hit(3, 5), ("zone", 1429))
        self.assertIsNone(page.hit(15, 14))
        self.assertIsNone(page.hit(-1, 5))

    def test_bundled_data_no_install_world_and_every_zone(self):
        a = atlas()
        zones = a.zones(None, {}, 3)
        self.assertEqual(set(zones), set(outdoor.ZONES))
        self.assertTrue(all(z.band and z.count is None for z in zones.values()))
        world = wm.render(a, None, zones, 384)
        self.assertEqual(world.hit(30, 30), ("continent", 1))
        self.assertEqual(world.hit(350, 30), ("continent", 0))
        self.assertIsNone(world.hit(191, 30))
        for c in wm.NAMES:
            page = wm.render(a, c, zones, 384)
            expected = {m for m, (_, b) in outdoor.ZONES.items() if b[0] == c}
            self.assertEqual({mid for count, mid in page.regions.getcolors() if mid}, expected)
            self.assertEqual(set(page.labels), {("zone", m) for m in expected})
            for target, (l, t, r, b) in page.labels.items():
                self.assertEqual(page.hit((l+r)//2, (t+b)//2), target)
            for mid in expected.intersection(wm.CITIES):
                x, y = travel.to_world(mid, .5, .5)[1:]
                point = wm.project(outdoor.extent(c), *page.image.size, x, y)
                self.assertEqual(page.regions.getpixel(point), mid)

    def test_shared_markers_and_missing_styles(self):
        a = atlas()
        zones = a.zones(None, {}, 3)
        spot = travel.to_world(1429, .5, .5)
        a.doors = [(spot, "West", False), (spot, "East", True)]
        with patch.object(outdoor, "render_bounds", return_value=Image.new("RGBA", (5, 5))):
            page = wm.render(a, 0, zones, 320, "terrain")
        self.assertEqual(page.style, "clean")
        self.assertEqual(len(page.markers), 1)
        x, y, doors = page.markers[0]
        self.assertEqual(page.hit(x, y), ("doors", [("West", False), ("East", True)]))
        with patch.object(wm.errlog, "note"):
            other = wm.render(a, 0, zones, 320, "game", Mock(side_effect=OSError))
        self.assertEqual(other.style, "clean")
        self.assertEqual(page.image.tobytes(), other.image.tobytes())
