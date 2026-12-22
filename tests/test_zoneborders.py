"""Each zone's map fills its own ground, whichever way the walk goes. No game art."""
import os
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image

import gamemaps
import mapview
import maplayers
import outdoor
import travel
import worldmap
import zoneart
import zoneborders
from forever_altstatus.maps import geometry
from forever_altstatus.maps.request import ArtworkCache, ZoneRequest

DEADWIND, DUSKWOOD, SWAMP, ELWYNN, STORMWIND = 1430, 1431, 1435, 1429, 1453
COLOURS = {DEADWIND: "#800000", DUSKWOOD: "#008000", SWAMP: "#000080", ELWYNN: "#808000", STORMWIND: "#ffffff"}
DARKSHIRE, STONARD, KARAZHAN = (travel.to_world(*at) for at in (
    (DUSKWOOD, .75, .45), (SWAMP, .45, .55), (DEADWIND, .47, .75)))
FLIGHT, GOLDSHIRE = travel.to_world(STORMWIND, .716, .722), travel.to_world(ELWYNN, .42, .65)
VIEW = (0, -11300, -4400, -9900, 0)


def rgb(colour):
    return tuple(int(colour[i:i+2], 16) for i in (1, 3, 5))


def at(image, bounds, spot):
    _, south, east, north, west = bounds
    return image.getpixel((round((west-spot[2])/(west-east)*image.width),
                           round((north-spot[1])/(north-south)*image.height)))[:3]


def atlas(missing=()):
    maps = object.__new__(gamemaps.Maps)
    maps.bounds = {mid: bounds for mid, (_, bounds) in outdoor.ZONES.items()}

    def zone(mid):
        if mid in missing:
            raise OSError("unreadable")
        return Image.new("RGBA", (300, 200), COLOURS.get(mid, "#606060"))
    maps.zone = zone
    return maps


def walk(start, end):
    return {"legs": [{"kind": "walk", "start": start, "end": end, "path": [start[1:], end[1:]]}]}


class Territory(unittest.TestCase):
    def test_every_zone_keeps_its_own_detail_both_ways(self):
        there, back = (atlas().render_bounds(mid, VIEW, 700) for mid in (SWAMP, DUSKWOOD))
        self.assertEqual(there.tobytes(), back.tobytes())
        for spot, mid in ((DARKSHIRE, DUSKWOOD), (STONARD, SWAMP), (KARAZHAN, DEADWIND)):
            self.assertEqual(at(there, VIEW, spot), rgb(COLOURS[mid]))

    def test_zoom_and_pan_do_not_move_a_border(self):
        views = [(VIEW, 400), (VIEW, 1600), ((0, -11200, -3900, -10000, -800), 900)]
        pictures = [(atlas().render_bounds(DEADWIND, bounds, width), bounds) for bounds, width in views]
        for spot in (DARKSHIRE, STONARD, KARAZHAN):
            self.assertEqual(len({at(image, bounds, spot) for image, bounds in pictures}), 1)

    def test_an_unreadable_neighbour_shows_what_lies_under_it(self):
        with patch("errlog.note"):
            image = atlas({SWAMP}).render_bounds(DEADWIND, VIEW, 700)
        edge = travel.to_world(DEADWIND, .97, .3)
        self.assertEqual(at(image, VIEW, KARAZHAN), rgb(COLOURS[DEADWIND]))
        self.assertEqual(at(image, VIEW, edge), rgb(COLOURS[DEADWIND]))

    def test_a_capital_shows_only_for_a_journey_there(self):
        for map_id, journey, goal, shown in (
                (ELWYNN, None, None, False), (STORMWIND, None, None, True),
                (ELWYNN, walk(FLIGHT, GOLDSHIRE), GOLDSHIRE, True),
                (STORMWIND, walk(GOLDSHIRE, FLIGHT), FLIGHT, True),
                (ELWYNN, walk(GOLDSHIRE, FLIGHT), FLIGHT, False)):
            request = ZoneRequest(map_id, 400, "game", journey=journey, goal=goal)
            self.assertEqual(zoneart.cities(request), (STORMWIND,) if shown else ())
        view = outdoor.ZONES[ELWYNN][1]
        for cities, colour in (((), ELWYNN), ((STORMWIND,), STORMWIND)):
            image = atlas().render_bounds(ELWYNN, view, 500, cities)
            self.assertEqual(at(image, view, FLIGHT), rgb(COLOURS[colour]))

    def test_lines_can_be_hidden_without_loading_the_map_again(self):
        maps = atlas()
        sources = zoneart.Sources(None, travel.OpenMap(None), maps, ArtworkCache(4))
        pictures = []
        for shown in (True, False):
            settings = {}
            maplayers.set_layer(settings, "outdoor", "borders", shown)
            with patch.object(maps, "render_bounds", wraps=maps.render_bounds) as load:
                pictures.append(zoneart.draw(ZoneRequest(
                    DEADWIND, 500, "game", maplayers.layers(settings, "outdoor")), sources))
            self.assertEqual(load.call_count, int(shown))
        lines, plain = pictures
        self.assertNotEqual(lines.tobytes(), plain.tobytes())
        self.assertEqual(at(lines, lines.info["bounds"], KARAZHAN), at(plain, plain.info["bounds"], KARAZHAN))
        self.assertIn("borders", maplayers.layers({}, "outdoor"))

    def test_forever_zones_own_their_ground(self):
        for map_id in outdoor.ZONES:
            if map_id in worldmap.CITIES or outdoor.ZONES[map_id][1][0] not in (0, 1):
                continue
            held = {zoneborders.owner(*travel.to_world(map_id, x / 10, y / 10)) for x in range(1, 10) for y in range(1, 10)}
            self.assertIn(map_id, held)
            self.assertLessEqual(held - {None}, set(outdoor.ZONES))

    def test_an_unknown_continent_has_no_borders(self):
        self.assertEqual(zoneborders.footprints((7, 0, 0, 10, 10), (20, 20)), [])

    def test_route_frame_has_room_and_stays_in_the_picture(self):
        self.assertEqual(geometry.around((0, 0, 0, 1000, 1000), [(0, 100, 100), (0, 600, 900), (1, 5, 5)]),
                         (0, 40, 4, 660, 996))


@unittest.skipUnless(sys.platform == "win32" or os.environ.get("DISPLAY"), "needs a display")
class FitTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("900x700")
        self.root.update()

    def large(self, *extra):
        result = Image.new("RGB", (1000, 800)), (.4, .4, .5, .5), *extra
        lens = mapview.LargeMap(self.root, "Test", lambda done, visit: done(result))
        self.root.update()
        return lens

    def middle(self, lens):
        left, top, wide, high = lens.box
        return ((lens.canvas.winfo_width()/2-left)/wide, (lens.canvas.winfo_height()/2-top)/high)

    def test_fit_to_route_and_zone_hold_until_the_reader_moves(self):
        lens = self.large((.1, .1, .2, .2))
        self.assertEqual(lens.fit.cget("text"), "Fit to zone")
        whole = lens.box
        lens.fit_route.invoke()
        for value in self.middle(lens):
            self.assertAlmostEqual(value, .2, places=2)
        self.assertGreater(lens.box[2], whole[2]*3)
        self.root.geometry("800x600")
        self.root.update()
        self.assertAlmostEqual(self.middle(lens)[0], .2, places=2)
        lens.fit.invoke()
        self.assertAlmostEqual(self.middle(lens)[0], .65, places=2)
        lens.canvas.event_generate("<Button-1>", x=100, y=100)
        lens.canvas.event_generate("<B1-Motion>", x=160, y=130)
        moved = lens.box
        self.root.geometry("900x700")
        self.root.update()
        self.assertEqual(lens.box, moved)

    def test_a_map_without_a_route_keeps_one_fit(self):
        lens = self.large(None)
        self.assertEqual(lens.fit.cget("text"), "Fit")
        self.assertFalse(lens.fit_route.winfo_manager())


if __name__ == "__main__":
    unittest.main()
