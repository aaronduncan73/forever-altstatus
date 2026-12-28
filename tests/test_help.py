"""Help covers every page, and everything it offers to do still works."""
from operator import attrgetter
from tkinter import ttk
import time
import ast
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from forever_app.help import helptopics
from forever_app.window import theme
from tests import test_item_links as base
from tests import realistic


class Words(unittest.TestCase):
    def test_every_topic_is_short_and_can_be_done(self):
        for tab, pages in helptopics.TOPICS.items():
            for page, topic in pages.items():
                with self.subTest(tab=tab, page=page):
                    self.assertTrue(3 <= len(topic.tasks) <= 6)
                    self.assertLess(len(topic.about), 130)
                    self.assertEqual(len({t[0] for t in topic.tasks}), len(topic.tasks))
                    for label, kind, _target, note in topic.tasks:
                        self.assertIn(kind, helptopics.KINDS)
                        self.assertLessEqual(len(label), 40)      # fits the panel at the largest text
                        self.assertTrue(note.endswith("."), note)


class MenuNames(unittest.TestCase):
    def test_a_message_names_an_entry_that_is_in_the_menu(self):
        named = {}
        for path in (Path(__file__).parents[1] / "forever_app").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for words in re.findall(r"\bData > ([A-Z][^.,;:()\"]*)", node.value):
                        named[words.strip()] = path.name
        with realistic.window(self) as ui:
            menu = ui.app.data_menu
            there = [menu.entrycget(n, "label").rstrip(".\u2026") for n in range(menu.index("end") + 1) if menu.type(n) != "separator"]
        there.append("Account")                     # only with more than one
        self.assertGreater(len(named), 5)
        self.assertEqual({words: where for words, where in named.items() if not any(words.startswith(e) or e.startswith(words) for e in there)}, {})


class HelpWindow(base.ItemLinkWindow):
    def pages(self, ui):
        """Show every page of the window in turn. -> (tab, page)"""
        for page in ui.notebook.tabs():
            ui.notebook.select(page)
            tab = ui.notebook.tab(page, "text")
            ui.app.root.update()
            if tab in ("Dungeons", "Raids"):
                for inner in ui.dungeons.dj_pages.tabs():
                    ui.dungeons.dj_pages.select(inner)
                    ui.app.root.update()
                    yield tab, ui.dungeons.dj_pages.tab(inner, "text")
            elif tab == "Market":
                for view in ui.market.market_box["values"]:
                    ui.market.market_view.set(view)
                    ui.market.market_box.event_generate("<<ComboboxSelected>>")
                    ui.app.root.update()
                    yield tab, view
            else:
                yield tab, ""

    def words(self, ui):
        return ui.details.drawer_text.get("1.0", "end")

    def test_help_follows_every_page(self):
        def check(ui, app):
            ui.dungeons.index.dungeon_only.set(False)
            ui.notebook.select(0)
            app.commands.run("help")
            seen = set()
            for tab, page in self.pages(ui):
                with self.subTest(tab=tab, page=page):
                    self.assertIn(page, helptopics.TOPICS[tab])
                    self.assertTrue(ui.help.is_open())
                    self.assertIn(helptopics.TOPICS[tab][page].about, self.words(ui))
                    seen.add((tab, page))
            self.assertEqual(seen, {(t, p) for t, pages in helptopics.TOPICS.items() for p in pages})
            self.assertEqual(set(ui.help.texts), set(ui.notebook.tabs()))
        self.stocked(check)

    def test_every_task_does_something_real(self):
        def check(ui, app):
            ui.dungeons.index.dungeon_only.set(False)
            with patch.object(app, "say") as say:
                for tab, page in list(self.pages(ui)):
                    for task in helptopics.TOPICS[tab][page].tasks:
                        with self.subTest(tab=tab, page=page, task=task[0]):
                            self.show(ui, tab, page)
                            say.reset_mock()
                            self.try_task(ui, tab, page, *task)
                            self.tidy(app)
        self.missing, self.off = set(), set()
        self.stocked(check)
        self.assertLessEqual(self.off, {"Make a levelling plan"})      # its note says what to choose first
        # Hidden while empty, and the status line says so. This window has no alerts and no upgrades in the Cellar.
        self.assertLessEqual(self.missing, {("Upgrades", "Look at an upgrade"), ("", "See what needs your attention"),
                                              ("", "See what to do next on every character")})

    def try_task(self, ui, tab, page, label, kind, target, note):
        end = time.monotonic() + 3
        while True:
            ui.app.say.reset_mock()
            ui.help.run(kind, target, note)
            ui.app.root.update()
            said = [call.args[0] for call in ui.app.say.call_args_list]
            # A busy Mac can take a moment to put a page on screen, and until then its controls count as hidden.
            if not any("nothing to show" in text for text in said) or time.monotonic() > end:
                break
            time.sleep(.02)
        self.assertFalse([text for text in said if "character first" in text])
        if kind == "page":
            self.assertEqual(ui.help.where(), (tab, target))
        elif kind == "view":
            self.assertEqual(ui.help.where(), ("Market", target))
        elif kind == "show" and any("nothing to show" in text for text in said):
            self.missing.add((page, label))
        elif kind == "show":
            self.assertTrue(all(side.winfo_manager() for side in ui.help.pointer.sides))
            control = attrgetter(target)(ui)
            if isinstance(control, ttk.Widget) and control.instate(["disabled"]):
                self.off.add(label)

    def tidy(self, app):
        for window in app.root.winfo_children():
            if window.winfo_class() == "Toplevel":
                window.destroy()
        app.commands.run("escape")

    def show(self, ui, tab, page):
        ui.app.commands.run("tab:" + tab)
        ui.app.root.update()
        if tab in ("Dungeons", "Raids"):
            ui.help.run("page", page)
        elif tab == "Market":
            ui.help.run("view", page)
        ui.app.root.update()

    def test_keyboard_back_and_close(self):
        def check(ui, app):
            root = app.root
            ui.notebook.select(0)
            root.update()
            root.focus_force()
            root.event_generate("<F1>")
            root.update()
            panel = ui.help
            self.assertIs(root.focus_get(), panel.buttons[0])
            panel.more_button.focus_set()
            panel.more_button.event_generate("<Return>")
            root.update()
            self.assertIn("Rested is projected forward", self.words(ui))
            self.assertIs(root.focus_get(), panel.more_button)
            panel.buttons[0].invoke()                         # What next, in the same panel
            root.update()
            self.assertFalse(panel.is_open())
            app.commands.run("back")
            root.update()
            self.assertTrue(panel.is_open())
            ui.repaint(app.prof_names)                        # F5 keeps it
            self.assertTrue(panel.is_open())
            root.focus_force()
            root.event_generate("<Escape>")
            root.update()
            self.assertFalse(app.panel.nav["open"])
            ui.notebook.select(3)                             # closed help stays closed
            root.update()
            self.assertFalse(app.panel.nav["open"])
            app.commands.run("help")
            app.commands.run("help")
            self.assertFalse(app.panel.nav["open"])
        self.stocked(check)

    def test_buttons_fit_at_the_largest_text(self):
        def check(ui, app):
            theme.set_size(app.root, max(theme.SIZES))
            app.root.geometry("1400x900+0+0")
            app.root.update()
            app.commands.run("help")
            for tab, page in self.pages(ui):
                room = ui.details.drawer_text.winfo_width() - 28
                for button in ui.help.buttons:
                    self.assertIsInstance(button, ttk.Button)
                    self.assertLessEqual(button.winfo_reqwidth(), room, (tab, page, button.cget("text")))
        self.stocked(check)


for name in [n for n in dir(base.ItemLinkWindow) if n.startswith("test_")]:
    setattr(HelpWindow, name, None)


if __name__ == "__main__":
    unittest.main()
