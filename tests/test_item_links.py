"""Links from items, recipes and characters to the tabs that have the rest."""
import datetime as dt
from types import SimpleNamespace
import unittest

from forever_app.panel import itemsources
from tests import test_tab_links as base

CLOTH, SHIRT = 2589, 2576


class SourceTests(unittest.TestCase):
    def setUp(self):
        npcs = {1: {1: "Ann", 13: "H"}, 2: {1: "Bo", 13: "A"}, 3: {1: "Rat"}, 4: {1: "Rat"}, 5: {1: "Cat"}}
        self.found = {}
        self.db = SimpleNamespace(
            item_sources=lambda _: self.found, npc=lambda n: npcs[n], object_name=lambda _: "Old Chest",
            npc_places=lambda n: [(9, 10.0, 20.0)] if n == 2 else [], quest=lambda _: {"name": "A Quest", "level": 7},
            starters=lambda _: [[2]])

    def lines(self, **found):
        self.found = found
        kind, lines = itemsources.Sources(self.db, {9: "Duskwood"}, "A").find(1)
        self.names = [target for line in lines for _words, target in line if target]
        return kind, [itemsources.text(line) for line in lines]

    def test_your_side_first_and_every_name_can_be_a_link(self):
        self.assertEqual(self.lines(vendors=[1, 2]), ("vendor", [
            "Sold by Bo (Alliance), Duskwood 10.0, 20.0", "Sold by Ann (Horde)"]))
        self.assertEqual(self.names, [("npc", 2, "Bo"), ("npc", 1, "Ann")])

    def test_quests_drops_and_objects(self):
        kind, lines = self.lines(quests=[8], drops=[3, 4, 5], objects=[6])
        self.assertEqual((kind, lines), ("quest", [
            "Reward from the quest A Quest (level 7), from Bo (Alliance), Duskwood 10.0, 20.0",
            "Drops from Rat, Cat", "Found in Old Chest"]))
        self.assertEqual(self.names[0], ("quest", 8, "A Quest"))
        self.assertEqual(self.lines(), (None, []))


class ItemLinkWindow(base.LinkWindow):
    def stocked(self, check):
        def run(ui, tab):
            app = ui.app
            def slot(item, name, count):
                return dict(id=item, name=name, count=count, quality=1, bound=False)

            def bag(slots):
                return dict(name="Bag", slots=16, free=16 - slots, bound=False, quality=1, item_id=None, kind="bag")
            app.bags["Ada"] = dict(bags=[bag(1)], bag_slots=[[slot(SHIRT, "Shirt", 1)] + [None] * 15], bank=[bag(1)],
                                   bank_slots=[[None] * 15 + [slot(CLOTH, "Linen Cloth", 9)]], mail_slots=[])
            app.items[:] = [dict(id=i, item=name, character="Ada", where=where, count=n, bound=0, unknown=0,
                                 unit=100, value=100 * n, source="Baganator")
                            for i, name, where, n in ((CLOTH, "Linen Cloth", "bank", 9), (SHIRT, "Shirt", "bags", 1))]
            days = [(dt.date(2026, 12, d), 100, 100, 5) for d in (1, 2, 3)]
            app.loaded["markets"] = {"": {
                item: dict(m=price, days=[(d, price, price, n) for d, _, _, n in days], today=days[-1][0])
                for item, price in ((CLOTH, 100), (SHIRT, 900))}}
            app.item_names.update({CLOTH: "Linen Cloth", SHIRT: "Shirt"})
            recipe = dict(name="Sew Shirt", item=SHIRT, made=1, reagents=[(CLOTH, 2, 9)], colour=1, grey=70, can_make=4,
                          category="Shirts", category_order=0, spell=3915)
            app.recipes["Ada"] = {"Tailoring": dict(recipes=[recipe], skill=40, max=75, read_at=40)}
            app.prof_rows["Ada"] = {"Tailoring": (40, 75)}
            app.prof_names[:] = ["Tailoring"]
            ui.professions.refresh_columns([])
            app.snapshot.view_changed()
            app.fills.again()
            app.root.update()
            check(ui, app)
        self.linked(run)

    def test_item_panel_leads_to_the_bank_market_and_recipe_and_back(self):
        def check(ui, app):
            app.panel.open_item(CLOTH)
            self.follow(ui, "9 in bank")
            self.assertEqual(self.tab(ui), ui.bags.bag_label)
            state = ui.bags.bag_state
            self.assertEqual((state["who"], state["found"]), ("Ada", CLOTH))
            self.assertIsNotNone(state["found_y"])
            self.back(ui)
            self.assertEqual(self.tab(ui), "Equipment")
            self.assertIn("Linen Cloth", ui.details.drawer_text.get("1.0", "2.0"))
            self.follow(ui, "Show in Market")
            self.assertEqual((self.tab(ui), ui.market.chart_state["item"]), ("Market", CLOTH))
            self.back(ui)
            app.panel.open_item(SHIRT)
            self.follow(ui, "Ada (Tailoring)")
            self.assertIn("Sew Shirt", ui.details.drawer_text.get("1.0", "2.0"))
            self.assertIn("profit", ui.details.drawer_text.get("1.0", "end"))
            self.follow(ui, "Ada's Tailoring recipes")
            self.assertEqual(self.tab(ui), "Professions")
            chosen = ui.professions.recipe_tab.tree.selection()
            self.assertEqual(ui.professions.recipe_rows[chosen[0]][0]["item"], SHIRT)
            self.back(ui)
            self.assertEqual(self.tab(ui), "Equipment")
            self.assertIn("Sew Shirt", ui.details.drawer_text.get("1.0", "2.0"))
        self.stocked(check)

    def test_market_to_the_maker_keeps_the_view_and_search(self):
        def check(ui, app):
            market = ui.market
            ui.notebook.select(market.market_frame)
            app.root.update()
            iid, (item, craft) = next((i, r) for i, r in market.market_rows.items() if r[0] == SHIRT)
            self.assertIn("Ada's Tailoring recipes", [row[0] for row in market.market_menu(iid)])
            market.show_chart(item, craft)
            where = market.chart_who.search("Ada", "1.0")
            self.assertTrue(set(market.chart_who.tag_names(where)) & set(market.chart_links.actions))
            market.open_market_item(item, craft)
            self.follow(ui, "Ada")
            self.assertEqual(self.tab(ui), "Professions")
            self.back(ui)
            market.market_query.set("nothing like it")
            market.fill_market()
            app.item_links.market(SHIRT)
            self.assertEqual((market.market_query.get(), market.chart_state["item"]), ("nothing like it", SHIRT))
        self.stocked(check)

    def test_every_character_tab_and_back(self):
        def check(ui, app):
            for label, show in app.item_links.tabs("Ada"):
                ui.notebook.select(ui.characters.chars_tab.frame)
                app.characters_tab.open_character("Ada")
                show()
                wanted = "Reputation & skills" if label == "Reputation" else label
                self.assertEqual(self.tab(ui), wanted)
                self.back(ui)
                self.assertEqual(self.tab(ui), "Characters")
                self.assertTrue(app.panel.nav["open"])
            labels = [row[0] for row in ui.characters.char_menu(ui.characters.chars_tab.tree.get_children()[0])]
            self.assertIn("Professions", labels)
        self.stocked(check)

    def test_search_opens_the_known_recipe(self):
        def check(ui, app):
            app.catalog[3915] = dict(recipe_name="Sew Shirt", item=SHIRT, profession="Tailoring", skill=1, source="trainer")
            ui.search.open_search("sew shirt")
            self.follow(ui, "Sew Shirt")
            self.assertEqual(app.panel.nav["stack"][-1][0], ("recipe", "Ada", "Tailoring", "Sew Shirt"))
        self.stocked(check)

    def test_items_menu(self):
        def check(ui, app):
            rows = ui.items
            iid = next(i for i, item in rows.item_rows.items() if item == CLOTH)
            menu = dict(rows.items_menu(iid))
            menu["Show in " + app.bags_tab.bag_label]()
            self.assertEqual(ui.bags.bag_state["place"], "bank")
            self.assertIn("Show in Market", menu)
        self.stocked(check)


for name in [n for n in dir(base.LinkWindow) if n.startswith("test_")]:
    setattr(ItemLinkWindow, name, None)


if __name__ == "__main__":
    unittest.main()
