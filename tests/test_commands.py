import tempfile
import sys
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
        self.launch(self.check_menus)

    def check_menus(self, root, ui):
        def labels(menu):
            return [None if menu.type(i) == "separator" else menu.entrycget(i, "label")
                    for i in range(menu.index("end") + 1)]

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
            *("Text size %d" % n for n in theme.SIZES), None, "Character columns", None, "World map", "Settings..."])
        view = ui["view_menu"]
        submenu = view.nametowidget(view.entrycget("Character columns", "menu"))
        self.assertEqual(labels(submenu), ["All columns", "Compact"])
        self.assertIn("columns:Compact", dict(ui["commands"].matches("compact")))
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

    def test_feature_commands(self):
        self.launch(self.check_features)

    def check_features(self, root, ui):
        app, commands = ui["app"], ui["commands"]
        queries = {"Gear sets": "gear-sets", "sets": "gear-sets", "World map": "world",
                   "map": "world", "What next": "next", "route": "next",
                   "levelling": "next", "Legacy": "tab:Legacy", "Preferences": "gear-preferences",
                   "Large map": "large-map", "Preparation": "preparation", "lockout": "tab:Raids",
                   "Barrow Deeps": "raid:Barrow Deeps", "raids": "tab:Raids"}
        for query, action in queries.items():
            with self.subTest(query=query):
                self.assertEqual(commands.matches(query)[0][0], action)
        for action, key in (("gear-sets", "sets"), ("gear-preferences", "preferences"), ("next", "next")):
            commands.run(action)
            owner = app.char_key("Ada") if key == "preferences" else "Ada"
            self.assertEqual(app.nav["stack"][-1][0][:2], (key, owner))
        with patch.object(app, "open_world") as world:
            commands.run("world")
            world.assert_called_once()
        commands.run("tab:Legacy")
        root.update()
        book = ui["notebook"]
        self.assertEqual(book.tab(book.select(), "text"), "Legacy")

    def test_both_search_links_select_the_raid_and_sort_preserves_heading(self):
        self.launch(self.check_instances)

    def check_instances(self, root, ui):
        app, commands = ui["app"], ui["commands"]
        tab = app.open_dungeon_named.__self__
        entry = ui["search_entry"]
        entry.insert(0, "Barrow Deeps")
        entry.focus_force()
        with patch.object(app, "rich_text") as output, patch.object(app, "dungeon_list", return_value=[]):
            entry.event_generate("<Return>")
            root.update()
            parts = output.call_args.args[1]
        links = {}
        for part in parts:
            if part[1] == "sub":
                section = part[0].strip()
            if part[0] == "Barrow Deeps":
                links[section] = part[2][1]
        self.assertEqual(set(links), {"Commands", "Dungeons"})
        table = tab.dungeon_tab
        for invoke in links.values():
            commands.run("tab:Dungeons")
            root.update()
            self.assertEqual(table.tree.heading("Dungeon", "text").split()[0], "Dungeon")
            invoke()
            root.update()
            self.assertEqual(ui["notebook"].select(), str(tab.raid_frame))
            self.assertEqual(tab.picked_entry()["name"], "Barrow Deeps")
            table.sort("Dungeon")
            self.assertEqual(table.tree.heading("Dungeon", "text").split()[0], "Raid")
        commands.run("preparation")
        root.update()
        self.assertEqual(tab.dj_pages.select(), str(tab.prep_box))
        with patch.object(app, "say") as status, patch("mapview.LargeMap") as view:
            commands.run("large-map")
            root.update()
            view.assert_not_called()
            self.assertIn("floor", status.call_args.args[0])
        commands.run("preparation")
        root.update()
        self.check_large_map(root, tab, commands)

    def check_large_map(self, root, tab, commands):
        canvas = tab.dj_map

        def paint():
            canvas.floor_box = (0, 0, 50, 50)
            canvas.floor_image = object()
            canvas.floor_title = "Barrow Deeps"
            canvas.coords_label.button.state(["!disabled"])

        with patch.object(tab, "draw_map", paint), patch("mapview.floor_scene"), patch("mapview.LargeMap") as view:
            commands.run("large-map")
            root.update()
            self.assertEqual(tab.dj_pages.select(), str(tab.dj_map_page))
            view.assert_called_once()
            self.assertEqual(view.call_args.args[1], "Barrow Deeps")

    def launch(self, check):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs Tk display")

        def run(root):
            errors = []
            root.report_callback_exception = lambda kind, error, tb: errors.append(error)
            try:
                root.update()
                check(root, sys._getframe(1).f_locals)
                if errors:
                    raise errors[0]
            finally:
                root.destroy()
                # Unmap handlers may queue idle jobs while Tk destroys this test window.
                for timer in root.tk.call("after", "info"):
                    root.tk.call("after", "cancel", timer)

        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(tk.Tk, "mainloop", run), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(altgui, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts):
            (Path(tmp)/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            altgui.launch(tmp)
