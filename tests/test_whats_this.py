"""Help in Search, the line at the top of each tab, and "What's this?"."""
from operator import attrgetter
from pathlib import Path
import re
import tkinter as tk
import unittest
from unittest.mock import patch

from forever_app.help import buttontips, helptopics, tabnotes, whatsthis
from tests.realistic import window
from tests.test_large_text import descendants

ASKED = ("TCheckbutton", "TRadiobutton", "Radiobutton", "TCombobox", "TEntry", "Entry", "TSpinbox", "Canvas", "Text",
         "TButton", "TMenubutton")


def shown(ui):
    """Every page of the window in turn."""
    for frame in ui.notebook.tabs():
        ui.notebook.select(frame)
        ui.app.root.update()
        tab = ui.notebook.tab(frame, "text")
        pages = ui.dungeons.dj_pages.tabs() if tab in ("Dungeons", "Raids") else [None]
        for page in pages:
            if page:
                ui.dungeons.dj_pages.select(page)
            ui.app.root.update()
            yield tab


class Words(unittest.TestCase):
    def test_words_are_short_sentences(self):
        said = [*whatsthis.COLUMNS.values(), *whatsthis.IN_TABLE.values(), *whatsthis.CHOICES.values(),
                *(w for _n, w in (*whatsthis.THINGS.values(), *whatsthis.PARTS.values())),
                *helptopics.VISITS.values(), whatsthis.A_RANK, whatsthis.A_WEAPON]
        for words in said:
            self.assertRegex(words, r"(?s)^[A-Z~].*[.]$")
            self.assertLess(len(words), 170, words)

    def test_every_tab_has_a_line(self):
        self.assertEqual(set(helptopics.VISITS), set(helptopics.TOPICS))


class Asking(unittest.TestCase):
    maxDiff = None

    def test_everything_in_the_window_has_words_of_its_own(self):
        with window(self) as ui:
            missing = set()
            for tab in shown(ui):
                known = ui.ask.known()
                for widget in filter(tk.Misc.winfo_viewable, descendants(ui.app.root)):
                    if widget.winfo_class() == "Treeview":
                        self.columns(ui, tab, widget, missing)
                    elif widget.winfo_class() in ASKED:
                        self.words(ui, tab, widget, missing)
                self.assertGreater(len(known), 40)
            self.assertEqual(missing, set())

    def words(self, ui, tab, widget, missing):
        about = ui.ask.about(widget, widget.winfo_rootx() + 2, widget.winfo_rooty() + 2)
        if about[1] in ("", helptopics.find(*ui.help.where()).about):
            missing.add((tab, widget.winfo_class(), str(widget).split("!notebook")[-1],
                         widget.cget("text") if "button" in widget.winfo_class().lower() else ""))

    def columns(self, ui, tab, tree, missing):
        x, top = tree.winfo_rootx(), tree.winfo_rooty()
        for at in range(2, tree.winfo_width() - 2, 12):
            about = ui.ask.about(tree, x + at, top + 8)
            if not about[0] and at > tree.winfo_width() - 20:
                continue
            if not about[1]:
                missing.add((tab, "column", about[0]))

    def test_every_named_control_exists(self):
        with window(self) as ui:
            for _tab in shown(ui):
                pass
            for path in whatsthis.THINGS:
                with self.subTest(path=path):
                    self.assertIsInstance(attrgetter(path)(ui), tk.Misc)

    def test_every_market_heading_has_words(self):
        market = (Path(__file__).parent.parent / "forever_app/market/tab_market.py").read_text(encoding="utf-8")
        for block in re.findall(r"_COLUMNS = \(\((.*?)\)", market, re.S):
            for name in re.findall(r'"([^"]+)"', block):
                self.assertIn(name, whatsthis.COLUMNS)

    def test_a_click_explains_and_does_nothing_else(self):
        with window(self) as ui:
            root, button = ui.app.root, ui.refresh_button
            root.update()
            with patch.object(ui.app, "reload") as reload:
                ui.ask.start()
                root.update()
                self.assertIsNotNone(ui.ask.catcher)
                x, y = button.winfo_rootx() + 5, button.winfo_rooty() + 5
                ui.ask.catcher.event_generate("<ButtonRelease-1>", rootx=x, rooty=y)
                root.update()
                self.assertIsNone(ui.ask.catcher)
                self.assertIsNone(root.grab_current())
                self.assertEqual(self.card(ui), ["Refresh (F5)", buttontips.TIPS["Refresh (F5)"]])
                reload.assert_not_called()
            ui.status.event_generate("<ButtonPress-1>")
            root.update()
            self.assertIsNone(ui.ask.card.window)
            self.assertFalse(ui.app.tooltip.quiet)

    def test_the_keyboard_alone(self):
        with window(self) as ui:
            root = ui.app.root
            ui.notebook.select(ui.items.items_tab.frame)
            root.update()
            root.focus_force()
            ui.items.box.focus_set()
            root.update()
            ui.app.commands.run("whats-this")
            root.update()
            ui.ask.catcher.event_generate("<Return>")
            root.update()
            self.assertEqual(self.card(ui), ["Find", "Shows only items with this in their name."])
            ui.ask.start()
            root.update()
            ui.ask.catcher.event_generate("<Escape>")
            root.update()
            self.assertIsNone(ui.ask.catcher)
            self.assertIsNone(ui.ask.card.window)

    def test_a_symbol_in_a_cell(self):
        with window(self) as ui:
            ui.notebook.select(ui.professions.prof_frame)
            ui.app.root.update()
            tree = ui.professions.prof_tab.tree
            row = tree.get_children()[0]
            tree.set(row, tree["columns"][1], "75 ▲")
            ui.app.root.update()
            left, top, wide, high = tree.bbox(row, tree["columns"][1])
            about = ui.ask.about(tree, tree.winfo_rootx() + left + wide // 2, tree.winfo_rooty() + top + high // 2)
            self.assertIn(whatsthis.SYMBOLS["▲"], about)
            self.assertEqual(about[1], whatsthis.A_RANK)

    @staticmethod
    def card(ui):
        return [w.cget("text") for w in descendants(ui.ask.card.window) if isinstance(w, tk.Label)] if ui.ask.card.window else []


class Search(unittest.TestCase):
    def test_map_lists_the_maps_and_takes_you_there(self):
        with window(self) as ui:
            tasks, buttons = ui.help.matches("map")
            said = [t[0] for t in tasks] + [b[0] for b in buttons]
            for name in ("Open the world map", "Make the map bigger", "Zone map", "Entrance map"):
                self.assertIn(name, said)
            self.assertEqual(len({t[0] for t in tasks}), len(tasks))
            ui.search.open_search("floor map")
            words = ui.details.drawer_text.get("1.0", "end")
            self.assertIn("Help\n", words)
            self.assertIn("See the floor map", words)
            self.assertEqual(ui.help.matches("xyzzy"), ([], []))

    def test_every_help_result_goes_to_its_page(self):
        with window(self) as ui:
            ui.dungeons.index.dungeon_only.set(False)
            shows = [(tab, page, *task[1:]) for tab, page, task in helptopics.tasks() if task[1] == "show"]
            self.assertGreater(len(shows), 40)
            for _tab in shown(ui):              # drawn once. No way through a map is looked for below, as nothing waits there
                pass
            for tab, page, kind, target, note in shows:
                with patch.object(ui.help, "point") as point, patch.object(ui.zones, "map_task"), patch.object(
                        ui.app.callbacks, "after", lambda _ms, action, *args, name=None: action(*args)):
                    ui.help.do_there(tab, page, kind, target, note)
                    ui.app.root.update_idletasks()
                self.assertEqual(ui.help.where(), (tab, page))
                point.assert_called_once_with(attrgetter(target)(ui), note)


class Lines(unittest.TestCase):
    def test_closed_once_is_closed_for_good(self):
        with window(self) as ui:
            notes, root = ui.app.tab_notes, ui.app.root
            for tab in shown(ui):
                self.assertIn(tab, notes.bars)
                self.assertTrue(notes.bars[tab].winfo_viewable())
            ui.notebook.select(0)
            root.update()
            with patch.object(ui.app.saving, "persist_settings") as saved:
                notes.close("Characters")
                saved.assert_called_once()
            self.assertEqual(ui.app.settings[tabnotes.CLOSED], ["Characters"])
            ui.notebook.select(1)
            ui.notebook.select(0)
            root.update()
            self.assertNotIn("Characters", notes.bars)
            with patch.object(ui.app.saving, "persist_settings"):
                notes.bring_back()
            self.assertIn("Characters", notes.bars)


if __name__ == "__main__":
    unittest.main()
