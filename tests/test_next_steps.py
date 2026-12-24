"""What training costs, shared materials, the next levels, pieces left behind and the next standing."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_altstatus import todo
from forever_altstatus.equipment import behind
from forever_altstatus.professions import pooled
from tab_reputation import ReputationTab
import trainingcost
from tests import realistic


class Bills(unittest.TestCase):
    def app(self, **copper):
        return SimpleNamespace(by_name={w: {"copper": c, "race": "Human", "class": "Mage", "level": 20, "account": "a"} for w, c in copper.items()},
                               who=Mock(visible=lambda: list(copper)))

    def test_who_can_send_the_rest(self):
        app = self.app(Ada=100, Bram=900, Cora=800, Dora=5)
        with patch("trainingcost.spell_fees", side_effect=lambda _app, w: {"Bram": 700}.get(w, 0)):
            self.assertEqual(trainingcost.against_purse(app, "Ada", 400), (400, 300, "Cora"))
            self.assertEqual(trainingcost.against_purse(app, "Ada", 5000), (5000, 4900, ""))
            self.assertEqual(trainingcost.against_purse(app, "Bram", 400), (400, 0, ""))

    def test_in_words(self):
        self.assertEqual(trainingcost.Bill(0).words(), "")
        self.assertEqual(trainingcost.Bill(500).words(), ": 5s")
        self.assertEqual(trainingcost.Bill(500, 200, "Bram").words(), ": 5s, 2s short, Bram can send it")


class Pooled(unittest.TestCase):
    def test_vendors_never_run_out(self):
        needs = [(1, 2, 0), (2, 1, 0), (3, 1, 0)]
        self.assertEqual(pooled.count(needs, {1: 9, 2: 3}, {3}), 3)
        self.assertEqual(pooled.count(needs, {1: 9}, {3}), 0)
        self.assertIsNone(pooled.count([(3, 1, 0)], {}, {3}))
        self.assertIsNone(pooled.count([], {}))

    def test_who_has_it(self):
        self.assertEqual(list(pooled.holders(1, [("Ada", 1, 2), ("Bram", 1, 3), ("Ada", 2, 9), ("Ada", 1, 4)]).items()), [("Ada", 6), ("Bram", 3)])


class Behind(unittest.TestCase):
    FULL = {slot: (36, 2) for slot in (*behind.ALWAYS, *behind.LATER)}

    def test_empty_first_then_the_lowest(self):
        worn = {**self.FULL, 1: (30, 2), 9: (20, 2), 7: (33, 2), 8: (34, 2)}
        del worn[15]
        self.assertEqual(behind.furthest(36, worn), [(15, 0), (9, 20), (1, 30)])
        self.assertEqual(behind.furthest(36, self.FULL), [])

    def test_what_does_not_count(self):
        worn = {**self.FULL, 4: (1, 1), 1: (None, 2), 3: (12, behind.HEIRLOOM), 11: (1, 3)}
        self.assertEqual(behind.furthest(36, worn), [])
        low = {slot: (12, 2) for slot in behind.ALWAYS}
        self.assertEqual(behind.furthest(12, low), [])


class Reputation(unittest.TestCase):
    def test_closest_first(self):
        tab = SimpleNamespace(app=SimpleNamespace(factions={1: "A", 2: "B", 3: "C"}, faction_groups={}), closest=Mock(get=lambda: True))
        self.assertEqual(ReputationTab.in_order(tab, {1: 100, 2: 2900, 3: 42500}), [2, 1, 3])
        tab.closest = Mock(get=lambda: False)
        self.assertEqual(ReputationTab.in_order(tab, {1: 100, 2: 2900, 3: 42500}), [3, 2, 1])

    def test_what_is_sold_next(self):
        tab = SimpleNamespace(app=SimpleNamespace(panel=Mock(item_name=lambda i: "item 5" if i == 5 else "Boots %d" % i)))
        with patch("voidquest.standings", return_value=[("Friendly", 0, [1]), ("Honored", 50, []), ("Revered", 900, [2, 3, 4])]):
            self.assertEqual(ReputationTab.next_goods(tab, "A", 1), "Revered: Boots 2, Boots 3 and 1 more")
        with patch("voidquest.standings", return_value=[("Friendly", 10, [5])]):
            self.assertEqual(ReputationTab.next_goods(tab, "A", 1), "Friendly: 1 item")
        with patch("voidquest.standings", return_value=[]):
            self.assertEqual(ReputationTab.next_goods(tab, "A", 1), "")


class InTheWindow(unittest.TestCase):
    def test_costs_levels_and_weak_slots(self):
        lessons = {1: {"cost": 5000}, 2: {"cost": 90000}, 3: {"cost": 700}}
        groups = {"now": [(1, 10, 0), (2, 12, 0)], "later": [(3, 28, 0)], "lessons": lessons}
        with patch("voidquest.training", return_value=groups), realistic.window(self) as ui:
            app = ui.app
            line = next(t.what for t in ui.characters.todo.tasks if t.kind == todo.SPELLS and t.who == "Ada")
            self.assertIn("Learn 2 new spells: 9g 50s", line)
            self.assertIn("short", line)
            ui.characters.coming_up.open("Ada")
            page = app.panel.drawer_text.get("1.0", "end")
            self.assertIn("Spells up to level 36 cost 7s in all", page)
            self.assertIn("Level 28\n\t1 spell to train   7s", page)
            gear = app.gear_tab
            gear.show_character("Ada")
            links = [w.cget("text") for w in gear.weakest.winfo_children()]
            self.assertEqual(links[0], "Furthest behind:")
            self.assertEqual(len(links), 4)
            gear.pick_slot("Feet")
            self.assertEqual(gear.slot_var.get(), "Feet")

    def test_materials_from_everyone(self):
        with realistic.window(self) as ui:
            shared = ui.app.professions_tab.shared
            recipe = {"reagents": [(2589, 2, 0)]}
            with patch.object(shared, "held", return_value=[("Ada", 2589, 3), ("Bram", 2589, 8)]):
                self.assertEqual(shared.shown("Ada", recipe), (5, 5))
                parts = []
                shared.words(parts, "Ada", recipe)
            text = "".join(p[0] for p in parts)
            self.assertIn("With everyone's materials: 5\n", text)
            self.assertIn("Linen Cloth: Bram has 8\n", text)
            self.assertEqual({w for w, *_ in shared.held("Ada")} - set(ui.app.by_name), set())

    def test_the_closest_box_shows_one_character(self):
        with realistic.window(self) as ui:
            tab = ui.app.reputation_tab
            tab.closest.set(True)
            tab.by_closest()
            self.assertFalse(tab.everyone.get())
            self.assertEqual(tab.drawn, ui.who.picked())


if __name__ == "__main__":
    unittest.main()
