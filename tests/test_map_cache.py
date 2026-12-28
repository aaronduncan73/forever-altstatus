"""Map cache clean-up runs entirely inside disposable test folders."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.dungeons import journal
from forever_app.maps import gamemaps
from forever_app.window import settingsui


CURRENT = "a" * 32
OLD = "b" * 32


class MapCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "app"
        self.root = self.home / "cache/gamemaps"
        self.game = self.home.parent / "WoW"
        self.game.mkdir()
        self.activate(CURRENT)
        log = patch("forever_app.maps.gamemaps.errlog.note")
        self.log = log.start()
        self.addCleanup(log.stop)

    def activate(self, key):
        (self.game / ".build.info").write_text(
            "Product|Active|Build Key|Tags\nwowf|1|" + key + "|enUS text?\n")

    def picture(self, build=CURRENT, locale="enUS", name="zone-1.png"):
        path = self.root / "v1" / build / locale / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"image")
        return path

    def test_scan_and_clear_other_builds_and_languages(self):
        current = self.picture()
        self.picture(name="floor-12.png")
        old = self.picture(OLD)
        other = self.picture(locale="deDE")
        result = gamemaps.cache_info(self.home, self.game)
        self.assertEqual(result.active, current.parent)
        self.assertFalse(result.incomplete)
        self.assertCountEqual([(f.build, f.locale, f.count, f.size, f.current) for f in result.folders],
                              [(CURRENT, "enUS", 2, 10, True), (OLD, "enUS", 1, 5, False),
                               (CURRENT, "deDE", 1, 5, False)])
        result = gamemaps.clear_cache(self.home, self.game)
        self.assertEqual(result.removed, 10)
        self.assertFalse(result.incomplete)
        self.assertEqual([f.folder for f in result.folders], [current.parent])
        self.assertTrue(current.exists())
        self.assertFalse(old.parent.parent.exists())
        self.assertFalse(other.parent.exists())
        self.assertEqual(gamemaps.clear_cache(self.home, self.game).removed, 0)

    def test_build_change_between_scan_and_click(self):
        first = self.picture()
        new = self.picture(OLD)
        gamemaps.cache_info(self.home, self.game)
        self.activate(OLD)
        gamemaps.clear_cache(self.home, self.game)
        self.assertFalse(first.exists())
        self.assertTrue(new.exists())

    def test_clear_all_preserves_neighbours_and_does_not_recreate_cache(self):
        for name in ("dungeon-notes.json", "dungeon-maps/own.png", "altstatus-settings.json",
                     "cache/other/zone-8.png"):
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
        self.picture()
        self.picture(OLD)
        result = gamemaps.clear_cache(self.home, self.game, all_versions=True)
        self.assertFalse(result.incomplete)
        self.assertEqual(result.folders, [])
        self.assertEqual(result.removed, 10)
        self.assertFalse(self.root.exists())
        self.assertEqual([p.read_bytes() for p in self.home.rglob("*") if p.is_file()], [b"keep"] * 4)
        self.assertFalse(gamemaps.clear_cache(self.home, self.game, all_versions=True).incomplete)
        self.assertFalse(self.root.exists())

    def test_unknown_build_cannot_clear_old(self):
        path = self.picture()
        (self.game / ".build.info").unlink()
        report = gamemaps.cache_info(self.home, self.game)
        self.assertIsNone(report.active)
        self.assertEqual(report.folders[0].size, 5)
        with self.assertRaises(ValueError):
            gamemaps.clear_cache(self.home, self.game)
        self.assertTrue(path.exists())
        self.assertEqual(gamemaps.clear_cache(self.home, self.game, all_versions=True).removed, 5)

    def test_game_inside_cache_is_refused(self):
        path = self.picture(OLD)
        with self.assertRaises(ValueError):
            gamemaps.clear_cache(self.home, path.parent, all_versions=True)
        self.assertTrue(path.exists())

    def test_install_location_is_refused(self):
        self.home = self.game / "_forever_" / "app"
        self.root = self.home / "cache/gamemaps"
        path = self.picture()
        with self.assertRaises(ValueError):
            gamemaps.clear_cache(self.home, self.game, all_versions=True)
        self.assertTrue(path.exists())

    def test_a_copy_of_the_characters_is_no_game(self):
        """Such a copy can lie anywhere, also beside the program: four folders up from it is only the game's in a game."""
        copied = self.home.parent / "backup" / "laptop" / "december" / "saved"
        saved = self.game / "_forever_" / "WTF" / "Account" / "ME" / "SavedVariables"
        addons = self.game / "_forever_" / "Interface" / "AddOns"
        for folder, found in ((copied, copied), (saved, self.game)):
            self.assertEqual(settingsui.game_folder(SimpleNamespace(game_addons=None, sv_dir=str(folder))), found)
        self.assertEqual(settingsui.game_folder(SimpleNamespace(game_addons=str(addons), sv_dir=str(saved))), self.game)
        self.picture()
        copied.mkdir(parents=True)
        self.assertEqual(len(gamemaps.cache_info(self.home, copied).folders), 1)

    def link(self, link, target):
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (NotImplementedError, OSError):
            self.skipTest("Creating symlinks is unavailable")

    def test_redirected_root_or_cache_is_refused(self):
        outside = self.game / "outside"
        outside.mkdir()
        marker = outside / "zone-42.png"
        marker.write_bytes(b"keep")
        self.root.parent.mkdir(parents=True)
        self.link(self.root, outside)
        with self.assertRaises(ValueError):
            gamemaps.clear_cache(self.home, self.game, all_versions=True)
        self.root.unlink()
        self.root.parent.rmdir()
        self.link(self.root.parent, outside)
        with self.assertRaises(ValueError):
            gamemaps.clear_cache(self.home, self.game, all_versions=True)
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_external_links_and_unrecognised_files_stay_in_place(self):
        owned = self.picture(OLD)
        self.link(owned.parent.parent / "frFR", self.game)
        outside = self.game / "zone-55.png"
        outside.write_bytes(b"keep")
        file_link = owned.parent / "floor-31.png"
        self.link(file_link, outside)
        note = self.picture(OLD, name="personal.txt")
        result = gamemaps.clear_cache(self.home, self.game, all_versions=True)
        self.assertTrue(result.incomplete)
        self.log.assert_called()
        self.assertFalse(owned.exists())
        self.assertEqual(outside.read_bytes(), b"keep")
        self.assertTrue(file_link.is_symlink())
        self.assertTrue(note.exists())

    def test_hardlink_is_skipped(self):
        path = self.picture(OLD)
        link = self.game / "copy.png"
        os.link(path, link)
        result = gamemaps.clear_cache(self.home, self.game)
        self.assertTrue(result.incomplete)
        self.assertTrue(path.exists())
        self.assertEqual(link.read_bytes(), b"image")

    @unittest.skipUnless(sys.platform == "win32", "Windows file sharing")
    def test_open_picture_survives_until_handle_is_closed(self):
        busy = self.picture(OLD)
        with busy.open("rb") as handle:
            report = gamemaps.clear_cache(self.home, self.game, all_versions=True)
            self.assertTrue(report.incomplete)
            self.assertEqual(report.removed, 0)
            self.assertEqual(handle.read(), b"image")
            self.assertTrue(busy.exists())
        self.assertEqual(gamemaps.clear_cache(self.home, self.game).removed, 5)

    def test_rebuilt_floors_preserve_other_sources_and_instances(self):
        j = object.__new__(journal.Journal)
        name = "Wailing Caverns"
        j.game_floors = {name: [{"file": "old.png"}]}
        keep = {(name, 1, "own"): object(), ("The Deadmines", 1, "game"): object()}
        j._images = {**keep, (name, 1, "game"): None, (name, 2, "game"): object()}
        floors = [{"file": "new.png"}]
        j.replace_game_floors(name, floors)
        self.assertEqual(j.game_floors[name], floors)
        self.assertEqual(j._images, keep)

    def test_busy_file_is_reported_and_can_be_retried(self):
        busy = self.picture(OLD)
        other = self.picture(OLD, name="floor-19.png")
        unlink = Path.unlink

        def delete(path):
            if path == busy:
                raise PermissionError("in use")
            unlink(path)

        with patch.object(Path, "unlink", delete):
            result = gamemaps.clear_cache(self.home, self.game)
        self.assertTrue(result.incomplete)
        self.assertEqual(result.removed, 5)
        self.assertEqual(result.folders[0].size, 5)
        self.assertFalse(other.exists())
        self.assertTrue(busy.exists())
        self.log.assert_called()
        self.assertFalse(gamemaps.clear_cache(self.home, self.game).incomplete)
        self.assertFalse(busy.exists())
