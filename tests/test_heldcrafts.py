"""Invented recipe books and stock for the guide's opening crafts."""
from functools import partial
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.professions import heldplan, profplan, skillup
from forever_app.program import ownfiles
from forever_ui.preferred_crafts import PreferredCrafts
from tests.window_fixture import opened


NAMES = {1: "Firefin Snapper", 2: "Empty Vial", 3: "Kingsblood", 4: "Stranglekelp", 5: "Leaded Vial",
         6: "Fire Oil", 7: "Elixir of Fire Power", 8: "Mana Potion", 9: "Test Dust", 10: "Test Flask",
         11: "Greater Magic Essence", 12: "Lesser Magic Essence", 13: "Greater Magic Wand",
         14: "Test Cogs", 15: "Test Gear"}


def stock(item, count, place="bags", who="Ada"):
    return dict(id=item, item=NAMES[item], character=who, where=place, count=count, bound=False)


def facts(item, levels, reagents, made=1):
    return dict(item=item, levels=levels, skill=levels[0], profession="Alchemy", reagents=reagents, made=made)


def example(app, fish, oil=42):
    app.item_names.update(NAMES)
    app.catalog = {101: facts(6, (130, 150, 160, 170), [(1, 2), (2, 1)], 2),
                   102: facts(7, (150, 175, 185, 195), [(6, 2), (3, 1), (5, 1)]),
                   103: facts(8, (160, 180, 190, 200), [(3, 1), (4, 1), (5, 1)])}
    app.recipes["Ada"] = {"Alchemy": {"recipes": [
        dict(spell=s, item=r["item"], name=NAMES[r["item"]]) for s, r in app.catalog.items()]}}
    app.items = [stock(1, fish), stock(6, oil), stock(2, 4), stock(3, 110), stock(4, 80)]


class Plans(unittest.TestCase):
    def setUp(self):
        self.market = {}
        panel = SimpleNamespace(item_name=NAMES.get, item_sources=lambda _: {})
        auctions = SimpleNamespace(usual=lambda _: None, table=lambda _: self.market)
        self.app = SimpleNamespace(item_names={}, recipes={}, panel=panel, vendor_ids=set(), vendor_prices={}, auctions=auctions)
        self.tab = SimpleNamespace(app=self.app, plan_holdings_ids={name.lower(): i for i, name in NAMES.items()})
        self.tab.preferred = PreferredCrafts(self.tab, str)
        self.work = partial(heldplan.work_out, self.tab, skillup.load())
        example(self.app, 5)

    def plan(self, reserves=None, target=195, route=None):
        return self.work(route or profplan.Route("alchemy", to=target), "Ada", profplan.Holdings(self.app.items), 151, reserves)

    def add(self, item, inputs, green=161, spell=104):
        self.app.catalog[spell] = facts(item, (100, 160, green, 180), inputs)
        self.app.recipes["Ada"]["Alchemy"]["recipes"].append(dict(spell=spell, name=NAMES[item], item=item))

    def test_all_snapper_counts_and_remaining_steps(self):
        for fish, crafts, end in [(0, 0, 151), (1, 0, 151), (2, 0, 151), (3, 0, 151),
                                  (5, 2, 152), (7, 3, 153), (40, 12, 160)]:
            with self.subTest(fish=fish):
                example(self.app, fish)
                result = self.plan()
                expected = [("Elixir of Fire Power", end, 166, 166-end), ("Mana Potion", 166, 195, 35)]
                if crafts:
                    expected.insert(0, ("Fire Oil", 151, end, crafts))
                self.assertEqual([(s["entry"]["craft"], max(151, s["entry"]["from"]), s["entry"]["to"], s["count"])
                                  for s in result["steps"]], expected)
                self.assertTrue(result["steps"][0]["current"])
                self.assertEqual(result["rest"].drawn["firefin snapper"], crafts * 2)
                self.assertEqual(result["vendor"]["empty vial"], max(0, crafts - 4))

    def test_output_credits_later_elixirs(self):
        example(self.app, 5, oil=10)
        result = self.plan()
        self.assertEqual(result["steps"][0]["count"], 2)
        self.assertEqual(result["rest"].short, {"firefin snapper": 13})

    def test_later_step_and_mail_need_protection_even_after_a_blocker(self):
        example(self.app, 0, oil=0)
        self.add(9, [(4, 1)])
        for spare in [0, 3]:
            self.app.items[-1] = stock(4, 35 + spare)
            result = self.plan()
            self.assertEqual([s["count"] for s in result["steps"] if s["entry"].get("held")], [3] if spare else [])
        self.app.items[-1] = stock(4, 33)
        self.app.items.append(stock(4, 10, who="Bea"))
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))

    def test_own_bank_mail_reservations_and_other_characters(self):
        self.app.items[0] = stock(1, 9, who="Bea")
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))
        self.app.items[0:1] = [stock(1, 2, "bank"), stock(1, 3, "mail")]
        self.assertEqual(self.plan()["steps"][0]["state"], "mail")
        self.assertFalse(self.plan({"Bea": {"firefin snapper": 2}})["steps"][0]["entry"].get("held"))

    def test_preview_replans_both_sides_of_a_reservation(self):
        example(self.app, 5, oil=0)
        holdings = profplan.Holdings(self.app.items)
        reserves = {"Bea": {"firefin snapper": 5}}
        result = self.plan(reserves)
        self.assertEqual((result["account"]["skill"], result["free_reach"]), (151, 154))
        effects = profplan.reserve_effect(lambda *_: profplan.Route("alchemy", to=195), holdings, reserves,
                                          {"Ada": {"Alchemy": (151, 225)}}, work_out=self.work)
        self.assertEqual(effects, [("Ada", "Alchemy", 151, 154)])

    def test_four_silver_and_unknown_prices(self):
        self.market.update({i: {"m": 100} for i in (3, 4, 6)})
        self.market[1] = {"m": 400}
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))
        del self.market[4]  # an unrelated missing price cancels
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))
        del self.market[1]
        self.assertTrue(self.plan()["steps"][0]["entry"]["held"])

    def test_missing_snapper_price_cannot_offset_dearer_vials(self):
        self.market.update({i: {"m": 100} for i in (3, 4, 6)})
        self.app.vendor_prices[2] = 50000
        self.assertEqual(self.plan()["steps"][0]["entry"]["craft"], "Elixir of Fire Power")
        self.app.vendor_prices[2] = 4
        self.assertEqual(self.plan()["steps"][0]["entry"]["craft"], "Fire Oil")
        # A real saving on an unpriced input could still offset the dearer vials.
        del self.market[6]
        self.app.vendor_prices[2] = 50000
        self.assertEqual(self.plan()["steps"][0]["entry"]["craft"], "Fire Oil")

    def test_tools_split_both_held_and_chosen_crafts(self):
        # Exactly enough for both batches. The rod has its own Lesser Magic Essences.
        cases = [
            ("enchanting", 104, 150, 13, (70, 110, 130, 150), [stock(11, 32), stock(12, 4)],
             [("Greater Magic Wand", 104, 109, 5), ("Runed Silver Rod", 109, 110, 1),
              ("Greater Magic Wand", 110, 130, 27), ("Enchant Boots - Minor Stamina", 130, 150, 20)]),
            ("engineering", 53, 59, 15, (40, 60, 65, 70), [stock(14, 5)],
             [("Test Gear", 53, 55, 2), ("Arclight Spanner", 55, 56, 1), ("Test Gear", 56, 59, 3)]),
        ]
        for key, start, target, item, levels, items, expected in cases:
            for chosen in (False, True):
                with self.subTest(key=key, chosen=chosen):
                    route = profplan.Route(key, to=target, extras=False)
                    recipe = dict(spell=111, name=NAMES[item], item=item)
                    self.app.recipes["Ada"] = {route.name: {"recipes": [recipe]}}
                    self.app.catalog = {111: dict(facts(item, levels, [(items[0]["id"], 1)]), profession=route.name)}
                    if chosen:
                        pick, _ = self.tab.preferred.pick(route, 111, "yellow", {111})
                        route.prefer([pick], start)
                    result = self.work(route, "Ada", profplan.Holdings(items), start, {})
                    rows = [(r["entry"]["craft"], r["entry"]["from"], r["entry"]["to"], r["count"])
                            for r in result["steps"]]
                    self.assertEqual(rows, expected)

    def test_green_first_stop_at_target_and_buy_new_vendor_input(self):
        self.add(9, [(3, 1), (10, 1)], green=153)
        self.app.panel.item_sources = lambda item: {"vendors": [1]} if item == 10 else {}
        result = self.plan(target=154)
        self.assertEqual([s["entry"]["craft"] for s in result["steps"]], ["Test Dust", "Fire Oil"])
        self.assertEqual(result["vendor"]["test flask"], 2)
        self.assertEqual(result["account"]["skill"], 154)

    def test_chosen_range_transmute_and_green(self):
        route = profplan.Route("alchemy", to=195)
        pick = route.pick("Test Dust", {"Kingsblood": 1}, "Test Dust", 1, levels=(152, 155, 162, 170), learn=152, until="yellow")
        route.prefer([pick], 151)
        example(self.app, 40)
        first, second = self.plan(route=route)["steps"][:2]
        self.assertEqual((first["count"], second["entry"]["pick"]), (2, pick))
        self.app.recipes["Ada"]["Alchemy"]["recipes"][0]["name"] = "Transmute: Fire Oil"
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))
        self.app.catalog[101]["levels"] = (100, 120, 151, 180)
        self.app.recipes["Ada"]["Alchemy"]["recipes"][0]["name"] = "Fire Oil"
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))

    def test_no_preparation_or_buying_limited_stock(self):
        example(self.app, 100, oil=42)
        self.app.recipes["Ada"]["Alchemy"]["recipes"] = []
        self.add(9, [(6, 44)])
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))
        self.app.vendor_ids.add(4)
        self.app.catalog[104]["reagents"] = [(4, 90), (3, 1)]
        self.assertFalse(self.plan()["steps"][0]["entry"].get("held"))

    def test_no_useful_stock_across_every_guide(self):
        for key in profplan.R.ROUTES:
            route = profplan.Route(key)
            self.app.catalog[101]["profession"] = route.name
            self.app.recipes["Ada"][route.name] = self.app.recipes["Ada"]["Alchemy"]
            self.app.items = []
            result = self.plan(route=route)
            self.assertEqual(result["route"].plan, profplan.Route(key).plan)
            self.assertEqual(result["rest"].short, profplan.demand(profplan.Route(key), {}, 151).short)


class Window(unittest.TestCase):
    def test_rank_known_alias_and_later_lesson(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ownfiles, "HERE", folder), \
                patch.object(ownfiles, "save_settings"), patch.object(ownfiles, "load_settings", return_value=dict(
                    setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False)):
            Path(folder, "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada", BaseInfo=3092, zone="Stormwind City"}}')
            Path(folder, "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Ada={level=40,pos={map=1453,x=.62,y=.72},professions={Alchemy={rank=150,max=150}}}}}')
            with opened(self, folder) as ui:
                tab = ui.professions
                example(tab.app, 7)
                recipes = tab.app.recipes["Ada"]["Alchemy"]["recipes"]
                recipes[0]["name"] = "Distil Fire Oil"
                recipes.pop()     # Mana Potion will need a lesson
                tab.plan_data["data"]["plans"]["Ada"] = {"Alchemy": {"target": 195}}
                tab.open_plan("Ada", "Alchemy")
                text = ui.details.drawer_text.get("1.0", "end")
                self.assertLess(text.index("Train Expert"), text.index("CURRENT  150–152"))
                self.assertIn("Fire Oil × 3", text)
                self.assertEqual(text.count("Uses what you already have"), 1)
                self.assertNotIn("Learn Fire Oil", text)
                self.assertIn("152–166  Elixir of Fire Power", text)
                self.assertIn("Learn Mana Potion", text)
                self.assertIn("Ainethil", text.split("Learn Mana Potion")[1])

                # Chosen oil covers 10 points. The usual route already has three oil crafts for two points.
                tab.plan_data["data"]["preferred"]["Ada"] = {"Alchemy": {"crafts": {"101": "yellow"}}}
                tab.open_plan("Ada", "Alchemy", again=True)
                changed = ui.details.drawer_text.get("1.0", "end")
                self.assertIn("3 more crafts than the usual route", changed)
                self.assertNotIn("Uses what you already have", changed)
