import tempfile
import tkinter as tk
from tkinter import ttk
from tests.window_fixture import opened
import unittest
from pathlib import Path
from unittest.mock import patch

from forever_app.online import artworkui
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_app.window.commands import Registry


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

        self.assertEqual(labels(ui.who.picker), ["Ada (20)", None, "Show all", "Show none", None, "Remove a character"])
        data = ["Refresh from the saved files", "Refresh when the game saves new data", None,
                "Choose WoW folder...", "Bring settings from another copy...",
                "Flight times…", "Quest times…", "Install companion addon", None,
                "Save as a web page…", "Share my notes…", "Import notes…", None, "Work offline"]
        data += ["Fetch icons and tooltips from Wowhead", "Download icons, names and quest notes automatically",
                 "Show character pictures from the armory"]
        if not artworkui.ImageTk:
            data.append("Pillow missing - run: python -m pip install pillow")
        self.assertEqual(labels(ui.data_menu), data)
        self.assertEqual(labels(ui.view_menu), [
            "Larger text", "Smaller text", "Normal text size", None,
            *("Text size %d" % n for n in theme.SIZES), None, "Character columns", "Tabs", None, "World map", "Settings..."])
        view = ui.view_menu
        submenu = view.nametowidget(view.entrycget("Character columns", "menu"))
        self.assertEqual(labels(submenu), ["All columns", "Compact"])
        self.assertIn("columns:Compact", dict(ui.commands.matches("compact")))
        self.assertEqual(labels(ui.help_menu), [
            "Help for this page", "What's this?", "What's new", None, "Check for updates", "Open the download page",
            "Open the error log", "Report a problem...", "Setup check", "What it reads and changes", None,
            f"About {theme.APP_NAME} {theme.VERSION}"])
        root.update()
        root.focus_force()
        root.event_generate("<Control-k>")
        root.update()
        self.assertEqual(root.focus_get(), ui.search.search_entry)
        for box in tk.Text(root), ttk.Entry(root):
            with self.subTest("a shortcut leaves what is typed alone", box=box.winfo_class()):
                box.place(x=0, y=0)
                box.insert("insert", "Pull the left pack")
                box.mark_set("insert", "1.4") if box.winfo_class() == "Text" else box.icursor(4)
                box.focus_force()
                root.update()
                box.event_generate("<Control-k>")
                root.update()
                self.assertEqual(box.get(*(["1.0", "end-1c"] if box.winfo_class() == "Text" else [])), "Pull the left pack")
                self.assertEqual(root.focus_get(), ui.search.search_entry)
                self.assertFalse(root.bind_class(box.winfo_class(), "<Alt-Left>"))
                box.destroy()
        self.assertIn("reload", dict(ui.commands.matches("F5")))
        self.assertIn("raid:Onyxia's Lair", dict(ui.commands.matches("onyxia")))

    def test_tab_order_and_shortcuts(self):
        self.launch(self.check_navigation)

    def check_navigation(self, root, ui):
        pages = ui.notebook.tabs()
        self.assertEqual(len(pages), 11)
        for n, page in enumerate(pages):
            label = ui.notebook.tab(page, "text")
            if n < 9:
                root.focus_force()
                root.event_generate(f"<Control-Key-{n+1}>")
            else:
                ui.commands.run("tab:" + label)
            root.update()
            self.assertEqual(ui.notebook.select(), page)
        ui.commands.run("settings")
        root.update()
        self.assertFalse(any(hasattr(ui.app, k) for k in (
            "items_tab", "upgrade_tab", "chars_tab", "drawer_text", "dj_search", "dj_pages")))

    def test_equipment_target(self):
        self.launch(self.check_target)

    def check_target(self, root, ui):
        tab = ui.commands.actions["tab:Equipment"].handler.__self__
        owner = ui.who.char_key("Ada")
        role = tab.role_for("Ada", ui.app.by_name["Ada"]["class"])
        rows = [dict(item=i, slot="Head", slot_id=1, gain=30-i, info=dict(random=False, req=1),
                     sources=[dict(kind="worn")], replaces_random=False, pct=None) for i in range(1, 26)]
        tab.planner.results["Ada", role, tab.levels_ahead()] = rows, [], "now"
        with patch.object(tab, "places_from", return_value=[]), patch.object(tab, "weapon_doubt", return_value=None), \
                patch.object(tab, "source_text", return_value=""), patch.object(ui.app.panel, "item_name", side_effect=str):
            for item in (24, 2):
                ui.who.set_all(False)
                tab.slot_var.set("Feet")
                if item == 24:
                    ui.details.follow_alert("Ada", ("equip", owner, item))
                else:
                    ui.commands.run("tab:Equipment", owner, item)
                root.update()
                self.assertEqual(ui.who.current_character(), "Ada")
                self.assertEqual(ui.notebook.select(), str(tab.equip_frame))
                tree = tab._upgrade_table.tree
                self.assertEqual(tree.selection(), (tree.focus(),))
                self.assertEqual(tab.upgrade_details[tree.focus()][0]["item"], item)
                if item == 24:
                    ui.commands.run("back")
                    root.update()
                    self.assertEqual(ui.notebook.index("current"), 0)
            ui.who.set_all(False)
            self.assertFalse(tab._upgrade_table.tree.get_children())
            self.assertFalse(tab.upgrade_details)

    def test_link_only_requires_a_command(self):
        from types import SimpleNamespace
        from forever_app.panel.detailspanel import DetailsPanel
        commands = Registry(None)
        calls = []
        commands.add("tab:Equipment", "Equipment", lambda *args: calls.append(args))
        DetailsPanel(SimpleNamespace(commands=commands), None).open_link(("equip", "Ada", 42))
        self.assertEqual(calls, [("Ada", 42)])

    def test_feature_commands(self):
        self.launch(self.check_features)

    def check_features(self, root, ui):
        app, commands = ui.app, ui.commands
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
            owner = app.who.char_key("Ada") if key == "preferences" else "Ada"
            self.assertEqual(app.panel.nav["stack"][-1][0][:2], (key, owner))
        with patch.object(app.zones_tab, "open_world") as world:
            commands.run("world")
            world.assert_called_once()
        commands.run("tab:Legacy")
        root.update()
        book = ui.notebook
        self.assertEqual(book.tab(book.select(), "text"), "Legacy")

    def test_both_search_links_select_the_raid_and_sort_preserves_heading(self):
        self.launch(self.check_instances)

    def check_instances(self, root, ui):
        app, commands = ui.app, ui.commands
        tab = app.dungeons_tab.open_dungeon_named.__self__
        entry = ui.search.search_entry
        entry.insert(0, "Barrow Deeps")
        entry.focus_force()
        with patch.object(app.panel, "rich_text") as output, patch.object(app.dungeons_tab.index, "dungeon_list", return_value=[]):
            ui.search.open_search()
            root.update()
            parts = output.call_args.args[1]
        links = {}
        for part in parts:
            if part[1] == "sub":
                section = part[0].strip()
            if part[0] == "Barrow Deeps":
                links[section] = part[2][1]
        self.assertEqual(set(links), {"Commands", "Dungeons"})
        table = tab.index.dungeon_tab
        for invoke in links.values():
            commands.run("tab:Dungeons")
            root.update()
            self.assertEqual(table.tree.heading("Dungeon", "text").split()[0], "Dungeon")
            invoke()
            root.update()
            self.assertEqual(ui.notebook.select(), str(tab.raid_frame))
            self.assertEqual(tab.index.picked_entry()["name"], "Barrow Deeps")
            table.sort("Dungeon")
            self.assertEqual(table.tree.heading("Dungeon", "text").split()[0], "Raid")
        commands.run("preparation")
        root.update()
        self.assertEqual(tab.dj_pages.select(), str(tab.quests.prep_box))
        with patch.object(app, "say") as status, patch("forever_app.maps.mapview.LargeMap") as view:
            commands.run("large-map")
            root.update()
            view.assert_not_called()
            self.assertIn("floor", status.call_args.args[0])
        commands.run("preparation")
        root.update()
        self.check_large_map(root, tab, commands)

    def check_large_map(self, root, tab, commands):
        canvas = tab.routes.dj_map

        def paint():
            canvas.floor_box = (0, 0, 50, 50)
            canvas.floor_image = object()
            canvas.floor_title = "Barrow Deeps"
            canvas.coords_label.button.state(["!disabled"])

        with patch.object(tab.routes, "draw_map", paint), patch("forever_app.maps.mapview.floor_scene"), patch("forever_app.maps.mapview.LargeMap") as view:
            commands.run("large-map")
            root.update()
            self.assertEqual(tab.dj_pages.select(), str(tab.routes.dj_map_page))
            view.assert_called_once()
            self.assertEqual(view.call_args.args[1], "Barrow Deeps")

    def launch(self, check):
        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts):
            saved = Path(tmp)/"SavedVariables"
            saved.mkdir()
            (saved/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            with opened(self, saved) as ui:
                check(ui.app.root, ui)
