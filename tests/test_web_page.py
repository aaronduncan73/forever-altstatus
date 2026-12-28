"""Save as a web page: what is in the file, and how it is kept up to date."""
from html.parser import HTMLParser
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_altstatus import webpage
from forever_altstatus.webpage import Line, Person
from forever_app.characters import savepage
from forever_altstatus.todo import Task
from forever_app.help import buttontips
from tests import realistic
from tests.test_large_text import descendants
from tests.window_fixture import until

ALONE = {"meta", "img", "br"}          # tags that are never closed


class Reader(HTMLParser):
    """Fails on tags that don't match, and keeps the words, links and pictures."""

    def __init__(self, text):
        super().__init__()
        self.inside, self.words, self.found = [], [], []
        self.feed(text)
        self.close()
        assert not self.inside, self.inside

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))
        if tag not in ALONE:
            self.inside.append(tag)

    def handle_endtag(self, tag):
        assert self.inside.pop() == tag, tag

    def handle_data(self, data):
        self.words.append(data)


class Page(unittest.TestCase):
    ADA = Person("Ada <Vale>", "#3fc7eb", "20 Gnome Mage", (("Guild", 'The "Lamp" & Lighters'),),
                 (("Gear", (Line("Rod of <i>Tests</i>", "Main Hand", "#1eff00", "https://example.com/item=1&x=2"),)), ("To do", ())))

    def test_everything_a_player_wrote_is_shown_as_it_is(self):
        text = webpage.page([self.ADA], "26 December 2026, 20:00", "9.9")
        page = Reader(text)
        words = "|".join(page.words)
        for expected in ("Ada <Vale>", 'The "Lamp" & Lighters', "Rod of <i>Tests</i>", "20 Gnome Mage", "up to 26 December 2026, 20:00"):
            self.assertIn(expected, words)
        self.assertNotIn("<i>", text)
        self.assertNotIn("To do", words)                                # nothing under it
        self.assertIn(("a", {"href": "https://example.com/item=1&x=2"}), page.found)

    def test_it_needs_nothing_from_elsewhere(self):
        page = Reader(webpage.page([self.ADA._replace(picture="data:image/webp;base64,AAAA"), self.ADA], "today", "9.9"))
        self.assertFalse({"script", "link", "iframe"} & {tag for tag, _ in page.found})
        self.assertEqual([a["src"] for tag, a in page.found if tag == "img"], ["data:image/webp;base64,AAAA"])
        self.assertEqual(["open" in a for tag, a in page.found if tag == "details"], [True, False])
        self.assertIn("My characters", page.words)


class InTheWindow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "page.html"

    def says(self, text):
        """Whether the page has it now. Windows refuses to read a file at the moment it is replaced."""
        try:
            return text in self.path.read_text(encoding="utf-8")
        except PermissionError:
            return False

    def test_saved_opened_and_kept_up_to_date(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"), \
                patch.object(savepage.folders, "show") as show, \
                patch.object(savepage.filedialog, "asksaveasfilename", return_value=str(self.path)):
            app = ui.app
            page = savepage.SavePage.__new__(savepage.SavePage)         # the window's own one is in its menu
            page.app = app
            names = app.who.visible()
            page.save(app.layout.child_window(savepage.TITLE), ["gear", "gold"], True)
            until(ui, lambda: show.called)
            show.assert_called_once_with(str(self.path))
            words = Reader(self.path.read_text(encoding="utf-8")).words
            for who in names:
                self.assertIn(who, words)
            self.assertIn("Gear", words)
            self.assertIn("Gold", words)
            self.assertNotIn("Professions", words)
            kept = app.settings[savepage.SETTING]
            self.assertEqual((kept["parts"], kept["file"], kept["without"]), (["gear", "gold"], str(self.path), []))

            # Written again only when there is something new.
            before = os.stat(self.path).st_mtime_ns
            with patch.object(savepage.safefile, "_stage", side_effect=AssertionError("nothing changed")):
                done = []
                page.start(self.path, ["gear", "gold"], names, done.append, self.fail)
                until(ui, lambda: done)
            self.assertEqual(os.stat(self.path).st_mtime_ns, before)
            app.by_name[names[0]]["copper"] = 1230000
            page.again()
            until(ui, lambda: self.says("123g"))

            page.stop(app.layout.child_window(savepage.TITLE))
            self.assertIsNone(app.settings[savepage.SETTING]["file"])
            self.assertEqual(app.settings[savepage.SETTING]["parts"], ["gear", "gold"])

    def test_whoever_was_left_out_stays_out(self):
        """The ticks are all back at the next start, and another account can be open then."""
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"), \
                patch.object(savepage.folders, "show") as show, \
                patch.object(savepage.filedialog, "asksaveasfilename", return_value=str(self.path)):
            app = ui.app
            page = savepage.SavePage.__new__(savepage.SavePage)
            page.app = app
            first, second, *_ = app.who.visible()
            app.who.shown[first].set(False)
            page.save(app.layout.child_window(savepage.TITLE), ["gold"], True)
            until(ui, lambda: show.called)
            self.assertFalse(self.says(first))
            app.who.set_all(True)
            app.by_name[second]["copper"] = 1230000
            page.again()
            until(ui, lambda: self.says("123g"))
            self.assertFalse(self.says(first))

            # Nor is their name in what the others have to do.
            tasks = [Task("send", second, "Send %s 2 Chunk of Boar Meat" % first, "in %s's bags" % first)]
            with patch.object(app.characters_tab.todo, "tasks", tasks):
                self.assertEqual(page.tasks([first], second), [Line("Send another character 2 Chunk of Boar Meat", "in another character's bags")])
                self.assertEqual(page.tasks([], second), [Line(tasks[0].what, tasks[0].where)])

            before = self.path.read_bytes()
            app.by_name[second]["copper"] = 4560000
            with patch.object(app, "folders", [("Another", app.sv_dir)]), patch.object(page, "start") as start:
                page.again()
                start.assert_not_called()
            self.assertEqual(self.path.read_bytes(), before)

    def test_a_folder_that_is_gone_is_said_and_nothing_else(self):
        with realistic.window(self) as ui, patch.object(savepage.errlog, "note"), patch("forever_app.program.background.errlog.note"):
            app = ui.app
            page = savepage.SavePage.__new__(savepage.SavePage)
            page.app = app
            app.settings[savepage.SETTING] = {"parts": [], "file": str(self.path.parent / "gone" / "page.html")}
            page.again()
            until(ui, lambda: "page.html" in ui.status.cget("text"))
            self.assertIn("Couldn’t write page.html", ui.status.cget("text"))

    def test_the_menu_opens_the_window_for_it(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("webpage")
            window = next(w for w in ui.app.root.winfo_children() if w.winfo_class() == "Toplevel" and w.title().startswith(savepage.TITLE))
            tips = {w.cget("text"): buttontips.lines(w)[1] for w in descendants(window) if w.winfo_class() == "TButton"}
            self.assertEqual(list(tips), ["Close", "Save…"])
            self.assertIn("where the file goes", tips["Save…"])


if __name__ == "__main__":
    unittest.main()
