import json
import tempfile
import unittest
from pathlib import Path

from forever_app.dungeons import dungeonshare as share


class DungeonSharing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.file = self.folder / "strategy.json"
        self.map = self.folder / "map.tga"
        self.map.write_bytes(b"floor one")
        self.floors = [{"file": self.map, "right": 1.0, "bottom": 0.75}]
        self.local = {"general": "Local tactics", "bosses": {"First": "Tank left"}}
        self.incoming = {"general": "Guild tactics", "trash": "Skip patrol",
                         "bosses": {"First": "Tank right"}, "routes": {"1": [[0.2, 0.8]]}}
        self.doc = share.pack("Example", self.incoming, self.floors)

    def test_roundtrip_contains_only_selected_content(self):
        share.write(self.file, self.doc)
        self.assertEqual(share.read(self.file), self.doc)
        self.assertNotIn(str(self.folder), self.file.read_text())
        merged, changes, conflicts = share.merge("Example", {}, self.doc, self.floors)
        self.assertEqual(merged, self.incoming)
        self.assertTrue(changes)
        self.assertEqual(conflicts, 0)
        self.assertEqual(share.merge("Example", merged, self.doc, self.floors), (merged, [], 0))

    def test_conflicts_preserve_both_inputs(self):
        keep, changes, conflicts = share.merge("Example", self.local, self.doc, self.floors)
        self.assertEqual(conflicts, 2)
        self.assertEqual(keep["bosses"]["First"], "Tank left")
        self.assertEqual(keep["trash"], "Skip patrol")
        use, _, _ = share.merge("Example", self.local, self.doc, self.floors, replace=True)
        self.assertEqual(use, self.incoming)
        self.assertEqual(self.local, {"general": "Local tactics", "bosses": {"First": "Tank left"}})

    def test_changed_floor_skips_only_its_route(self):
        for floors in ([], [dict(self.floors[0], bottom=0.5)]):
            merged, changes, _ = share.merge("Example", {}, self.doc, floors)
            self.assertNotIn("routes", merged)
            self.assertEqual(merged["trash"], self.incoming["trash"])
            self.assertTrue(any("Skipped" in line for line in changes))
        self.map.write_bytes(b"different artwork")
        self.assertNotIn("routes", share.merge("Example", {}, self.doc, self.floors)[0])

    def test_no_art_can_still_export_notes(self):
        with self.assertRaises(ValueError):
            share.pack("Example", self.incoming, [])
        self.assertFalse(share.pack("Example", self.incoming, [], include_routes=False)["routes"])

    def test_invalid_files_and_wrong_dungeon(self):
        with self.assertRaises(ValueError):
            share.merge("Other dungeon", {}, self.doc, self.floors)
        for bad in (2, True, None):
            with self.assertRaises(ValueError):
                share.validate(dict(self.doc, version=bad))
        for point in ([2, 0], [float("nan"), 0], [True, 1], ["0.5", 0], []):
            doc = json.loads(json.dumps(self.doc))
            doc["routes"]["1"]["points"] = [point]
            with self.assertRaises(ValueError):
                share.validate(doc)
        self.file.write_bytes(b"x" * (share.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            share.read(self.file)

    def test_untouched_fields_and_floors_survive_replace(self):
        old = {"bosses": {"Extra": "Keep this"}, "routes": {"2": [[1, 0]]}}
        out, _, _ = share.merge("Example", old, self.doc, self.floors, replace=True)
        self.assertEqual(out["bosses"]["Extra"], "Keep this")
        self.assertEqual(out["routes"]["2"], [[1, 0]])
