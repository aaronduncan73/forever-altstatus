"""On a screen where Windows shows everything larger, the program draws larger itself: text stays sharp and nothing stays small."""
from contextlib import contextmanager
import re
import sys
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

import altgui
from forever_altstatus import screen
from forever_altstatus.maps.canvas import MapCanvas, font
from forever_app.maps import maplayers
from forever_app.start import onecopy
from forever_app.window import density, theme, widgets
from tests import realistic
from tests.window_fixture import opened

GROWS = "A Mac enlarges its windows itself"


@contextmanager
def larger(dpi):
    """Windows opened meanwhile are on a screen of that density. Tk keeps it for the next window, so it goes back at the end."""
    usual, of = [], density.of

    def found(root):
        usual.append(root.tk.call("tk", "scaling"))
        root.tk.call("tk", "scaling", dpi / 72)
        return of(root)
    with patch.object(density, "of", found):
        yield
    if usual:
        root = tk.Tk()
        root.tk.call("tk", "scaling", usual[0])
        root.destroy()


def measured(top):
    """{(control, its words): the size it asks for} of all that shows. Not of text that wraps to the room it gets."""
    found, todo = {}, [top]
    while todo:
        widget = todo.pop()
        todo += [w for w in widget.winfo_children() if w.winfo_viewable()]
        if widget.winfo_class() in ("TButton", "TLabel", "Label", "TCombobox", "TEntry", "TCheckbutton", "TMenubutton"):
            words, wraps = (str(widget.cget(option)) if option in widget.keys() else "" for option in ("text", "wraplength"))
            if wraps in ("", "0"):
                found[str(widget), words] = widget.winfo_reqwidth(), widget.winfo_reqheight()
    return found


class Screens(unittest.TestCase):
    def test_windows_is_asked_before_the_first_window(self):
        with patch("sys.platform", "win32"), patch("ctypes.windll", create=True) as dll, \
                patch.object(onecopy, "take", return_value=False), patch("builtins.print"):
            altgui.run()
        dll.shcore.SetProcessDpiAwareness.assert_called_once_with(1)

    def test_an_old_windows_goes_on_without_it(self):
        with patch("sys.platform", "win32"), patch("ctypes.windll", create=True) as dll, patch.object(density.errlog, "note") as note:
            dll.shcore.SetProcessDpiAwareness.side_effect = OSError
            density.draw_sharply()
        note.assert_called_once_with()

    def test_a_saved_size_is_right_on_another_screen(self):
        with patch.object(screen, "DENSITY", 1.5):
            saved = screen.ordinary(1500)
            self.assertEqual(saved, 1000)
            self.assertEqual(screen.dense(saved), 1500)
        with patch.object(screen, "DENSITY", 1.25):
            self.assertEqual(screen.dense(saved), 1250)


class Gaps(unittest.TestCase):
    """Every gap grows at once, in one place. A distance that was measured has its size already, and is given as a float."""

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        self.addCleanup(self.root.destroy)
        density.grow_gaps(self.root, 1.5)

    def test_gaps_grow(self):
        label = ttk.Label(self.root, text="-padx", padding=(4, 2), wraplength=100)
        label.pack(padx=5, pady=(3, 0))
        self.assertEqual([str(n) for n in label.cget("padding")], ["6", "3"])
        self.assertEqual((label.pack_info()["padx"], label.pack_info()["pady"]), (8, (5, 0)))
        self.assertEqual((label.cget("text"), int(str(label.cget("wraplength")))), ("-padx", 100))
        ttk.Style(self.root).configure("Wide.TLabel", padding=(4, 2))
        self.assertEqual([str(n) for n in ttk.Style(self.root).lookup("Wide.TLabel", "padding")], ["6", "3"])

    def test_a_measured_gap_stays(self):
        label = ttk.Label(self.root, padding=(4.0, 2))
        label.grid(padx=5.0, pady="6p")
        self.assertEqual([float(str(n)) for n in label.cget("padding")], [4, 3])
        self.assertEqual(label.grid_info()["padx"], 5)

    def test_it_grows_once(self):
        density.grow_gaps(self.root, 1.5)
        label = tk.Label(self.root)
        label.pack(padx=4)
        self.assertEqual(label.pack_info()["padx"], 6)

    def test_moving_a_control_to_another_line_keeps_its_gap(self):
        bar = ttk.Frame(self.root)
        bar.pack()
        button = ttk.Button(bar, text="Go")
        button.pack(side="left", padx=(0, 6))
        gap = button.pack_info()["padx"]
        widgets.wrap_controls(bar, 1)
        self.root.update()
        self.assertEqual((gap, button.pack_info()["padx"]), ((0, 9), (0, 9)))

    def test_mistakes_are_still_told(self):
        with self.assertRaisesRegex(tk.TclError, "bad pad value"):
            ttk.Label(self.root).pack(padx="wide")


class Pictures(unittest.TestCase):
    """The names and marks on a map are drawn into its picture."""

    def drawn(self, larger):
        with patch.object(screen, "DENSITY", larger):
            wide = screen.dense(400)
            canvas = MapCanvas(Image.new("RGBA", (wide, wide)), (0, 0, 0, 100, 100), "clean", font)
            canvas.beside(*canvas.px(50, 50), "Sentinel Hill", canvas.small, "#ffffff")
            feature = maplayers.Feature((0, 50, 50), "Peacebloom", "#7ddc6a")
            maplayers.features(canvas.image, canvas.bounds, [feature], {"gathering"})
            _arrow, label = canvas.taken
            middle = wide / 2
            return label[2] - label[0], [bool(maplayers.nearby(canvas.image, middle + away, middle)) for away in (4, 7, 12)]

    def test_names_and_marks_grow(self):
        (usual, near), (larger, further) = self.drawn(1), self.drawn(2)
        self.assertAlmostEqual(larger / usual, 2, delta=.2)
        self.assertEqual((near, further), ([True, False, False], [True, True, False]))


class FirstWindow(unittest.TestCase):
    def bottom(self, wide, high, larger):
        """Where the window ends that opens for the first time, with the title and the menu above it."""
        placed = []
        root = SimpleNamespace(winfo_screenwidth=lambda: wide, winfo_screenheight=lambda: high, geometry=placed.append,
                               minsize=lambda *_: None)
        with patch.object(screen, "DENSITY", larger):
            altgui._size_window(root, {})
        width, height, x, y = map(int, re.findall(r"\d+", placed[0]))
        self.assertLessEqual(x + width, wide)
        return y + height + 58 * larger

    def test_the_taskbar_hides_nothing_of_it(self):
        for wide, high, larger in (1920, 1080, 1), (1920, 1080, 1.25), (1920, 1080, 1.5), (1366, 768, 1), (3840, 2160, 2):
            with self.subTest(high=high, larger=larger):
                self.assertLessEqual(self.bottom(wide, high, larger), high - 48 * larger)


@unittest.skipIf(sys.platform == "darwin", GROWS)
class Window(unittest.TestCase):
    def test_nothing_in_the_window_stays_small(self):
        sizes = []
        with realistic.sample() as folder:
            for dpi in 96, 144:
                with larger(dpi), opened(self, folder) as ui:
                    found = {}
                    for tab in ui.notebook.tabs():
                        ui.notebook.select(tab)
                        ui.app.root.update()
                        found.update(measured(ui.app.root))
                    self.assertEqual(int(ttk.Style(ui.app.root).lookup("Treeview", "rowheight")), theme.row_height())
                    sizes.append((found, theme.row_height(), ui.app.layout.px(10)))
        (usual, row, ten), (large, larger_row, fifteen) = sizes
        self.assertEqual((row, ten, larger_row, fifteen), (24, 10, 36, 15))
        both = usual.keys() & large.keys()
        self.assertGreater(len(both), 100)
        small = {key: (usual[key], large[key]) for key in both      # not 1.5: Windows draws the smallest letters rather wide
                 if any(now < before * 1.2 for before, now in zip(usual[key], large[key]) if before > 6)}
        self.assertEqual(small, {})


if __name__ == "__main__":
    unittest.main()
