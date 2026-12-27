"""Press things in the real window, over realistic files, and see that nothing goes wrong.

The random walk is different on every run. A failure names its number: put it in
CLICK_SEED to take the same walk again, and CLICK_STEPS for a longer one.
"""
from contextlib import contextmanager
import os
import random
import sys
import time
import tkinter as tk
from tkinter import ttk
import traceback
import unittest
from unittest.mock import patch

from tests import realistic

ASKED = ("tkinter.messagebox.askyesno", "tkinter.messagebox.askokcancel", "tkinter.messagebox.askretrycancel",
         "tkinter.messagebox.showinfo", "tkinter.messagebox.showerror", "tkinter.messagebox.showwarning",
         "tkinter.simpledialog.askstring", "tkinter.filedialog.askdirectory", "tkinter.filedialog.askopenfilename",
         "tkinter.filedialog.asksaveasfilename")
EXPECTED = (OSError, ImportError)          # no network, no Windows, no optional addon
ELSEWHERE = {"Close the window", "Not now"}


def mapped(widget):
    """This widget and everything on screen inside it. A menu is no place to click here."""
    if isinstance(widget, tk.Menu) or not widget.winfo_ismapped():
        return
    yield widget
    for child in widget.winfo_children():
        yield from mapped(child)


class Hand:
    """Clicks like a person: on what is on screen, where it is."""

    def __init__(self, ui, chance):
        self.ui, self.root, self.chance, self.done = ui, ui.app.root, chance, []

    def settle(self, seconds=.02):
        end = time.monotonic() + seconds
        while True:
            self.root.update()
            if time.monotonic() >= end:
                return
            time.sleep(.002)

    def click(self, widget, x, y, double=False):
        for _ in range(1 + double):                # Tk makes a double click of two quick ones
            for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                if widget.winfo_exists():           # what was clicked may have closed itself
                    widget.event_generate(event, x=x, y=y)

    def row(self, tree, which=None, double=False):
        rows = [r for r in tree.get_children() if tree.bbox(r)]
        if not rows:
            return False
        row = rows[which] if which is not None else self.chance.choice(rows)
        x, y, wide, high = tree.bbox(row)
        self.click(tree, x + min(20, wide // 2), y + high // 2, double)
        return row

    def heading(self, tree):
        self.click(tree, self.chance.randrange(5, max(6, tree.winfo_width() - 5)), 8)

    def link(self, text):
        links = getattr(getattr(text, "rich_links", None), "targets", None)
        if not links:
            return False
        target = self.chance.choice(list(links.values()))
        self.ui.app.panel.open_link(target)
        return target

    def choose(self, box):
        values = box["values"]
        if not values or str(box["state"]) == "disabled":
            return False
        picked = self.chance.randrange(len(values))
        box.current(picked)
        box.event_generate("<<ComboboxSelected>>")
        return values[picked]

    def page(self, book):
        tabs = [t for t in book.tabs() if book.tab(t, "state") == "normal"]
        book.select(self.chance.choice(tabs))
        return book.tab(book.select(), "text")

    def press(self, button):
        label = str(button.cget("text"))
        if label in ELSEWHERE or str(button.cget("state")) == "disabled":
            return False
        self.click(button, button.winfo_width() // 2, button.winfo_height() // 2)
        return label or "?"

    def somewhere(self, widget):
        spot = [self.chance.randrange(max(1, n)) for n in (widget.winfo_width(), widget.winfo_height())]
        self.click(widget, *spot)
        return spot

    def use(self, widget):
        """Do what this kind of control is for. -> what was done, or a false value"""
        if isinstance(widget, ttk.Treeview):
            act = self.chance.choice((self.row, self.row, lambda t: self.row(t, double=True), self.heading))
        else:
            act = next((do for kind, do in ((ttk.Notebook, self.page), (ttk.Combobox, self.choose), (tk.Text, self.link),
                                            ((ttk.Button, tk.Button, ttk.Checkbutton, tk.Checkbutton, ttk.Radiobutton),
                                             self.press), ((tk.Canvas, tk.Listbox, tk.Label), self.somewhere))
                        if isinstance(widget, kind)), None)
        did = act(widget) if act else None
        if did:
            self.done.append("%s %s %r" % (type(widget).__name__, widget, did))
            self.settle()
        return did

    def wander(self, tries=20):
        """Use something at random in the front window."""
        windows = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_ismapped()]
        around = list(mapped(windows[-1] if windows else self.root))
        return any(self.use(self.chance.choice(around)) for _ in range(tries))

    def close_extras(self):
        for child in self.root.winfo_children():
            # One that belonged to the window before it, or a tooltip, may have gone with that.
            if isinstance(child, tk.Toplevel) and child.winfo_exists() and child.winfo_ismapped() and not child.overrideredirect():
                child.event_generate("<Escape>")
                if child.winfo_exists():
                    child.destroy()


@contextmanager
def realistic_window(test):
    """The window, with every fault it met on the way, also the ones it would only have logged."""
    faults = []

    def note(where=None):
        error = sys.exc_info()[1]
        if not isinstance(error, EXPECTED) and not isinstance(error.__cause__, EXPECTED):
            faults.append("%s\n%s" % (where or "", traceback.format_exc()[-1500:]))

    def raised(kind, error, trace):
        faults.append("".join(traceback.format_exception(kind, error, trace))[-1500:])

    guards = [patch(name, return_value=None) for name in ASKED]
    guards += [patch("webbrowser.open", return_value=True), patch("subprocess.Popen", side_effect=OSError("not here")),
               patch("urllib.request.urlopen", side_effect=OSError("no internet here")),
               patch.object(tk.Misc, "wait_window", lambda *_: None), patch.object(tk.Misc, "grab_set", lambda *_: None),
               patch.object(tk.Menu, "tk_popup", lambda *_: None), patch("forever_app.program.errlog.note", note)]
    for guard in guards:
        guard.start()
        test.addCleanup(guard.stop)
    with realistic.window(test) as ui:
        ui.app.root.report_callback_exception = raised
        yield ui, faults


class ClickThrough(unittest.TestCase):
    def tables(self, hand, widget):
        """The first and last row of every table on screen, and its headings."""
        for tree in [w for w in mapped(widget) if isinstance(w, ttk.Treeview)]:
            for which in (0, -1):
                if tree.winfo_exists() and tree.winfo_ismapped() and hand.row(tree, which):
                    hand.settle()

    def test_every_tab_page_and_table(self):
        with realistic_window(self) as (ui, faults):
            hand = Hand(ui, random.Random(1))
            hand.settle(.5)
            seen = set()
            for tab in ui.notebook.tabs():
                ui.notebook.select(tab)
                hand.settle(.3)
                name = ui.notebook.tab(tab, "text")
                frame = ui.app.root.nametowidget(tab)
                books = [w for w in mapped(frame) if isinstance(w, ttk.Notebook)]
                pages = [(book, page) for book in books for page in book.tabs()] or [(None, None)]
                for book, page in pages:
                    if book and book.tab(page, "state") == "normal":
                        book.select(page)
                    hand.settle(.05)
                    self.tables(hand, frame)
                    seen.add(name)
                    self.assertEqual(faults, [], name)
            self.assertEqual(len(seen), len(ui.notebook.tabs()))

    def test_every_item_opens(self):
        """The fault this file is for: an item with a sell price opened nothing."""
        with realistic_window(self) as (ui, faults):
            hand = Hand(ui, random.Random(1))
            for item, (name, _quality, _lines) in realistic.ITEMS.items():
                ui.app.panel.open_link(("item", item))
                hand.settle()
                shown = ui.details.drawer_text.get("1.0", "end")
                self.assertIn(name, shown)
                if "Sell Price" in _lines:
                    self.assertIn("Sell price", shown, name)
                self.assertEqual(faults, [], name)

    def test_a_random_walk(self):
        seed = int(os.environ.get("CLICK_SEED") or random.SystemRandom().randrange(10 ** 6))
        steps = int(os.environ.get("CLICK_STEPS") or 250)
        with realistic_window(self) as (ui, faults):
            hand = Hand(ui, random.Random(seed))
            hand.settle(.5)
            tabs = ui.notebook.tabs()
            for step in range(steps):
                if step % 12 == 0:
                    hand.close_extras()
                    ui.notebook.select(tabs[step // 12 % len(tabs)])
                    hand.settle(.1)
                hand.wander()
                if faults:
                    self.fail("CLICK_SEED=%d, step %d. The last clicks:\n%s\n\n%s"
                              % (seed, step, "\n".join(hand.done[-8:]), faults[0]))


if __name__ == "__main__":
    unittest.main()
