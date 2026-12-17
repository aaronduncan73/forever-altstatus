import json
import unittest

import gathering as vg
import luasv
import maplayers
from tools.make_voidgather import parse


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
        self.assertEqual((len(maps), sum(map(len, maps.values()))), (24, 1147))
        self.assertEqual((len(req["h"]), len(req["m"])), (28, 12))

    def test_world_skill_range(self):
        from dataclasses import replace
        import worldmap
        zone = worldmap.Zone(1424, None, "All", None, 0)
        zone = replace(zone, skills=vg.ranges(1424, {}, short=True))
        self.assertEqual(worldmap._caption(zone, {"gathering"}), ("", "H50–150  M1–230"))
        self.assertEqual(worldmap._caption(zone, set()), ("", ""))

    def test_own_and_shared_are_additive(self):
        db = luasv.load('''VoidGatherDB = {
            nodes = {[1411] = {{k="herb", n="Earthroot", x=.1,y=.5},{k="skin",n="Bad",x=2,y=0}}},
            shared = {[1411] = {{k="herb", n="Earthroot", x=.1,y=.5},
                               {k="mining",n="Iron Deposit", x=.9,y=.8,f="Bram"}}}}''')
        saved = vg.observations(db["VoidGatherDB"])
        self.assertEqual(len(vg.nodes(1411, saved)), len(vg.nodes(1411, {})) + 2)
        self.assertNotIn("Bram", str(saved))
        self.assertEqual(vg.observations(None), {})

    def test_colour_and_range(self):
        self.assertEqual([vg.band(60 + d, 60) for d in (-1, 0, 24, 25, 49, 50, 99, 100)],
                         ["red", "orange", "orange", "yellow", "yellow", "green", "green", "grey"])
        self.assertNotIn("gathering", maplayers.layers({}, "outdoor"))
        skills = {"Herbalism": (60, 75), "Mining": (120, 150)}
        saved = {1429: {("h", 1000, 2000, "Earthroot"), ("m", 3000, 4000, "Iron Deposit"),
                        ("m", 5100, 5100, "Tin Vein"), ("s", 5200, 5200, "Unknown")}}
        features = list(vg.features(1429, saved, skills))
        self.assertEqual(vg.ranges(1429, saved), "Herbalism 15  Mining 65–125")
        self.assertEqual([item.colour for item in features],
                         [vg.COLOURS[n] for n in ("yellow", "red", "green", "unknown")])
        self.assertIn("Iron Deposit · Mining 125", features[1].label)
        try:
            from PIL import Image
        except ImportError:
            return
        import outdoor
        image = Image.new("RGB", (600, 400))
        for enabled, count in ((set(), 0), ({"gathering"}, 4)):
            maplayers.features(image, outdoor.ZONES[1429][1], features, enabled)
            self.assertEqual(len(image.info["features"]), count)
