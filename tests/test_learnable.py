"""Recipes a character could learn now, and where."""
import unittest
from unittest.mock import patch

from forever_app.professions import skillup
from forever_altstatus.professions import learnable
from tests import realistic


def facts(item, skill, source="trainer", *, prof="Tailoring", scroll=None, **others):
    return dict(dict(item=item, profession=prof, skill=skill, levels=(1, 50, 60, 70), made=1, reagents=[], recipe_item=scroll,
                     recipe_name="", source=source, fee=None), **others)


NAMES = {1: "Linen Bag", 2: "Red Vest", 3: "Silk Cloak", 4: "Healing Potion", 5: "Bronze Bar", 6: "Odd Robe"}


def lessons(catalogue, taught=None, prof="Tailoring", known=(), skill=55, level=20):
    return learnable.lessons(prof, (skill, level), known, catalogue, taught or {}, NAMES.get)


class Rules(unittest.TestCase):
    def test_skill_known_recipes_and_colours(self):
        catalogue = {10: facts(1, 40, fee=100), 11: facts(2, 55, "drops", levels=(55, 80, 90, 100), scroll=99, recipe_name="Pattern: Red Vest"),
                     12: facts(3, 56, fee=5)}
        self.assertEqual([(r.name, r.colour, r.source) for r in lessons(catalogue)], [("Red Vest", 0, "drops"), ("Linen Bag", 1, "trainer")])
        for known in ({"spell": 11, "name": ""}, {"item": 2, "name": ""}, {"name": "Red Vest"}):
            self.assertEqual([r.name for r in lessons(catalogue, known=[known])], ["Linen Bag"])

    def test_what_the_catalogue_gets_wrong(self):
        catalogue = {10: facts(6, 1, "drops", levels=(1, 315, 320, 330)),           # its skill is missing
                     11: facts(1, 40),                                              # no trainer has it now
                     12: facts(4, 40, prof="Alchemy", fee=50),
                     1_000_012: facts(4, 40, prof="First Aid", fee=50)}             # moved in Forever
        self.assertEqual([(r.name, r.source) for r in lessons(catalogue)], [("Linen Bag", learnable.UNKNOWN)])
        self.assertEqual(lessons(catalogue, prof="Alchemy"), [])
        self.assertEqual([r.name for r in lessons(catalogue, prof="First Aid")], ["Healing Potion"])

    def test_the_trainers_own_list(self):
        def offer(name, skill, level=0):
            return {name.lower(): dict(name=name, skill=skill, fee=50, level=level)}
        taught = {**offer("Smelt Bronze", 50), **offer("Enchant Boots", 50), **offer("Too High", 60), **offer("Too Young", 50, 30),
                  "scroll only": {"item": 7}}
        found = lessons({10: facts(5, 50, prof="Mining")}, taught, "Mining")
        self.assertEqual([(r.name, r.craft, r.fee) for r in found], [("Bronze Bar", "Smelt Bronze", 50), ("Enchant Boots", "Enchant Boots", 50)])
        self.assertEqual([r.name for r in lessons({10: facts(5, 50, prof="Mining")}, taught, "Mining", [{"name": "Smelt Bronze"}])],
                         ["Enchant Boots"])


class NextRank(unittest.TestCase):
    def test_what_each_material_will_be_for(self):
        catalogue = {10: facts(1, 40, reagents=[(90, 2)], levels=(40, 50, 60, 70)), 11: facts(2, 130, reagents=[(90, 1), (91, 1)], levels=(130, 140, 150, 160)),
                     12: facts(3, 131, reagents=[(92, 1)], levels=(131, 140, 150, 160)),            # a rank after that
                     13: facts(6, 20, reagents=[(93, 1)], levels=(20, 30, 40, 50)),                 # gives no more skill
                     14: facts(4, 60, prof="Alchemy", reagents=[(94, 1)], levels=(60, 70, 80, 90)),
                     1_000_014: facts(4, 60, prof="First Aid", reagents=[(95, 1)], levels=(60, 70, 80, 90))}
        books = learnable.books(catalogue)
        self.assertEqual({prof: sorted(book) for prof, book in books.items()}, {"Tailoring": [10, 11, 12, 13], "First Aid": [1_000_014]})
        self.assertEqual(learnable.coming("Tailoring", 55, (), books["Tailoring"]), {90: [(40, 1), (130, 2)], 91: [(130, 2)]})
        self.assertEqual(learnable.coming("Tailoring", 55, [{"item": 2, "spell": 11}], books["Tailoring"]), {90: [(40, 1)]})


class List(unittest.TestCase):
    def test_from_the_switch_to_directions(self):
        with realistic.window(self) as ui:
            app, tab, panel = ui.app, ui.professions, ui.details
            app.prof_rows.setdefault("Ada", {})["Tailoring"] = (107, 150)
            app.recipes.setdefault("Ada", {})["Tailoring"] = dict(skill=107, max=150, read_at=107, recipes=[])
            app.item_names.update({901: "Vendor Vest", 902: "Auction Robe", 903: "Held Hat", 904: "Lost Boots", 4305: "Bolt of Silk Cloth"})
            app.catalog.clear()
            app.catalog.update({1: facts(901, 100, "sold by a vendor", scroll=801), 2: facts(902, 100, "drops", scroll=802),
                                3: facts(903, 100, "drops", scroll=803), 4: facts(904, 100, "a recipe item", scroll=804),
                                3839: facts(4305, 100, fee=450)})
            app.auctions.table()[802] = dict(m=1234)
            app.items.append(dict(id=803, character="Bram", where="bank", count=1))
            app.vendor_prices[801] = 300
            seller = [dict(name="Shopkeeper", zone="Westfall")]
            taught = {"recipes": {"Tailoring": {k: v for k, v in skillup.load()["recipes"]["Tailoring"].items() if k == "bolt of silk cloth"}}}
            with patch.object(panel, "vendor_places", side_effect=lambda who, item: seller if item == 801 else []), \
                    patch.object(skillup, "load", return_value={**skillup.load(), **taught}):
                ui.notebook.select(tab.prof_frame)
                tab.pick("Ada", "Tailoring")
                self.assertTrue(tab.recipe_tab.frame.winfo_manager())
                tab.learn.buttons["Can learn now"].invoke()
                rows = {row[0]: row[3:] for row in (tab.learn.table.tree.item(i, "values") for i in tab.learn.rows)}
                self.assertEqual(rows["Vendor Vest"], ("Vendor", "Shopkeeper, Westfall", "3s"))
                self.assertEqual(rows["Auction Robe"], ("Auction house", "At its usual price", "12s 34c"))
                self.assertEqual(rows["Held Hat"], ("Already yours", "Held by Bram", "Free"))
                self.assertEqual((rows["Bolt of Silk Cloth"][0], rows["Bolt of Silk Cloth"][2]), ("Trainer", "4s 50c"))
                self.assertNotIn("Lost Boots", rows)
                self.assertIn("1 left out", tab.recipe_heading.cget("text"))
                self.assertFalse(tab.recipe_tab.frame.winfo_manager())
                silk = next(i for i, (lesson, *_) in tab.learn.rows.items() if lesson.name == "Bolt of Silk Cloth")
                tab.learn.open(silk)
                self.assertIn("Learn Bolt of Silk Cloth", panel.drawer_text.get("1.0", "end"))
                robe = next(i for i, (lesson, *_) in tab.learn.rows.items() if lesson.name == "Auction Robe")
                tab.learn.open(robe)
                self.assertIn("Usual price", panel.drawer_text.get("1.0", "end"))
                tab.learn.buttons["Known"].invoke()
                self.assertTrue(tab.recipe_tab.frame.winfo_manager())


if __name__ == "__main__":
    unittest.main()
