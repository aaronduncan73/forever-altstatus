"""Entrance source selection, shared Atlas sheets and saved preferences."""
from pathlib import Path
import tempfile
import unittest

from forever_app.dungeons import journal

try:
    from PIL import Image
except ImportError:
    Image = None


SHARED = {
    "Dire Maul": ["Dire Maul: " + wing for wing in ("East", "North", "West")],
    "Scarlet Monastery": ["Scarlet Monastery: " + wing for wing in
                           ("Graveyard", "Library", "Armory", "Cathedral")],
    "Blackrock Mountain": ["Blackrock Depths", "Lower Blackrock Spire", "Upper Blackrock Spire",
                            "Molten Core", "Blackwing Lair", "BRD", "LBRS", "UBRS"],
}
SINGLE = ("Blackfathom Deeps", "The Deadmines", "Gnomeregan", "Maraudon",
          "Sunken Temple", "Uldaman", "Wailing Caverns")


class AtlasEntranceTests(unittest.TestCase):
    def test_shared_names_leave_interior_matching_unchanged(self):
        for group, names in SHARED.items():
            expected, = journal.atlas_maps(group, entrance=True)
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(journal.atlas_maps(name, entrance=True), [expected])
                    self.assertNotIn(expected, journal.atlas_maps(name))
        for name in ("Blackrock Mountain: Lower Blackrock Spire", "Dire Maul (East)",
                     "Scarlet Monastery (Armoury)"):
            self.assertEqual(len(journal.atlas_maps(name, entrance=True)), 1)
        self.assertEqual(journal.atlas_maps("Nowhere", entrance=True), [])

    @unittest.skipUnless(Image, "Pillow is needed to open the sheets")
    def test_open_every_sheet_and_show_all_legend_rows(self):
        keys = set()
        for name in (*SINGLE, *SHARED):
            found, = journal.atlas_maps(name, entrance=True)
            keys.add(found[0])
            picture, legend = journal.entrance_sheet(found, 320)
            self.assertLessEqual(max(picture.size), 320)
            self.assertTrue(legend)
            self.assertEqual(len(legend), len(found[2]["rows"]))
        self.assertEqual(len(keys), 10)
        self.assertIn("GPL", journal.ATLAS_CREDIT)
        found, = journal.atlas_maps("Scarlet Monastery: Library", entrance=True)
        self.assertIn(("E", "Library"), journal.entrance_sheet(found, 320)[1])
        self.assertIsNone(journal.entrance_sheet(("x", "missing.jpg", {}), 320))

    def test_choice_round_trip_and_absent_source(self):
        east, west = "Dire Maul: East", "Dire Maul: West"
        notes = {east: {"map_source": "game"}, west: {"map_source": "atlas"}}
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(journal.entrance_source(notes[east], True), "outdoor")
            journal.set_entrance_source(notes[east], "atlas")
            journal.save_notes(folder, notes)
            saved = journal.load_notes(folder)
            self.assertEqual(journal.entrance_source(saved[east], True), "atlas")
            self.assertEqual(journal.entrance_source(saved[east], False), "outdoor")
            self.assertEqual(journal.entrance_source(saved[west], True), "outdoor")
            self.assertEqual(saved[east]["map_source"], "game")
            journal.set_entrance_source(saved[east], "outdoor")
            journal.save_notes(folder, saved)
            self.assertEqual(journal.load_notes(folder)[east], {"map_source": "game"})
            self.assertFalse(journal.atlas_maps(east, Path(folder), entrance=True))
