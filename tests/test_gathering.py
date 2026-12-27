import hashlib
import json
import unittest
from unittest.mock import patch

from forever_app.maps import gathering as vg, maplayers
from forever_app.saved import luasv
from tools.make_voidgather import LEDGER, SOURCES, parse


class Gathering(unittest.TestCase):
    def test_generation_and_coverage(self):
        fixture = '''if forever then
VG.SeedData = {
[1429]="h,15,300,Earthroot;m,900,9999,Copper Vein",
}
else
VG.SeedData = {
[1429]="m,1,1,Other",
}
end'''
        skills = '''if VG.IS_FOREVER then
local REQ = {
herb = { ["Earthroot"] = 15, },
mining = { ["Copper Vein"] = 1, },
}
local function build() end
end'''
        data = json.loads(json.dumps(parse(fixture, skills)))
        self.assertEqual(data["maps"], {"1429": [["h", 15, 300, "Earthroot"], ["m", 900, 9999, "Copper Vein"]]})
        self.assertEqual(data["requirements"], {"h": {"Earthroot": 15}, "m": {"Copper Vein": 1}})
        with self.assertRaises(ValueError):
            parse(fixture.replace("9999", "10000"), skills)
        maps, req = vg.bundled()
        # Future approvals must be present without changing a single pinned seed record.
        ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
        additions = [(mid, *row) for key in SOURCES for mid, *row in ledger[key]]
        rows = [(mid, *row) for mid, items in maps.items() for row in items]
        added = set(additions)
        self.assertEqual(len(added), len(additions))
        self.assertTrue(added.issubset(rows))
        seed = sorted(row for row in rows if row not in added)
        self.assertEqual((len({r[0] for r in seed}), len(seed)), (24, 1147))
        self.assertEqual(hashlib.sha256(json.dumps(seed).encode()).hexdigest(),
                         "acdf148a2b548a133e405edcda769c91f9b8465f5717cb0620ddcd513d75ca69")
        self.assertEqual((len(req["h"]), len(req["m"])), (28, 12))

    def test_world_skill_range(self):
        from dataclasses import replace
        from forever_app.maps import worldmap
        zone = worldmap.Zone(1424, None, "All", None, 0)
        with patch.object(vg, "bundled", return_value=({}, vg.bundled()[1])):
            saved = {1424: [("h", 1, 2, "Mageroyal"), ("h", 2, 3, "Liferoot"),
                            ("m", 3, 4, "Copper Vein"), ("m", 4, 5, "Truesilver Deposit")]}
            zone = replace(zone, skills=vg.ranges(1424, saved, short=True))
        self.assertEqual(worldmap._caption(zone, {"gathering"}), ("", "H50–150  M1–230"))
        self.assertEqual(worldmap._caption(zone, set()), ("", ""))

    def test_own_and_shared_are_additive(self):
        db = luasv.load('''VoidGatherDB = {
            nodes = {[1411] = {{k="herb", n="Earthroot", x=.1,y=.5},{k="skin",n="Bad",x=2,y=0}}},
            shared = {[1411] = {{k="herb", n="Earthroot", x=.1,y=.5},
                               {k="mining",n="Iron Deposit", x=.9,y=.8,f="Bram"}}}}''')
        saved = vg.observations(db["VoidGatherDB"])
        with patch.object(vg, "bundled", return_value=({1411: [("h", 1, 2, "Peacebloom")]}, {})):
            self.assertEqual(len(vg.nodes(1411, saved)), 3)
        self.assertNotIn("Bram", str(saved))
        self.assertEqual(vg.observations(None), {})

    def test_colour_and_range(self):
        self.assertEqual([vg.band(60 + d, 60) for d in (-1, 0, 24, 25, 49, 50, 99, 100)],
                         ["red", "orange", "orange", "yellow", "yellow", "green", "green", "grey"])
        self.assertNotIn("gathering", maplayers.layers({}, "outdoor"))
        skills = {"Herbalism": (60, 75), "Mining": (120, 150)}
        saved = {1429: {("h", 1000, 2000, "Earthroot"), ("m", 3000, 4000, "Iron Deposit"),
                        ("m", 5100, 5100, "Tin Vein"), ("s", 5200, 5200, "Unknown")}}
        with patch.object(vg, "bundled", return_value=({}, vg.bundled()[1])):
            features = list(vg.features(1429, saved, skills))
            self.assertEqual(vg.ranges(1429, saved), "Herbalism 15  Mining 65–125")
        self.assertEqual([item.colour for item in features],
                         [vg.COLOURS[n] for n in ("yellow", "red", "green", "unknown")])
        self.assertIn("Iron Deposit · Mining 125", features[1].label)
        try:
            from PIL import Image
        except ImportError:
            return
        from forever_app.maps import outdoor
        image = Image.new("RGB", (600, 400))
        for enabled, count in ((set(), 0), ({"gathering"}, 4)):
            maplayers.features(image, outdoor.ZONES[1429][1], features, enabled)
            self.assertEqual(len(image.info["features"]), count)

    def test_filter_defaults_persistence_and_cache(self):
        saved = {1429: {("l", 1, 1, "Lumber")}}
        options = vg.available(saved)
        self.assertIn("l", options)
        settings = {}
        herbs = vg.selection(settings, "world", {"Herbalism": (60, 75)}, options)
        ore = vg.selection(settings, "world", {"Mining": (120, 150)}, options)
        self.assertEqual(herbs, {"h"})
        self.assertEqual(vg.selection({}, "world", {"Alchemy": (100, 150)}, options), set(options))
        maplayers.set_layer(settings, "world", "gathering", True)
        self.assertNotEqual(maplayers.layers(settings, "world", herbs), maplayers.layers(settings, "world", ore))
        vg.choose(settings, "world", ore)
        restored = json.loads(json.dumps(settings))
        self.assertEqual(vg.selection(restored, "world", {}, options), ore)
        self.assertEqual(vg.selection(restored, "outdoor", {}, options), set(options))
        vg.choose(settings, "world", [])
        self.assertFalse(vg.selection(settings, "world", {}, options))
        vg.choose(settings, "world", None)
        self.assertEqual(vg.selection(settings, "world", {"Skinning": (30, 75)}, options), {"s"})

    def test_one_filter_for_world_and_outdoor(self):
        saved = {1429: [("h", 1, 2, "Earthroot"), ("m", 3, 4, "Copper Vein"), ("s", 5, 6, "Beast")]}
        with patch.object(vg, "bundled", return_value=({}, vg.bundled()[1])):
            self.assertNotIn("l", vg.available(saved))
            all_pins = list(vg.features(1429, saved, {}))
            self.assertEqual(list(vg.features(1429, saved, {}, {"h"})), all_pins[:1])
            self.assertEqual(vg.ranges(1429, saved, kinds={"h"}), "Herbalism 15")
            self.assertEqual(vg.ranges(1429, saved, short=True, kinds={"m"}), "M1")
            self.assertEqual(vg.ranges(1429, saved, kinds={"s"}), "")
