"""The gear names beside the picture, whatever the width and the height."""
import tkinter as tk
import unittest
from unittest.mock import patch

from forever_app.equipment.dollfit import APART, ROW, DollFit
from forever_ui.scrollarea import ScrollArea
from tests import realistic
from forever_app.window import widgets

NAMES = "Cap", "Bracers of the Quiet Harbour at Dawn"


def piece(parent, anchor, name=NAMES[0]):
    """A box and the lines beside it, as the Equipment tab makes them."""
    box, text = tk.Frame(parent, width=34, height=34), tk.Frame(parent)
    for words in ("Slot", name):
        tk.Label(text, text=words, anchor=anchor, bd=0, pady=0).pack(fill="x")
    return box, text


class Fit(unittest.TestCase):
    def gear(self, ui):
        """Eight rows with a long name in one, a picture 260 high between them, and three weapons below, one with a long name."""
        grid = tk.Frame(ui.app.root)
        self.addCleanup(lambda: widgets.is_open(grid) and grid.destroy())
        fit = DollFit(grid, lambda n: n)
        for row in range(8):
            for column, anchor in ((0, "w"), (3, "e")):
                box, text = piece(grid, anchor, NAMES[row == 2])
                box.grid(row=row, column=column, pady=APART)
                text.grid(row=row, column=column + 1, sticky="nwe", pady=APART)
                fit.add(row, box, text)
        fit.strip = tk.Frame(grid)
        fit.strip.grid(row=8, column=0, columnspan=5)
        for n in range(3):
            cell = tk.Frame(fit.strip)
            cell.pack(side="left")
            box, text = piece(cell, "center", NAMES[n == 1])
            box.pack(), text.pack()
            fit.add_weapon(box, text)
        picture = tk.Frame(grid, width=180, height=260)
        picture.grid(row=0, column=2, rowspan=8)
        fit.show(picture, 200)
        ui.app.root.update_idletasks()
        return fit, fit.rows[2][0][1].winfo_children()[1]

    def test_the_picture_gives_way_to_the_names(self):
        with realistic.window(self) as ui:
            fit, name = self.gear(ui)
            for width, shown in ((600, True), (400, False), (600, True)):
                fit.fit(width, 2000)
                self.assertEqual(bool(fit.picture.winfo_manager()), shown, width)
                self.assertGreaterEqual(int(str(name.cget("wraplength"))), 118)
            self.assertEqual([text.winfo_children()[1].cget("justify") for _box, text in fit.rows[2]], ["left", "right"])

    def test_a_long_name_gets_what_the_others_can_spare(self):
        with realistic.window(self) as ui:
            fit, name = self.gear(ui)
            weapon = fit.weapons[1][1].winfo_children()[1]
            line, natural = name.winfo_reqheight(), fit.natural()
            for width, lines in ((natural, [1, 1]), (natural - 20, [2, 1]), (natural, [1, 1])):
                fit.fit(width, 2000)
                self.assertEqual([round(label.winfo_reqheight() / line) for label in (name, weapon)], lines, width)

    def test_a_low_window_takes_the_space_first_and_then_the_picture(self):
        with realistic.window(self) as ui:
            fit, _name = self.gear(ui)

            def laid_out(height):
                """How tall it says and really is, the first row, whether the weapons' names are beside them, the picture."""
                says = fit.fit(600, height)
                ui.app.root.update_idletasks()
                self.assertEqual(says, fit.grid.winfo_reqheight(), height)
                beside = fit.weapons[0][0].pack_info()["side"] == "left"
                return says, int(fit.grid.rowconfigure(0)["minsize"]), beside, bool(fit.picture.winfo_manager())
            most, row, beside, picture = laid_out(2000)
            self.assertEqual((row, beside, picture), (ROW, False, True))
            closer, row, beside, picture = laid_out(most - 40)
            self.assertEqual((beside, picture), (False, True))
            self.assertTrue(0 < row < ROW and most - 60 < closer <= most - 40, (row, closer))
            least, row, beside, picture = laid_out(0)
            self.assertEqual((row, beside, picture), (0, True, False))
            self.assertLess(laid_out(least + 20)[0], least + 21)
            self.assertEqual(laid_out(2000), (most, ROW, False, True))      # it all comes back

    def test_what_still_does_not_fit_can_be_scrolled_to(self):
        with realistic.window(self) as ui:
            asked = []

            def fit(width, height):
                asked.append(width)
                return needs
            area = ScrollArea(ui.app.root, fit, "black")
            for n in range(20):
                tk.Label(area.content, text=n).pack()
            for needs, high, bar in ((300, 400, False), (300, 200, True), (100, 200, False), (900, 200, True)):
                area.place(x=0, y=0, width=300, height=high)
                ui.app.root.update()
                area.settle()
                self.assertEqual(bool(area.bar.winfo_manager()), bar, (needs, high))
                self.assertEqual(asked[-1], 300 - bar * area.bar.winfo_reqwidth())
            inside = area.content.winfo_children()[3]
            for turn, moved in ((-120, self.assertGreater), (120, self.assertLess), (120, self.assertEqual)):
                before = area.canvas.canvasy(0)
                inside.event_generate("<MouseWheel>", delta=turn)
                moved(area.canvas.canvasy(0), before)
            area.destroy()

    def test_every_piece_can_be_reached_in_the_smallest_window(self):
        with realistic.window(self) as ui:
            ui.app.root.geometry("900x560")
            ui.app.commands.run("tab:Equipment", "Ada")
            for _ in range(5):
                ui.app.root.update()
            area, weapon = ui.equipment.gear_area, ui.equipment.fitted.weapons[0][0]
            self.assertTrue(area.bar.winfo_ismapped())
            area.canvas.yview_moveto(1)
            ui.app.root.update()
            bottom = weapon.winfo_rooty() + weapon.winfo_height()
            self.assertLessEqual(bottom, area.winfo_rooty() + area.winfo_height())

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
