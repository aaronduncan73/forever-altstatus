"""Enter and the menu key work the same on every list, and the keyboard gets into the details panel and back."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from forever_app.panel import detailspanel
from tests import realistic
from tests.window_fixture import until
from forever_app.window import theme, widgets

LISTS = (("Characters", "characters.chars_tab"), ("Items", "items.items_tab"), ("Market", "market.market_tab"),
         ("Professions", "professions.recipe_tab"), ("Reputation & skills", "reputation.skill_tab"),
         ("Zones", "zones.zone_quests"))


def reach(ui, path):
    for name in path.split("."):
        ui = getattr(ui, name)
    return ui


class Notes(unittest.TestCase):
    def test_tab_goes_on_to_the_next_box_and_leaves_the_note_alone(self):
        with realistic.window(self) as ui:
            root = ui.app.root
            boxes = [tk.Text(root, height=1, width=9) for _ in range(2)]
            for n, box in enumerate(boxes):
                box.place(x=0, y=40*n)
            boxes[0].insert("1.0", "Left pack first")
            boxes[0].focus_force()
            root.update()
            boxes[0].event_generate("<Tab>")
            root.update()
            self.assertEqual(boxes[0].get("1.0", "end-1c"), "Left pack first")
            self.assertIs(root.focus_get(), boxes[1])


class Focus(unittest.TestCase):
    def test_a_link_and_the_tabs_show_that_the_keyboard_is_there(self):
        with realistic.window(self) as ui:
            root, link = ui.app.root, ui.characters.game_link
            before = str(link.cget("background"))
            link.focus_force()
            root.update()
            self.assertNotEqual(str(link.cget("background")), before)
            ui.notebook.focus_force()
            root.update()
            self.assertEqual(str(link.cget("background")), before)
            style = ttk.Style(root)
            self.assertNotEqual(style.lookup("TNotebook.Tab", "focuscolor"), style.lookup("TNotebook.Tab", "background"))
            self.assertNotEqual(style.lookup("TNotebook.Tab", "focuscolor"), theme.BG)


class Lists(unittest.TestCase):
    def on_each(self, check):
        with realistic.window(self) as ui:
            for page, path in LISTS:
                with self.subTest(page):
                    ui.app.commands.run("tab:" + page)
                    ui.app.root.update()
                    until(ui, lambda: "Checking" not in ui.zones.zone_note.cget("text"))    # Zones then draws its lists again
                    table = reach(ui, path)
                    row = table.tree.get_children("")[-1]
                    table.see(row)
                    ui.app.root.update()
                    check(ui, table, row)
                    ui.details.close_drawer()

    def test_enter_opens_what_a_click_opens_and_then_goes_into_it(self):
        def check(ui, table, row):
            panel, tree = ui.details, table.tree
            x, y, _width, height = tree.bbox(row, table.columns[0])
            for press in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                tree.event_generate(press, x=x + 4, y=y + height // 2)
            ui.app.root.update()
            clicked = panel.showing()
            self.assertIsNotNone(clicked)
            panel.close_drawer()
            tree.focus(row)
            with patch.object(panel, "enter") as goes_in:
                table.keyboard.press()
                self.assertEqual(panel.showing(), clicked)
                goes_in.assert_not_called()
                table.keyboard.press()
                goes_in.assert_called_once_with()
        self.on_each(check)

    def test_the_menu_key_opens_the_menu_below_the_row(self):
        def check(_ui, table, row):
            table.tree.focus(row)
            with patch.object(widgets, "show_menu") as shown:
                table.keyboard.press_menu()
            menu, x, y = shown.call_args.args
            left, top, _width, height = table.tree.bbox(row)
            self.assertEqual(y, table.tree.winfo_rooty() + top + height)
            self.assertTrue(0 <= x - table.tree.winfo_rootx() - left < 40)
            self.assertEqual(menu.entrycget("end", "label"), "Copy the whole list")
        self.on_each(check)

    def test_a_list_reached_with_tab_has_a_row_to_start_from(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("tab:Items")
            ui.app.root.update()
            tree, keyboard = ui.items.items_tab.tree, ui.items.items_tab.keyboard
            tree.selection_set()
            tree.focus("")
            keyboard.arrive()
            ui.app.root.update()
            first = tree.get_children("")[0]
            self.assertEqual((tree.focus(), tree.selection()), (first, (first,)))
            self.assertTrue(all(line.winfo_ismapped() for line in keyboard.ring))
            keyboard.depart()
            ui.app.root.update()
            self.assertFalse(any(line.winfo_ismapped() for line in keyboard.ring))

    def test_page_keys_take_the_row_along_and_leave_none_cut_off(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("tab:Items")
            ui.app.root.geometry("900x505")
            ui.app.root.update()
            tree, keyboard = ui.items.items_tab.tree, ui.items.items_tab.keyboard
            rows = tree.get_children("")
            keyboard.start()
            at = [0]
            for key in ("Next", "Next", "Prior", "End", "Next", "Home", "Prior"):
                keyboard.jump(Mock(keysym=key))
                ui.app.root.update()
                at.append(rows.index(tree.focus()))
                self.assertEqual(tree.selection(), (tree.focus(),))
                _x, y, _width, height = tree.bbox(tree.focus())
                self.assertLessEqual(y + height, tree.winfo_height(), key)
            page = at[1]
            self.assertGreater(page, 3)
            self.assertEqual(at[2:], [2 * page, page, len(rows) - 1, len(rows) - 1, 0, 0])

    def test_a_zone_opens_its_map_and_a_profession_row_picks_the_character(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("tab:Zones")
            ui.app.root.update()
            with patch.object(ui.zones, "open_outdoor") as opened:
                ui.zones.zone_tab.keyboard.press()
            self.assertEqual(opened.call_args.kwargs["zone"], ui.zones.selected_zone_row()[0]["zone"])
            ui.app.commands.run("tab:Professions")
            ui.app.root.update()
            table = ui.professions.prof_tab
            row = next(r for r in table.tree.get_children("") if table.tree.set(r, "Character") != ui.app.who.picked())
            table.tree.focus(row)
            table.keyboard.press()
            self.assertEqual(ui.app.who.picked(), table.tree.set(row, "Character"))

    def test_every_list_of_a_dungeon_has_a_menu(self):
        with realistic.window(self) as ui:
            ui.app.links.open_dungeon(realistic.CAVE)
            ui.app.root.update()
            for path, first in (("index.dungeon_tab", "Copy row"), ("loot.dj_boss_tab", "Copy row"),
                                ("loot.dj_loot_tab", "Item details")):
                with self.subTest(path):
                    table = reach(ui.dungeons, path)
                    table.tree.focus(table.tree.get_children("")[0])
                    with patch.object(widgets, "show_menu") as shown:
                        table.keyboard.press_menu()
                    self.assertEqual(shown.call_args.args[0].entrycget(0, "label"), first)


class Panel(unittest.TestCase):
    def long_page(self, panel):
        """Eighty lines, with a link in each."""
        text = panel.detail_window(("long",), "A long page", lambda: self.long_page(panel))
        panel.rich_text(text, [part for n in range(80) for part in (("Line %d" % n, "", ("item", 2589)), ("\n", ""))])

    def test_back_returns_to_the_line_and_the_link_it_left(self):
        with realistic.window(self) as ui:
            panel, text = ui.details, ui.details.drawer_text
            self.long_page(panel)
            ui.app.root.update()
            text.yview("40.0")
            ui.app.root.update()
            panel.links.at = 43
            panel.links.follow(panel.links.places()[43].tag)
            ui.app.root.update()
            self.assertEqual((panel.showing(), panel.links.at, text.index("@0,0")), (("item", 2589), 0, "1.0"))
            panel.drawer_back()
            ui.app.root.update()
            self.assertEqual((panel.showing(), panel.links.at, text.index("@0,0")), (("long",), 43, "40.0"))
            panel.open_item(2996)
            self.assertEqual(panel.links.at, 0)

    def test_the_place_waits_until_a_page_has_been_worked_out(self):
        with realistic.window(self) as ui:
            panel, text = ui.details, ui.details.drawer_text
            self.long_page(panel)
            text.yview("40.0")
            ui.app.root.update()
            panel.open_item(2589)

            def slowly():
                panel.rich_text(panel.detail_window(("long",), "A long page", slowly), [("Working it out...", "dim")])
            panel.nav["stack"][0] = panel.nav["stack"][0]._replace(reopen=slowly)
            panel.drawer_back()
            self.assertEqual(text.index("@0,0"), "1.0")
            panel.rich_text(text, [("Line %d\n" % n, "") for n in range(80)])
            ui.app.root.update()
            self.assertEqual(text.index("@0,0"), "40.0")

    def test_the_keyboard_goes_into_the_panel_and_back_to_the_list(self):
        with realistic.window(self) as ui, \
                patch.object(detailspanel, "holder", lambda root: root.focus_lastfor()):       # also without a real one
            ui.app.commands.run("tab:Characters")
            ui.app.root.update()
            panel, tree = ui.details, ui.characters.chars_tab.tree
            tree.focus_set()
            panel.open_item(2589)
            for wanted in (panel.drawer_text, tree, panel.drawer_text):
                panel.go_between()
                self.assertEqual(ui.app.root.focus_lastfor(), wanted)
            panel.close_drawer()
            self.assertEqual(ui.app.root.focus_lastfor(), tree)
            panel.open_item(2589)
            panel.enter()
            ui.app.commands.run("tab:Items")            # the list it came from is out of sight
            ui.app.root.update()
            panel.close_drawer()
            self.assertEqual(ui.app.root.focus_lastfor(), ui.notebook)


if __name__ == "__main__":
    unittest.main()
