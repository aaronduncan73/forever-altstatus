"""A refresh leaves the reader where they were: the row, the order and the filters."""
import tkinter as tk
from tkinter import ttk
import unittest

from forever_app.window import widgets


class PlaceKept(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.table = widgets.Table(ttk.Notebook(self.root), "Items", ("Item", "Who", "Count"), (90, 90, 60), {"Count"},
                                   parent=self.root)
        self.table.frame.pack(fill="both", expand=True)

    def fill(self, rows, about=None):
        self.table.clear(about)
        for item, who, count in rows:
            self.table.add((item, who, count), {"Item": item.lower(), "Who": who, "Count": count})
        self.table.resort()

    def picked(self):
        return [self.table.tree.item(iid, "values")[:2] for iid in self.table.tree.selection()]

    def test_the_same_row_is_picked_again_wherever_it_went(self):
        self.table.identity = "Item", "Who"
        self.fill([("Ore", "Ada", 1), ("Ore", "Bram", 2), ("Silk", "Ada", 3)])
        self.table.tree.selection_set(self.table.tree.get_children()[1])
        self.fill([("Silk", "Ada", 3), ("Ore", "Bram", 9), ("Wool", "Ada", 4), ("Ore", "Ada", 1)])
        self.assertEqual(self.picked(), [("Ore", "Bram")])
        self.fill([("Silk", "Ada", 3)])
        self.assertEqual(self.picked(), [])

    def test_two_rows_alike_are_told_apart_by_their_order(self):
        rows = [("Ore", "Ada", 5), ("Ore", "Ada", 7), ("Silk", "Ada", 1)]
        self.fill(rows)
        second = self.table.tree.get_children()[1]
        self.table.tree.selection_set(second)
        self.fill(rows)
        self.assertEqual(self.table.tree.selection(), (self.table.tree.get_children()[1],))

    def test_the_list_of_another_character_starts_afresh(self):
        rows = [("Ore", "", 1), ("Silk", "", 2)]
        self.fill(rows, "Ada")
        self.table.tree.selection_set(self.table.tree.get_children()[1])
        self.fill(rows, "Bram")
        self.assertEqual(self.picked(), [])

    def test_it_waits_while_the_list_is_empty(self):
        rows = [("Ore", "", 1), ("Silk", "", 2)]
        self.fill(rows, "Ada")
        self.table.tree.selection_set(self.table.tree.get_children()[1])
        self.table.clear("Ada")
        self.fill(rows, "Ada")
        self.assertEqual(self.picked(), [("Silk", "")])

    def test_a_list_as_long_as_before_stays_scrolled(self):
        rows = [("Item %03d" % n, "", n) for n in range(200)]
        self.fill(rows)
        self.root.geometry("300x200")
        self.root.update()
        self.table.tree.yview_moveto(.5)
        self.root.update()
        before = self.table.tree.yview()
        self.fill(rows)
        self.root.update()
        self.assertAlmostEqual(self.table.tree.yview()[0], before[0], places=2)
        self.fill(rows[:3])
        self.assertEqual(self.table.tree.yview()[0], 0)

    def test_a_list_filled_twice_before_it_is_drawn_still_goes_to_its_row(self):
        rows = [("Item %03d" % n, "", n) for n in range(200)]
        self.fill(rows)
        far = self.table.tree.get_children()[150]
        self.table.tree.selection_set(far)
        self.table.see(far)
        self.fill(rows)
        self.root.geometry("300x200")
        for _ in range(3):
            self.root.update()
        self.assertEqual(self.picked(), [("Item 150", "")])
        self.assertTrue(self.table.tree.bbox(self.table.tree.selection()[0]))

    def test_the_usual_order_gives_way_to_the_one_asked_for(self):
        self.fill([("Ore", "Ada", 1), ("Silk", "Bram", 2)])
        self.table.sort_unless_chosen("Count", True)
        self.assertEqual(self.table.last_sort, "Count")
        self.table.sort_by_hand("Who")
        self.table.sort_unless_chosen("Count", True)
        self.assertEqual((self.table.last_sort, self.table.descending["Who"]), ("Who", self.table.chosen["Who"]))
        self.table.hide_columns("Who")
        self.table.sort_unless_chosen("Count", True)
        self.assertEqual(self.table.last_sort, "Count")


if __name__ == "__main__":
    unittest.main()
