"""Measure actual Tk fonts and restore the Characters preset from disk."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_app.program import ownfiles
from forever_app.window.commands import Registry
from forever_app.window import theme
from forever_app.characters.tab_characters import CharactersTab
from forever_app.window.widgets import Table


class ColumnSizes(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY)
        isolated.start()
        self.addCleanup(isolated.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        theme.apply(self.root, 10)
        self.root.geometry("720x400")
        self.book = ttk.Notebook(self.root)
        self.book.pack(fill="both", expand=True)

    def test_sorted_headers_and_cells_survive_zoom_both_ways(self):
        samples = {"Fit": "99 can enter", "Req": "60", "Gain": "+123.4"}
        table = Table(self.book, "Upgrades", ("Item", *samples), (570, 40, 20, 20), {"Req", "Gain"})
        table.minimums(**samples)
        table.add(("Ada", *samples.values()), samples)
        for size in (10, 11, 12, 13, 14, 10):
            old = theme.SIZE
            theme.set_size(self.root, size)
            table.rescale(size / old)
            for col, value in samples.items():
                table.sort(col)
                self.root.update_idletasks()
                heading = table._heading_width(table.tree.heading(col, "text"))
                cell = int(self.root.tk.call("font", "measure", theme.font(), value)) + 12
                minimum = table.tree.column(col, "minwidth")
                self.assertGreaterEqual(minimum, max(heading, cell))
                self.assertGreaterEqual(table.tree.column(col, "width"), minimum)
                self.assertEqual(table.tree.xview(), (0.0, 1.0))

    def test_restart_and_restore_all(self):
        def build():
            app = SimpleNamespace(settings=ownfiles.load_settings(), commands=Registry(self.root), saving=SimpleNamespace(),
                                  snapshot=Mock())
            app.saving.persist_settings = lambda: ownfiles.save_settings(app.settings)
            tab = CharactersTab(app, self.book)
            cols = ("Character", "Account", "Class", "Race", "Played", "Parked", "Alerts")
            tab.chars_tab = Table(self.book, "Characters", cols, (85,) * len(cols), set())
            menu = tk.Menu(self.root, tearoff=False)
            tab.column_menu(menu)
            return tab.chars_tab.tree, menu.nametowidget(menu.entrycget("end", "menu"))

        with tempfile.TemporaryDirectory() as folder, patch.object(
                ownfiles, "SETTINGS_FILE", str(Path(folder) / "settings.json")):
            tree, menu = build()
            menu.invoke("Compact")
            expected = ("Character", "Account", "Class", "Parked", "Alerts")
            self.assertEqual(tree.cget("displaycolumns"), expected)
            tree, menu = build()
            self.assertEqual(tree.cget("displaycolumns"), expected)
            menu.invoke("All columns")
            self.assertIn(build()[0].cget("displaycolumns"), (("#all",), "#all"))
