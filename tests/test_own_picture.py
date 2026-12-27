"""Your own map picture for an instance the Dungeon Journal has no map of."""
import os
import tempfile
import unittest
from importlib import import_module

from forever_app.dungeons import journal
from forever_app.saved import addonsource


class OwnPictureTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = self.dir.name

    def picture(self, name="map.png", size=(40, 30)):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        path = os.path.join(self.folder, name)
        Image.new("RGB", size, (90, 60, 30)).save(path)
        return path

    def test_slug(self):
        self.assertEqual(addonsource.picture_slug("Onyxia's Lair"), "onyxia-s-lair")
        self.assertEqual(addonsource.picture_slug("!!"), "map")

    def test_set_replace_remove(self):
        self.assertIsNone(journal.own_picture(self.folder, "Onyxia's Lair"))
        first = journal.set_own_picture(self.folder, "Onyxia's Lair", self.picture())
        self.assertTrue(first.endswith(os.path.join("dungeon-maps", "onyxia-s-lair.png")))
        self.assertEqual(journal.own_picture(self.folder, "Onyxia's Lair"), first)
        second = journal.set_own_picture(self.folder, "Onyxia's Lair", self.picture("map.jpg"))
        self.assertTrue(second.endswith(".jpg"))
        self.assertFalse(os.path.exists(first))
        self.assertIsNone(journal.set_own_picture(self.folder, "Onyxia's Lair", None))
        self.assertIsNone(journal.own_picture(self.folder, "Onyxia's Lair"))

    def test_refuses_non_pictures(self):
        text = os.path.join(self.folder, "notes.txt")
        with open(text, "w") as f:
            f.write("hello")
        with self.assertRaises(ValueError):
            journal.set_own_picture(self.folder, "X", text)
        fake = os.path.join(self.folder, "fake.png")
        with open(fake, "w") as f:
            f.write("not a picture")
        try:
            import_module("PIL")
        except ImportError:
            return
        with self.assertRaises(ValueError):
            journal.set_own_picture(self.folder, "X", fake)

    def test_journal_uses_it_only_without_an_addon_map(self):
        j = journal.Journal.__new__(journal.Journal)
        j.maps = {"Has Map": {"floors": [{"file": "addon.blp", "label": "", "right": 1, "bottom": 1}]}}
        j._images, j._grids, j._routes = {}, {}, {}
        j.pictures = self.folder
        j.atlas = os.path.join(self.folder, "no-atlas")     # leave the bundled Atlas maps out
        self.assertEqual(j.floors("Onyxia's Lair"), [])
        journal.set_own_picture(self.folder, "Onyxia's Lair", self.picture(size=(50, 20)))
        journal.set_own_picture(self.folder, "Has Map", self.picture())
        floors = j.floors("Onyxia's Lair")
        self.assertEqual(len(floors), 1)
        self.assertTrue(floors[0]["own"])
        self.assertEqual(j.floor_image("Onyxia's Lair", 1).size, (50, 20))
        self.assertEqual(j.floors("Has Map")[0]["file"], "addon.blp")
        j._routes[("Onyxia's Lair", 1)] = []
        j.forget_pictures("Onyxia's Lair")
        self.assertEqual((j._images, j._routes), ({}, {}))


if __name__ == "__main__":
    unittest.main()
