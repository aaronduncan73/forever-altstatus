"""Quests in plain sight, locked boxes, savings, shopping, Cooking plans, disenchanting, recent pages and kept orders."""
import math
import unittest
from unittest.mock import patch

from forever_altstatus import locks, savings, todo
from forever_altstatus.locks import Picker
from forever_altstatus.market import salvage, shopping
from forever_altstatus.professions import practice
from forever_altstatus.professions.practice import Craft
from forever_altstatus.saved.progress import DAY, State
from forever_altstatus.savings import Goal
from tests import realistic


class Locks(unittest.TestCase):
    def test_what_it_needs(self):
        self.assertEqual(locks.needed(["Odd Box", "Locked", "Requires Lockpicking (70)"]), 70)
        self.assertEqual(locks.needed(["Odd Box", "Locked"]), 1)
        self.assertIsNone(locks.needed(["Odd Box", "Requires Lockpicking (70)"]))

    def test_who(self):
        ada, bram = Picker("Ada", 20), Picker("Bram", 30)
        self.assertEqual(locks.opener(70, "Ada", [bram, ada]), ada)
        self.assertEqual(locks.opener(120, "Ada", [ada, bram]), bram)
        self.assertIsNone(locks.opener(200, "Ada", [ada, bram]))


class Savings(unittest.TestCase):
    def test_saved_and_changed(self):
        one = Goal("a", 500, "a mount")
        self.assertEqual(savings.read([*savings.written([one]), {"char": "a"}, {"char": "a", "copper": True, "for": "x"}, 5]), [one])
        self.assertEqual(savings.read(None), [])
        self.assertEqual(savings.changed([one], one._replace(price=900)), [one._replace(price=900)])
        self.assertEqual(savings.changed([one], Goal("a", 5, "bags"), one), [Goal("a", 5, "bags")])

    def test_pace(self):
        def at(day, gold):
            return State(day * DAY, 10, 0, gold, 0, {})
        self.assertEqual(savings.pace([at(0, 9000), at(30, 100), at(40, 1100)]), 100)
        self.assertIsNone(savings.pace([at(30, 100), at(31, 1100)]))
        self.assertIsNone(savings.pace([at(30, 1100), at(40, 100)]))
        self.assertIsNone(savings.pace([]))
        self.assertEqual(savings.days_left(250, 100), 3)
        self.assertIsNone(savings.days_left(250, None))

    def test_the_bar_is_full_only_at_the_end(self):
        self.assertEqual(savings.bar(.99, 10), "█" * 9 + "░")
        self.assertEqual(savings.bar(3, 10), "█" * 10)


class Shopping(unittest.TestCase):
    def test_the_list(self):
        self.assertEqual(shopping.added({1: 2}, [(1, 3), (2, 1), (3, 0)]), {1: 5, 2: 1})
        self.assertEqual(shopping.read([*shopping.written({1: 5}), {"item": 2, "count": 0}, {"item": "x", "count": 1}, 3]), {1: 5})

    def test_for_auctionator(self):
        self.assertEqual(shopping.importable("Mine", [("Linen Cloth", 20), ('Odd "one"', 1)]), 'Mine^"Linen Cloth";;;;;;;;;;;#;;20')


class Salvage(unittest.TestCase):
    def test_average(self):
        odds = [("Dust", 75, 1, 3), ("Essence", 20, 1, 1), ("Shard", 5, 1, 1)]
        found = salvage.expected(odds, {"Dust": 100, "Essence": 200, "Shard": 1000}.get)
        self.assertAlmostEqual(found.worth, .95 * (150 + 40 + 50))
        self.assertEqual(found.likeliest[0], "Dust")
        self.assertAlmostEqual(salvage.expected(odds, {"Dust": 100, "Essence": 200}.get).worth, .95 * 190)
        self.assertIsNone(salvage.expected(odds, {"Dust": 100}.get))
        self.assertIsNone(salvage.expected([], {}.get))


class Practice(unittest.TestCase):
    EASY = Craft("Broth", 1, (1, 60, 70, 80), ((1, 1, 20),))
    LATER = Craft("Stew", 50, (50, 100, 110, 120), ((2, 1, 30),), learn=100)

    def way(self, crafts, start, end, stock=None):
        return [(s.start, s.end, s.craft and s.craft.name, s.crafts) for s in practice.way_up(crafts, start, end, stock or {})]

    def test_moves_on_when_it_pays(self):
        self.assertEqual(self.way([self.EASY, self.LATER], 50, 90), [(50, 70, "Broth", 24), (70, 90, "Stew", 20)])

    def test_uses_what_there_is(self):
        dear = Craft("Stew", 50, (50, 100, 110, 120), ((2, 1, 30),), learn=500)
        self.assertEqual(self.way([self.EASY, dear], 50, 60, {2: 50}), [(50, 60, "Broth", 10)])
        free = Craft("Stew", 50, (50, 100, 110, 120), ((2, 1, 30),))
        self.assertEqual(self.way([self.EASY, free], 50, 60, {2: 50})[0][2], "Stew")

    def test_nothing_to_make(self):
        self.assertEqual(self.way([self.LATER], 40, 60), [(40, 50, None, 0), (50, 60, "Stew", 10)])
        unpriced = Craft("Soup", 1, (1, 60, 70, 80), ((3, 1, None),))
        self.assertEqual(unpriced.a_point(5, {}), math.inf)
        self.assertEqual(unpriced.a_point(5, {3: 1}), 0)


class InTheWindow(unittest.TestCase):
    def test_the_to_do_list(self):
        with realistic.window(self) as ui:
            app, tasks = ui.app, ui.characters.todo

            def of(kind):
                ui.characters.fill_characters()
                return [t for t in tasks.tasks if t.kind == kind]
            app.gear_tab.art["cache"]["2589"]["lines"] += ["Locked", "Requires Lockpicking (25)"]
            self.assertEqual(of(todo.LOCKED), [])
            app.by_name["Ada"]["known_spells"] = {locks.PICK_LOCK}
            self.assertTrue(any(t.who == "Ada" and t.what.startswith("Open") for t in of(todo.LOCKED)))
            self.assertFalse(any(t.who == "Ada" and t.what.startswith("Send") for t in of(todo.LOCKED)))

            goal = Goal(app.who.char_key("Ada"), 1, "a hat")
            tasks.savings.keep([goal])
            self.assertEqual([t.what for t in of(todo.SAVED)], ["Pay for a hat: 1c is there"])
            text = app.panel.drawer_text
            self.assertIn("100%", text.get("1.0", "end"))
            with patch("savingup.simpledialog.askstring", return_value="9000g for a castle"):
                tasks.savings.ask("Ada", goal)
            self.assertIn("a castle", text.get("1.0", "end"))
            self.assertEqual(of(todo.SAVED), [])
            tasks.savings.remove(savings.read(app.settings["savings"])[0])
            self.assertEqual(app.settings["savings"], [])

    def test_quests_in_plain_sight(self):
        with realistic.window(self) as ui:
            app, finds = ui.app, ui.characters.todo.quests
            if app.routes.quest_planner() is None:
                self.skipTest("no quest data")
            plan = app.gear_tab.planner["obj"]
            quest = 56
            app.quest_logs["Ada"], app.quest_progress["Ada"] = {quest}, {quest: 1}
            finds.made_from = None
            found = finds.tasks(["Ada"])
            self.assertIn(todo.HAND_IN, [t.kind for t in found])
            finds.made_from = None
            app.quest_logs["Ada"], app.quest_progress["Ada"] = set(), {}
            plan.completed["Ada"] = set()
            with patch.object(type(plan.db), "item", return_value={"starts": quest}), \
                    patch.object(type(finds), "state", return_value=("open", 1)):
                self.assertIn(todo.BEGIN, [t.kind for t in finds.tasks(["Ada"])])

    def test_shopping_and_recent_pages(self):
        with realistic.window(self) as ui:
            app = ui.app

            def page():
                return app.panel.drawer_text.get("1.0", "end")
            app.shopping.open()
            self.assertIn("Nothing on it yet", page())
            app.shopping.add([(2589, 5)])
            app.panel.open_item(2589)
            self.assertIn("5 on the shopping list", page())
            app.shopping.open()
            self.assertIn("5 Linen Cloth", page())
            app.shopping.copy()
            self.assertIn('"Linen Cloth";', app.root.clipboard_get())
            ui.search.open_search("")
            self.assertIn("Linen Cloth", page().partition("Looked at last")[2])
            self.assertIn(["item", 2589, "Linen Cloth"], app.settings["recent_pages"])
            app.shopping.change(2589, 0)
            self.assertEqual(app.settings["shopping"], [])

    def test_lists(self):
        with realistic.window(self) as ui:
            table = ui.items.items_tab
            table.sort_by_hand("Count")
            ui.items.fill_items()
            window = {}
            ui.layout.save_into(window)
            self.assertEqual(window["sorts"][table.kept_as], {"Count": table.descending["Count"]})
            table.start_sorted({"Gone": True, "Item": True})
            self.assertEqual((table.last_sort, table.chosen), ("Item", {"Item": True}))
            table.copy_all()
            copied = ui.app.root.clipboard_get().splitlines()
            self.assertTrue(copied[0].startswith("Item\t"))
            self.assertEqual(len(copied), 1 + len(table.tree.get_children()))

            ui.market.market_view.set("Sell or disenchant")
            ui.market.fill_market()
            self.assertIn("Enchanting", ui.market.market_tab.footer.cget("text"))

    def test_professions(self):
        with realistic.window(self) as ui:
            tab, app = ui.professions, ui.app
            who = next(w for w in app.who.visible() if (app.recipes.get(w) or {}) and app.prof_rows.get(w))
            other = next(p for p in ("Alchemy", "Fishing", "Mining") if p not in app.prof_rows[who])
            self.assertIn(tab.find.theirs(who, other), app.prof_rows[who])
            tab.pick(who, tab.find.theirs(who, other))
            tab.find.typed.set("zzz")
            tab.show_recipes()
            self.assertEqual(tab.recipe_rows, {})
            app.prof_rows[who]["Cooking"] = (10, 75)
            tab.open_plan(who, "Cooking")
            self.assertIn("Cooking 10/75", app.panel.drawer_text.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
