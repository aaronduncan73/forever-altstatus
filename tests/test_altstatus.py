"""Tests for the parts of Forever Alt Status that don't need a window.

    python -m unittest discover tests        (from the folder with the scripts)

tests/sample-sv holds small made-up saved files in the addons' own formats,
with invented characters (Ada and Bram), so nothing here depends on anyone's
real game data.
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
SAMPLE = os.path.join(HERE, "sample-sv")

from forever_app.saved import addonsource
from forever_altstatus.professions import recipes as recipe_rules
from forever_app.saved import altdata          # noqa: E402
from forever_app.saved import belongings       # noqa: E402
from forever_app.saved import charread        # noqa: E402
from forever_app.start import gamefolder      # noqa: E402
from forever_app.online import armory           # noqa: E402
from forever_app.equipment import gearplan         # noqa: E402
from forever_app.dungeons import journal          # noqa: E402
from forever_app.saved import luasv            # noqa: E402
from forever_app.window import theme            # noqa: E402
from forever_altstatus import facts
from forever_altstatus.professions import training
from forever_altstatus.saved import characters, companion as companion_data
from forever_altstatus.saved.reader import FolderReader
from forever_altstatus.quests import experience


class LuaReading(unittest.TestCase):
    def test_tables_lists_and_values(self):
        data = luasv.load('X = { ["a"] = 1, ["b"] = "two", [3] = true, '
                          '["list"] = { 10, 20, }, ["neg"] = -1.5, }')["X"]
        self.assertEqual(data["a"], 1)
        self.assertEqual(data["b"], "two")
        self.assertIs(data[3], True)
        self.assertEqual(altdata._as_list(data["list"]), [10, 20])
        self.assertEqual(data["neg"], -1.5)

    def test_escaped_strings(self):
        data = luasv.load(r'Y = { ["s"] = "say \"hi\"\nbye", }')["Y"]
        self.assertEqual(data["s"], 'say "hi"\nbye')


class SmallHelpers(unittest.TestCase):
    def test_short_names(self):
        self.assertEqual(altdata.short("Ada-Default"), "Ada")
        self.assertEqual(altdata.short("Bram - Default"), "Bram")

    def test_money(self):
        self.assertEqual(theme.money(12282), "1g 22s 82c")
        self.assertEqual(theme.money(4878), "48s 78c")
        self.assertEqual(theme.money(5), "5c")
        self.assertEqual(altdata.money(0), "-")

    def test_standing(self):
        self.assertEqual(facts.standing(0), ("Neutral", 0, 3000))
        self.assertEqual(facts.standing(3100)[0], "Friendly")
        self.assertEqual(facts.standing(42999)[0], "Exalted")
        self.assertEqual(facts.standing(-2000)[0], "Unfriendly")
        self.assertEqual(facts.standing(-3500)[0], "Hostile")

    def test_next_rank(self):
        self.assertEqual(training.next_rank("Mining", 57, 75, 11)[0], "ready")
        self.assertEqual(training.next_rank("Mining", 57, 75, 7)[0], "ready")       # gathering is taught at any level
        self.assertEqual(training.next_rank("Alchemy", 57, 75, 9)[0], "level")
        self.assertEqual(training.next_rank("Herbalism", 130, 150, 9)[1], "Herbalism 130/150: Expert needs level 10")
        self.assertEqual(training.next_rank("First Aid", 130, 150, 9)[0], "ready")  # the book asks for no level
        for profession in ("Cooking", "First Aid", "Fishing"):                      # their Artisan quests ask for 225
            self.assertIsNone(training.next_rank(profession, 205, 225, 40))
            self.assertEqual(training.next_rank(profession, 225, 225, 40)[0], "ready")
        self.assertEqual(training.next_rank("Mining", 42, 75, 11)[0], "soon")
        self.assertIsNone(training.next_rank("Mining", 20, 75, 11))
        self.assertIn("buy the book", training.next_rank("Cooking", 130, 150, 28)[1])
        self.assertIn("visit a trainer", training.next_rank("Cooking", 60, 75, 12)[1])
        self.assertIsNone(training.next_rank("Mining", 300, 300, 60))


class SavedFiles(unittest.TestCase):
    def test_mail_days_left(self):
        mail = altdata.collect_mail(SAMPLE)
        self.assertEqual(set(mail), {"Ada", "Bram"})
        ada = mail["Ada"]
        # The bare letter that carried the cloth is folded into its attachment.
        self.assertEqual(len(ada), 2)
        self.assertEqual(ada[0]["money"], 1500)        # soonest to run out first
        self.assertEqual(ada[1]["item_id"], 2589)
        self.assertEqual(ada[1]["name"], "Linen Cloth")
        self.assertGreater(ada[1]["left"], ada[0]["left"])

    def test_quest_logs_from_both_sources(self):
        logs = altdata.collect_quest_logs(SAMPLE)
        self.assertEqual(logs["Ada"], {783, 7})          # DataStore's packed log
        self.assertEqual(logs["Bram"], {33})             # Questie: 7 was handed in

    def test_bags(self):
        bags = altdata.collect_bags(SAMPLE)["Ada"]
        backpack, pouch = bags["bags"][0], bags["bags"][1]
        self.assertEqual((backpack["slots"], backpack["free"]), (4, 2))
        self.assertEqual((pouch["name"], pouch["slots"], pouch["free"]),
                         ("Small Brown Pouch", 2, 1))
        self.assertEqual([b["kind"] for b in bags["bags"][2:]], ["empty"] * 3)
        self.assertIsNone(bags["bank"])                   # never opened
        hearth = bags["bag_slots"][0][2]
        self.assertTrue(hearth["bound"])

    def test_items_add_up_stacks(self):
        rows = {(r["item"], r["where"]): r["count"] for r in altdata.collect_items(SAMPLE)}
        self.assertEqual(rows[("Linen Cloth", "bags")], 8)
        self.assertEqual(rows[("Linen Cloth", "mail")], 20)
        self.assertEqual(rows[("Hearthstone", "bags")], 1)

    def test_missing_files_are_empty(self):
        empty = tempfile.mkdtemp()
        try:
            self.assertEqual(altdata.collect_mail(empty), {})
            self.assertEqual(altdata.collect_quest_logs(empty), {})
            self.assertEqual(altdata.collect_bags(empty), {})
            self.assertEqual(altdata.collect_items(empty), [])
        finally:
            shutil.rmtree(empty)


class Armory(unittest.TestCase):
    def test_page_address(self):
        self.assertEqual(armory.slug("  Ada  Lovelace "), "ada-lovelace")
        self.assertTrue(armory.page_url("Ada Lovelace", "eu").endswith(
            "/forever/eu/armory/character/ada-lovelace"))

    def test_picture_from_page(self):
        page = ('{"render":{"foreground":{"url":"https://render.worldofwarcraft.com/'
                'forever-us/character/x/1-main-raw.png"}}}')
        self.assertTrue(armory.picture_url(page).endswith("1-main-raw.png"))
        escaped = page.replace('"', '\\"')
        self.assertTrue(armory.picture_url(escaped).endswith("1-main-raw.png"))
        avatar = '"https://render.worldofwarcraft.com/forever-us/character/x/2-avatar.jpg"'
        self.assertTrue(armory.picture_url(avatar).endswith("2-main-raw.png"))
        self.assertIsNone(armory.picture_url("<html>no picture</html>"))


class StatWeights(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def tearDown(self):
        gearplan.load_custom_weights(self.folder)        # back to the defaults
        shutil.rmtree(self.folder)

    def test_changes_are_saved_and_undone(self):
        default = gearplan.DEFAULT_WEIGHTS["Warrior"]["Tank"]["sta"]
        custom = gearplan.save_custom_weights(
            self.folder, {"Warrior": {"Tank": {"sta": default + 1, "def": 0}}})
        self.assertEqual(custom, {"Warrior": {"Tank": {"sta": default + 1, "def": 0}}})
        weights = gearplan.ROLE_WEIGHTS["Warrior"]["Tank"]
        self.assertEqual(weights["sta"], default + 1)
        self.assertNotIn("def", weights)                 # 0 drops the stat
        gearplan.save_custom_weights(self.folder, {})
        self.assertEqual(gearplan.ROLE_WEIGHTS["Warrior"]["Tank"]["sta"], default)
        self.assertFalse(os.path.exists(os.path.join(self.folder, gearplan.WEIGHTS_FILE)))

    def test_unchanged_values_are_not_saved(self):
        same = dict(gearplan.DEFAULT_WEIGHTS["Rogue"]["Damage"])
        self.assertEqual(gearplan.save_custom_weights(
            self.folder, {"Rogue": {"Damage": same}}), {})


class AltoholicData(unittest.TestCase):
    """Reading Altoholic's packed numbers (made-up values)."""

    def test_recipe_colour(self):
        levels = (1, 45, 65, 85)
        self.assertEqual([recipe_rules.colour_at(levels, n) for n in (10, 50, 70, 90)],
                         [0, 1, 2, 3])

    def test_choose_any_folder(self):
        root = tempfile.mkdtemp()
        try:
            sv = os.path.join(root, "_forever_", "WTF", "Account", "ME", "SavedVariables")
            os.makedirs(sv)
            with open(os.path.join(sv, "DataStore_Characters.lua"), "w") as saved:
                saved.write("DataStore_Characters_Info = {}")
            for start in (root, os.path.join(root, "_forever_"), os.path.dirname(sv), sv):
                self.assertEqual(gamefolder.resolve_sv(start), [os.path.normpath(sv)])
            self.assertEqual(gamefolder.resolve_sv(tempfile.gettempdir() + "/nothing-here"), [])
        finally:
            shutil.rmtree(root)


class CompanionAddon(unittest.TestCase):
    """The Forever Alt Status addon's own saved file (sample-sv holds one the
    addon wrote in a test run with made-up game answers)."""

    def test_skills_and_professions(self):
        fas = altdata.load_companion(SAMPLE)
        skills = altdata.collect_skills({}, fas)["Ada"]
        self.assertEqual(skills[95], (60, 70))
        self.assertEqual(skills[136], (55, 70))
        names, rows, _ = altdata.collect_professions(SAMPLE, {}, fas)
        self.assertEqual(rows["Ada"]["Tailoring"], (75, 150))
        self.assertEqual(names, ["Tailoring", "Cooking"])        # secondary last

    def test_unlearned_all_professions(self):
        """Addon 1.3.0: an empty list stamped professionsAt wins over older
        sources that still remember the old professions."""
        fas = {"chars": {"Ada Stone": {"professions": {}, "professionsAt": 1}}}
        rows = altdata.collect_professions(SAMPLE, {}, fas)[1]
        self.assertEqual(rows["Ada"], {})
        af = {"chars": {"Ada Stone": {"profs": {"Cooking": 40}, "profMax": {"Cooking": 75},
                                      "recipes": {"Cooking": {"old meal": 1}}}}}
        fas = {"chars": {"Ada Stone": {"professions": {}, "professionsAt": 1}}}
        self.assertEqual(altdata.collect_professions(SAMPLE, af, fas)[1]["Ada"], {})
        recipes = altdata.collect_recipes(SAMPLE, af, fas)[0]
        self.assertFalse(recipes.get("Ada"))                        # no Old Meal either
        fas = {"chars": {"Ada Stone": {"professions": {}}}}         # older addon
        rows = altdata.collect_professions(SAMPLE, {}, fas)[1]
        self.assertNotEqual(rows.get("Ada"), {})

    def test_recipes_with_reagents(self):
        recipes, names = altdata.collect_recipes(SAMPLE)
        tailoring = {r["name"]: r for r in recipes["Ada"]["Tailoring"]["recipes"]}
        self.assertEqual(set(tailoring), {"Brown Linen Vest", "Linen Cloak"})
        vest = tailoring["Brown Linen Vest"]
        self.assertEqual([(i, q) for i, q, _ in vest["reagents"]], [(2996, 2), (2320, 1)])
        self.assertEqual((vest["category"], vest["colour"], vest["item"]), ("Chest", 2, 2568))
        self.assertEqual(names[2568], "Brown Linen Vest")

    def test_vendor_prices(self):
        vendor, prices = altdata.collect_vendor(SAMPLE)
        self.assertIn(2320, vendor)
        self.assertEqual(prices[2678], 2.0)                       # 10c for 5


class Market(unittest.TestCase):
    """Usual prices, price changes and crafting profit (made-up prices)."""

    def days(self, *prices):
        import datetime as dt
        start = dt.date(2026, 12, 1)
        return [(start + dt.timedelta(days=n), p, p, 10) for n, p in enumerate(prices)]

    def test_usual_price_ignores_one_odd_scan(self):
        record = {"m": 900, "days": self.days(100, 110, 90, 105, 900)}
        self.assertEqual(altdata.usual_price(record), 105)
        self.assertEqual(altdata.usual_price({"m": 50, "days": []}), 50)

    def test_price_change(self):
        self.assertAlmostEqual(altdata.price_change(self.days(100, 100, 120)), 0.2)
        self.assertIsNone(altdata.price_change(self.days(100)))

    def test_crafting_profit(self):
        market = {2568: {"m": 300, "days": self.days(300)},      # the vest
                  2996: {"m": 50, "days": self.days(50)}}        # bolt of linen
        recipes = {"Ada": {"Tailoring": {"recipes": [
            {"name": "Brown Linen Vest", "item": 2568, "made": 1, "colour": 2,
             "reagents": [(2996, 2, 0), (2320, 1, 0)]}]}}}
        rows = altdata.crafting_profit(recipes, market, {2320}, {2320: 10})
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["cost"], 2 * 50 + 10)               # thread from a vendor
        self.assertAlmostEqual(row["sells"], 300 * 0.95)
        self.assertAlmostEqual(row["profit"], 285 - 110)
        self.assertEqual(row["makers"], [("Ada", 2)])
        no_price = altdata.crafting_profit(recipes, market, set(), {})
        self.assertIsNone(no_price[0]["profit"])                  # thread unpriced

    def test_recipes_they_could_learn(self):
        market = {2568: {"m": 300, "days": self.days(300)},
                  2572: {"m": 900, "days": self.days(900)},      # a robe nobody knows
                  2996: {"m": 50, "days": self.days(50)}}
        recipes = {"Ada": {"Tailoring": {"recipes": [
            {"name": "Brown Linen Vest", "item": 2568, "made": 1, "colour": 1,
             "reagents": [(2996, 2, 0)]}]}},
                   "Bram": {"Tailoring": {"recipes": []}}}
        catalog = {
            2385: {"item": 2568, "profession": "Tailoring", "skill": 10,
                   "levels": (10, 45, 57, 70), "made": 1, "reagents": [(2996, 2)],
                   "recipe_item": None, "recipe_name": "", "source": "trainer"},
            2389: {"item": 2572, "profession": "Tailoring", "skill": 40,
                   "levels": (40, 65, 77, 90), "made": 1, "reagents": [(2996, 3)],
                   "recipe_item": 2598, "recipe_name": "Pattern: Red Linen Robe",
                   "source": "drops"}}
        professions = {"Ada": {"Tailoring": (50, 75)}, "Bram": {"Tailoring": (30, 75)},
                       "Cara": {"Tailoring": (99, 150)}}     # recipes never read
        rows = {r["item"]: r for r in altdata.crafting_profit(
            recipes, market, set(), {}, catalog, professions)}
        self.assertEqual(rows[2568]["makers"], [("Ada", 1)])
        self.assertEqual(rows[2568]["learners"], [("Bram", 0)])  # orange at 30
        robe = rows[2572]
        self.assertEqual((robe["makers"], robe["learners"]), ([], [("Ada", 0)]))
        self.assertEqual((robe["recipe"], robe["source"], robe["recipe_item"]),
                         ("Red Linen Robe", "drops", 2598))

    def test_skillup_forever_learn_levels(self):
        game = tempfile.mkdtemp()
        sv = os.path.join(game, "WTF", "Account", "DEMO", "SavedVariables")
        data = os.path.join(game, "Interface", "AddOns", "SkillUpForever", "Data")
        os.makedirs(sv)
        os.makedirs(data)
        files = {
            "Recipes.lua": "ns.RecipeData = {\n"
            "\t[2153] = { skillLine = 165, reagents = { { itemID = 2318, quantity = 4 }, "
            "{ itemID = 2320, quantity = 1 } }, output = { itemID = 2303, quantity = 1 } },\n"
            "\t[1000001] = { skillLine = 185, reagents = { { itemID = 13890, quantity = 1 } }, "
            "output = { itemID = 200001, quantity = 1 } },\n"
            "\t[1000002] = { skillLine = 185, reagents = {}, output = false },\n"
            "}\nns.RecipeScrolls = {\n\t[1000001] = { 200002, 225 },\n}\n",
            "Trainer.lua": "ns.TrainerFees = {\n\t[2153] = { 50, 15 },\n}\n",
            "Thresholds.lua": "ns.Thresholds = {\n\t[2153] = { 1, 45, 60, 75 },\n"
            "\t[1000001] = { 225, 245, 250, 255 },\n}\n"}
        for name, text in files.items():
            with open(os.path.join(data, name), "w") as fh:
                fh.write(text)
        catalog = altdata.recipe_catalog(sv)
        self.assertEqual(sorted(catalog), [2153, 1000001])     # no item, no row
        bracers, fish = catalog[2153], catalog[1000001]
        self.assertEqual((bracers["source"], bracers["fee"], bracers["skill"],
                          bracers["levels"]), ("trainer", 50, 15, (15, 45, 60, 75)))
        self.assertEqual((fish["source"], fish["recipe_item"], fish["profession"],
                          fish["levels"], fish["reagents"]),
                         ("a recipe item", 200002, "Cooking", (225, 245, 250, 255),
                          [(13890, 1)]))
        # Once a trainer has been seen teaching it, it's a trainer recipe.
        with open(os.path.join(sv, "ForeverAltStatus.lua"), "w") as fh:
            fh.write('ForeverAltStatusDB = { ["trainers"] = { ["Cooking"] = { '
                     '["Plated Fish"] = { ["item"] = 200001, ["skill"] = 220, '
                     '["cost"] = 1500 } } } }\n')
        fish = altdata.recipe_catalog(sv)[1000001]
        self.assertEqual((fish["source"], fish["fee"], fish["skill"], fish["recipe_item"]),
                         ("trainer", 1500, 220, None))


class QuestPace(unittest.TestCase):
    def test_journey_from_questie(self):
        bram = altdata.collect_journeys(SAMPLE)["Bram"]
        self.assertEqual([e["Timestamp"] for e in bram], [500, 600, 700, 800])

    def test_time_is_shared_and_breaks_skipped(self):
        def q(t, kind, qid):
            return {"Event": "Quest", "SubType": kind, "Quest": qid, "Timestamp": t}
        zone = {1: "Vale", 2: "Vale", 3: "Hills"}.get
        journey = [q(0, "Accept", 1), q(60, "Accept", 2),
                   q(660, "Complete", 1),          # 600s shared by 1 and 2
                   q(960, "Complete", 2),          # 300s, 2 alone
                   q(9000, "Accept", 3),           # after a long break
                   q(9120, "Complete", 3)]
        pace = experience.quest_pace({"Ada": journey}, zone)
        self.assertEqual(pace["quests"][1], [360.0])     # 60 alone + 300
        self.assertEqual(pace["quests"][2], [600.0])     # 300 + 300
        self.assertEqual(pace["quests"][3], [120.0])
        self.assertEqual(pace["zones"]["Vale"], {"secs": 960.0, "quests": 2})
        self.assertEqual(gearplan.quest_minutes(pace, 2, "Vale"), (10.0, "timed"))
        self.assertEqual(gearplan.quest_minutes(pace, 9, "Vale"), (None, None))

    def test_quests_close_together_are_one_stop(self):
        zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)

        def e(qid, zone, where, xp=1000):
            return {"id": qid, "zone_id": zone, "where": where, "xp": xp}
        from forever_altstatus.quests.groups import hubs as group_stops
        hubs = group_stops([e(1, 11, (40, 50)), e(2, 11, (45, 52)), e(3, 11, (80, 20)),
                         e(4, 12, (41, 50)), e(5, 11, None, xp=10)], zx.HUB_RADIUS)
        groups = sorted(sorted(x["id"] for x in h["quests"]) for h in hubs)
        self.assertEqual(groups, [[1, 2, 5], [3], [4]])
        zx.zones, zx.parent = {11: "Vale"}, {}
        hub = {"zone_id": 11, "x": 40.0, "y": 50.0}
        self.assertAlmostEqual(zx.travel_minutes((11, 40, 60), hub), 10 * zx.TRAVEL_PER_UNIT)
        self.assertEqual(zx.travel_minutes((12, 40, 50), hub), zx.ZONE_CHANGE)

    def test_instance_of_walks_up_to_the_instance(self):
        zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        zx.instances = {717}
        zx.parent = {9001: 717, 9002: 11}
        self.assertEqual(zx.instance_of(717), 717)
        self.assertEqual(zx.instance_of(9001), 717)
        self.assertIsNone(zx.instance_of(9002))
        self.assertIsNone(zx.instance_of(11))
        self.assertIsNone(zx.instance_of(0))


class QuestProgress(unittest.TestCase):
    def test_companion_quest_states(self):
        fas = {"chars": {"Corin Test": {"quests": {378: 1, 2040: 0, "x": 1}},
                         "Other One": {"level": 5}}}
        got = companion_data.quest_progress(fas, label=altdata.short)
        self.assertEqual(got, {"Corin": {378: 1, 2040: 0}})


class BelowVendor(unittest.TestCase):
    def test_sell_price_lines(self):
        cache = {"10": {"lines": ["Bread", "Sell Price: 1 64"]},
                 "11": {"lines": ["Sell Price: 2 3 4Dropped by somebody"]},
                 "12": {"lines": ["No price"]},
                 "13": {"lines": ["Max Stack: 20Sell Price: 4"]}}
        self.assertEqual(altdata.vendor_sell_prices(cache), {10: 164, 11: 20304, 13: 4})

    def test_below_vendor(self):
        market = {10: {"m": 100}, 11: {"m": 500}, 12: {"m": 50}}
        rows = altdata.below_vendor(market, {10: 164, 11: 400})
        self.assertEqual([(r["item"], r["gain"]) for r in rows], [(10, 64)])

    def test_turnover(self):
        from datetime import date
        d = [date(2026, 12, n) for n in (1, 2, 3, 4)]
        stuck = [(x, 500, 500, 3) for x in d]
        busy = [(d[0], 500, 500, 30), (d[1], 450, 450, 20), (d[2], 480, 480, 25),
                (d[3], 440, 440, 12)]
        self.assertEqual(altdata.turnover(stuck), ("no sign", 4))
        self.assertEqual(altdata.turnover(busy), ("yes", 4))
        self.assertEqual(altdata.turnover(busy[:2]), (None, 2))

    def test_companion_played(self):
        self.assertEqual(characters.companion_played(FolderReader(SAMPLE, luasv.load).table, altdata.short), {"Ada": 9000})

    def test_class_weapon_skills(self):
        rogue = training.class_weapon_skills("Rogue")
        self.assertIn(44, rogue)                 # Forever: rogues use one-handed axes
        self.assertNotIn(172, rogue)
        self.assertIn(229, training.class_weapon_skills("Druid"))
        taught = set().union(*training.WEAPON_MASTERS.values())
        self.assertTrue(training.class_weapon_skills("Warrior") <= taught)

    def test_dungeon_helpers(self):
        self.assertEqual(gearplan.in_range((10, 17, 26), 17), "in range")
        self.assertEqual(gearplan.in_range((10, 17, 26), 26), "in range")
        self.assertEqual(gearplan.in_range((10, 17, 26), 16), "can enter")
        self.assertEqual(gearplan.in_range((10, 17, 26), 10), "can enter")
        self.assertIsNone(gearplan.in_range((10, 17, 26), 9))
        self.assertEqual(gearplan.in_range((10, 17, 26), 27), "above")
        self.assertIsNone(gearplan.in_range((17, 17, 26), 16))       # no earlier entry
        self.assertEqual(gearplan.group_role("Restoration"), "Healer")
        self.assertEqual(gearplan.group_role("Feral"), "Tank")
        self.assertEqual(gearplan.group_role("Fire"), "Damage")
        self.assertTrue(gearplan.same_dungeon("blackrockspire", "Lower Blackrock Spire"))
        self.assertTrue(gearplan.same_dungeon("templeofatalhakkar", "Sunken Temple",
                                              "TheTempleOfAtal'Hakkar"))
        self.assertFalse(gearplan.same_dungeon("deadmines", "Shadowfang Keep"))

    def test_cheaper_than_vendor(self):
        market = {1: {"m": 99}, 2: {"m": 300}}
        rows = altdata.cheaper_than_vendor(market, {1: 250, 2: 250, 3: 10})
        self.assertEqual([(r["item"], r["saving"]) for r in rows], [(1, 151)])

    def test_above_vendor(self):
        from datetime import date
        day = date(2026, 12, 1)
        market = {1: {"m": 900, "days": [(day, 1000, 1000, 5)]},     # 10x, profit 850
                  2: {"m": 20, "days": [(day, 20, 20, 5)]},          # 10x, profit 17
                  3: {"m": 150, "days": [(day, 150, 150, 5)]}}       # 1.5x
        rows = altdata.above_vendor(market, {1: 100, 2: 2, 3: 100}, 1.0, 100)
        self.assertEqual([r["item"] for r in rows], [1])
        self.assertAlmostEqual(rows[0]["profit"], 850)
        self.assertAlmostEqual(rows[0]["markup"], 9)


class DungeonJournal(unittest.TestCase):
    """journal.py reads the Dungeon Journal addon's Lua source. These files
    are made up in its format: two dungeons, one map floor."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        game = os.path.join(self.tmp, "_forever_")
        self.sv = os.path.join(game, "WTF", "Account", "ACCOUNT", "SavedVariables")
        os.makedirs(self.sv)
        self.addon = addon = os.path.join(game, "Interface", "AddOns", "ForeverDungeonJournal")
        for sub in ("Data", "Core", "Media"):
            os.makedirs(os.path.join(addon, sub))
        with open(os.path.join(addon, "Data", "Dungeons.lua"), "w") as f:
            f.write("""local ADDON_NAME, FDJ = ...
local SOMEWHERE = FDJ.Constants.SOMEWHERE
FDJ.DB = {
    ["Gloomy Cellar"] = {
        level = "12-18",
        location = "Under the inn",
        description = "Rats.",
        quests = {{
            id = 900001, name = "Rat Trouble", faction = "Alliance", level = 14,
            requires = 10, pickup = "Innkeeper", turnin = SOMEWHERE,
            objective = "Kill rats.", classOnly = "WARRIOR",
            rewardItems = {{800001, "Ratty Cloak", 2}},
            rewardChoice = true,
        }},
        bosses = {
            { name = "Big Rat", npcID = 1, loot = {
                {800002, "Rat Tooth", "Neck", 3},
                {800003, "Cheese", "Quest Item", 1, allTrash = true},
            } },
            { name = "Rat King", loot = {}, rare = true },
        },
    },
}
local DB = FDJ.DB
DB["Leaky Sewer"] = { level = "20-25", location = "", description = "",
    quests = {}, bosses = {} }
FDJ.ORDER = { "Leaky Sewer", "Gloomy Cellar" }
""")
        with open(os.path.join(addon, "Data", "Bosses.lua"), "w") as f:
            f.write('FDJ.BOSS_LEVELS = { ["Gloomy Cellar"] = { ["Big Rat"] = "15" } }\n')
        with open(os.path.join(addon, "Core", "Journal.lua"), "w") as f:
            f.write("""FDJ.DUNGEON_MAPS = {
    ["Gloomy Cellar"] = {
        floors = { { texture = "Interface\\\\AddOns\\\\ForeverDungeonJournal\\\\Media\\\\Cellar",
                     texBottom = 512 / 1024 } },
        entrance = { floor = 1, x = 0.1, y = 0.5, angle = 0 },
        bosses = { { name = "Big Rat", x = 0.9, y = 0.5 } },
    },
}
""")
        open(os.path.join(addon, "Media", "Cellar.tga"), "wb").close()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_reads_dungeons_bosses_quests(self):
        self.assertEqual(journal.find(self.sv), self.addon)
        j = journal.Journal(self.addon)
        self.assertEqual(j.problems, [])
        self.assertEqual(j.order, ["Gloomy Cellar", "Leaky Sewer"])   # by level
        d = j.dungeons["Gloomy Cellar"]
        self.assertEqual(d["levels"], (12, 18))
        boss = d["bosses"][0]
        self.assertEqual((boss["name"], boss["level"]), ("Big Rat", "15"))
        self.assertEqual(boss["loot"][0]["id"], 800002)
        self.assertTrue(boss["loot"][1]["all_trash"])
        self.assertTrue(d["bosses"][1]["rare"])
        q = d["quests"][0]
        self.assertEqual((q["id"], q["faction"], q["classes"]),
                         (900001, "Alliance", ["Warrior"]))
        self.assertEqual(q["turnin"], "")                # a name, not a string
        self.assertEqual(q["reward_items"], [{"id": 800001, "name": "Ratty Cloak"}])
        m = j.maps["Gloomy Cellar"]
        self.assertAlmostEqual(m["floors"][0]["bottom"], 0.5)
        self.assertEqual(m["entrance"], {"floor": 1, "x": 0.1, "y": 0.5})
        self.assertEqual([s[2] for s in j.stops("Gloomy Cellar", 1)],
                         ["Entrance", "Big Rat"])

    def test_route_follows_the_corridor(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("needs Pillow")
        # A dark picture with a light U-shaped corridor: in at the left,
        # down, across and up to the boss on the right.
        img = Image.new("RGB", (400, 400), (40, 30, 20))
        draw = ImageDraw.Draw(img)
        for box in ((10, 90, 60, 110), (10, 90, 30, 180), (10, 160, 390, 180),
                    (370, 90, 390, 180), (340, 90, 390, 110)):
            draw.rectangle(box, fill=(220, 200, 160))
        img.save(os.path.join(self.addon, "Media", "Cellar.tga"))
        j = journal.Journal(self.addon)
        self.assertEqual(j.floor_image("Gloomy Cellar", 1).size, (400, 200))
        (points, found), = j.route("Gloomy Cellar", 1)
        self.assertTrue(found)
        self.assertGreater(max(y for _x, y in points), 0.75)    # went down and round

    def test_same_place_and_notes(self):
        self.assertTrue(addonsource.same_place("Stratholme", "Stratholme: Living"))
        self.assertTrue(addonsource.same_place("Sunken Temple (Atal'Hakkar)", "Sunken Temple"))
        self.assertTrue(addonsource.same_place("The Shapers Terrace Forever", "Shaper's Terrace"))
        self.assertFalse(addonsource.same_place("Gnomeregan", "Uldaman"))
        journal.save_notes(self.tmp, {"Gloomy Cellar": {"trash": "Pull slowly.",
                                                        "bosses": {"Big Rat": ""}},
                                      "Leaky Sewer": {"general": ""}})
        self.assertEqual(journal.load_notes(self.tmp),
                         {"Gloomy Cellar": {"trash": "Pull slowly."}})


class ReviewFixes(unittest.TestCase):
    """The first round of fixes from the December 2026 review."""

    def tearDown(self):
        charread.set_roster([])

    def test_same_first_name_stays_apart(self):
        charread.set_roster(["Ada North", "Ada South", "Bram North"])
        self.assertEqual(charread.label("Ada North"), "Ada North")
        self.assertEqual(charread.label("Ada South-Forever"), "Ada South")
        self.assertEqual(charread.label("Bram North"), "Bram")
        self.assertEqual(altdata.short("Bram North-Forever"), "Bram")
        charread.set_roster(["Ada North", "Bram North"])
        self.assertEqual(charread.label("Ada North"), "Ada")

    def test_horde_skyborne(self):
        self.assertEqual(charread.RACES[96], "Skyborne (Horde)")
        self.assertIn("Skyborne (Horde)", gearplan.HORDE_RACES)
        self.assertNotIn("Skyborne", gearplan.HORDE_RACES)
        self.assertEqual(gearplan.RACE_BIT["Skyborne (Horde)"], 1 << 33)
        self.assertEqual((gearplan.RACE_BIT["Alliance"], gearplan.RACE_BIT["Horde"]), (77 | 1 << 32, 178 | 1 << 33))

    def test_completed_quests_read_as_lua(self):
        self.assertEqual(charread.completion_history(charread._sv_table(SAMPLE, "Questie.lua"), {})[0], {"Bram": {7}})

    def _planner(self):
        plan = gearplan.Planner.__new__(gearplan.Planner)
        plan.db = None
        return plan

    def test_no_upgrade_above_the_look_ahead(self):
        cape = ["Silk Cape", "Back", "12 Armor", "+4 Intellect", "+3 Stamina",
                "Requires Level 19"]
        tips = {900: cape}
        found = {900: [{"kind": "dungeon", "name": "Test", "boss": "X"}]}
        plan = self._planner()
        rows, _p, _c = plan.upgrades("Mage", 14, "Frost", {}, tips, found, ahead=2)
        self.assertEqual(rows, [])
        rows, _p, _c = plan.upgrades("Mage", 14, "Frost", {}, tips, found, ahead=5)
        self.assertEqual([r["item"] for r in rows], [900])

    def test_unknown_worn_item_is_not_an_empty_slot(self):
        cape = ["Silk Cape", "Back", "12 Armor", "+4 Intellect", "Requires Level 10"]
        found = {900: [{"kind": "dungeon", "name": "Test", "boss": "X"}]}
        plan = self._planner()
        # Something is worn on the back (item 100) but its stats aren't known.
        plan.db = type("NoQuestie", (), {"item": staticmethod(lambda i: None)})()
        rows, _p, current = plan.upgrades("Mage", 14, "Frost", {15: 100},
                                          {900: cape}, found)
        self.assertEqual(rows, [])
        self.assertNotIn(15, current)
        self.assertEqual(plan.unknown_slots, [15])
        # With nothing worn there it is an upgrade.
        rows, _p, _c = plan.upgrades("Mage", 14, "Frost", {}, {900: cape}, found)
        self.assertEqual(len(rows), 1)

    def test_unknown_main_hand_hides_off_hand_scores(self):
        orb = ["Glowing Orb", "Held In Off-hand", "+3 Intellect", "Requires Level 10"]
        found = {901: [{"kind": "dungeon", "name": "Test", "boss": "X"}]}
        plan = self._planner()
        plan.db = type("NoQuestie", (), {"item": staticmethod(lambda i: None)})()
        rows, _p, _c = plan.upgrades("Mage", 14, "Frost", {16: 100}, {901: orb}, found)
        self.assertEqual(rows, [])
        rows, _p, _c = plan.upgrades("Mage", 14, "Frost", {}, {901: orb}, found)
        self.assertEqual(len(rows), 1)

    def test_last_ask_is_auctionators_own(self):
        import datetime as dt
        day = dt.date(2026, 12, 1)
        basis = altdata.price_basis({"m": 845, "days": [(day, 844, 844, 3)], "today": day})
        self.assertEqual((basis["ask"], basis["low"]), (845, 844))


if __name__ == "__main__":
    unittest.main()


class DataSources(unittest.TestCase):
    """Stage 2 of the review: one parse per refresh, per-container coverage,
    price labels."""

    def test_bank_from_altoholic_when_baganator_never_saw_it(self):
        bank = {6: {"items": {1: (2589 << 16) | 12},
                    "links": {1: "|cnIQ1:|Hitem:2589::|h[Linen Cloth]|h|r"}}}
        with patch.object(belongings, "datastore_containers", lambda sv, label=None: {"Ada": bank}):
            rows = altdata.collect_items(SAMPLE)
        got = {(r["character"], r["where"], r["source"]): r["count"]
               for r in rows if r["item"] == "Linen Cloth"}
        self.assertEqual(got[("Ada", "bank", "Altoholic")], 12)
        self.assertEqual(got[("Ada", "bags", "Baganator")], 8)
        self.assertNotIn(("Ada", "bags", "Altoholic"), got)

    def test_price_basis_says_when_its_stale(self):
        import datetime as dt
        start = dt.date(2026, 11, 1)
        days = [(start, 100, 100, 5), (start + dt.timedelta(days=1), 120, 120, 4)]
        basis = altdata.price_basis({"days": days, "today": dt.date(2026, 12, 1)})
        self.assertTrue(basis["stale"])
        self.assertEqual(basis["price"], 120)
        fresh = altdata.price_basis({"days": days, "today": start + dt.timedelta(days=2)})
        self.assertFalse(fresh["stale"])
        self.assertEqual((fresh["price"], fresh["days"]), (110, 2))



class ProfessionPlanner(unittest.TestCase):
    """Stage 3 of the review: the account-wide planner, from a frozen input."""

    @staticmethod
    def row(who, item, n, where="bags", bound=0):
        return {"character": who, "item": item, "count": n, "where": where,
                "bound": bound, "id": None}

    def frozen(self, extra=()):
        from forever_app.professions import profplan
        rows = [self.row("Dorn", "Rough Stone", 28), self.row("Dorn", "Copper Bar", 31),
                self.row("Juno", "Rough Stone", 40), self.row("Juno", "Copper Bar", 20),
                self.row("Juno", "Copper Bar", 20, "bank"),
                self.row("Juno", "Linen Cloth", 30),
                self.row("Juno", "Handful of Copper Bolts", 3),
                self.row("Kit", "Copper Bar", 25, bound=25)] + list(extra)
        return profplan, profplan.Holdings(rows), profplan.Route("engineering", to=75)

    @staticmethod
    def totals(transfers):
        out = {}
        for t in transfers:
            out[t["item"]] = out.get(t["item"], 0) + t["count"]
        return out

    def test_engineering_30_to_75_transfer_list(self):
        P, holdings, route = self.frozen()
        plan = P.plan(route, "Dorn", holdings, 30)
        self.assertEqual(plan["own"]["skill"], 55)
        self.assertEqual(plan["account"]["skill"], 75)
        self.assertEqual(self.totals(plan["transfers"]),
                         {"Rough Stone": 28, "Copper Bar": 31, "Linen Cloth": 28})

    def test_tailoring_makes_its_own_bolts(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("Ada", "Linen Cloth", 60),
                        self.row("Ada", "Coarse Thread", 28),
                        self.row("Bran", "Bolt of Linen Cloth", 28)])
        plan = P.plan(P.Route("tailoring", to=75), "Ada", h, 1)
        self.assertEqual(plan["account"]["skill"], 55)
        self.assertEqual(plan["account"]["ledger"].used["bolt of linen cloth"], 28)
        self.assertEqual(plan["account"]["ledger"].drawn, {"linen cloth": 60, "coarse thread": 28})
        self.assertEqual(plan["rest"].drawn, plan["account"]["ledger"].drawn)
        self.assertEqual(plan["transfers"], [])
        self.assertEqual(plan["steps"][1]["state"], "ready")
        self.assertEqual(plan["steps"][1]["mail"], [])
        self.assertEqual(plan["rest"].short, {"wool cloth": 90})

    def test_partial_bolts_draw_only_the_balance_and_collect_first(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("Ada", "Linen Cloth", 30),
                        self.row("Ada", "Bolt of Linen Cloth", 3, "bank"),
                        self.row("Ada", "Bolt of Linen Cloth", 4, "mail"),
                        self.row("Bran", "Bolt of Linen Cloth", 28)])
        plan = P.plan(P.Route("tailoring", to=55), "Ada", h, 16)
        first, belts = plan["steps"]
        self.assertEqual(first["count"], 15)
        self.assertEqual(belts["actual"]["batch"].drawn["bolt of linen cloth"], 13)
        self.assertEqual([(x["from"], x["count"]) for x in belts["mail"]],
                         [("Ada", 4), ("Bran", 6)])
        self.assertEqual(belts["mail"], plan["transfers"])
        self.assertEqual(plan["vendor"], {"coarse thread": 28})

    def test_smelting_and_engineering_bolts(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("Ada", "Rough Stone", 56),
                        self.row("Ada", "Copper Ore", 62),
                        self.row("Ada", "Linen Cloth", 28),
                        self.row("Bran", "Handful of Copper Bolts", 28),
                        self.row("Bran", "Rough Blasting Powder", 56)])
        plan = P.plan(P.Route("engineering", to=75), "Ada", h, 1)
        self.assertEqual(plan["account"]["skill"], 75)
        self.assertEqual(plan["account"]["ledger"].made["copper bar"], 62)
        self.assertEqual(plan["account"]["ledger"].drawn["copper ore"], 62)
        self.assertFalse(plan["transfers"])
        self.assertFalse(any(s["mail"] for s in plan["steps"]))

    def test_bronze_surplus_carries_into_the_next_batch(self):
        from forever_app.professions import profplan as P
        # 66 bars, then 25. Smelt pairs after using the single bar on hand.
        h = P.Holdings([self.row("Ada", "Bronze Bar", 1), self.row("Ada", "Copper Ore", 45),
                        self.row("Ada", "Tin Ore", 45), self.row("Ada", "Coarse Grinding Stone", 10)])
        plan = P.plan(P.Route("blacksmithing", to=100, extras=False), "Ada", h, 84)
        self.assertEqual(plan["account"]["skill"], 100)
        self.assertEqual(plan["account"]["ledger"].made["bronze bar"], 90)
        self.assertEqual(plan["account"]["ledger"].drawn["bronze bar"], 1)
        batch = plan["steps"][1]["actual"]["batch"]
        self.assertEqual((batch.used["bronze bar"], batch.drawn["bronze bar"]), (1, 0))
        self.assertFalse(plan["transfers"])

    def test_cured_hides_and_runed_rods(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("Ada", "Light Hide", 10),
                        self.row("Ada", "Light Leather", 150),
                        self.row("Bran", "Cured Light Hide", 10)])
        plan = P.plan(P.Route("leatherworking", to=80), "Ada", h, 30)
        self.assertEqual(plan["account"]["skill"], 80)
        self.assertFalse(plan["transfers"])
        # The runed rod is a tool. The unmodified rod really is a reagent.
        h = P.Holdings([self.row("Bran", "Runed Silver Rod", 1),
                        self.row("Bran", "Silver Rod", 1),
                        self.row("Ada", "Strange Dust", 3),
                        self.row("Ada", "Lesser Magic Essence", 4),
                        self.row("Ada", "Shadowgem", 1)])
        plan = P.plan(P.Route("enchanting", to=110), "Ada", h, 109)
        self.assertEqual(plan["account"]["skill"], 110)
        self.assertEqual(self.totals(plan["transfers"]), {"Silver Rod": 1})

    def test_bound_goods_never_move(self):
        P, holdings, route = self.frozen()
        plan = P.plan(route, "Dorn", holdings, 30)
        self.assertNotIn("Kit", {t["from"] for t in plan["transfers"]})
        # Kit's own bound bars still count for Kit.
        self.assertEqual(holdings.owned("Kit")["copper bar"], 25)

    def test_reserving_copper_shows_on_both(self):
        P, holdings, route = self.frozen()
        reserves = {"Bram": {"Copper Bar": 30}}
        dorn = P.plan(route, "Dorn", holdings, 30, reserves)
        self.assertLess(dorn["account"]["skill"], 75)
        self.assertEqual(dorn["free_reach"], 75)
        self.assertEqual(dorn["held_back"]["Bram"]["copper bar"], 30)
        bram = P.plan(P.Route("engineering", to=75), "Bram", holdings, 35, reserves)
        self.assertEqual(sum(c["copper bar"] for c in bram["kept_for"].values()), 30)
        self.assertGreater(bram["reserved"]["skill"], bram["own"]["skill"])

    def test_mail_is_not_on_hand(self):
        P, holdings, route = self.frozen([self.row("Dorn", "Linen Cloth", 10, "mail"),
                                          self.row("Ada", "Linen Cloth", 5, "mail")])
        plan = P.plan(route, "Dorn", holdings, 30)
        linen = [(t["from"], t["where"], t["count"]) for t in plan["transfers"]
                 if t["item"] == "Linen Cloth"]
        self.assertEqual(linen[0], ("Dorn", "mail", 10))     # collect your own first
        self.assertEqual(linen[1], ("Juno", "bags", 18))     # on hand before mailboxes

    def test_checklist_fresh_alchemy_uses_each_letter_only_once(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("A", "Silverleaf", 6),
                        self.row("B", "Silverleaf", 49, "bank"),
                        self.row("A", "Peacebloom", 45)])
        result = P.plan(P.Route("alchemy", to=56), "A", h, 1)
        first, second = result["steps"]
        self.assertEqual(first["entry"]["craft"], "Elixir of Minor Force")
        self.assertEqual((first["count"], second["count"]), (10, 45))
        self.assertTrue(first["current"])
        self.assertFalse(second["current"])
        self.assertEqual(first["state"], "mail")
        self.assertEqual([s["mail"][0]["count"] for s in (first, second)], [4, 45])
        self.assertEqual(first["mail"][0]["where"], "bank")
        self.assertEqual(result["transfers"][0]["count"], 49)
        self.assertEqual(result["vendor"], {"empty vial": 55})
        self.assertEqual(result["own"]["skill"], 7)
        self.assertEqual(result["account"]["skill"], 56)

    def test_checklist_mid_step_and_clipped_target(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("A", k, 20) for k in ("Mageroyal", "Peacebloom", "Empty Vial")])
        route = P.Route("alchemy", to=66)
        step, = P.plan(route, "A", h, 63)["steps"]
        self.assertEqual(step["entry"]["craft"], "Minor Mana Potion")
        self.assertEqual(step["count"], P.remaining(route.plan[-1], 63))
        self.assertEqual(step["count"], 4)
        self.assertEqual(step["state"], "ready")
        self.assertEqual((step["actual"]["before"], step["actual"]["after"]), (63, 66))
        self.assertEqual(P.plan(route, "A", h, 66)["steps"], [])

    def test_shortfall_stops_actual_batches_but_keeps_rest_visible(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("A", "Mageroyal", 9), self.row("A", "Peacebloom", 20)])
        result = P.plan(P.Route("alchemy", to=90), "A", h, 56)
        here, later = result["steps"]
        self.assertEqual(here["state"], "short")
        self.assertEqual(here["short"], {"mageroyal": 6})
        self.assertEqual(here["actual"]["crafts"], 9)
        self.assertEqual(here["actual"]["after"], result["account"]["skill"])
        self.assertEqual(result["vendor"], {"empty vial": 9})
        self.assertEqual(here["actual"]["batch"].buy, result["vendor"])
        self.assertEqual(later["state"], "later")
        self.assertIsNone(later["actual"])
        self.assertEqual(later["mail"], [])
        self.assertEqual(later["short"]["earthroot"], 46)

    def test_checklist_optional_class_already_owned_and_skipped(self):
        from forever_app.professions import profplan as P
        def extras(cls, rows=()):
            plan = P.plan(P.Route("enchanting", to=150, cls=cls), "A", P.Holdings(rows), 130)
            return [s for s in plan["steps"] if s["entry"]["kind"] == "extra"]
        self.assertEqual(extras("Mage"), [])
        self.assertEqual(extras("Shaman", [self.row("A", "Polished Driftwood Icon", 1)]), [])
        icon, = extras("Shaman")
        self.assertEqual(icon["state"], "short")
        self.assertEqual(icon["actual"]["crafts"], 0)
        self.assertFalse(icon["current"])
        self.assertEqual(icon["entry"]["skill"], 130)

    def test_checklist_enchanting_manual_stretch(self):
        from forever_app.professions import profplan as P
        from unittest.mock import patch
        # The current guide mentions disenchanting in notes only.
        sample = dict(P.R.ROUTES["enchanting"], steps=[
            P.R.manual(1, 21, "Disenchanting"), P.R.ROUTES["enchanting"]["steps"][2]])
        with patch.dict(P.R.ROUTES, enchanting=sample):
            result = P.plan(P.Route("enchanting", to=70), "A", P.Holdings([]), 8)
        first, second = result["steps"]
        self.assertEqual((first["state"], first["count"]), ("manual", 0))
        self.assertTrue(first["current"])
        self.assertEqual(first["actual"]["after"], 21)
        self.assertEqual(second["state"], "short")
        self.assertEqual(result["account"]["skill"], 21)

    def test_checklist_intermediates_yield_and_carried_output(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("A", "Bolt of Linen Cloth", 18),
                        self.row("A", "Linen Cloth", 20)])
        step, = P.plan(P.Route("tailoring", to=55), "A", h, 30)["steps"]
        self.assertEqual(step["state"], "buy")
        self.assertEqual(step["actual"]["batch"].made, {"bolt of linen cloth": 10})
        self.assertEqual(step["actual"]["batch"].used["linen cloth"], 20)
        h = P.Holdings([self.row("A", "Firefin Snapper", 40), self.row("A", "Kingsblood", 16)])
        oil, elixir = P.plan(P.Route("alchemy", to=166), "A", h, 130)["steps"]
        self.assertEqual(oil["count"] * oil["entry"]["yields"], 40)
        self.assertFalse(elixir["actual"]["batch"].made)
        self.assertEqual(elixir["actual"]["batch"].used["fire oil"], 32)

    def test_checklist_collect_mail_and_respect_reservations(self):
        from forever_app.professions import profplan as P
        h = P.Holdings([self.row("A", "Silverleaf", 6, "mail"),
                        self.row("B", "Silverleaf", 8, "bank")])
        result = P.plan(P.Route("alchemy", to=11), "A", h, 1, {"C": {"silverleaf": 5}})
        step, = result["steps"]
        self.assertEqual(step["state"], "short")
        self.assertEqual(step["mail"], result["transfers"])
        self.assertEqual(step["mail"][0]["where"], "mail")
        self.assertEqual(step["short"], {"silverleaf": 1})

    def test_plan_history(self):
        import datetime as dt
        from forever_app.professions import profplan as P
        data = {"plans": {}, "reserves": {}}
        P.set_status(data, "Dorn", "Engineering", "proposed", today=dt.date(2026, 12, 1))
        P.set_status(data, "Ada", "Tailoring", "proposed", today=dt.date(2026, 12, 1))
        P.set_status(data, "Dorn", "Engineering", "confirmed", today=dt.date(2026, 12, 9))
        entry = data["plans"]["Dorn"]["Engineering"]
        self.assertEqual(entry["history"], [["2026-12-01", "proposed"],
                                            ["2026-12-09", "confirmed"]])


class Search(unittest.TestCase):
    """Stage 4 of the review: search by name or ID."""

    def test_ids(self):
        from forever_app.window import search
        self.assertEqual(search.parse("2589")[1], 2589)
        self.assertEqual(search.parse("#2589")[1], 2589)
        self.assertEqual(search.parse("item:2589")[1], 2589)
        self.assertIsNone(search.parse("Linen 2")[1])

    def test_ranking(self):
        from forever_app.window import search
        entries = [(1, "Red Linen Shirt"), (2, "Linen Cloth"), (3, "Bolt of Linen Cloth"),
                   (4, "Wool Cloth"), (2589, "Linen")]
        self.assertEqual([k for k, _ in search.rank("linen cloth", entries)], [2, 3])
        self.assertEqual(search.rank("linen", entries)[0], (2589, "Linen"))
        self.assertEqual(search.rank("2589", entries), [(2589, "Linen")])
        self.assertEqual(search.rank("", entries), [])


class Inventory(unittest.TestCase):
    """Second review: one reader for the tabbed bank and binding."""

    SV = """SYNDICATOR_DATA = {
 ["Characters"] = {
  ["Ada Stone-Default"] = {
   ["bags"] = { { { ["itemID"] = 6948, ["itemCount"] = 1, ["isBound"] = false,
       ["itemLink"] = "|cff|Hitem:6948::|h[Ring of the Shadow]|h|r" }, {} } },
   ["bank"] = {},
   ["bankTabs"] = {
    { ["slots"] = {
       { ["itemID"] = 6948, ["itemCount"] = 1, ["isBound"] = true,
         ["itemLink"] = "|cff|Hitem:6948::|h[Ring of the Shadow]|h|r" },
       {},
       { ["itemID"] = 2770, ["itemCount"] = 20, ["isBound"] = false,
         ["itemLink"] = "|cff|Hitem:2770::|h[Copper Ore]|h|r" } } },
    { ["slots"] = 16 },
   },
  },
  ["Bram Stone-Default"] = {
   ["bags"] = { {} },
   ["bank"] = { { { ["itemID"] = 2835, ["itemCount"] = 5,
       ["itemLink"] = "|cff|Hitem:2835::|h[Rough Stone]|h|r" } } },
  },
 },
}
"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "Syndicator.lua"), "w") as fh:
            fh.write(self.SV)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_tabbed_bank_and_binding_per_place(self):
        rows = {(r["character"], r["where"], r["id"]): r
                for r in altdata.collect_items(self.dir)}
        bag_ring = rows[("Ada", "bags", 6948)]
        bank_ring = rows[("Ada", "bank", 6948)]
        self.assertEqual((bag_ring["count"], bag_ring["bound"]), (1, 0))
        self.assertEqual((bank_ring["count"], bank_ring["bound"]), (1, 1))
        self.assertEqual(rows[("Ada", "bank", 2770)]["count"], 20)
        # Older files: the legacy bank layout, binding not recorded.
        bram = rows[("Bram", "bank", 2835)]
        self.assertEqual((bram["count"], bram["unknown"], bram["source"]), (5, 5, "Baganator"))

    def test_bags_tab_reads_the_same_slots(self):
        bags = altdata.collect_bags(self.dir)["Ada"]
        self.assertEqual(len(bags["bank_slots"]), 1)     # the numeric-only tab is skipped
        self.assertIsNone(bags["bank_slots"][0][1])      # recorded empty stays empty
        self.assertTrue(bags["bank_slots"][0][0]["bound"])

    def test_placeholder_tab_and_sparse_slots(self):
        """Verification review: a tab Syndicator created but hasn't filled
        isn't an observed empty bank, and slot numbers keep their place."""
        from forever_app.saved import inventory
        c = inventory.containers({"bags": {}, "bankTabs": {1: {"slots": {}}}})
        self.assertIsNone(c["bank"])                       # Altoholic may fill in
        ore = {"itemID": 2770, "itemCount": 4}
        c = inventory.containers({"bankTabs": {1: {"slots": {3: ore}}}})
        self.assertEqual([s and s.item_id for s in c["bank"][0]], [None, None, 2770])

    def test_planner_never_moves_the_bound_copy(self):
        from forever_app.professions import profplan
        h = profplan.Holdings(altdata.collect_items(self.dir))
        sendable = h.sendable("Ada")
        self.assertEqual(sendable["bags"]["ring of the shadow"], 1)
        self.assertEqual(sendable.get("bank", {}).get("ring of the shadow", 0), 0)

    def test_cli_holdings_reads_the_tabs(self):
        import ahprice
        rows = ahprice.holdings(self.dir, {"2770": {"m": 10}, "6948": {"m": 500},
                                           "2835": {"m": 3}})
        qty = {iid: n for _v, n, _u, iid, _name in rows}
        self.assertEqual(qty, {2770: 20, 6948: 2, 2835: 5})


class BankAndAliasRegressions(unittest.TestCase):
    def bank(self, tabs, with_syndicator=True, ds_tabs=(6, 7)):
        import ahprice
        with tempfile.TemporaryDirectory() as folder:
            def write(filename, data):
                with open(os.path.join(folder, filename), "w", encoding="utf-8") as fh:
                    fh.write(data)
            write("DataStore.lua", 'DataStore_CharacterIDs={Set={["Default..Ada"]=1}}')
            # DS containers 6 and 7 are physical tabs 1 and 2.
            packed = (2770 << 16) | 4
            containers = ",".join("[%d]={info=32,items={[3]=%d}}" % (n, packed) for n in ds_tabs)
            write("DataStore_Containers.lua", "DataStore_Containers_Characters={{Containers={"
                  + containers + "}}}")
            if with_syndicator:
                write("Syndicator.lua", 'SYNDICATOR_DATA={Characters={["Ada North-Default"]='
                      '{bags={},bankTabs={' + tabs + '}}}}')
            bags = altdata.collect_bags(folder)["Ada"]
            rows = {r["id"]: r for r in altdata.collect_items(folder) if r["where"] == "bank"}
            cli = {iid: n for _, n, _, iid, _ in ahprice.holdings(
                folder, {"2770": {"m": 10}, "2835": {"m": 1}})}
            self.assertEqual(cli, {i: r["count"] for i, r in rows.items()})
            return bags, rows

    def test_bank_placeholder_and_datastore_only(self):
        for present in (True, False):
            with self.subTest(syndicator=present):
                bags, rows = self.bank("{slots={}}", present)
                self.assertEqual([(b["tab_id"], b["source"]) for b in bags["bank"]],
                                 [(1, "Altoholic"), (2, "Altoholic")])
                self.assertEqual([s[2]["count"] for s in bags["bank_slots"]], [4, 4])
                self.assertEqual((rows[2770]["count"], rows[2770]["unknown"]), (8, 8))

    def test_mixed_bank_retains_slot_binding_and_provenance(self):
        bags, rows = self.bank("{slots={[3]={itemID=2770,itemCount=2,isBound=true}}},{slots={}}")
        self.assertEqual([b["source"] for b in bags["bank"]], ["Baganator", "Altoholic"])
        self.assertEqual(bags["bank_slots"][0][:2], [None, None])
        self.assertEqual([s[2]["count"] for s in bags["bank_slots"]], [2, 4])
        row = rows[2770]
        self.assertEqual((row["count"], row["bound"], row["unknown"], row["source"]),
                         (6, 2, 4, "Altoholic + Baganator"))

    def test_explicit_empty_and_physical_second_tab(self):
        bags, rows = self.bank('{slots={{}}},{name="Materials",slots={[3]={itemID=2835}}}')
        self.assertEqual(set(rows), {2835})
        self.assertEqual(bags["bank_slots"][0], [None])
        self.assertEqual((bags["bank"][1]["tab_id"], bags["bank"][1]["name"]), (2, "Materials"))
        self.assertEqual(bags["bank_slots"][1][2]["id"], 2835)

    def test_second_tab_keeps_its_number_when_first_has_no_observation(self):
        bags, rows = self.bank('{slots={}},{name="Materials",slots={[3]={itemID=2835}}}', ds_tabs=())
        self.assertEqual(set(rows), {2835})
        self.assertEqual([(b["tab_id"], b["name"]) for b in bags["bank"]], [(2, "Materials")])
        self.assertEqual(bags["bank_slots"][0][2]["id"], 2835)

    def test_cli_keeps_same_first_name_characters_separate(self):
        import ahprice
        with tempfile.TemporaryDirectory() as d:
            def write(name, data):
                with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                    fh.write(data)
            write("DataStore.lua",
                  'DataStore_CharacterIDs={Set={["Default..Ada North"]=1,["Default..Ada South"]=2}}')
            packed = (2770 << 16) | 4
            write("DataStore_Containers.lua",
                  "DataStore_Containers_Characters={{Containers={[6]={info=8,items={%d}}}},"
                  "{Containers={[6]={info=8,items={%d}}}}}" % (packed, packed))
            write("Syndicator.lua", 'SYNDICATOR_DATA={Characters={'
                  '["Ada North-Default"]={bankTabs={{slots={{}}}}},'
                  '["Ada South-Default"]={bankTabs={{slots={}}}}}}')
            rows = ahprice.holdings(d, {"2770": {"m": 10}})
            self.assertEqual([(iid, n) for _, n, _, iid, _ in rows], [(2770, 4)])

    def test_goal_conflict_prefers_guid_in_either_order(self):
        from forever_app.saved import identity
        roster = {"Ada": {"name": "Ada North", "guid": "Player-N"}}
        legacy = {"char": "name:Ada North", "item": 2840, "added": "old"}
        guid = {"char": "Player-N", "item": 2840, "added": "canonical"}
        for goals in ([legacy, guid], [guid, legacy]):
            self.assertEqual(identity.migrate_goals(roster, goals), ([guid], [legacy]))
        promoted = dict(legacy, char="Player-N")
        self.assertEqual(identity.migrate_goals(roster, [promoted, guid]), ([promoted], [guid]))
        self.assertEqual(identity.migrate_goals(roster, [guid]), ([guid], []))

    def test_unknown_goal_and_explicit_clear_survive_roster_changes(self):
        from forever_app.saved import identity
        north = {"name": "Ada North", "guid": "Player-N"}
        south = {"name": "Ada South", "guid": "Player-S"}
        old = {"who": "Ada", "item": 2840}
        mapping = {"Ada": "Elemental", "Player-N": None, "Player-S": "Frost"}
        two = {"Ada North": north, "Ada South": south}
        self.assertEqual(identity.migrate_goals(two, [old]), ([old], []))
        for roster, label in ((two, "Ada North"), ({"Ada": north}, "Ada")):
            roles, rest = identity.by_label(roster, mapping)
            self.assertIsNone(roles[label])
            self.assertEqual(rest["Ada"], "Elemental")
            self.assertEqual(identity.by_key(roster, roles, rest), mapping)


class Identity(unittest.TestCase):
    """Second review: saved settings follow the character, not the name shown."""

    def test_settings_survive_a_second_ada(self):
        from forever_app.saved import identity
        one = {"Ada": {"name": "Ada North", "guid": "Player-1-A"}}
        # An old file keyed by the name shown moves to the GUID when saved.
        roles, rest = identity.by_label(one, {"Ada": "Elemental", "Gone": "Tank"})
        self.assertEqual(roles, {"Ada": "Elemental"})
        saved = identity.by_key(one, roles, rest)
        self.assertEqual(saved, {"Player-1-A": "Elemental", "Gone": "Tank"})
        # A second Ada: both are now shown by full name.
        two = {"Ada North": {"name": "Ada North", "guid": "Player-1-A"},
               "Ada South": {"name": "Ada South", "guid": "Player-1-B"}}
        roles, rest = identity.by_label(two, saved)
        self.assertEqual(roles, {"Ada North": "Elemental"})
        self.assertEqual(rest, {"Gone": "Tank"})          # kept, not lost

    def test_ambiguous_old_name_is_kept_unplaced(self):
        from forever_app.saved import identity
        two = {"Ada North": {"name": "Ada North", "guid": "Player-1-A"},
               "Ada South": {"name": "Ada South", "guid": "Player-1-B"}}
        roles, rest = identity.by_label(two, {"Ada": "Restoration"})
        self.assertEqual(roles, {})
        self.assertEqual(rest, {"Ada": "Restoration"})

    def test_no_guid_falls_back_to_full_name(self):
        from forever_app.saved import identity
        roster = {"Bram": {"name": "Bram Stone", "guid": None}}
        self.assertEqual(identity.key(roster, "Bram"), "name:Bram Stone")
        self.assertEqual(identity.owner(roster, "name:Bram Stone"), "Bram")

    def test_migrate_while_unambiguous(self):
        """Verification review: an untouched legacy entry is moved at load,
        so a later second Ada doesn't strand it."""
        from forever_app.saved import identity
        one = {"Ada": {"name": "Ada North", "guid": "Player-1-A"}}
        moved, changed = identity.migrate(one, {"Ada": "Elemental", "Gone": "Tank"})
        self.assertTrue(changed)
        self.assertEqual(moved, {"Player-1-A": "Elemental", "Gone": "Tank"})
        self.assertEqual(identity.migrate(one, moved), (moved, False))   # idempotent
        two = {"Ada North": {"name": "Ada North", "guid": "Player-1-A"},
               "Ada South": {"name": "Ada South", "guid": "Player-1-B"}}
        self.assertEqual(identity.by_label(two, moved)[0], {"Ada North": "Elemental"})

    def test_provisional_key_follows_the_guid(self):
        from forever_app.saved import identity
        roster = {"Bram": {"name": "Bram Stone", "guid": "Player-1-C"}}
        self.assertEqual(identity.owner(roster, "name:Bram Stone"), "Bram")
        moved, changed = identity.migrate(roster, {"name:Bram Stone": "Tank"})
        self.assertEqual((moved, changed), ({"Player-1-C": "Tank"}, True))

    def test_guid_value_wins_a_collision(self):
        from forever_app.saved import identity
        one = {"Ada": {"name": "Ada North", "guid": "Player-1-A"}}
        for saved in ({"Player-1-A": "Elemental", "Ada": "Restoration"},
                      {"Ada": "Restoration", "Player-1-A": "Elemental"}):
            mine, rest = identity.by_label(one, saved)
            self.assertEqual(mine, {"Ada": "Elemental"})
            self.assertEqual(rest, {"Ada": "Restoration"})       # kept, not lost
