"""Exercise the actual first-run buttons against a changing local installation."""
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk
import unittest
from unittest.mock import patch

import altgui
import companion
import theme


class Start(unittest.TestCase):
    def test_recheck_without_restarting(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Tk needs a display")

        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)

        def inspect(root):
            widgets = list(children(root))
            buttons = {w["text"]: w for w in widgets if isinstance(w, ttk.Button)}

            def check(message):
                root.update()
                labels = " ".join(str(w["text"]) for w in widgets if isinstance(w, ttk.Label))
                self.assertIn(message, labels)
                self.assertTrue({"Open download page", "Choose folder...", "Check again"} <= buttons.keys())

            check("Altoholic missing")
            buttons["Open download page"].invoke()
            browser.assert_called_once_with(companion.ALTOHOLIC_PAGE)
            for name in companion.REQUIRED:
                if name == "DataStore_Quests":
                    continue
                (addons / name).mkdir()
                (addons / name / (name + ".toc")).write_text("## Interface: 16001")
            buttons["Check again"].invoke()
            check("partly installed")
            check("DataStore_Quests")
            (addons / "DataStore_Quests").mkdir()
            (addons / "DataStore_Quests/DataStore_Quests.toc").write_text("## Interface: 16001")
            buttons["Check again"].invoke()
            check("no saves yet")
            check("/reload")
            (sv / "DataStore_Characters.lua").write_text("DataStore_Characters_Info = {}")
            buttons["Check again"].invoke()

        with tempfile.TemporaryDirectory() as tmp, patch.object(tk.Tk, "mainloop", inspect), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch("webbrowser.open") as browser, patch("ownfiles.load_settings", return_value={}), \
                patch("accountchoice.remember_sv", side_effect=lambda p: p), \
                patch("altgui.launch", return_value=None) as launch:
            game = Path(tmp) / "_forever_"
            sv = game / "WTF/Account/Ada/SavedVariables"
            addons = game / "Interface/AddOns"
            sv.mkdir(parents=True)
            addons.mkdir(parents=True)
            altgui.run(str(sv))
            launch.assert_called_once_with(str(sv), {})
