import os
import tempfile
import unittest

import journal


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

    def test_entrance_maps_kept_apart(self):
        self.assertEqual([k for k, _p, _l in journal.atlas_maps("The Deadmines")], ["CL_TheDeadmines"])
        self.assertEqual([k for k, _p, _l in journal.atlas_maps("The Deadmines", entrance=True)],
                         ["CL_TheDeadminesEnt"])


if __name__ == "__main__":
    unittest.main()
