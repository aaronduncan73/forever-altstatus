import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from forever_app.dungeons import dungeonshare as ds
from forever_app.maps import outdoor


class RouteExchangeTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "map"
        self.file.write_bytes(b"floor art")
        self.floors = [dict(file=self.file, right=i, bottom=1) for i in (1, 2)]
        self.local = dict(active_route="Escort", routes={"1": [[0, 1]], "2": [[0.2, 0]]},
                          general="guild secret", route_variants={"Solo": {}})
        self.doc = ds.pack_route("WC", self.local, self.floors)

    def test_route_file_round_trip(self):
        p = self.file.with_suffix(".route.json")
        ds.write(p, self.doc, ds.validate_route)
        doc = ds.read(p, ds.validate_route)
        self.assertEqual(set(doc), {"format", "version", "dungeon", "name", "routes"})
        self.assertEqual(set(doc["routes"]), {"1", "2"})
        with self.assertRaises(ValueError):
            ds.read(p)
        first, label = ds.import_route("WC", {"general": "keep"}, doc, self.floors)
        again, _ = ds.import_route("WC", first, doc, self.floors)
        self.assertEqual(first, again)
        self.assertEqual((label, first["general"], first["routes"]), ("Escort", "keep", self.local["routes"]))

    def test_smooth_flag_is_optional_and_checked(self):
        ds.set_smooth(self.local, True)
        doc = ds.pack_route("WC", self.local, self.floors)
        self.assertIs(doc["smooth"], True)
        imported, _ = ds.import_route("WC", {}, doc, self.floors)
        self.assertTrue(ds.smooth(imported))
        with self.assertRaises(ValueError):
            ds.validate_route(dict(doc, smooth=1))

    def test_collision_preserves_both_and_legacy_alias(self):
        old = {"routes": {"1": [[1, 0]]}, "route_variants": {"escort": {"1": [[1, 1]]}}}
        original = copy.deepcopy(old)
        new, name = ds.import_route("WC", old, self.doc, self.floors)
        self.assertEqual(name, "Escort (2)")
        self.assertEqual(ds.variants(new)["My route"], old["routes"])
        self.assertEqual(ds.variants(new)["escort"], old["route_variants"]["escort"])
        self.assertEqual(old, original)
        _, label = ds.import_route("WC", new, dict(self.doc, name="Default"), self.floors)
        self.assertEqual(label, "Imported Default")

    def test_reject_mismatched_floor_and_instance_before_mutation(self):
        before = copy.deepcopy(self.local)
        for instance, floors in [("Other", self.floors), ("WC", self.floors[:1]), ("WC", self.floors[::-1])]:
            with self.assertRaises(ValueError):
                ds.import_route(instance, self.local, self.doc, floors)
        self.assertEqual(before, self.local)

    def test_default_export_omits_personal_geometry(self):
        doc = ds.pack("WC", self.local, self.floors, include_routes=False)
        self.assertEqual(doc["routes"], {})
        self.assertEqual(doc["notes"]["general"], "guild secret")


class OutdoorTests(unittest.TestCase):
    def test_entrance_validation_and_link(self):
        j = Mock()
        j.literal.return_value = {"WC": {"label": "Wailing Caverns Entrance", "mapID": 1413,
                                        "x": 0.46, "y": 0.364}, "Bad": 0}
        mid, spot, source = outdoor.entrance(j, None, "Wailing Caverns")
        self.assertEqual((mid, source), (1413, "ForeverDungeonJournal"))
        self.assertIn("1413g:46.00,36.40:Wailing+Caverns", outdoor.web_map(mid, spot))
        self.assertEqual(outdoor.entrance(j, None, "Bad"), (None, None, ""))
        self.assertIsNone(outdoor.zone_id("Unknown"))

    def test_missing_art(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch.object(outdoor, "TERRAIN", Path(d) / "none"):
            self.assertIsNone(outdoor.render(d, 1445))
            self.assertIsNone(outdoor.render(d, None))

    def test_world_y_runs_east_and_world_x_runs_south(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        from unittest.mock import patch
        # Four quadrants meeting at world (0,0), exactly on a LOD tile boundary.
        with tempfile.TemporaryDirectory() as d, patch.dict(outdoor.ZONES, {99: ("Test", (1,-500,-500,500,500))}):
            base = Path(d) / "OpenMap/Media/Textures/Forever/MapMiniLOD"
            base.mkdir(parents=True)
            for col, row, colour in [(7,7,"red"), (8,7,"green"), (7,8,"blue"), (8,8,"white")]:
                Image.new("RGB", (256, 256), colour).save(base / f"1_4_{col}_{row}.tga")
            im = outdoor.render(d, 99)
            self.assertEqual(im.size, (120, 120))
            self.assertEqual([im.getpixel(pt)[:3] for pt in [(0,0),(119,0),(0,119),(119,119)]],
                             [(255,0,0),(0,128,0),(0,0,255),(255,255,255)])
