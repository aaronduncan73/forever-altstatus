"""The window for a first start, used like a new player does: against an installation that changes meanwhile."""
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import altgui
from forever_app.program import ownfiles
from forever_app.start import companion, firstrun, gamefolder
from forever_app.window import theme


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


class FirstWindow:
    """What is on it, while it is open."""

    def __init__(self, root):
        self.root = root

    def words(self):
        self.root.update()
        return "\n".join(str(w["text"]) for w in widgets(self.root) if isinstance(w, ttk.Label) and w.winfo_ismapped())

    def shows(self, *words, seconds=10):
        """Wait until all of these are there: the window looks by itself."""
        end = time.monotonic() + seconds
        while not all(word in self.words() for word in words):
            if time.monotonic() > end:
                raise AssertionError(f"{words} never came. It says:\n{self.words()}")
            time.sleep(.005)

    def ticked(self):
        return self.words().count("✓")

    def press(self, text):
        next(w for w in widgets(self.root) if isinstance(w, ttk.Button) and w["text"] == text and w.winfo_ismapped()).invoke()

    def closes(self, seconds=10):
        end = time.monotonic() + seconds
        try:
            while time.monotonic() < end and self.root.winfo_exists():
                self.root.update()
                time.sleep(.005)
        except tk.TclError:
            return
        raise AssertionError("It is still open. It says:\n" + self.words())


class Start(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.wow = self.home / "World of Warcraft"
        self.addons = self.wow / "_forever_/Interface/AddOns"
        self.saved = self.wow / "_forever_/WTF/Account/ADA/SavedVariables"
        self.settings = self.home / "settings.json"
        for patched in (patch.object(ownfiles, "SETTINGS_FILE", str(self.settings)),
                        patch.object(gamefolder, "SETTINGS_FILE", str(self.settings)), patch.object(gamefolder, "HERE", str(self.home / "app")),
                        patch.object(gamefolder, "_usual_places", list), patch.object(firstrun, "EVERY", 15),
                        patch("forever_app.start.onecopy.listen"), patch("altgui.launch", return_value=None)):
            started = patched.start()
            self.addCleanup(patched.stop)
        self.launch = started

    @contextmanager
    def opened(self, use, sv=None):
        """Start the program, and let `use(FirstWindow)` be the person in front of it."""
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Tk needs a display")
        with patch.object(tk.Tk, "mainloop", lambda root: use(FirstWindow(root))), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY):
            altgui.keep_open(sv)
        yield

    def add(self, version="99.0.0"):
        """The companion addon, as somebody else put it there."""
        self.install(companion.NAME)
        (self.addons / companion.NAME / (companion.NAME + ".toc")).write_text("## Version: " + version)

    def install(self, *names):
        for name in names:
            (self.addons / name).mkdir(parents=True)
            (self.addons / name / (name + ".toc")).write_text("## Interface: 16001")

    def save(self, account="ADA"):
        folder = self.wow / "_forever_/WTF/Account" / account / "SavedVariables"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "DataStore_Characters.lua").write_text("DataStore_Characters_Info = {}")
        return folder

    def test_the_steps_tick_themselves_off(self):
        self.addons.mkdir(parents=True)

        def person(window):
            window.shows("It wasn't found")
            self.assertEqual(window.ticked(), 0)
            with patch("tkinter.filedialog.askdirectory", return_value=str(self.wow)):
                window.press("Choose folder…")
            window.shows(str(self.wow / "_forever_"), "comes with the program")
            self.assertEqual(window.ticked(), 1)
            with patch.object(companion.shutil, "copy2", side_effect=PermissionError("The disk is full")):
                window.press("Add the addon")
            window.shows("It couldn't be added", "The disk is full")
            self.assertEqual(window.ticked(), 1)
            window.press("Add the addon")
            window.shows("is in the game's AddOns folder", "type /reload there first")
            self.assertEqual(window.ticked(), 2)
            self.assertEqual(sorted(p.name for p in (self.addons / companion.NAME).iterdir()),
                             sorted(p.name for p in Path(companion.bundled_dir()).iterdir()))
            self.save()
            window.closes()

        with self.opened(person):
            self.launch.assert_called_once_with(str(self.saved), {})
            self.assertEqual(json.loads(self.settings.read_text())["sv_path"], str(self.saved))

    def test_a_game_that_never_had_an_addon(self):
        game = self.wow / "_forever_"
        game.mkdir(parents=True)

        def person(window):
            with patch("tkinter.filedialog.askdirectory", return_value=str(self.wow)):
                window.press("Choose folder…")
            window.shows("The game isn't in that folder")
            (game / ".flavor.info").touch()
            window.shows("comes with the program")
            window.press("Add the addon")
            window.shows("is in the game's AddOns folder")
            window.root.destroy()

        with self.opened(person):
            self.assertTrue((self.addons / companion.NAME / (companion.NAME + ".toc")).is_file())

    def test_another_addon_will_do(self):
        self.install(*companion.ALTOHOLIC)

        def person(window):
            window.shows("Altoholic is there, and that is enough")
            self.assertEqual(window.ticked(), 2)
            self.add("1.18.0")
            (self.addons / "Altoholic/Altoholic.toc").unlink()
            window.shows("Yours is version 1.18.0")
            self.assertEqual(window.ticked(), 1)
            window.root.destroy()

        with self.opened(person, str(self.saved)):
            self.launch.assert_not_called()

    def test_what_is_wrong_with_a_folder(self):
        (self.home / "Downloads").mkdir()
        (self.home / "Old/_retail_").mkdir(parents=True)

        def person(window):
            for folder, words in (("Downloads", "There is no _forever_ folder in"), ("Old", "WoW Forever isn't"), ("Old/_retail_", "WoW Forever isn't")):
                with patch("tkinter.filedialog.askdirectory", return_value=str(self.home / folder)):
                    window.press("Choose folder…")
                window.shows(words)
                self.assertEqual(window.ticked(), 0)
            window.root.destroy()

        with self.opened(person):
            self.launch.assert_not_called()

    def test_what_it_is_about_to_do(self):
        """Told in full before it does any of it."""
        def person(window):
            self.assertIn(firstrun.SAFE, window.words())
            link = next(w for w in widgets(window.root) if isinstance(w, ttk.Label) and w["text"] == "What it reads and changes")
            link.event_generate("<Button-1>")
            page = next(w for w in widgets(window.root) if isinstance(w, tk.Text)).get("1.0", "end")
            self.assertIn("ForeverAltStatus: its addon, when you press the button that adds or updates it.", page)
            window.press("Quit")

        with self.opened(person):
            self.launch.assert_not_called()

    def test_looking_around_first(self):
        def person(window):
            with patch("forever_app.start.example.subprocess.Popen") as start:
                window.press("Look around first")
            self.assertEqual(start.call_args.args[0][-1], "--example")
            window.shows("Opens the whole program with made-up characters", "Find the game")
            with patch("forever_app.start.example.subprocess.Popen", side_effect=OSError("No such program")):
                window.press("Look around first")
            window.shows("It couldn't be opened. No such program")
            window.root.destroy()

        with self.opened(person):
            self.launch.assert_not_called()

    def test_a_good_folder_is_remembered(self):
        self.addons.mkdir(parents=True)

        def chooses(window):
            with patch("tkinter.filedialog.askdirectory", return_value=str(self.addons)):
                window.press("Choose folder…")
            window.shows("comes with the program")
            window.root.destroy()

        def comes_back(window):
            window.shows(str(self.wow / "_forever_"), "comes with the program")
            window.root.destroy()

        with self.opened(chooses), self.opened(comes_back):
            self.launch.assert_not_called()
        self.save()
        self.assertEqual(gamefolder._default_sv(), str(self.saved))

    def test_a_drive_that_comes_back(self):
        def person(window):
            window.shows(str(self.wow / "_forever_") + " isn't there now")
            self.add()
            self.save()
            window.closes()

        with self.opened(person, str(self.saved)):
            self.launch.assert_called_once_with(str(self.saved), {})

    def test_two_accounts_are_asked_about_once(self):
        self.add()
        both, gone = [str(self.save("ADA")), str(self.save("BRAM"))], self.saved.parents[1] / "CORA/SavedVariables"

        def person(window):
            with patch("forever_app.start.firstrun.pick_account", return_value=None) as pick:
                window.shows("2 accounts")
                for _ in range(20):
                    window.root.update()
                    time.sleep(.005)
                pick.assert_called_once()
                self.assertEqual(sorted(pick.call_args.args[1]), both)
            with patch("forever_app.start.firstrun.pick_account", return_value=both[1]):
                window.press("Choose the account…")
            window.closes()

        with self.opened(person, str(gone)):
            self.launch.assert_called_once_with(both[1], {})


class Folders(unittest.TestCase):
    def test_any_folder_of_the_game_will_do(self):
        with tempfile.TemporaryDirectory() as home:
            wow = Path(home) / "World of Warcraft"
            game = wow / "_forever_"
            (game / "Interface/AddOns").mkdir(parents=True)
            (wow / "_retail_").mkdir()
            for folder in (wow, game, game / "Interface/AddOns", game / "WTF/Account/ADA/SavedVariables", wow / "_retail_"):
                self.assertEqual(gamefolder.forever(str(folder)), str(game), folder)
                self.assertEqual(gamefolder.trouble(str(folder)), "")
            self.assertEqual(gamefolder.forever('"%s" ' % wow), str(game))
            for folder in (home, None, ""):
                self.assertIsNone(gamefolder.forever(folder))

    def test_a_game_that_nothing_was_saved_in_yet(self):
        with tempfile.TemporaryDirectory() as home, patch.object(gamefolder, "HERE", home), \
                patch.object(gamefolder, "_registry_wow", lambda: str(Path(home) / "nowhere")), \
                patch.object(gamefolder, "_usual_places", lambda: [str(Path(home) / "Games/World of Warcraft")]):
            self.assertIsNone(gamefolder.installed())
            game = Path(home) / "Games/World of Warcraft/_forever_"
            game.mkdir(parents=True)
            self.assertEqual(gamefolder.installed(), str(game))


if __name__ == "__main__":
    unittest.main()
