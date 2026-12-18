import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import altgui
import theme
from commands import Registry


class Commands(unittest.TestCase):
    def test_alias_and_enabled_check(self):
        calls = []
        reg = Registry(None)
        reg.add("next", "What next?", lambda: calls.append(1), aliases=("route",))
        reg.add("off", "Route", lambda: calls.append(2), enabled=lambda: False)
        self.assertEqual(reg.matches("route"), [("next", "What next?")])
        reg.run("off")
        reg.run("next")
        self.assertEqual(calls, [1])

    def test_real_menus_and_search_shortcut(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs Tk display")

        def labels(menu):
            return [None if menu.type(i) == "separator" else menu.entrycget(i, "label")
                    for i in range(menu.index("end") + 1)]

        def run(root):
            import sys
            ui = sys._getframe(1).f_locals
            try:
                self.assertEqual(labels(ui["picker"]), ["Ada (20)", None, "Show all", "Show none"])
                data = ["Refresh from the saved files", "Refresh when the game saves new data", None,
                        "Choose WoW folder...", "Bring settings from another copy...",
                        "Check Altoholic installation", "Install companion addon", None,
                        "Share my notes…", "Import notes…", None]
                data += (["Fetch icons and tooltips from Wowhead",
                          "Download icons, names and quest notes automatically"]
                         if altgui.wowhead else ["wowhead.py not found"])
                if altgui.armory:
                    data.append("Show character pictures from the armory")
                if not altgui.ImageTk:
                    data.append("Pillow missing - run: python -m pip install pillow")
                self.assertEqual(labels(ui["data_menu"]), data)
                self.assertEqual(labels(ui["view_menu"]), [
                    "Larger text", "Smaller text", "Normal text size", None,
                    *("Text size %d" % n for n in theme.SIZES), None, "World map", "Settings..."])
                self.assertEqual(labels(ui["help_menu"]), [
                    "Check for updates", "Open the download page", "Open the error log",
                    "Report a problem...", "Setup check", None, f"About {theme.APP_NAME} {theme.VERSION}"])
                root.update()
                root.focus_force()
                root.event_generate("<Control-k>")
                root.update()
                self.assertEqual(root.focus_get(), ui["search_entry"])
                self.assertIn("reload", dict(ui["commands"].matches("F5")))
                self.assertIn("raid:Onyxia's Lair", dict(ui["commands"].matches("onyxia")))
            finally:
                root.destroy()

        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(tk.Tk, "mainloop", run), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(altgui, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts):
            (Path(tmp)/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            altgui.launch(tmp)
