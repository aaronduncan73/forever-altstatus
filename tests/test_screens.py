"""The main screens over realistic files: each opens, says what it should, and logs no fault."""
import random
import time
import tkinter as tk
from tkinter import ttk
import unittest

from forever_app.equipment import gearplan, itemstats
from tests.realistic import CAVE, ITEMS
from tests.test_click_through import Hand, mapped, realistic_window

try:
    from PIL import Image
except ImportError:
    Image = None

QUIT = {"exit", "quit"}


class Screens(unittest.TestCase):
    def open(self, check):
        with realistic_window(self) as (ui, faults):
            self.ui, self.app, self.faults = ui, ui.app, faults
            self.hand = Hand(ui, random.Random(1))
            self.hand.settle(.3)
            check()
            self.assertEqual(faults, [])

    def panel(self):
        return self.ui.details.drawer_text.get("1.0", "end")

    def wait(self, ready, what):
        end = time.monotonic() + 30
        while not ready():
            self.assertEqual(self.faults, [], what)
            self.assertLess(time.monotonic(), end, what)
            self.hand.settle(.01)

    def picture(self, title):
        """Wait for a map in the details panel. -> the widget that shows it"""
        def shown():
            return [w for w in mapped(self.ui.details.drawer_text) if isinstance(w, tk.Canvas) or getattr(w, "photo", None)]
        self.wait(shown, title)
        self.assertIn(title, self.panel())
        return shown()[0]

    def follow(self, words):
        panel = self.ui.details.drawer_text
        for tag, target in panel.rich_links.targets.items():
            if words in panel.get(*panel.tag_ranges(tag)[:2]):
                self.app.panel.open_link(target)
                self.hand.settle()
                return
        self.fail("no link says " + words)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_world_map_down_to_a_zone(self):
        def check():
            zones = self.ui.zones
            zones.open_world(None, "Ada")
            self.picture("World map")
            self.assertIn("Choose a continent", self.panel())
            zones.open_world(0, "Ada")
            label = self.picture("Eastern Kingdoms")
            for words in ("Duskwood", "Remaining quests up to level 29 (Ada + 3)", "No XP"):
                self.assertIn(words, self.panel())
            for x in range(5, label.winfo_width(), 60):          # what is under the pointer is named
                label.event_generate("<Motion>", x=x, y=label.winfo_height() // 2)
            label.event_generate("<Leave>")
            pickers = [w for w in mapped(self.ui.details.drawer_text) if isinstance(w, ttk.Combobox)]
            pickers[0].set("Cora")
            pickers[0].event_generate("<<ComboboxSelected>>")
            self.wait(lambda: "(Cora + 3)" in self.panel(), "another character")
            self.ui.details.drawer_back()                        # the world map is Cora's now too
            self.picture("World map")
            self.assertEqual(self.ui.details.showing(), ("world", None, "Cora"))
            zones.open_world(0, "Cora")
            self.wait(lambda: "(Cora + 3)" in self.panel(), "her continent again")
            pickers = [w for w in mapped(self.ui.details.drawer_text) if isinstance(w, ttk.Combobox)]
            pickers[1].set("Terrain")
            pickers[1].event_generate("<<ComboboxSelected>>")
            self.wait(lambda: zones.map_style() == "terrain", "another style")
            label = self.picture("Eastern Kingdoms")
            label.event_generate("<Button-1>", x=label.winfo_width() // 2, y=label.winfo_height() // 2)
            self.hand.settle(.2)
        self.open(check)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_zone_map_and_directions(self):
        def check():
            self.ui.zones.open_outdoor(zone="Duskwood", who="Ada")
            self.picture("Duskwood")
            self.ui.zones.open_outdoor(zone="Westfall", who="Ada")
            self.picture("Westfall")
            self.ui.zones.open_outdoor(instance=CAVE, who="Ada")
            self.hand.settle(.5)
            self.assertIn(CAVE, self.panel())
        self.open(check)

    def test_what_next_and_levelling(self):
        def check():
            for who in ("Ada", "Cora", "Bram"):
                self.app.routes.open_next(who)
                self.wait(lambda who=who: "Time to play" in self.panel(), who)
            self.app.characters_tab.open_character("Ada")
            self.hand.settle()
            self.assertIn("Ada", self.panel())
        self.open(check)

    def test_strategy_opens_on_the_dungeon_picked_on_another_page(self):
        """Its floor may count as mapped before the page is opened, and then no <Map> comes: another dungeon's bosses stayed."""
        def check():
            tab = self.ui.dungeons
            names = [e["name"] for e in tab.index.dungeon_list() if tab.loot.bosses_of(e)][:2]
            floor = tab.strategy.strategy_map
            floor.winfo_ismapped = lambda: True
            for event in ("<Map>", "<Configure>"):
                floor.unbind(event)
            for name in (*names, names[0]):
                tab.dj_pages.select(tab.loot.dj_over_box)
                self.app.links.open_dungeon(name)
                self.hand.settle(.1)
                tab.dj_pages.select(tab.strategy.strategy_page)
                self.hand.settle(.1)
                rows = tab.strategy.boss_list
                self.assertEqual({rows.set(row, "boss") for row in rows.get_children()},
                                 set(tab.strategy.encounters(tab.index.picked_entry())), name)
        self.open(check)

    def test_dungeon_quests_and_preparation(self):
        def check():
            tab = self.ui.dungeons
            for page in ("quests", "loot", "upgrades"):
                self.app.links.open_dungeon(CAVE, who="Ada", page=page)
                self.wait(lambda: not tab.loot.checking(CAVE), "upgrades")
                self.hand.settle(.1)
            self.app.links.open_dungeon(CAVE, who="Ada", page="quests")
            quests = [q["name"] for q in tab.quests.quests_of(next(e for e in tab.index.dungeon_list() if e["name"] == CAVE))]
            self.assertIn("A Full Larder", quests)
            for which, _row in enumerate(tab.quests.dj_quest_tab.tree.get_children()):
                self.hand.row(tab.quests.dj_quest_tab.tree, which)
            shown = tab.quests.dj_quest_text.get("1.0", "end")
            for words in ("A Full Larder", "Find the cheese.", "Damp Pantry Hood"):
                self.assertIn(words, shown)
        self.open(check)

    def test_trainers_services_and_recipes(self):
        def check():
            panel = self.ui.details
            for who, craft in (("Ada", "Tailoring"), ("Bram", "Alchemy"), ("Cora", "Cooking")):
                self.app.panel.open_trainer(who, craft)
                self.hand.settle()
                self.assertIn(craft, self.panel())
            self.app.panel.open_training("Ada")
            self.hand.settle(.2)
            self.app.panel.open_services("Ada")
            self.hand.settle(.2)
            self.assertTrue(panel.drawer_text.get("1.0", "end").strip())
        self.open(check)

    def test_every_command(self):
        """Everything in the menus and in Ctrl+K."""
        def check():
            ran = 0
            for name in sorted(self.app.commands.actions):
                label = self.app.commands.actions[name].label if name in self.app.commands.actions else None
                if label is None or QUIT & {name.lower(), label.lower()}:
                    continue
                self.app.commands.run(name)
                self.hand.settle()
                self.assertEqual(self.faults, [], name)
                self.hand.close_extras()
                ran += 1
            self.assertGreater(ran, 40)
        self.open(check)

    def test_a_worn_item(self):
        def check():
            self.app.panel.open_worn("Ada", 1)
            self.hand.settle()
            self.assertIn(ITEMS[900004][0], self.panel())
        self.open(check)

    def test_upgrades_compared_and_scored(self):
        def check():
            app, gear = self.app, self.ui.equipment
            drop = dict(kind="dungeon", name=CAVE, boss="Cook Grimble", chance=20, levels=(20, 20, 38))
            tip = {n: itemstats.parse_tooltip([ITEMS[n][0]] + ITEMS[n][2].split("|")) for n in (900001, 900002, 900006)}
            rows = [dict(item=item, slot=slot, slot_id=slot_id, gain=gain, raw_gain=gain, pct=12.5, info=tip[item], base=4.0,
                         replaces_info=replaces, replaces_random=False, best=True, sources=[drop])
                    for item, slot, slot_id, gain, replaces in ((900001, "Main hand", 16, 9.5, tip[900006]),
                                                                (900002, "Head", 1, 6.0, None))]
            app.gear_tab.planner.results["Ada", app.gear_tab.role_for("Ada", "Mage"), app.gear_tab.levels_ahead()] = rows, [], "now"
            app.commands.run("tab:Equipment", "Ada")
            self.hand.settle()
            tree = gear._upgrade_table.tree
            self.assertEqual(len(gear.upgrade_details), 2)
            for iid in tree.get_children():
                self.assertIn("Upgrade: +", "\n".join(gear.upgrade_lines(iid)))
                x, y, _wide, high = tree.bbox(iid)
                tree.event_generate("<Motion>", x=x + 9, y=y + high // 2)
                gear.upgrade_leave()
            for picked in (tree.get_children()[:1], tree.get_children()):
                tree.selection_set(picked)
                gear.compare_selected()
                self.hand.settle()
                self.hand.close_extras()
            before = gearplan.ROLE_WEIGHTS
            gear.open_weights()
            self.hand.settle()
            window = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_ismapped()][-1]
            for label in ("Save", "Back to defaults", "Close"):
                next(w for w in mapped(window) if isinstance(w, ttk.Button) and w.cget("text") == label).invoke()
                self.hand.settle()
            self.assertEqual(gearplan.ROLE_WEIGHTS, before)
            gear.open_preferences("Ada")
            self.hand.settle()
        self.open(check)


if __name__ == "__main__":
    unittest.main()
