"""Copying a page of the details panel, and where its long lines go on."""
import tkinter as tk
import unittest

from tests import realistic


class Copy(unittest.TestCase):
    def test_a_page_as_text(self):
        with realistic.window(self) as ui:
            panel, root = ui.details, ui.app.root
            text = panel.detail_window(("try",), "Shopping", lambda: None)
            panel.rich_text(text, [("Buy\n", "head"), ("\tThread\t", ""), ("4 of them", "", ("call", lambda: None)), ("\n\t", ""),
                                   ("Vendor   ", ""), ("Map", "link", ("call", lambda: None)), ("\n\n\n\nMap of the world\n", "")])
            grid = tk.Frame(text)
            grid.copied_rows = [("Level", "Played"), ("2", "1:00")]
            text.configure(state="normal")
            text.window_create("end", window=grid)
            panel.copy_page()
            self.assertEqual(root.clipboard_get(), "Shopping\n\nBuy\n    Thread  4 of them\n    Vendor\n\nMap of the world\nLevel\tPlayed\n2\t1:00\n")

    def test_long_lines_go_on_below_their_words(self):
        with realistic.window(self) as ui:
            panel = ui.details
            text = panel.detail_window(("try",), "Lines", lambda: None)
            panel.rich_text(text, [("Plain\n\tOne\n\tName\tValue\n\t\tDeep\n", "")])
            found = [set(text.tag_names("%d.0" % n)) & {"hang", "hang_first"} for n in range(1, 5)]
            self.assertEqual(found, [set(), {"hang_first"}, {"hang"}, {"hang"}])


if __name__ == "__main__":
    unittest.main()
