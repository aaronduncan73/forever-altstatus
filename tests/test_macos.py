"""The Mac's own ways, checked on any computer."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from forever_app.program import folders, macos
from forever_app.start import gamefolder


class Folders(unittest.TestCase):
    def test_only_a_mac_app_keeps_files_apart_from_the_program(self):
        self.assertEqual(folders.personal("program", None), "program")
        with tempfile.TemporaryDirectory() as home:
            kept = folders.personal("program", home)
            self.assertTrue(os.path.isdir(kept))
            self.assertEqual(Path(kept).relative_to(home).as_posix(), "Library/Application Support/Forever Alt Status")

    def test_the_game_is_found_in_applications(self):
        with tempfile.TemporaryDirectory() as home:
            saved = Path(home, "World of Warcraft/_forever_/WTF/Account/ADA/SavedVariables")
            saved.mkdir(parents=True)
            (saved / "DataStore_Characters.lua").write_text("x = {}", encoding="utf-8")
            with patch.object(sys, "platform", "darwin"), patch.object(gamefolder, "MAC_FOLDERS", (home,)), \
                    patch.object(gamefolder, "_saved_choice", return_value=None), \
                    patch.object(gamefolder, "HERE", home), patch.object(gamefolder, "SV_FILE", os.path.join(home, "none")), \
                    patch.dict(os.environ, {"ALTSTATUS_SV": ""}):
                self.assertEqual(gamefolder._default_sv(), str(saved))


class Quit(unittest.TestCase):
    def test_it_closes_the_window_that_is_open(self):
        """The Mac always asks the first one, which has closed when another account was chosen."""
        self.addCleanup(macos.closed)
        first, second = Mock(), Mock()
        with patch.object(macos, "ON", True):
            macos.connect(first.root, first.close)
            quits = first.root.createcommand.call_args[0][1]
            macos.closed()
            quits()
            first.close.assert_not_called()
            macos.connect(second.root, second.close)
            quits()
        first.close.assert_not_called()
        second.close.assert_called_once_with()


class Ways(unittest.TestCase):
    def test_shortcuts(self):
        with patch.object(macos, "ON", False):
            self.assertEqual(macos.keys(("<Control-k>",)), ("<Control-k>",))
            self.assertEqual(macos.shortcut("Ctrl+K"), "Ctrl+K")
        with patch.object(macos, "ON", True):
            self.assertEqual(macos.keys(("<Control-k>", "<F5>")), ("<Control-k>", "<F5>", "<Command-k>"))
            self.assertEqual(macos.shortcut("Ctrl++"), "Cmd++")

    def test_right_click_is_passed_on_once(self):
        event = Mock(x=1, y=2, x_root=3, y_root=4)
        event.widget.bind.return_value = ""
        event.widget.winfo_class.return_value = "Canvas"
        event.widget.gettags.return_value = ("cell",)
        event.widget.tag_bind.return_value = ""
        macos._right_click(event)
        event.widget.event_generate.assert_called_once_with("<Button-3>", x=1, y=2, rootx=3, rooty=4)
        for listener in ("bind", "tag_bind"):        # one that already listens for button 2
            with self.subTest(listener):
                event.widget.event_generate.reset_mock()
                getattr(event.widget, listener).return_value = "script"
                macos._right_click(event)
                event.widget.event_generate.assert_not_called()
                getattr(event.widget, listener).return_value = ""


if __name__ == "__main__":
    unittest.main()
