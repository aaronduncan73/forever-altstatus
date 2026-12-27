"""Game maps use only synthetic records, tiles and temporary caches here."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock

from forever_app.maps import gamemaps, mapdb

try:
    from PIL import Image
except ImportError:
    Image = None


class MapTableTests(unittest.TestCase):
    def test_packed_record_and_relationship(self):
        # A two-byte UiMapXMapArt record, one palette entry, external ID and parent.
        header = b"WDC5\x05\0\0\0".ljust(136, b"\0")
        header += struct.pack("<9IHH7I", 1, 2, 2, 0, 0, 0xEAE7DA2A, 1, 1, 1,
                              4, 0, 2, 0, 1, 48, 0, 4, 1)
        section = struct.pack("<Q8I", 0, 304, 1, 0, 0, 4, 20, 0, 0)
        columns = struct.pack("<HH5I", 0, 1, 4, 3, 0, 1, 0)
        columns += struct.pack("<HH5I", 1, 13, 0, 5, 1, 13, 0)
        body = struct.pack("<IH6I", 0, 123 << 1, 456, 1, 789, 789, 789, 0)
        data = header + section + bytes(8) + columns + body
        self.assertEqual(list(mapdb.rows(data, 1957217)), [(456, 789, [0, 123])])
        with self.assertRaises(ValueError):
            list(mapdb.rows(data, 1957210))
        with self.assertRaises(ValueError):
            list(mapdb.rows(data[:-1], 1957217))

    def test_cache_is_external_and_build_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            game = home / "WoW"
            first = gamemaps.cache_path(home, (game, "one", "enUS"))
            self.assertNotEqual(first, gamemaps.cache_path(home, (game, "two", "enUS")))
            self.assertNotEqual(first, gamemaps.cache_path(home, (game, "one", "deDE")))
            with self.assertRaises(ValueError):
                gamemaps.cache_path(game / "_forever_", (game, "one", "enUS"))

    def test_cache_accepts_program_folder_reached_by_another_name(self):
        # Windows runners reach TEMP through an 8.3 short name (RUNNER~1); a linked
        # ancestor stands in for that here.
        with tempfile.TemporaryDirectory() as directory:
            real = Path(directory).resolve() / "real"
            (real / "home").mkdir(parents=True)
            alias = Path(directory) / "alias"
            try:
                alias.symlink_to(real, target_is_directory=True)
            except OSError:
                self.skipTest("cannot make links here")
            game = real / "WoW"
            path = gamemaps.cache_path(alias / "home", (game, "one", "enUS"))
            self.assertEqual(path, real / "home" / "cache" / "gamemaps" / "v1" / "one" / "enUS")

    def test_incomplete_floor_set_is_never_published(self):
        from unittest.mock import patch
        maps = object.__new__(gamemaps.Maps)
        maps.cache = Path("unused")
        with patch.object(gamemaps, "cached", side_effect=[object(), FileNotFoundError()]):
            with self.assertRaises(FileNotFoundError):
                maps.floors("The Deadmines")

    def test_source_choice_keeps_journal_coordinates_separate(self):
        from forever_app.dungeons import journal
        j = object.__new__(journal.Journal)
        j.maps = {"Cave": {"floors": [{"file": "journal"}],
                           "entrance": {"floor": 1, "x": 0.25, "y": 0.4}}}
        j.chosen = {"Cave": "game"}
        j.game_floors = {}
        self.assertEqual(j.source("Cave"), "journal")
        j.game_floors["Cave"] = [{"file": "local"}]
        self.assertEqual(j.source("Cave"), "game")
        self.assertEqual(j.main_source("Cave"), "journal")
        self.assertEqual(j.stops("Cave", 1), [])
        self.assertEqual(j.floors("Cave")[0]["file"], "local")

    def test_floor_numbering(self):
        self.assertEqual(gamemaps.floor_tiles(100)[2, 1], 101)
        self.assertEqual(gamemaps.floor_tiles(449580)[2, 0], 449627)
        self.assertEqual(len(set(gamemaps.floor_tiles(100).values())), 12)


@unittest.skipUnless(Image, "Pillow required for pictures")
class MapImageTests(unittest.TestCase):
    def test_dxt1(self):
        header = bytearray(148)
        struct.pack_into("<4sI4B3I", header, 0, b"BLP2", 1, 2, 0, 0, 1, 4, 4, 148)
        struct.pack_into("<I", header, 84, 8)
        image = gamemaps.texture(header + struct.pack("<HHI", 0xf800, 0, 0))
        self.assertGreater(image.getpixel((1, 2))[0], 240)

    def test_extent_matches_world_projection(self):
        maps = object.__new__(gamemaps.Maps)
        maps.bounds = {1: (0, 0, 0, 100, 200)}
        picture = Image.new("RGBA", (200, 100), "red")
        picture.paste("blue", (100, 50, 200, 100))
        maps.zone = lambda _: picture
        view = maps.render_bounds(1, (0, 25, 50, 75, 150), 200)
        self.assertEqual(view.size, (200, 100))
        self.assertEqual(view.getpixel((90, 45)), (255, 0, 0, 255))
        self.assertEqual(view.getpixel((110, 55)), (0, 0, 255, 255))
        with self.assertRaises(ValueError):
            maps.render_bounds(1, (1, 25, 50, 75, 150), 200)

    def test_cached_and_damaged_image(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.png"
            create = Mock(return_value=Image.new("RGBA", (20, 10), "green"))
            gamemaps.cached(path, (20, 10), create)
            gamemaps.cached(path, (20, 10), create)
            self.assertEqual(create.call_count, 1)
            Image.new("RGB", (1, 2)).save(path)
            gamemaps.cached(path, (20, 10), create)
            self.assertEqual(create.call_count, 2)
