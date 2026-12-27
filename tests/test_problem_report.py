"""Help > Report a problem: the project's own form, filled in, and the report to paste into it."""
from pathlib import Path
import re
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from forever_app.program import about, diagnostics, errlog, folders
from tests import realistic

FORM = (Path(__file__).resolve().parents[1]/".github/ISSUE_TEMPLATE/problem.yml").read_text(encoding="utf-8")
ERROR = (f"2026-12-26 10:00:00  {about.VERSION}  quests.py:12 read\nTraceback (most recent call last):\n"
         + "".join(f'  File "part{n}.py", line {n}, in step\n    völlig = "falsch"\n    ~~~~~~^^^^\n' for n in range(200)) + "KeyError: 'gone'")


def fields(address):
    parts = urlsplit(address)
    return parts._replace(query="").geturl(), {name: said for name, (said,) in parse_qs(parts.query).items()}


class Form(unittest.TestCase):
    def test_its_own_fields_are_filled_in(self):
        page, filled = fields(diagnostics.form(ERROR))
        self.assertEqual(page, "https://github.com/aaronduncan73/forever-altstatus/issues/new")
        self.assertEqual(filled.pop("template"), "problem.yml")
        self.assertEqual(set(filled), {"report", "system"})
        self.assertLess(set(filled), set(re.findall(r"id: (\w+)", FORM)))

    def test_windows_can_open_it(self):
        for error in ("", ERROR, ERROR + "x" * 5000):
            with self.subTest(len(error)):
                self.assertLessEqual(len(diagnostics.form(error, copied=True)), about.LONGEST)
        report = fields(diagnostics.form(ERROR))[1]["report"]
        for kept in (about.VERSION, "quests.py:12 read", "part199.py", "KeyError: 'gone'"):
            self.assertIn(kept, report)
        for gone in ("part0.py", "^^"):
            self.assertNotIn(gone, report)

    def test_only_a_copied_report_can_be_pasted(self):
        for copied in (True, False):
            self.assertEqual("clipboard" in fields(diagnostics.form(ERROR, copied=copied))[1]["report"], copied)

    def test_every_kind_of_copy_is_one_of_its_choices(self):
        choices = re.search(r"options: \[(.+)\]", FORM)[1].split(", ")
        seen = []
        with tempfile.TemporaryDirectory() as here:
            for frozen, mac, uninstaller in ((True, False, True), (True, False, False), (True, True, False), (False, False, False)):
                uninstall = Path(here)/"unins000.exe"
                uninstall.touch() if uninstaller else uninstall.unlink(missing_ok=True)
                with patch.multiple(folders, FROZEN=frozen, MAC_APP=mac, HERE=here):
                    seen.append(fields(diagnostics.form())[1]["system"])
        self.assertEqual(seen, choices)


class Window(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name)/"log"
        log.write_text(ERROR + " of Cora\n\n", encoding="utf-8")
        logged = patch.object(errlog, "LOG_FILE", str(log))
        logged.start()
        self.addCleanup(logged.stop)

    def open(self, ui):
        ui.commands.run("report")
        self.win = next(w for w in ui.app.root.winfo_children() if isinstance(w, tk.Toplevel) and w.title().startswith("Report a problem"))
        self.win.update()

    def parts(self, kind, widget=None):
        for child in (widget or self.win).winfo_children():
            yield from [child] if isinstance(child, kind) else self.parts(kind, child)

    def press(self, words):
        with patch("webbrowser.open", return_value=True) as browser:
            next(b for b in self.parts(ttk.Button) if b.cget("text") == words).invoke()
        return fields(browser.call_args.args[0])[1] if browser.called else None

    def says(self):
        return " ".join(label.cget("text") for label in self.parts(ttk.Label))

    def test_the_report_is_shown_before_anything_opens(self):
        with realistic.window(self) as ui, patch("webbrowser.open") as browser:
            self.open(ui)
            browser.assert_not_called()
            shown = next(self.parts(tk.Text)).get("1.0", "end")
            for kept in (about.VERSION, "Characters: 4", "KeyError: 'gone'"):
                self.assertIn(kept, shown)
            self.assertNotIn("Cora", shown)
            self.assertIn("names are taken out", self.says())

    def test_it_is_copied_and_the_form_opens(self):
        with realistic.window(self) as ui:
            self.open(ui)
            filled = self.press("Copy it and open the form")
            self.assertEqual(ui.app.root.clipboard_get().strip(), diagnostics.report(ui.app).strip())
            self.assertIn("clipboard", filled["report"])
            self.assertNotIn("Cora", filled["report"])
            self.assertIn("Paste it", self.says())

    def test_the_clipboard_can_be_left_alone(self):
        with realistic.window(self) as ui:
            ui.app.root.clipboard_clear()
            ui.app.root.clipboard_append("a picture of it")
            self.open(ui)
            filled = self.press("Open the form without it")
            self.assertEqual(ui.app.root.clipboard_get(), "a picture of it")
            self.assertIn("KeyError: 'gone'", filled["report"])
            self.assertNotIn("clipboard", filled["report"])

    def test_no_browser(self):
        with realistic.window(self) as ui:
            self.open(ui)
            with patch.object(diagnostics.webbrowser, "open", return_value=False):
                next(b for b in self.parts(ttk.Button) if b.cget("text") == "Copy it and open the form").invoke()
            self.assertIn("github.com/aaronduncan73/forever-altstatus/issues", self.says())

    def test_names_that_cannot_be_checked(self):
        with realistic.window(self) as ui, patch.object(ui.app, "local_names", side_effect=OSError), patch("forever_app.program.errlog.note"), \
                patch.object(ui.app, "say") as say, patch("webbrowser.open") as browser:
            ui.commands.run("report")
            filled = fields(browser.call_args.args[0])[1]
            self.assertIn(about.VERSION, filled["report"])
            self.assertNotIn("KeyError", filled["report"])
            self.assertIn("only your version", say.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
