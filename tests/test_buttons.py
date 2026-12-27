"""Buttons stand out, and everything that opens a map looks the same."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock

from forever_app.window import theme, widgets
from forever_app.panel.details import RichLinks
from tests import test_tab_links as base
from tests.test_large_text import descendants


def contrast(one, two):
    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        red, green, blue = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    high, low = sorted((light(one), light(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class Colours(unittest.TestCase):
    def test_text_and_borders_are_easy_to_see(self):
        for back, edge, text, hover in (theme.BUTTON, theme.MAIN_BUTTON, theme.MAP_BUTTON):
            self.assertGreater(contrast(text, back), 7)
            self.assertGreater(contrast(text, hover), 4.5)
            self.assertGreater(contrast(edge, theme.BG), 4.5)
        self.assertGreater(contrast(theme.BUTTON_OFF, theme.BG), 3)


class MapButtons(base.LinkWindow):
    def test_map_buttons_share_a_look_and_come_first(self):
        def check(ui, _tab):
            buttons = {b.cget("text").strip(): b for b in descendants(ui.app.root) if isinstance(b, ttk.Button)}
            for name in ("Zone map", "World map", "Inn map", "Entrance map", "Enlarge map"):
                self.assertEqual(str(buttons[name].cget("style")), "Map.TButton", name)
                self.assertIn(theme.MAP_PICTURE, str(buttons[name].cget("image")), name)
            for name in ("What next?", "Find upgrades", "Show plan"):
                self.assertEqual(str(buttons[name].cget("style")), "Accent.TButton", name)
            for text, button in buttons.items():
                if text.endswith(" map"):
                    self.assertEqual(str(button.cget("style")), "Map.TButton", text)
            ui.notebook.select(ui.zones.zone_frame)
            ui.app.root.update()
            self.assertLess(buttons["Zone map"].winfo_rootx(), buttons["World map"].winfo_rootx())
            self.assertLess(buttons["World map"].winfo_rootx(), buttons["What next?"].winfo_rootx())
            ui.notebook.select(ui.dungeons.dungeon_frame)
            ui.app.root.update()
            self.assertLess(buttons["Entrance map"].winfo_rootx(), buttons["Import notes + route…"].winfo_rootx())
        self.window(check)


for name in [n for n in dir(base.LinkWindow) if n.startswith("test_")]:
    setattr(MapButtons, name, None)


class MapPicture(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)

    def test_the_picture_on_a_link_opens_the_map_too(self):
        text = tk.Text(self.root)
        text.pack()
        opened = Mock()
        RichLinks(text, opened, Mock(), Mock()).fill([("The inn", ""), ("  Map", "link", ("zone", 1)), ("\nMap", "head")])
        self.root.update()
        self.assertEqual(text.get("1.0", "end").strip(), "The inn   Map\nMap")
        images = text.dump("1.0", "end", image=True)
        self.assertEqual(len(images), 1)
        x, y, width, height = text.bbox(images[0][2])
        text.links.click(Mock(x=x + width // 2, y=y + height // 2))
        opened.assert_called_once_with(("zone", 1))

    def test_the_picture_follows_the_text_size(self):
        import tkinter.font as tkfont
        button = widgets.map_button(self.root, "Zone map")
        self.assertEqual(button.cget("text"), " Zone map")
        heights = []
        for size in (8, 14):
            tkfont.nametofont("TkDefaultFont", self.root).configure(size=size)
            theme.draw_map_picture(self.root)
            heights.append(int(self.root.tk.call("image", "height", theme.MAP_PICTURE)))
        self.assertLess(*heights)


if __name__ == "__main__":
    unittest.main()
