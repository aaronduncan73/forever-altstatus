"""One answer on a page: a single drop chance and where it comes from, one line about the hearthstone, and weapon
skill only for those who swing the weapon."""
import unittest
from unittest.mock import Mock, patch

from forever_altstatus.equipment import droprates, scoring
from forever_app.equipment import gearplan
from forever_app.quests import hearth
from tests import realistic
from tests.test_held_gear import row
from tests.window_fixture import until

LADLE, HOOD, MAIL, STAFF = 900001, 900002, 900003, 900006


def tooltip(item):
    return realistic.ITEMS[item][2].split("|")


def drop(boss, chance=None, name=realistic.CAVE):
    return {"kind": "dungeon", "name": name, "boss": boss, "levels": (18, 20, 28), "chance": chance, "classic": bool(chance)}


class DropChances(unittest.TestCase):
    def test_wowheads_line_is_read_wherever_it_runs_on(self):
        self.assertEqual(droprates.counted(tooltip(MAIL)), ("Old Squint", 1.02))
        self.assertEqual(droprates.counted(["Dropped by: Crowd Pummeler 9-60Drop Chance: 31.50%"]), ("Crowd Pummeler 9-60", 31.5))
        self.assertEqual(droprates.counted(["Max Stack: 20Sell Price: 50Dropped by: The Last Keeper"]), ("The Last Keeper", None))
        self.assertIsNone(droprates.counted(tooltip(HOOD)))
        self.assertIsNone(droprates.counted(()))

    def test_forevers_own_count_beats_classics_rate(self):
        ways = [drop("Cook Grimble / His Apprentice", 47.0), drop("Old Squint", 12.0), {"kind": "quest", "name": "A Full Larder", "level": 22}]
        self.assertEqual([droprates.words(w) for w in ways], [" (47% in Classic)", " (12% in Classic)", ""])
        droprates.settle(ways, tooltip(LADLE))
        self.assertEqual([droprates.words(w) for w in ways], [" (20%)", " (12% in Classic)", ""])

    def test_small_chances_are_not_rounded_to_nothing(self):
        self.assertEqual([droprates.percent(p) for p in (99.6, 31.06, 1.02, .9, .456, .02)], ["100%", "31%", "1%", "0.9%", "0.46%", "0.02%"])

    def test_the_search_counts_with_it(self):
        """Where to go, and whether a dungeon is worth it, go by the same figure as the item's page."""
        plan = gearplan.Planner.__new__(gearplan.Planner)
        plan.db = None
        rows, _places, _worn = plan.upgrades("Priest", 30, "Holy", {}, {LADLE: ["Ladle", *tooltip(LADLE)]}, {LADLE: [drop("Cook Grimble", 47.0)]})
        self.assertEqual([(s["chance"], s["classic"]) for s in rows[0]["sources"]], [(20.24, False)])

    def test_an_items_page_has_one_chance(self):
        with realistic.window(self) as ui:
            gear = ui.app.gear_tab
            ui.notebook.select(gear.equip_frame)
            ui.who.pick("Ada")
            source = drop("Cook Grimble", 47.0)
            droprates.settle([source], tooltip(LADLE))
            gear.planner.results["Ada", "Frost", 5] = [dict(row(LADLE, 16, 3.0), sources=[source], pct=None)], [], "11:02"
            ui.details.open_item(LADLE)
            page = ui.details.drawer_text.get("1.0", "end")
            self.assertIn("Sell price: 34s 12c\nDrops from Cook Grimble, 20% (Wowhead)\n", page)
            self.assertIn("  The Sunken Pantry - Cook Grimble (20%)\n", page)
            self.assertNotIn("Drop Chance", page)

    def test_the_worn_gears_tooltip_is_tidy_too(self):
        with realistic.window(self) as ui:
            ui.notebook.select(ui.app.gear_tab.equip_frame)
            ui.who.pick("Ada")
            with patch.object(ui.app.tooltip, "bind") as bind:
                ui.who.pick("Bram")
                until(ui, lambda: bind.called)
            shown = [line for call in bind.call_args_list for line in call.args[1]]
            self.assertIn("Drops from Old Squint, 1% (Wowhead)", shown)
            self.assertFalse([line for line in shown if "Sell Price:" in line], "a price without its coins")


class Hearthstone(unittest.TestCase):
    """The inn, how far it is from the most quest XP, and what moving there saves, in one line."""
    HUB = dict(zone="Westfall", x=55, y=50, xp=3000)
    INNS = {"Farley": (1429, .42, .65), "Heather": (1436, .52, .53)}

    def advice(self, seconds, bind="Goldshire"):
        """`seconds`: from each inn to the quests. The hearthstone is at Farley's."""
        spots = {name: hearth.travel.to_world(*spot) for name, spot in self.INNS.items()}
        journey = Mock(side=1, known=set(), character={"class": "Mage", "level": 22, "bind": bind})
        journey.om.find.return_value = spots["Farley"]
        journey.om.place_name.side_effect = lambda spot: next({"Farley": "Goldshire", "Heather": "Sentinel Hill"}[n]
                                                              for n, s in spots.items() if s == spot)
        journey.om.subzones = []
        journey.om.travel = {"services": [(n, name, "Innkeeper", 1, spot, 128, []) for n, (name, spot) in enumerate(spots.items())]}
        by_spot = {spot: seconds[name] for name, spot in spots.items()}
        with patch("forever_app.quests.hearth.travel.plan", side_effect=lambda om, start, *_a, **_k: {"seconds": by_spot[start]}):
            return hearth.recommend(self.HUB, journey, None)

    def test_a_better_inn(self):
        found = self.advice({"Farley": 700, "Heather": 100})
        self.assertEqual(found.text, "Set your hearthstone at Heather in Sentinel Hill, Westfall: 2 min from the most quest XP "
                                     "(3,000 at Westfall 55, 50), and 10 min nearer than your inn now.")
        self.assertEqual((found.zone, found.pin[3]), ("Westfall", "Heather · Sentinel Hill"))

    def test_the_inn_they_have_is_near_enough(self):
        found = self.advice({"Farley": 280, "Heather": 100})
        self.assertEqual(found.text, "Your hearthstone is well placed: Farley in Goldshire, Elwynn Forest is 5 min from the most quest XP "
                                     "(3,000 at Westfall 55, 50).")
        self.assertEqual((found.zone, found.pin[3]), ("Elwynn Forest", "Farley · Goldshire"))

    def test_nobody_knows_where_it_is_set(self):
        found = self.advice({"Farley": 700, "Heather": 40}, bind=None)
        self.assertEqual(found.text, "The best inn for your hearthstone is Heather in Sentinel Hill, Westfall: under a minute from the most "
                                     "quest XP (3,000 at Westfall 55, 50).")


class WeaponSkill(unittest.TestCase):
    """Skill counts for those who hit with the weapon. A caster's staff is worn for its stats."""

    def test_whose_damage_counts(self):
        staff, wand, mace = ({"slot": slot, "type": kind, "dps": 9.0, "stats": {}} for slot, kind in (
            ("twohand", "Staff"), ("ranged", "Wand"), ("main", "Mace")))
        for cls, role, swung in (("Mage", "Frost", (wand,)), ("Priest", "Holy", (wand,)), ("Shaman", "Restoration", ()),
                                 ("Druid", "Feral", ()), ("Shaman", "Enhancement", (staff, mace)), ("Warrior", "Tank", (staff, wand, mace))):
            weights = scoring.DEFAULT_WEIGHTS[cls][role]
            for info in (staff, wand, mace):
                self.assertEqual(scoring.fights_with(info, weights), info in swung, (cls, role, info["type"]))

    def test_only_those_who_hit_with_it_are_told(self):
        with realistic.window(self) as ui:
            gear, staff = ui.app.gear_tab, {"slot": "twohand", "type": "Staff"}
            self.assertIsNone(gear.weapon_doubt("Ada", staff))                       # a mage, 104 of 130
            self.assertEqual(gear.worn_skill("Ada", {"item_id": STAFF}), ("Staves 104/130", False))
            self.assertEqual(gear.weapon_doubt("Bram", staff), ("low skill", "Staves 144/180"))
            self.assertEqual(gear.worn_skill("Bram", {"item_id": STAFF}), ("Staves 144/180", True))
            for who in ("Ada", "Bram"):                                              # nobody can hold what they never learned
                self.assertEqual(gear.weapon_doubt(who, {"slot": "main", "type": "Mace"}), ("untrained", "Maces not trained"))

    def test_a_second_role_counts_too(self):
        with realistic.window(self) as ui:
            gear, staff = ui.app.gear_tab, {"slot": "twohand", "type": "Staff"}
            with patch.object(gear, "load_roles", return_value={"Bram": "Restoration"}):
                self.assertIsNone(gear.weapon_doubt("Bram", staff))
            with patch.object(gear, "load_roles", return_value={"Bram": "Restoration", "_second": {"Bram": "Enhancement"}}):
                self.assertEqual(gear.weapon_doubt("Bram", staff), ("low skill", "Staves 144/180"))


class Preparation(unittest.TestCase):
    def test_it_points_at_the_picker(self):
        with realistic.window(self) as ui:
            dungeons = ui.app.dungeons_tab
            entry = next(e for e in dungeons.index.dungeon_list() if e["name"] == realistic.CAVE)
            dungeons.quests.show_preparation(entry)
            page = dungeons.quests.prep_text.get("1.0", "end")
            self.assertIn("For someone else, pick them at the top of the window.", page)
            self.assertNotIn("on the left", page)


if __name__ == "__main__":
    unittest.main()
