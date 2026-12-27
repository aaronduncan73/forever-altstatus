"""Hidden notebook pages are parked and come back when shown."""
import os
import tkinter as tk
import unittest
from tkinter import ttk

from forever_app.window import tabpark


class FakeUser32:
    def __init__(self):
        self.parent = {}
        self.redrawn = []

    def SetParent(self, hwnd, parent):
        self.parent[hwnd] = parent

    def RedrawWindow(self, hwnd, *_):
        self.redrawn.append(hwnd)


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "needs a display")
class TabParkTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.nb = ttk.Notebook(self.root)
        self.nb.pack()
        self.pages = []
        for name in "abc":
            page = ttk.Frame(self.nb)
            ttk.Label(page, text=name).pack()
            self.nb.add(page, text=name)
            self.pages.append(page)
        self.root.update()
        self.fake = FakeUser32()
        self.keeper = tabpark.install(self.root, self.fake)

    def tearDown(self):
        self.root.destroy()

    def where(self, page):
        return self.fake.parent.get(page.winfo_id())

    def settle(self):
        for _ in range(3):
            self.root.update()

    def test_hidden_pages_parked_at_start(self):
        a, b, c = self.pages
        self.assertIsNone(self.where(a))
        self.assertEqual(self.where(b), self.keeper.park_hwnd)
        self.assertEqual(self.where(c), self.keeper.park_hwnd)

    def test_switching_brings_page_back_and_parks_old(self):
        a, b, _ = self.pages
        self.nb.select(b)
        self.settle()
        self.assertEqual(self.where(b), self.nb.winfo_id())
        self.assertIn(b.winfo_id(), self.fake.redrawn)
        self.assertEqual(self.where(a), self.keeper.park_hwnd)
        self.nb.select(a)
        self.settle()
        self.assertEqual(self.where(a), self.nb.winfo_id())
        self.assertEqual(self.where(b), self.keeper.park_hwnd)

    def test_release_puts_everything_back(self):
        self.keeper.release()
        for page in self.pages[1:]:
            self.assertEqual(self.where(page), self.nb.winfo_id())
        self.assertFalse(self.keeper.parked)


if __name__ == "__main__":
    unittest.main()
