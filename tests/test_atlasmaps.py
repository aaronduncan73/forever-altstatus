import os
import tempfile
import unittest

from forever_app.dungeons import journal


class AtlasMapsTest(unittest.TestCase):
    def test_names_match(self):
        self.assertEqual(journal._atlas_name("Dire Maul (East)"), journal._atlas_name("Dire Maul: East"))
        self.assertEqual(journal._atlas_name("Blackfathom DeepsMapA"), "blackfathomdeeps")
        self.assertEqual(journal._atlas_name("Blackrock Mountain: Lower Blackrock Spire"),
                         journal._atlas_name("Lower Blackrock Spire"))
        self.assertEqual(journal._atlas_name("Stormwind Stockades"), journal._atlas_name("The Stockade"))

    def test_bundled_onyxia(self):
        found = journal.atlas_maps("Onyxia's Lair")
        self.assertEqual([k for k, _p, _l in found], ["CL_OnyxiasLair"])
        floor = journal.atlas_floor(*found[0])
        stops = journal.atlas_stops(floor["legend"])
        self.assertEqual(stops[0][2], "Entrance")
        self.assertEqual(stops[-1][2], "3 Onyxia")
        self.assertTrue(all(0 <= x <= 1 and 0 <= y <= 1 for x, y, _ in stops))

    def test_journal_falls_back_to_atlas_then_own_picture_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            j = journal.Journal(os.path.join(tmp, "missing"))
            j.pictures = tmp
            self.assertEqual(j.floors("Onyxia's Lair")[0]["atlas"], "CL_OnyxiasLair")
            self.assertEqual(j.stops("Onyxia's Lair", 1)[0][2], "Entrance")
            os.makedirs(os.path.join(tmp, journal.PICTURES_DIR))
            open(os.path.join(tmp, journal.PICTURES_DIR, "onyxia-s-lair.png"), "wb").close()
            self.assertTrue(j.floors("Onyxia's Lair")[0]["own"])

    def test_sources_and_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            j = journal.Journal(os.path.join(tmp, "missing"))
            j.pictures = tmp
            j.maps = {"Maraudon": {"floors": [{"file": "a.blp", "label": "", "right": 1, "bottom": 1}]}}
            self.assertEqual([k for k, _ in j.sources("Maraudon")], ["journal", "atlas"])
            self.assertEqual(j.source("Maraudon"), "journal")
            self.assertEqual(j.main_source("Maraudon"), "journal")
            j.chosen = {"Maraudon": "atlas"}
            self.assertEqual([f["label"] for f in j.floors("Maraudon")], ["Atlas map A", "Atlas map B"])
            self.assertTrue(j.stops("Maraudon", 1)[0][2].startswith("Entrance"))
            j.chosen = {"Maraudon": "own"}          # no picture: falls back
            self.assertEqual(j.source("Maraudon"), "journal")
            j.chosen, j.prefer = None, ("atlas", "journal", "own")
            self.assertEqual(j.source("Maraudon"), "atlas")
            self.assertEqual(j.main_source("Onyxia's Lair"), "own")

    def test_entrance_maps_kept_apart(self):
        self.assertEqual([k for k, _p, _l in journal.atlas_maps("The Deadmines")], ["CL_TheDeadmines"])
        self.assertEqual([k for k, _p, _l in journal.atlas_maps("The Deadmines", entrance=True)],
                         ["CL_TheDeadminesEnt"])


if __name__ == "__main__":
    unittest.main()


class JournalTextures(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.reader = journal.Journal(folder.name)
        os.mkdir(os.path.join(folder.name, "Media"))
        self.art = os.path.join(folder.name, "Media", "Site.blp")
        self.name = "Onyxia's Lair"
        self.reader.chosen = {self.name: "journal"}

    def load(self, suffix):
        floors = {1: {"texture": "Media/missing.png"},
                  2: {"texture": r"Interface\AddOns\ForeverDungeonJournal\Media\Site" + suffix}}
        self.reader.maps[self.name] = self.reader._map({"floors": floors})

    def test_explicit_and_legacy_textures_preserve_floor_numbers(self):
        open(self.art, "wb").close()
        for suffix in (".blp", ""):
            with self.subTest(suffix=suffix):
                self.load(suffix)
                self.assertEqual(self.reader.source(self.name), "journal")
                self.assertEqual([f["file"] for f in self.reader.floors(self.name)], [None, self.art])

    def test_missing_files_override_even_a_pinned_journal(self):
        self.load(".blp")
        self.assertEqual(self.reader.source(self.name), "atlas")
        self.assertEqual(self.reader.floors(self.name)[0]["atlas"], "CL_OnyxiasLair")
        self.assertEqual(self.reader.main_source(self.name), "journal")
