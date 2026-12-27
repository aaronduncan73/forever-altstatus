"""Every button says what it does, and one setting turns that off."""
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from forever_app.help import buttontips
from forever_app.window import widgets
from tests.test_large_text import descendants
from tests.test_tab_links import LinkWindow

ROOT = Path(__file__).resolve().parent.parent
# On the windows that open before the main one.
BEFORE = {"Combined", "Show this account", "Quit", "Choose the account…", "Add the addon", "Look around first"}
OTHER = {" ", "<Leave>", "About this list", "Account", "Character", "Compare with what is worn", "Cut from the end", "Cut from the start",
         "Details", "Fetch ", "Home page", "Legacy", "Personal", "QUEST_PREREQ_CHAINS",
         "QUEST_PREREQ_DETAILS", "Shared", "Source", "WM_DELETE_WINDOW", "What's new", "\\u2039  "}     # not buttons


def written():
    """Labels in the code: Button(..., text="X"), button(row, "X", ...), and the ("X", action) tables."""
    found = {}
    for path in [*ROOT.glob("*.py"), *(ROOT / "forever_app").rglob("*.py"), *(ROOT / "forever_ui").glob("*.py")]:
        code = path.read_text(encoding="utf-8")
        for pattern in (r'ttk\.(?:Menub|B)utton\([^"\n]*text="([^"]+)"', r'\bbuttons?\([\w.()]+, "([^"]+)"',
                        r'map_button\(\w+, "([^"]+)"', r'(?:button|btn|quick|expand|edit|action|step)\.configure\(text="([^"]+)"',
                        r'buttons\["[^"]+"\]\.configure\(text="([^"]+)"', r'\("([A-Z][^"]*)", self\.[\w.]+\)',
                        r'\(\w+, "([^"]+)", (?:self|edit)\.\w+\)', r'for text, kind in \(\("([^"]+)"'):
            for text in re.findall(pattern, code):
                found.setdefault(text, path.name)
    return found


class WordsTests(unittest.TestCase):
    maxDiff = None

    def test_every_label_in_the_code_has_words(self):
        labels = written()
        self.assertGreater(len(labels), 90)
        missing = {t: f for t, f in labels.items()
                   if buttontips.label(t) not in buttontips.TIPS and t not in BEFORE | OTHER}
        self.assertEqual(missing, {})

    def test_labels_are_matched_without_numbers_or_arrows(self):
        for text, name in (("‹  Back to Characters", "Back to"), ("Copy line 2 of 14", "Copy line # of #"),
                           ("Fetch 12 icons", "Fetch # icons"), ("Import 3", "Import #"), ("▸  Quickest points next", "Quickest points next"),
                           ("Choose files...", "Choose files"), ("More (2 on)", "More"), ("Get Auctionator", "Get"), (" Zone map", "Zone map"), ("Only Shaman", "Only"),
                           ("Import notes + route…", "Import notes + route"), ("New data: Refresh (F5)", "New data: Refresh (F5)")):
            self.assertEqual(buttontips.label(text), name)
            self.assertIn(name, buttontips.TIPS)

    def test_words_are_short_sentences(self):
        for words in [*buttontips.TIPS.values(), *buttontips.PLACES.values()]:
            self.assertRegex(words, r"^[A-Z].*[.]$")
            self.assertLess(len(words), 150)


class ShowingTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        self.tip = widgets.Tooltip(self.root)
        buttontips.bind(self.root, self.tip)

    def over(self, widget):
        widget.pack()
        self.root.update()
        widget.event_generate("<Enter>", x=2, y=2)
        self.root.update()
        return [w.cget("text") for w in descendants(self.tip.window) if isinstance(w, tk.Label)] if self.tip.window else []

    def test_shows_even_when_greyed_out_and_hides_on_a_click(self):
        button = ttk.Button(self.root, text="Fit")
        button.state(["disabled"])
        self.assertEqual(self.over(button), ["Fit", "Show the whole map."])
        button.event_generate("<ButtonPress-1>", x=2, y=2)
        self.assertIsNone(self.tip.window)

    def test_the_place_decides_between_meanings(self):
        window = tk.Toplevel(self.root)
        window.title("Saved journeys  ·  Forever Alt Status")           # as layout.child_window writes it
        self.assertIn("other way", self.over(ttk.Button(window, text="Reverse"))[1])
        self.assertEqual(self.over(ttk.Button(window, text="Something new")), [])

    def test_a_tooltip_of_its_own_wins_and_both_can_be_turned_off(self):
        button, item = ttk.Button(self.root, text="Fit"), tk.Label(self.root, text="Sword")
        self.tip.bind(button, ["My own"])
        self.tip.bind(item, ["Sword of Tests"])
        self.assertEqual(self.over(button), ["My own"])
        self.tip.hide()
        self.tip.controls = False
        self.assertEqual(self.over(button), [])
        self.assertEqual(self.over(ttk.Button(self.root, text="Fit")), [])
        self.assertEqual(self.over(item), ["Sword of Tests"])


class WindowTests(LinkWindow):
    def test_the_real_window_and_its_setting(self):
        def check(ui, _tab):
            for button in descendants(ui.app.root):
                if isinstance(button, (ttk.Button, ttk.Menubutton)) and str(button) not in ui.app.tooltip.own:
                    if button.cget("text"):
                        self.assertTrue(buttontips.lines(button), button.cget("text"))
            with patch.object(ui.app.saving, "persist_settings"):
                ui.app.commands.run("settings")
                ui.app.root.update()
                tick = next(w for w in descendants(ui.app.root) if isinstance(w, ttk.Checkbutton)
                            and w.cget("text").startswith("Say what a button"))
                tick.invoke()
                self.assertFalse(ui.app.tooltip.controls)
                self.assertIs(ui.app.settings["button_tooltips"], False)
                tick.invoke()
                self.assertTrue(ui.app.tooltip.controls)
        self.window(check)


for name in [n for n in dir(LinkWindow) if n.startswith("test_")]:
    setattr(WindowTests, name, None)
del LinkWindow      # its own tests run in their own file


if __name__ == "__main__":
    unittest.main()
