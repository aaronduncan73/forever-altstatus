"""The page that says what the program reads, changes and asks the internet for."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.program import network
from forever_app.start import companion, gamelist, plainfacts
from tests import realistic
from tests.test_large_text import descendants


def words(saved=(), addons=None):
    return "".join(text for text, _style in plainfacts.facts(saved, addons))


class Facts(unittest.TestCase):
    def test_every_download_is_on_it(self):
        self.assertEqual(set(plainfacts.ASKS), set(network.PURPOSES))
        page = words()
        for site, _label in network.PURPOSES.values():
            self.assertIn(site.removeprefix("the "), page)
        guide = Path(plainfacts.__file__).with_name("docs").joinpath("internet-and-files.md").read_text(encoding="utf-8")
        self.assertIn(plainfacts.TITLE, guide)

    def test_it_says_what_is_on_this_computer(self):
        with tempfile.TemporaryDirectory() as folder:
            before = words([folder + "/SavedVariables"], folder)
            self.assertIn(folder + "/SavedVariables", before)
            self.assertEqual(before.count("It isn't there now."), 2)
            Path(folder, companion.NAME).mkdir()
            after = words([], folder)
            self.assertIn("when you press the button that adds or updates it. It is there now.", after)
            self.assertIn("View > Settings can take it out. It isn't there now.", after)

    def test_it_names_both_folders_that_it_writes_in_the_game(self):
        page = words()
        for name in (companion.NAME, gamelist.NAME):
            self.assertIn(name + ": ", page)


class Window(unittest.TestCase):
    def test_it_opens_from_help_with_a_link_to_the_source(self):
        with realistic.window(self) as ui, patch("webbrowser.open") as browser:
            ui.app.commands.run("facts")
            ui.app.root.update()
            window = next(w for w in ui.app.root.winfo_children() if w.winfo_class() == "Toplevel" and w.title().startswith(plainfacts.TITLE))
            text = next(w for w in descendants(window) if w.winfo_class() == "Text")
            self.assertIn(ui.app.sv_dir, text.get("1.0", "end"))
            text.see("link.first")
            ui.app.root.update()
            x, y, width, height = text.bbox("link.first")
            text.event_generate("<Motion>", x=x + 2, y=y + 2)
            text.event_generate("<Button-1>", x=x + 2, y=y + 2)
            ui.app.root.update()
            browser.assert_called_once_with(plainfacts.HOME)


if __name__ == "__main__":
    unittest.main()
