"""Revision and cache boundaries. Never require an installed game."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from forever_app.saved import accounts, altdata, charread
from forever_altstatus.saved.reader import ChangedInput, FolderReader, Unusable
from forever_app.saved import luasv
from tools.smoke_package import sample


class FolderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.a, self.b = sample(root / "A"), sample(root / "B")
        self.addCleanup(charread.set_roster, [])

    def test_interleaved_readers_reuse_only_their_own_tables(self):
        parse = Mock(wraps=luasv.load)
        name = "DataStore.lua"
        (self.b / name).write_text("DataStore_CharacterGUIDs = {}")
        left, right = FolderReader(self.a, parse), FolderReader(self.b, parse)
        a, b = left.table(name), right.table(name)
        self.assertNotEqual(a, b)
        self.assertIs(a, left.table(name))
        self.assertIs(b, right.table(name))
        self.assertEqual(parse.call_count, 2)
        (self.a / name).write_text("DataStore_CharacterGUIDs = {}")
        with self.assertRaises(ChangedInput):
            left.table(name)
        right.manifest.verify()

    def test_reject_change_during_parse_then_retry(self):
        name = "DataStore.lua"

        def changing(text):
            (self.a / name).write_text("DataStore_CharacterGUIDs = {}")
            return luasv.load(text)

        with self.assertRaises(ChangedInput):
            FolderReader(self.a, changing).table(name)
        self.assertEqual(FolderReader(self.a, luasv.load).table(name), {"DataStore_CharacterGUIDs": {}})

    def test_reject_old_folder_updates_even_after_its_tables_expire(self):
        real = accounts.merge
        folders = [("A", str(self.a)), ("B", str(self.b))]
        for filename in ("Syndicator.lua", "DataStore_Spells.lua", "Auctionator.lua"):
            path = self.a / filename
            def change(parts, stamps):
                path.write_text("Added = {}")
                return real(parts, stamps)
            with self.subTest(filename=filename), patch.object(accounts, "merge", change):
                with self.assertRaises(ChangedInput):
                    accounts.load(folders)
            path.unlink()

    def test_collectors_do_not_depend_on_published_or_nested_roster(self):
        (self.a / "DataStore_Characters.lua").write_text(
            'DataStore_Characters_Info={{name="Ada North"},{name="Ada South"}}')
        (self.a / "ForeverAltStatus.lua").write_text(
            'ForeverAltStatusDB={chars={["Ada North"]={played=7,completed={12}},'
            '["Ada South"]={played=8,completed={13}}}}')
        charread.set_roster(["Ada North"])
        real = altdata.collect_professions
        def nested(*args, **kwargs):
            charread.read(self.b)
            return real(*args, **kwargs)
        with patch.object(altdata, "collect_professions", nested):
            data = altdata.load_all(self.a)
        self.assertEqual(data["completed"], {"Ada North": {12}, "Ada South": {13}, "Bram": {7}})
        self.assertEqual([r["played"] for r in data["characters"]], [7, 8])
        self.assertEqual(charread.label("Ada North"), "Ada")

    def test_required_rows_and_optional_absence(self):
        self.assertTrue(all(row["known_spells"] is None for row in altdata.load_all(self.a)["characters"]))
        path = self.a / "DataStore_Characters.lua"
        for value in ("{", "{}", "{{}}", "{{name=false}}"):
            path.write_text("DataStore_Characters_Info = " + value)
            with self.assertRaises(ValueError):
                altdata.load_all(self.a)
        path.unlink()
        with self.assertRaises(Unusable):
            altdata.load_all(self.a)

    def test_cli_read_does_not_pull_in_window_or_full_collectors(self):
        import subprocess
        import sys
        code = ("import sys; from forever_app.saved import charread; charread.read(sys.argv[1]); "
                "assert not set(sys.modules).intersection({'altgui','forever_app.saved.altdata','tkinter','forever_app.start.mainwindow'})")
        subprocess.run([sys.executable, "-c", code, str(self.a)], check=True, timeout=30)
