import unittest

from forever_app.dungeons import journal
from forever_app.maps import gamemaps


class MapPreferenceTests(unittest.TestCase):
    def test_defaults_do_not_write_settings(self):
        settings = {}
        self.assertEqual(gamemaps.outdoor_style(settings), "game")
        self.assertEqual(gamemaps.PREFERENCES[gamemaps.preference(settings)],
                         ("game", "journal", "atlas", "own"))
        self.assertEqual(settings, {})

    def test_explicit_settings_keep_the_old_fallback_orders(self):
        for style in ("clean", "terrain", "game"):
            self.assertEqual(gamemaps.outdoor_style({"map_style": style}), style)
        for source, order in (("journal", ("journal", "own", "atlas")),
                              ("atlas", ("atlas", "journal", "own"))):
            key = gamemaps.preference({"map_prefer": source})
            self.assertEqual(gamemaps.PREFERENCES[key], order + ("game",))

    def test_late_floors_respect_a_pin_and_leave_route_ownership_alone(self):
        j = object.__new__(journal.Journal)
        j.maps = {"Cave": {"floors": [{"file": "map.png"}]}}
        j.prefer = gamemaps.PREFERENCES["game"]
        j.chosen, j.game_floors, j._images = {}, {}, {}
        self.assertTrue(j.wants_game("Cave"))
        self.assertEqual(j.source("Cave"), "journal")
        j.chosen["Cave"] = "journal"
        j.replace_game_floors("Cave", [{"file": "map.png"}])
        self.assertEqual(j.source("Cave"), "journal")
        self.assertFalse(j.wants_game("Cave"))
        self.assertEqual(j.sources("Cave")[0][0], "game")
        j.chosen.clear()
        self.assertEqual(j.source("Cave"), "game")
        self.assertEqual(j.main_source("Cave"), "journal")


try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None


@unittest.skipUnless(Image, "Pillow required for floor matching")
class CrosswalkTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.maps = object.__new__(gamemaps.Maps)
        self.maps.cache = Path(self.directory.name)
        self.maps.store = None
        self.j = journal.Journal(str(self.maps.cache))

    def prepare(self, name, order):
        refs = []
        for i, anchor in enumerate(gamemaps.FLOORS[name]):
            picture = Image.new("RGB", (1002, 668), "white")
            x = 150 + 80*i
            ImageDraw.Draw(picture).rectangle((x, 80, x+44, 560), fill="black")
            picture.save(self.maps.cache / f"floor-{anchor}.png")
            path = self.maps.cache / f"ref-{i}.png"
            picture.save(path)
            refs.append(dict(file=str(path), right=1, bottom=1))
        floors = [refs[i-1] for i in order]
        self.j.maps[name] = dict(floors=floors, entrance=dict(floor=1, x=.5, y=.4),
                                 bosses=[dict(x=.6, y=.4, floor=1, name="Boss")],
                                 transitions=[dict(x=.7, y=.4, floor=1, to=2)] if len(order) > 1 else [])
        self.j.replace_game_floors(name, self.maps.floors(name, floors))

    def test_single_floor_copies_only_suggestions(self):
        name = "Wailing Caverns"
        self.prepare(name, [1])
        j = self.j
        self.assertEqual(j.stops(name, 1), [(.5, .4, "Entrance"), (.6, .4, "Boss")])
        self.assertTrue(j.route(name, 1)[0][1])
        self.assertIn((name, 1, "game"), j._routes)
        j.replace_game_floors(name, [{"file": "map.png"}])
        self.assertEqual(j.stops(name, 1), [])
        self.assertFalse(j._routes or j._grids or j._images)
        j.chosen = {name: "journal"}
        self.assertEqual(len(j.stops(name, 1)), 2)

    def test_other_spots_of_a_boss_are_not_extra_stops(self):
        name = "Wailing Caverns"
        self.prepare(name, [1])
        self.j.maps[name]["bosses"].append(dict(x=.8, y=.4, floor=1, name="Boss", alt=True))
        self.assertEqual(self.j.stops(name, 1), [(.5, .4, "Entrance"), (.6, .4, "Boss")])
        self.assertEqual(len(self.j.markers(name, 1)["bosses"]), 2)      # still drawn

    def test_stops_side_by_side_are_not_marked_untraced(self):
        from forever_app.dungeons.journal import trace
        (_, together), = trace((10, 10, [1] * 100), [(.51, .51), (.52, .51)])
        self.assertTrue(together)
        walled = (20, 10, [None if i % 20 == 10 else 1 for i in range(200)])
        (_, through), = trace(walled, [(.05, .5), (.95, .5)])
        self.assertFalse(through)

    def test_reversed_order_and_transition_destination(self):
        name = "The Deadmines"
        self.prepare(name, [2, 1])
        self.assertEqual(self.j.stops(name, 1), [])
        self.assertEqual(self.j.stops(name, 2)[-1], (.7, .4, "To floor 1"))
        self.assertEqual(self.j.markers(name, 2)["transitions"][0]["to"], 1)
        self.assertEqual(self.j.maps[name]["transitions"][0]["to"], 2)

    def test_missing_or_duplicate_geometry_is_not_a_match(self):
        name = "The Deadmines"
        self.prepare(name, [1, 1])
        self.assertEqual(self.j.stops(name, 1), [])
        self.assertEqual(self.j.stops(name, 2), [])
        self.assertEqual(gamemaps.match_floors([None], [None]), {})
        self.assertIsNone(gamemaps._detail(Image.new("RGB", (300, 200))))

    def test_redrawn_journal_pictures_keep_their_pins(self):
        name = "Upper Blackrock Spire"
        self.prepare(name, [1])
        pins = self.j.maps[name]
        blank = self.maps.cache / "UpperBlackrockSpireMap.png"
        Image.new("RGB", (1002, 668)).save(blank)
        pins["floors"] = [dict(file=str(blank), right=1, bottom=1)]
        # This picture sets the other storey beside the main map. That pin has no place here.
        pins.update(entrance=None, bosses=[dict(x=.632, y=.437, floor=1, name="Stadium"),
                                           dict(x=.13, y=.29, floor=1, name="Upstairs")])
        self.j.replace_game_floors(name, self.maps.floors(name, pins["floors"]))
        (x, y, boss), = self.j.stops(name, 1)
        self.assertEqual((round(x, 2), round(y, 2), boss), (.5, .25, "Stadium"))
        self.assertEqual(gamemaps.redrawn(name, [dict(file="Another.blp")]), {})
        self.assertEqual(gamemaps.redrawn("Scholomance", [dict(file="a.blp")] * 4), {})

    def test_scholomance_study_pins_return_to_their_own_floor(self):
        name, floors = "Scholomance", [dict(file=None, right=1, bottom=1)] * 4
        self.prepare(name, [1, 2, 3, 4])
        game = [dict(f, **gamemaps.redrawn(name, floors)[i]) for i, f in enumerate(self.j.game_floors[name], 1)]
        self.j.maps[name] = dict(floors=floors, entrance=None, transitions=[], bosses=[
            dict(x=.44, y=.64, floor=2, name="Viewing room"), dict(x=.708, y=.739, floor=2, name="Coven"),
            dict(x=.313, y=.646, floor=3, name="Ossuary")])
        self.j.replace_game_floors(name, game)
        self.assertEqual([s[2] for s in self.j.stops(name, 2)], ["Viewing room"])
        coven, ossuary = self.j.stops(name, 3)
        self.assertEqual((round(coven[0], 2), round(coven[1], 2)), (.72, .71))
        self.assertEqual(self.j.route(name, 3), [([coven[:2], ossuary[:2]], False)])   # joined by another floor

    def test_unmatched_destination_and_invalid_pins_are_skipped(self):
        name = "Shadowfang Keep"
        self.prepare(name, [1, 7, 4, 6])
        self.j.maps[name]["bosses"][0]["x"] = float("nan")
        self.j.game_floors[name][6].pop("journal_floor")
        self.assertEqual(self.j.stops(name, 1), [(.5, .4, "Entrance")])
        self.assertFalse(self.j.markers(name, 2))


@unittest.skipUnless(Image, "Pillow required for map rendering")
class NeighbourTests(unittest.TestCase):
    def setUp(self):
        self.maps = object.__new__(gamemaps.Maps)
        self.maps.bounds = {
            1: (0, 0, 0, 100, 100), 2: (0, -100, 0, 20, 100),
            3: (1, 0, 0, 100, 100), 4: (0, -150, 0, -100, 100),
            5: (0, 0, 100, 100, 200), 6: (0, -300, 0, -200, 100),
        }
        self.view = (0, -100, 0, 100, 100)

    def test_skip_self_another_continent_touching_and_disjoint(self):
        self.assertEqual(self.maps.neighbours(1, self.view), [2])

    def test_target_on_top_with_transparent_areas_and_no_composite_cache(self):
        target = Image.new("RGBA", (100, 100), "red")
        target.paste((0, 0, 0, 0), (0, 80, 25, 100))
        other = Image.new("RGBA", (100, 120), "blue")
        self.maps.zone = {1: target, 2: other}.__getitem__
        result = self.maps.render_bounds(1, self.view, 100)
        self.assertEqual(result.getpixel((50, 90)), (255, 0, 0, 255))
        self.assertEqual(result.getpixel((10, 90)), (0, 0, 255, 255))
        self.assertEqual(result.getpixel((50, 190)), (0, 0, 255, 255))
        other.paste("white", (0, 0, 100, 120))
        self.assertEqual(self.maps.render_bounds(1, self.view, 100).getpixel((50, 190)),
                         (255, 255, 255, 255))

    def test_missing_neighbour_leaves_space_for_clean(self):
        from unittest.mock import patch
        self.maps.zone = {1: Image.new("RGBA", (100, 100), "red")}.__getitem__
        with patch("forever_app.program.errlog.note"):
            result = self.maps.render_bounds(1, self.view, 100)
        self.assertEqual(result.getpixel((50, 50)), (255, 0, 0, 255))
        self.assertEqual(result.getpixel((50, 150))[3], 0)
        with self.assertRaises(KeyError):
            self.maps.render_bounds(2, self.view, 100)


class GameBoundsTests(unittest.TestCase):
    def bounds(self, spots, width=360):
        from forever_app.maps import outdoor, travel
        from unittest.mock import patch
        with patch.dict(outdoor.ZONES, {999: ("Test", (0, 0, 0, 200, 300))}):
            return travel.game_bounds(999, spots, width)

    def test_keep_native_frame_even_for_an_inside_edge_or_other_continent(self):
        for points in ([], [(0, 0, 300)], [(1, -400, 800)], [None, (0, 100, 100)]):
            self.assertEqual(self.bounds(points), (0, 0, 0, 200, 300))

    def test_allow_for_bends_and_both_ends(self):
        _, s, e, n, w = self.bounds([(0, -60, 180), (0, 60, 330), (0, 240, -20)])
        for distance, span in ((-60-s, n-s), (n-240, n-s), (w-330, w-e), (-20-e, w-e)):
            self.assertAlmostEqual(distance/span, .10)

    def test_outside_entrance_and_narrow_panel_have_marker_clearance(self):
        _, s, e, n, w = self.bounds([(0, -5, 150)], 180)
        self.assertGreaterEqual((-5-s)*180/(w-e), 24)
        self.assertEqual((e, n, w), (0, 200, 300))

    def test_southshore_and_the_western_bend(self):
        from forever_app.maps import travel
        start = (0, -783, -517)
        bend = (0, -220, 865)
        _, s, e, n, w = travel.game_bounds(1416, [start, bend], 384)
        self.assertGreaterEqual((start[1] - s) / (n - s), .099)
        self.assertGreaterEqual((w - bend[2]) / (w - e), .099)
