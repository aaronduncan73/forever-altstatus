"""Dividers keep their share of the window, lists keep a few rows, Alerts stays in view, and nothing overlaps or is cut off."""
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from forever_app.characters import tab_characters
from forever_app.program import macos
from tests import realistic
from forever_app.window import theme, widgets, windowlayout
from forever_app.window.windowlayout import WindowLayout
from forever_ui.scrollarea import ScrollArea


class Dividers(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        for change in (patch.multiple(theme, _ROOT=[], _FONTS={}),):
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(self.root.destroy)
        theme.apply(self.root)

    def split(self, height, window=None, page=None, orient="vertical", least=0):
        self.root.geometry("900x%d+0+0" % height)
        app = SimpleNamespace(root=self.root, callbacks=self.root, settings={"window": window} if window else {})
        with patch.object(WindowLayout, "fit_tabs"):
            layout = WindowLayout(app, None)
        layout.main_split.pack_forget()
        pane = ttk.PanedWindow(page or self.root, orient=orient)
        tables = [widgets.Table(None, "", ("Name",), (100,), set(), parent=pane) for _ in range(2)]
        for table in tables:
            pane.add(table.frame, weight=1)
        layout.remember_split("zones", pane, least=least)
        pane.pack(fill="both", expand=True)
        self.settle()
        return layout, pane, tables

    def settle(self):
        for _ in range(4):
            done = tk.BooleanVar(self.root)
            self.root.after(60, done.set, True)
            self.root.wait_variable(done)
            self.root.update()

    def test_the_share_is_kept_and_a_list_keeps_its_rows(self):
        layout, pane, tables = self.split(1000, {"shares": {"zones": [.8]}})
        self.assertAlmostEqual(pane.sashpos(0) / pane.winfo_height(), .8, delta=.01)
        self.root.geometry("900x500")
        self.settle()
        rows = (tables[1].tree.winfo_height() - theme.row_height()) / theme.row_height()
        self.assertGreater(rows, windowlayout.ROWS_KEPT - 1)
        self.assertEqual(layout.sash_shares(), {"zones": [.8]})         # the small window doesn't change it
        self.root.geometry("900x1000")
        self.settle()
        self.assertAlmostEqual(pane.sashpos(0) / pane.winfo_height(), .8, delta=.01)

    def tabs(self):
        """A page with a divider goes on the first."""
        tabs = ttk.Notebook(self.root)
        tabs.pack(fill="both", expand=True)
        page, other = ttk.Frame(tabs), ttk.Frame(tabs)
        tabs.add(page)
        tabs.add(other)
        return tabs, page, other

    def test_a_list_gets_the_width_that_larger_text_needs_when_it_is_in_view_again(self):
        tabs, page, other = self.tabs()
        _layout, pane, _tables = self.split(700, page=page, orient="horizontal", least=200)
        pane.sashpos(0, 210)
        tabs.select(other)
        self.settle()
        with patch.object(theme, "SIZE", 14):
            tabs.select(page)
            self.settle()
        self.assertEqual(pane.sashpos(0), 311)

    def test_a_divider_stays_where_it_is_while_another_tab_is_in_view(self):
        for orient in ("vertical", "horizontal"):
            with self.subTest(orient):
                tabs, page, other = self.tabs()
                layout, pane, tables = self.split(700, page=page, orient=orient)
                pane.sashpos(0, 250)
                size = windowlayout.extent(pane)
                tabs.select(other)
                self.settle()
                tables[1].footer.configure(text="\n".join(["one line more"] * 9))
                tables[1].tree.column("Name", width=700)
                self.settle()
                self.assertEqual(layout.sash_shares(), {"zones": [round(250 / size, 4)]})       # the program may be closed now
                tabs.select(page)
                self.settle()
                self.assertEqual(pane.sashpos(0), 250)
                tabs.destroy()

    def test_distances_from_before_are_read_with_the_window_they_were_for(self):
        old = {"geometry": "1854x1200+0+0", "sashes": {"zones": [600], "market": [400]}}
        layout, pane, _tables = self.split(600, old)
        self.assertAlmostEqual(pane.sashpos(0) / pane.winfo_height(), .5, delta=.02)
        saved = dict(old, geometry="900x600+0+0")
        layout.save_into(saved)
        self.assertEqual(saved["sashes"], {"market": [400]})            # that tab was never opened
        self.assertEqual(saved["sash_window"], "1854x1200+0+0")
        self.assertEqual(list(saved["shares"]), ["zones"])

    def test_damaged_settings_are_left_out(self):
        layout, _pane, _tables = self.split(600, {"shares": {"zones": ["x"], "market": 5, "bags": [7]}, "sashes": []})
        self.assertEqual(list(layout.shares), [])


class Words(unittest.TestCase):
    def test_a_low_chart_has_the_prices_it_has_room_for(self):
        with realistic.window(self) as ui:
            market = ui.market
            item = next(item for item, record in market.table.items() if len(record.get("days") or ()) > 1)
            for height, prices in ((300, 3), (75, 2), (56, 0), (40, 0)):
                with self.subTest(height), patch.object(market.chart, "winfo_width", return_value=600), \
                        patch.object(market.chart, "winfo_height", return_value=height):
                    market.show_chart(item)
                    labels = [i for i in market.chart.find_all() if market.chart.type(i) == "text" and market.chart.itemcget(i, "anchor") == "e"]
                    self.assertEqual(len(labels), prices)
                    tops = sorted(market.chart.bbox(i)[1] for i in labels)
                    self.assertTrue(all(b - a > 12 for a, b in zip(tops, tops[1:])), tops)
                    self.assertEqual(bool(market.chart.find_all()), height > 50)

    def test_an_empty_chart_stays_empty_under_the_mouse(self):
        with realistic.window(self) as ui:
            market = ui.market
            ui.app.commands.run("tab:Market")
            ui.app.root.update()
            for item, drawn in ((next(i for i, record in market.table.items() if record.get("days")), True), (0, False)):
                market.show_chart(item)
                market.chart.event_generate("<Motion>", x=100, y=40)
                self.assertEqual(bool(market.chart.find_all()), drawn)

    def test_a_long_heading_goes_on_below(self):
        with realistic.window(self) as ui:
            index = ui.dungeons.index
            ui.app.commands.run("tab:Dungeons")
            for size in ("900x560", "1500x900"):
                ui.app.root.geometry(size)
                for _ in range(4):
                    ui.app.root.update()
                self.assertEqual(int(str(index.dj_sub.cget("wraplength"))), index.dj_sub.winfo_width())
                self.assertLessEqual(index.dj_sub.winfo_reqwidth(), index.dj_sub.winfo_width() + 4)


class SettingsOnALaptop(unittest.TestCase):
    def test_the_last_row_can_be_reached(self):
        # A Mac says itself what the menu bar, the title bar and the Dock leave of its screen.
        room = 1366, 768 - 48 - 53 if macos.ON else 2000
        with realistic.window(self) as ui, patch.object(tk.Misc, "winfo_screenheight", return_value=768), \
                patch.object(tk.Wm, "maxsize", return_value=room):
            root = ui.app.root
            root.geometry("900x560+0+0")
            ui.app.commands.run("settings")
            for _ in range(5):
                root.update()
            window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable())
            close = next(w for w in window.winfo_children() if isinstance(w, ttk.Button))
            self.assertEqual(close.cget("text"), "Close")
            self.assertLessEqual(close.winfo_rooty() + close.winfo_height(), 768 - 48)
            area = next(w for w in window.winfo_children() if isinstance(w, ScrollArea))
            last = area.content.winfo_children()[0].winfo_children()[-1]
            self.assertIn("Saved in", last.cget("text"))
            area.canvas.yview_moveto(1)
            root.update()
            self.assertLessEqual(last.winfo_rooty() + last.winfo_height(), area.winfo_rooty() + area.winfo_height())

    def test_less_room_than_it_asked_for_is_enough(self):
        """A Mac makes a window lower than it was told to be, and so may you. It doesn't ask for its size again and again."""
        real, asked = tk.Toplevel.geometry, []

        def lower(window, new=None):
            answer = real(window, new)
            if new and "x" in new:
                asked.append(new)
                if len(asked) < 50:
                    window.after_idle(real, window, "%dx500" % int(new.split("x")[0]))
            return answer
        with realistic.window(self) as ui, patch.object(tk.Misc, "winfo_screenheight", return_value=2000), \
                patch.object(tk.Toplevel, "geometry", lower):
            ui.app.commands.run("settings")
            for _ in range(5):
                ui.app.root.update()
            window = next(w for w in ui.app.root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable())
            self.assertLessEqual(len(asked), 3)
            self.assertEqual(window.winfo_height(), 500)
            area = next(w for w in window.winfo_children() if isinstance(w, ScrollArea))
            body = area.content.winfo_children()[0]
            self.assertTrue(area.bar.winfo_ismapped())
            self.assertGreaterEqual(body.winfo_width(), body.winfo_reqwidth())      # the scroll bar covers nothing


class TabRow(unittest.TestCase):
    def test_the_tabs_stay_where_they_are_when_another_is_chosen(self):
        def starts(tabs):
            at = {}
            for x in range(tabs.winfo_width()):
                at.setdefault(tabs.identify(x, 20) and tabs.index("@%d,20" % x), x)
            return at
        with realistic.window(self) as ui:
            tabs, seen = ui.notebook, []
            for page in tabs.tabs()[:3]:
                tabs.select(page)
                ui.app.root.update()
                seen.append(starts(tabs))
            self.assertEqual(seen, seen[:1] * 3)


class BelowTheMap(unittest.TestCase):
    def test_a_laptop_shows_the_buttons_under_a_dungeons_map(self):
        with realistic.window(self) as ui:
            root, dungeons = ui.app.root, ui.dungeons
            root.geometry("1366x728+0+0")
            ui.app.commands.run("tab:Dungeons")
            for page, canvas in ((dungeons.routes.dj_map_page, dungeons.routes.dj_map),
                                 (dungeons.strategy.strategy_page, dungeons.strategy.strategy_map)):
                dungeons.dj_pages.select(page)
                for _ in range(5):
                    root.update()
                bar = canvas.coords_label.master
                for button in bar.winfo_children():
                    self.assertTrue(button.winfo_viewable())
                    end = button.winfo_rooty() + button.winfo_reqheight()
                    self.assertLessEqual(end, canvas.master.winfo_rooty() + canvas.master.winfo_height())
                self.assertEqual({str(w.cget("text")).strip() for w in bar.winfo_children()} & {"Enlarge map", "Layers"}, {"Enlarge map", "Layers"})


class Columns(unittest.TestCase):
    def test_alerts_outlast_the_less_useful_columns(self):
        floors = {name: 100 for name in ("Character", "Race", "XP", "Played", "Full in", "To level", "Offline", "Alerts")}
        self.assertEqual(tab_characters.narrow_hides(floors, (), 800), set())
        self.assertEqual(tab_characters.narrow_hides(floors, (), 650), {"Race", "Full in"})
        self.assertEqual(tab_characters.narrow_hides(floors, (), 50), set(tab_characters.COMPACT_HIDES))


if __name__ == "__main__":
    unittest.main()
