"""Find boxes say how much is left and clear themselves, and the Characters list keeps to who is picked."""
import unittest
from unittest.mock import patch

from forever_altstatus import todo
from forever_app.program import ownfiles
from tests import realistic
from tests.window_fixture import opened, until
from forever_app.window import widgets

# The page to be on, where its box is, some words, and how much of the list they leave (one, when it isn't said).
BOXES = (("Items", "items.box", "cloth", "16 of 40"), ("Market", "market.market_find", "vest", "1 of 2"),
         ("Bags & Mail", "bags.bag_search", "cloth", "4 of 10"), ("Professions", "professions.find.box", "cloak", "1 of 3"),
         ("Dungeons", "dungeons.index.search_box", "pantry", None), ("Legacy", "legacy.legacy_page.find", "rank", "54 of 130"))


def press(box, key):
    box.focus_force()
    box.update()
    box.event_generate(key)
    box.update()


class Boxes(unittest.TestCase):
    def test_each_says_how_much_is_left_and_escape_clears_it_first(self):
        with realistic.window(self) as ui:
            for page, path, words, count in BOXES:
                with self.subTest(page):
                    ui.app.commands.run("tab:" + page)
                    ui.details.open_item(2589)
                    box = ui
                    for name in path.split("."):
                        box = getattr(box, name)
                    ui.app.root.update()
                    self.assertFalse(box.cross.winfo_ismapped())
                    count = count or "1 of %d" % len(ui.dungeons.index.dungeon_rows)
                    for typed, left in ((words, count), ("nothing is called this", "0 of " + count.split()[-1])):
                        box.delete(0, "end")
                        box.insert(0, typed)
                        until(ui, lambda count=box.count, left=left: count.cget("text") == left)   # Professions waits for a pause
                        ui.app.root.update()
                        self.assertTrue(box.cross.winfo_ismapped() and box.count.winfo_ismapped())
                    press(box, "<Escape>")
                    self.assertEqual((box.get(), box.cross.winfo_ismapped(), ui.details.nav["open"]), ("", 0, True))
                    press(box, "<Escape>")
                    self.assertFalse(ui.details.nav["open"])

    def test_the_count_is_of_the_rows_shown(self):
        with realistic.window(self) as ui:
            box, rows = ui.items.box, ui.items.items_tab.tree
            whole = len(rows.get_children())
            ui.items.query.set("cloth")
            self.assertEqual(box.count.cget("text"), "%d of %d" % (len(rows.get_children()), whole))
            ui.items.group_var.set(True)
            ui.items.query.set("")
            whole = len(rows.get_children())
            ui.items.query.set("cloth")
            self.assertEqual(box.count.cget("text"), "%d of %d" % (len(rows.get_children()), whole))

    def test_a_click_on_the_cross_clears_it_and_leaves_you_typing(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("tab:Items")
            ui.items.query.set("cloth")
            ui.app.root.update()
            ui.items.box.cross.invoke()
            ui.app.root.update()
            self.assertEqual(ui.items.query.get(), "")
            self.assertIs(ui.app.root.focus_lastfor(), ui.items.box)

    def test_leaving_search_takes_its_words_and_its_page_away(self):
        with realistic.window(self) as ui:
            ui.search.search_for("cloth")
            press(ui.search.search_entry, "<Escape>")
            self.assertEqual((ui.search.search_var.get(), ui.details.nav["open"]), ("", False))


class CharacterList(unittest.TestCase):
    def test_a_right_click_picks_the_character(self):
        with realistic.window(self) as ui:
            table = ui.characters.chars_tab
            rows = {table.tree.set(iid, "Character"): iid for iid in table.tree.get_children()}
            with patch.object(widgets, "show_menu"):
                for who in ("Dora", "Bram"):
                    table.popup(rows[who], ui.characters.char_menu)
                    self.assertEqual(ui.app.who.picked(), who)
                    self.assertIn(who, ui.app.who.button.cget("text"))

    def test_it_starts_at_the_picked_character(self):
        for n, picked, rows in ((1, "Ada", 2), (2, "Bram", 3), (3, "Cora", 2), (4, "Dora", 1)):
            with self.subTest(picked, rows=rows), realistic.sample() as folder, patch.object(todo, "share_rows", return_value=rows):
                ownfiles.load_settings()["current_character"] = "Player-1-%08d" % n
                with opened(self, folder) as ui:
                    ui.app.root.update()
                    tree = ui.characters.chars_tab.tree
                    self.assertEqual((int(str(tree.cget("height"))), len(tree.get_children())), (rows, 4))
                    self.assertEqual(tree.set(tree.selection()[0], "Character"), picked)
                    _x, y, _width, height = tree.bbox(tree.selection()[0]) or (0, 9999, 0, 0)
                    self.assertLessEqual(y + height, tree.winfo_height(), "%s is out of view" % picked)


class NotDrawnYet(unittest.TestCase):
    def test_a_list_goes_to_its_row_when_it_is_first_drawn(self):
        with realistic.window(self) as ui:
            for row in (0, 1, 12, 29):
                with self.subTest(row):
                    box = widgets.tk.Toplevel(ui.app.root)
                    box.withdraw()
                    table = widgets.Table(None, "Rows", ("Row",), (100,), (), parent=box)
                    table.frame.pack(fill="both", expand=True)
                    rows = [table.add((n,), {"Row": n}) for n in range(30)]
                    table.see(rows[row])
                    box.geometry("200x200+0+0")
                    box.deiconify()
                    for _ in range(5):
                        ui.app.root.update()
                    self.assertTrue(table.tree.bbox(rows[row]))
                    box.destroy()


class EnterInSearch(unittest.TestCase):
    def test_it_opens_what_has_that_name_and_else_goes_into_the_list(self):
        with realistic.window(self) as ui:
            panel, box = ui.app.panel, ui.search.search_entry

            def enter(words):
                box.focus_force()
                ui.search.search_var.set(words)
                box.event_generate("<Return>")
                ui.app.root.update()
                return panel.nav["stack"][-1].key[0]
            self.assertNotEqual(enter("ada"), "search")
            self.assertEqual(enter("ad"), "search")
            self.assertIs(ui.app.root.focus_get(), panel.drawer_text)
            self.assertEqual(enter("zzqx"), "search")
            self.assertIs(ui.app.root.focus_get(), box)


if __name__ == "__main__":
    unittest.main()
