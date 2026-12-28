"""A friend's notes come in without typing a path, whichever dungeon is picked."""
import os
import tempfile
from tkinter import ttk
import unittest
from unittest.mock import patch

from tests import realistic


def inside(widget):
    for child in widget.winfo_children():
        yield child
        yield from inside(child)


class SharedNotes(unittest.TestCase):
    def test_out_and_in_again_with_another_dungeon_picked(self):
        with realistic.window(self) as ui, tempfile.TemporaryDirectory() as folder:
            root, path = ui.app.root, os.path.join(folder, "Plan.strategy.json")

            def press(text):
                root.update()
                next(w for w in inside(root) if isinstance(w, ttk.Button) and w.winfo_viewable() and str(w.cget("text")) == text).invoke()
                root.update()

            def open_one(name):
                ui.app.links.open_dungeon(name)
                ui.dungeons.dj_pages.select(ui.dungeons.strategy.strategy_page)
                root.update()

            ui.app.commands.run("tab:Dungeons")
            root.update()
            open_one("Gnomeregan")
            with patch("tkinter.filedialog.asksaveasfilename", return_value=path), patch("tkinter.filedialog.askopenfilename", return_value=path):
                press("Export notes + route…")
                press("Browse…")
                self.assertTrue(os.path.exists(path))
                open_one("Razorfen Kraul")
                press("Import notes + route…")
                press("Browse…")
            self.assertEqual(ui.dungeons.index.picked_entry()["name"], "Gnomeregan")
            self.assertTrue(any(isinstance(w, ttk.Button) and w.winfo_viewable() and str(w.cget("text")) == "Import" for w in inside(root)))


if __name__ == "__main__":
    unittest.main()
