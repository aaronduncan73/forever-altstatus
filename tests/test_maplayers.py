import unittest
from unittest.mock import patch

import maplayers as ml
import outdoor
import travel
import worldmap
from tests.drawn import draw_map

try:
    from PIL import Image
except ImportError:
    Image = None


class Positions(unittest.TestCase):
    def test_sources(self):
        row = dict(level=20)
        point = travel.to_world(1429, .4, .5)
        inside = ml.character("Ada", row, dict(instance="Wailing Caverns", at=100), lambda _: point, None)
        self.assertEqual(inside.spot, point)
        self.assertIn("2 h ago", inside.hint(7300))
        estimate = ml.character("Bram", row, None, None, lambda: point)
        self.assertIn("approx.", estimate.hint())
        self.assertFalse(estimate.at)
        self.assertIsNone(ml.character("Ada", row, None, None, lambda: None))

    @unittest.skipUnless(Image, "Pillow")
    def test_projection_hits_and_toggle(self):
        pin = ml.character("Ada", dict(level=20), dict(map=1429, x=.5, y=.5, at=50), None, None)
        pins = (pin, pin._replace(name="Bram", at=0))
        enabled = ml.layers({}, "outdoor")
        bounds = outdoor.ZONES[1429][1]
        pts = ml.project(bounds, (201, 101), pins, enabled)
        self.assertEqual(pts[0][:2], (100, 50))
        off = ml.layers({"map_characters": {"outdoor": False}}, "outdoor")
        self.assertFalse(ml.project(bounds, (201, 101), pins, off))
        self.assertNotEqual(enabled, off)
        misses = ml.project.cache_info().misses
        ml.project(bounds, (201, 101), pins, enabled | {"new_layer"})
        self.assertEqual(ml.project.cache_info().misses, misses + 1)
        om = travel.OpenMap(None)
        img = draw_map(None, om, 1429, 400, pins=pins, layers=enabled)
        hits = img.info["pin_hits"]
        self.assertEqual({p.name for _, p in hits}, {"Ada", "Bram"})
        self.assertNotEqual(hits[0][0], hits[2][0])
        hidden = draw_map(None, om, 1429, 400, pins=pins, layers=off)
        self.assertFalse(hidden.info["pin_hits"])
        with patch.object(worldmap.gearplan, "Planner", side_effect=FileNotFoundError):
            atlas = worldmap.Atlas("unused", None)
        atlas.doors = []
        zones = atlas.zones("", {}, 3)
        for continent in (0, None):
            page = worldmap.render(atlas, continent, zones, 420, pins=pins, enabled=enabled)
            (x, y, r, b), who = page.image.info["pin_hits"][0]
            self.assertEqual(page.hit((x+r)//2, (y+b)//2), ("character", who))
            if continent == 0:
                px, py = worldmap.project(outdoor.extent(0), *page.image.size, *pin.spot[1:])
                rect = page.image.info["pin_hits"][1][0]
                self.assertLessEqual(abs(px - rect[0] - 6), 1)
                self.assertLessEqual(abs(py - rect[1] - 6), 1)

class Controls(unittest.TestCase):
    def test_persist_per_kind(self):
        import json
        for kind, keys in ml.KINDS.items():
            for key in keys:
                settings = {}
                enabled = ml.layers(settings, kind)
                ml.set_layer(settings, kind, key, key not in enabled)
                saved = json.loads(json.dumps(settings))
                self.assertEqual(ml.layers(saved, kind), enabled ^ {key})
                for other in ml.KINDS.keys() - {kind}:
                    self.assertEqual(ml.layers(saved, other), ml.layers({}, other))

    def test_floor(self):
        floor = dict(transitions=[1], entrance=2)
        for key, indices in (("route", [0]), ("doors", [1, 2]), ("bosses", [3])):
            result = ml.floor_layers({key}, floor, [3], [4])
            self.assertEqual([i for i, item in enumerate(result) if item], indices)

    @unittest.skipUnless(Image, "Pillow")
    def test_individual_outdoor_layers(self):
        from types import SimpleNamespace
        om = travel.OpenMap(None)
        point = travel.to_world(1429, .5, .5)
        other = travel.to_world(1429, .7, .7)
        om.instances = [("Dungeon", point, False, 1, 2), ("Raid", other, True, 1, 2)]
        om.transports = [("boat", "Ship", point, other)]
        book = SimpleNamespace(personal={"notes": {"17": {"spots": [
            dict(zone=1429, x=80, y=20, kind="do")]}}}, shared={"notes": {}})

        def render(enabled):
            return draw_map(None, om, 1429, 391, layers=frozenset(enabled),
                                   journey={"legs": [dict(kind="walk", start=point, end=other)]},
                                   features=ml.notes(book, 1429))

        baseline = render(set()).tobytes()
        for layer in ("zones", "levels", "cities", "flights", "boats", "dungeons", "raids", "route", "notes"):
            with self.subTest(layer=layer):
                img = render({layer})
                self.assertTrue(img.tobytes() != baseline)
        x, y, _ = img.info["features"][0]
        self.assertEqual(ml.nearby(img, x, y)[0].quest, 17)

    @unittest.skipUnless(Image, "Pillow")
    def test_world_overlays(self):
        with patch.object(worldmap.gearplan, "Planner", side_effect=FileNotFoundError):
            atlas = worldmap.Atlas("unused", None)
        atlas.doors = [(travel.to_world(1429, .5, .5), "Dungeon", False),
                       (travel.to_world(1429, .8, .7), "Raid", True)]
        zones = atlas.zones("", {}, 3)

        def render(enabled):
            return worldmap.render(atlas, 0, zones, 340, enabled=frozenset(enabled))

        base = render(set())
        self.assertFalse(base.markers or base.labels)
        for layer in ("zones", "levels", "cities", "dungeons", "raids"):
            with self.subTest(layer=layer):
                view = render({layer})
                self.assertTrue(view.image.tobytes() != base.image.tobytes())
                if view.markers:
                    self.assertEqual(view.markers[0][2][0][1], layer == "raids")
