"""A Mac runs a menu's command while the menu is still being opened, so the window can close under it."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import unittest
from unittest.mock import patch

import altgui
from forever_app.program import errlog, ownfiles
from forever_app.start import gamefolder
from forever_app.window import theme, widgets

SAMPLE = Path(__file__).with_name("sample-sv")


@unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform in ("win32", "darwin"), "needs a display")
class MenuClosesWindow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.sv = self.home / "game/_forever_/WTF/Account/ADA/SavedVariables"
        shutil.copytree(SAMPLE, self.sv)
        (self.sv / "DataStore_Characters.lua").write_text(
            'DataStore_Characters_Info = {{name="Ada",BaseInfo=3117},{name="Bram",BaseInfo=2236}}', encoding="utf-8")
        self.other = self.home / "other"
        self.other.mkdir()
        (self.other / "altstatus-settings.json").write_text(json.dumps(
            {"auto_download": False, "portraits": False, "setup_shown": True, "check_updates_on_start": False,
             "sv_path": r"F:\elsewhere\SavedVariables"}), encoding="utf-8")
        self.own = self.home / "altstatus-settings.json"
        shutil.copy(self.other / "altstatus-settings.json", self.own)
        for patched in (patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY),
                        patch.multiple(ownfiles, HERE=str(self.home), SETTINGS_FILE=str(self.own)),
                        patch.object(gamefolder, "SETTINGS_FILE", str(self.own)),
                        patch.object(filedialog, "askdirectory", return_value=str(self.other)),
                        patch.object(messagebox, "askyesno", return_value=True)):
            patched.start()
            self.addCleanup(patched.stop)

    def test_bringing_settings_from_the_menu_opens_the_window_again(self):
        ask_tk, problems = tk.Menu.tk_popup, []

        def as_on_a_mac(menu, x, y, entry=""):
            """Run the command first, then come back to Tk's own code, as tk_popup does there."""
            labels = [menu.entrycget(i, "label") if menu.type(i) != "separator" else ""
                      for i in range(menu.index("end") + 1)]
            menu.invoke(next(i for i, label in enumerate(labels) if label.startswith("Bring settings")))
            ask_tk(menu, x, y, entry)

        def click(bar):
            bar.post(*next(pair for pair in bar.buttons if pair[0].cget("text") == "Data"))

        build = altgui.create_window

        def create(root, *args):
            window, close = build(root, *args)
            root.after(50, click, window.menubar)
            return window, close

        with patch.object(tk.Menu, "tk_popup", as_on_a_mac), patch.object(altgui, "create_window", create), \
                patch.object(errlog, "note", lambda where=None: problems.append((where, sys.exc_info()[1]))):
            again = altgui.launch(str(self.sv))
        self.assertEqual(problems, [])
        self.assertEqual(again, str(self.sv))
        saved = json.loads(self.own.read_text(encoding="utf-8"))
        self.assertEqual(saved["sv_path"], str(self.sv))         # not the other computer's folder

    def test_the_next_window_has_its_own_fonts(self):
        for _window in range(2):
            root = tk.Tk()
            try:
                theme.apply(root)
                self.assertIn(theme.font(4, True), root.tk.splitlist(root.tk.call("font", "names")))
            finally:
                root.destroy()

    def test_a_menu_that_cannot_open_still_says_so(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        menu = tk.Menu(root)
        with patch.object(menu, "tk_popup", side_effect=tk.TclError("no")), self.assertRaises(tk.TclError):
            widgets.show_menu(menu, 0, 0)


if __name__ == "__main__":
    unittest.main()
