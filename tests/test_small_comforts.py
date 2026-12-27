"""The window fits its toolbars, remembers how it was left and says what a refresh brought."""
import tkinter as tk
from tkinter import ttk
import unittest

from forever_altstatus import wording
from forever_altstatus.quests.headway import Headway, Need
from forever_altstatus.saved import progress
from forever_app.legacy import legacyui
from tests import realistic
from tests.test_large_text import descendants
from forever_app.maps import travel
from forever_app.window import widgets


class Words(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual([wording.plural(1, "stop"), wording.plural(2400, "stop"), wording.plural(2, "quest is", "quests are")],
                         ["1 stop", "2,400 stops", "2 quests are"])
        self.assertEqual([wording.spell(89), wording.spell(108), wording.spell(1)], ["89 minutes", "1.8 hours", "1 minute"])
        self.assertEqual([wording.coin(n) for n in (0, 10, 125, 20500)], ["<1c", "10c", "1s 25c", "2g 5s"])
        self.assertEqual(wording.money(12282), "1g 22s 82c")
        self.assertEqual([wording.part(7, 1651, "stack"), wording.part(0, 1, "stack"), wording.part(1, 1, "recipe")],
                         ["7 of 1,651 stacks", "0 of 1 stack", "1 recipe"])

    def test_ranks_in_their_order(self):
        self.assertEqual(sorted(["Rank 10", "Rank 3", "Ape", "Rank 7"], key=legacyui.in_order), ["Ape", "Rank 3", "Rank 7", "Rank 10"])

    def test_nothing_held_yet(self):
        self.assertEqual(Headway(items=(Need("Rusty Key", 1, None),)).summary(), "no Rusty Key yet")
        self.assertEqual(Headway(items=(Need("Rusty Key", 1, None, bags=2),)).summary(), "2 Rusty Key so far")

    def test_parked_in_a_place_no_map_names(self):
        row = {"zone": "The Snug Tavern", "parent_zone": "The Snug Tavern", "logout": 5000, "zone_at": 5000}
        self.assertEqual(travel.parked(row, {"map": 1431, "at": 4980}, ())[0], "The Snug Tavern, Duskwood")
        self.assertEqual(travel.parked(row, {"map": 1431, "at": 100}, ())[0], "The Snug Tavern")

    def test_news_of_a_character(self):
        def gain(**changed):
            before = progress.State(1, 20, 30.0, 500, 9, {"Cooking": 70})
            return progress.news(progress.Gain(before, before._replace(**changed), None, 20))
        self.assertEqual(gain(), "")
        self.assertEqual(gain(level=21, xp=4.0, gold=12500, skills={"Cooking": 75}), "level 21, +1g 20s 00c, Cooking 75")
        self.assertEqual(gain(xp=42.4, gold=450), "+12% XP, -50c")


class InTheWindow(unittest.TestCase):
    def test_filters_and_panel_width_are_kept(self):
        with realistic.window(self) as ui:
            ui.zones.above_var.set(5)
            ui.items.where_var.set("Bank")
            ui.market.market_view.set("Selling")
            ui.app.root.setvar(str(ui.equipment.options.ahead), "")             # a number that can't be read
            ui.details.width = 555
            ui.capture_window()
            saved = ui.app.settings["window"]
        self.assertEqual(saved["panel_width"], 555)
        self.assertEqual({k: saved["choices"][k] for k in ("zones_above", "items_where", "market_view")},
                         {"zones_above": 5, "items_where": "Bank", "market_view": "Selling"})
        self.assertNotIn("levels_ahead", saved["choices"])

    def test_only_a_sensible_choice_comes_back(self):
        with realistic.window(self) as ui:
            layout = ui.app.layout
            layout.choices = {"a": "Bank", "b": "Moon", "c": 1, "d": 7}
            boxes = [tk.StringVar(value="Bags") for _ in range(2)], tk.BooleanVar(value=False), tk.IntVar(value=3)
            layout.remember_choice("a", boxes[0][0], ("Bags", "Bank"))
            layout.remember_choice("b", boxes[0][1], ("Bags", "Bank"))
            layout.remember_choice("c", boxes[1], (False, True))
            layout.remember_choice("d", boxes[2], range(9))
            self.assertEqual([boxes[0][0].get(), boxes[0][1].get(), boxes[1].get(), boxes[2].get()], ["Bank", "Bags", False, 7])

    def test_a_refresh_says_what_it_brought(self):
        with realistic.window(self) as ui:
            ui.characters.progress.read = None
            ui.characters.progress.keep()
            ui.app.by_name["Ada"]["copper"] += 10000
            self.assertEqual(ui.characters.progress.news(), ["Ada: +1g 00s 00c"])

    def test_one_menu_at_a_time(self):
        with realistic.window(self) as ui:
            tree = ui.items.items_tab.tree
            first = widgets.fresh_menu(tree)
            second = widgets.fresh_menu(tree)
            self.assertFalse(widgets.is_open(first))
            self.assertTrue(widgets.is_open(second))

    def test_settings_marks_every_choice_as_it_is(self):
        with realistic.window(self) as ui:
            ui.app.commands.run("settings")
            ui.app.root.update()
            groups = {}
            for button in descendants(ui.app.root):
                if button.winfo_class() == "TRadiobutton" and button.winfo_toplevel() is not ui.app.root:
                    groups.setdefault(str(button.cget("variable")), []).append(button.instate(["selected", "!alternate"]))
            self.assertEqual([sum(group) for group in groups.values()], [1] * 5)      # one of each

    def test_the_ticks_go_below_when_there_is_no_room(self):
        with realistic.window(self) as ui:
            bar = tk.Frame(ui.app.root)
            first, second = ttk.Frame(bar, width=200, height=10), ttk.Frame(bar, width=200, height=10)
            widgets.drop_when_narrow(bar, first, second)
            for width, row in ((500, 0), (300, 1), (500, 0)):
                bar.place(x=0, y=0, width=width, height=60)
                ui.app.root.update()
                self.assertEqual(second.grid_info()["row"], row)


if __name__ == "__main__":
    unittest.main()
