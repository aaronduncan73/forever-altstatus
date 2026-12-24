"""The gear names beside the picture, whatever the width."""
import tkinter as tk
import unittest
from unittest.mock import patch

from dollfit import DollFit
from tests import realistic
import widgets


class Fit(unittest.TestCase):
    def test_the_picture_gives_way_to_the_names(self):
        with realistic.window(self) as ui:
            grid = tk.Frame(ui.app.root)
            fit = DollFit(grid, lambda n: n)
            labels = []
            for column, anchor in ((0, "w"), (3, "e")):
                box, text = tk.Frame(grid, width=34, height=34), tk.Frame(grid)
                box.grid(row=0, column=column)
                labels.append(tk.Label(text, text="A Name", anchor=anchor))
                fit.add(box, text)
            picture = tk.Label(grid, text="picture")
            picture.grid(row=0, column=2)
            fit.show(picture, 200)
            ui.app.root.update_idletasks()
            fit.fit(600)
            self.assertTrue(picture.winfo_manager())
            roomy = int(str(labels[0].cget("wraplength")))
            fit.fit(400)
            self.assertFalse(picture.winfo_manager())
            self.assertGreaterEqual(int(str(labels[0].cget("wraplength"))), 118)
            self.assertEqual(labels[1].cget("justify"), "right")
            fit.fit(600)
            self.assertTrue(picture.winfo_manager())
            self.assertEqual(int(str(labels[0].cget("wraplength"))), roomy)

    def test_the_details_panel_squeezes_the_gear_first(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            gear = ui.app.gear_tab
            split = gear.equip_split
            sizes = {"at": 700}

            def sashpos(_pane, *new):
                if new:
                    sizes["at"] = new[0]
                return sizes["at"]
            with patch.object(split, "sashpos", lambda _i, *new: sashpos(split, *new)), \
                    patch.object(split, "winfo_width", lambda: sizes["wide"]):
                gear.squeezed = None
                for wide, at in ((1400, 700), (970, 370), (1000, 400), (1400, 700)):
                    sizes["wide"] = wide
                    gear.share_room()
                    self.assertEqual(sizes["at"], at, wide)
                self.assertIsNone(gear.squeezed)
                sizes["at"] = 500                       # moved by hand
                gear.share_room()
                self.assertEqual(sizes["at"], 500)

    def test_a_handler_is_only_called_for_a_new_width(self):
        # Its own changes to the widget came back as events, and on Windows and the Mac they never ended.
        with realistic.window(self) as ui:
            frame, seen = tk.Frame(ui.app.root), []
            widgets.on_width(frame, seen.append)
            for width, height in ((200, 50), (200, 60), (200, 70), (300, 70)):
                frame.place(x=0, y=0, width=width, height=height)
                ui.app.root.update()
            self.assertEqual(seen, [200, 300])


if __name__ == "__main__":
    unittest.main()
