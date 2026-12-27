"""Published route and strategy documents, kept literal so a later writer cannot redefine them."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from forever_app.dungeons import dungeonshare as share, journal, strategies

try:
    from PIL import Image
except ImportError:
    Image = None

# SHA-256 of the crop bounds and the original artwork bytes, as released files carry them.
FIRST = "9bf75837fdbc18ba85d57ac841eaf9c16ea9a8172b10f034ed2f71d0aab14dd1"
SECOND = "ea6c8d30c0f4def1eaad628c6d8a937beaa7718577dbda615c0d36e4a291ec4c"
ROUTE = {"format": "forever-altstatus.map-route", "version": 1, "dungeon": "Wailing Caverns",
         "name": "Left first", "routes": {
             "1": {"map": FIRST, "points": [[0.25, 0.5], [0.5, 0.5]]},
             "2": {"map": SECOND, "points": [[0.1, 0.9]]}}}
STRATEGIES = {
    1: {"general": "Stay together", "bosses": {"Lady Anacondra": "Interrupt sleep"}},
    2: {"general": "Stay together", "trash": "Skip the raptors"},
    3: {"bosses": {"Lady Anacondra": {"summary": "Interrupt sleep", "slots": {"Kick": "First sleep"}}}}}


def strategy(version):
    doc = {"format": "forever-altstatus.dungeon-strategy", "version": version,
           "dungeon": "Wailing Caverns", "notes": deepcopy(STRATEGIES[version]),
           "routes": deepcopy(ROUTE["routes"])}
    if version > 1:
        doc.update(set="Guild", source={"label": "Guild night"})
    return doc


class PublishedFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.floors = []
        for name, right, bottom in (("one", 1.0, 0.75), ("two", 1.0, 0.5)):
            file = self.home / (name + ".tga")
            file.write_bytes(("floor " + name).encode())
            self.floors.append(dict(file=file, right=right, bottom=bottom, label=name))
        self.local = {"routes": {"1": [[0.9, 0.9]]}, "active_route": "Mine",
                      "general": "Ada leads", "smooth": {"Mine": True}}

    def test_signature_covers_bytes_and_both_bounds(self):
        self.assertEqual([share.floor_signature(f) for f in self.floors], [FIRST, SECOND])
        for change in (dict(right=0.5), dict(bottom=1.0)):
            self.assertNotEqual(share.floor_signature(dict(self.floors[0], **change)), FIRST)
        self.floors[0]["file"].write_bytes(b"floor One")
        self.assertNotEqual(share.floor_signature(self.floors[0]), FIRST)

    def test_route_v1_is_accepted_whole_or_not_at_all(self):
        before = deepcopy(self.local)
        entry, label = share.import_route("Wailing Caverns", self.local, ROUTE, self.floors)
        self.assertEqual(label, "Left first")
        self.assertEqual(entry["routes"], {k: r["points"] for k, r in ROUTE["routes"].items()})
        self.assertEqual(share.variants(entry)["Mine"], before["routes"])
        self.assertTrue(share.smooth(entry, "Mine"))
        self.assertEqual(entry["general"], "Ada leads")
        for floors in (self.floors[:1], [self.floors[0], dict(self.floors[1], bottom=1.0)],
                       [self.floors[0], dict(self.floors[1], file=None)]):
            with self.assertRaises(ValueError):
                share.import_route("Wailing Caverns", self.local, ROUTE, floors)
        with self.assertRaises(ValueError):
            share.import_route("Deadmines", self.local, ROUTE, self.floors)
        self.assertEqual(self.local, before)

    def test_route_export_is_unchanged_and_carries_no_artwork(self):
        entry = {"routes": {k: r["points"] for k, r in ROUTE["routes"].items()},
                 "active_route": "Left first"}
        self.assertEqual(share.pack_route("Wailing Caverns", entry, self.floors), ROUTE)
        text = json.dumps(share.pack_route("Wailing Caverns", entry, self.floors))
        self.assertNotIn(str(self.home), text)
        self.assertNotIn("floor one", text)

    def test_name_collisions(self):
        entry, _ = share.import_route("Wailing Caverns", self.local, ROUTE, self.floors)
        again, label = share.import_route("Wailing Caverns", entry, ROUTE, self.floors)
        self.assertEqual((again, label), (entry, "Left first"))
        other = deepcopy(ROUTE)
        other["routes"]["2"]["points"] = [[0.2, 0.2]]
        both, label = share.import_route("Wailing Caverns", entry, other, self.floors)
        self.assertEqual(label, "Left first (2)")
        self.assertEqual(share.variants(both)["Left first"], entry["routes"])
        _, label = share.import_route("Wailing Caverns", entry, dict(ROUTE, name="default"), self.floors)
        self.assertEqual(label, "Imported Default")

    def test_strategy_versions_keep_compatible_floors(self):
        for version in STRATEGIES:
            with self.subTest(version=version):
                doc = share.validate(strategy(version))
                local = deepcopy(self.local)
                local["bosses"] = {"Lady Anacondra": {"slots": {"Kick": "First sleep"}}}
                strategies.prepare("Wailing Caverns", local)
                strategies.assign(local, "2026-12-22", strategies.PERSONAL, "Lady Anacondra", "Kick", "Bram")
                before = deepcopy(local)
                entry, label = share.import_set("Wailing Caverns", local, doc, self.floors[:1], "Guild")
                self.assertEqual(local, before)
                self.assertEqual(label, "Imported strategy")
                self.assertEqual(entry["routes"], {"1": ROUTE["routes"]["1"]["points"]})
                self.assertEqual(entry["roster"], before["roster"])
                self.assertEqual(entry["strategies"][strategies.PERSONAL],
                                 before["strategies"][strategies.PERSONAL])
                guild = entry["strategies"]["Guild"]
                self.assertEqual({k: guild.get(k) for k in STRATEGIES[version]}, STRATEGIES[version])
                self.assertEqual(guild.get("source"), doc.get("source"))

    def test_notes_exchange_needs_no_artwork(self):
        doc = strategy(3)
        with self.assertRaisesRegex(ValueError, "just the notes"):
            share.import_set("Wailing Caverns", {}, doc, [], "Guild")
        entry, label = share.import_set("Wailing Caverns", {}, doc, [], "Guild", include_routes=False)
        self.assertIsNone(label)
        self.assertIn("Guild", entry["strategies"])
        self.assertFalse(share.pack("Wailing Caverns", entry, [], include_routes=False)["routes"])
        with self.assertRaises(ValueError):
            share.import_set("Deadmines", {}, doc, self.floors, "Guild")

    @unittest.skipUnless(Image, "Pillow")
    def test_equal_pixels_are_not_an_equal_signature(self):
        picture = Image.new("RGB", (32, 24), "#406080")
        picture.putpixel((3, 4), (250, 10, 10))
        floors = []
        for name, level in (("a.png", 0), ("b.png", 9)):
            picture.save(self.home / name, compress_level=level)
            floors.append(dict(file=str(self.home / name), right=1, bottom=1))
        pixels = {hashlib.sha256(journal.open_floor(f).tobytes()).hexdigest() for f in floors}
        self.assertEqual(len(pixels), 1)
        self.assertNotEqual(*map(share.floor_signature, floors))
