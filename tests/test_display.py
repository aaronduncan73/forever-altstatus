"""How things look: contrast, tick boxes, shared column widths and full names."""
import os
import sys
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forever_app.dungeons import dungeonloot
from forever_app.window import theme, widgets


def contrast(one, two):
    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    high, low = sorted((light(one), light(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ContrastTests(unittest.TestCase):
    def test_hints_and_item_names_can_be_read(self):
        for colour in (theme.FAINT, theme.DIM, theme.QUALITY[3], theme.QUALITY[4], theme.DIFFICULTY[3]):
            for back in (theme.BG, theme.PANEL):
                self.assertGreaterEqual(contrast(colour, back), 4.5, (colour, back))


class WearableTests(unittest.TestCase):
    def test_says_now_or_the_level(self):
        loot = Mock()
        loot.app.by_name = {"Ada": {"level": 30}}
        loot.dj_scored = {"Mines": {"Ada": {1: {"Head": {"info": {"req": 32}}}, 2: {"Head": {"info": {"req": 30}}}}}}
        kind = next(c for c in vars(dungeonloot).values() if isinstance(c, type) and hasattr(c, "wearable"))
        self.assertEqual(kind.wearable(loot, "Mines", "Ada", 1), "Level 32")
        self.assertEqual(kind.wearable(loot, "Mines", "Ada", 2), "Now")
        self.assertEqual(kind.wearable(loot, "Mines", "Ada", 3), "Now")


class WindowTests(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY)
        isolated.start()
        self.addCleanup(isolated.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        theme.apply(self.root)

    def table(self, width, **options):
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True)
        self.root.geometry("%dx300" % width)
        table = widgets.Table(notebook, "Zones", ("Zone", "Level", "Quests"), (150, 60, 60), {"Level"}, **options)
        self.root.update()
        return table

    def test_ticks_follow_the_text_size(self):
        before = self.root.tk.call("image", "height", "altstatus-tick")
        theme.set_size(self.root, 14)
        self.assertGreater(self.root.tk.call("image", "height", "altstatus-tick"), before)

    def test_spare_width_is_shared(self):
        table = self.table(1200)
        extra = [table.tree.column(c, "width") - table.natural[c] for c in table.columns]
        self.assertGreater(min(extra), 100)
        self.assertLessEqual(max(extra) - min(extra), 2)

    def test_named_columns_keep_the_spare(self):
        table = self.table(1200, stretch=("Zone",))
        self.assertEqual(table.tree.column("Level", "width"), table.natural["Level"])

    def test_only_a_cut_name_is_shown_in_full(self):
        table = self.table(500)
        tip = Mock()
        table.full_names(tip)
        long = "The Temple of Atal'Hakkar and everything else around it, all of it"
        first, second = table.tree.insert("", "end", values=(long, 1, 2)), table.tree.insert("", "end", values=("Elwynn", 1, 2))
        self.root.update()
        for row in (second, first):
            x, y, _w, _h = table.tree.bbox(row, "Zone")
            table.tree.event_generate("<Motion>", x=x + 5, y=y + 5)
            self.root.update()
        self.assertEqual([c.args[1] for c in tip.show.call_args_list], [[long]])


if __name__ == "__main__":
    unittest.main()
