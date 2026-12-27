"""Talents: the gear role they lead to until one is picked, and the points nobody has spent yet."""
import unittest
from unittest.mock import patch

from forever_altstatus import talents, todo
from forever_altstatus.saved import talents as saved
from forever_altstatus.talents import Talents
from forever_app.equipment import gearplan
from tests import realistic
from tests.window_fixture import until

SHAMAN = "101,1,1,1,5,9001,9002,102;102,1,2,1,5,9001,9002,;201,2,1,1,5,9003,9004,;301,3,1,1,5,9005,9006,"


class Rules(unittest.TestCase):
    def test_every_tree_leads_to_a_role_there_are_weights_for(self):
        self.assertEqual(set(talents.TREES), set(gearplan.DEFAULT_WEIGHTS))
        for cls, trees in talents.TREES.items():
            self.assertEqual(len(trees), 3, cls)
            self.assertLessEqual({role for _name, role in trees} - {""}, set(gearplan.roles_for(cls)), cls)

    def test_only_a_clear_lead_counts(self):
        for cls, trees, role in (("Warrior", (0, 0, 5), "Tank"), ("Warrior", (0, 0, 4), None), ("Warrior", (10, 9, 12), "Damage"),
                                 ("Shaman", (27, 0, 0), "Elemental"), ("Shaman", (30, 0, 21), "Elemental"), ("Mage", (21, 20, 10), None),
                                 ("Mage", (3, 0, 11), "Frost"), ("Priest", (5, 0, 0), None), ("Priest", (14, 5, 20), "Shadow"),
                                 ("Druid", (), None), ("Tinker", (5, 0, 0), None)):
            self.assertEqual(talents.role(cls, trees), role, (cls, trees))

    def test_a_point_a_level_from_ten(self):
        self.assertEqual([talents.unspent(level, spent) for level, spent in ((9, 0), (10, 0), (10, 1), (36, 27), (60, 40))], [0, 1, 0, 0, 11])

    def test_in_words(self):
        self.assertEqual(talents.waiting(Talents(left=1, legacy=2)), "1 talent point and 2 Legacy points")
        self.assertEqual(talents.waiting(Talents(left=0, legacy=1)), "1 Legacy point")
        self.assertEqual(talents.spread("Mage", (3, 0, 11)), "11 Frost, 3 Arcane")
        self.assertEqual(talents.spread("Mage", (0, 0, 0)), "")


class Saved(unittest.TestCase):
    AF = {"legacyPool": 3, "talentTrees": {"SHAMAN": SHAMAN}, "chars": {
        "Bram Stoker": {"class": "SHAMAN", "level": 36, "seen": 100, "specGroup": 2, "talents": ["201:5", "101:5,102:4,301:1"], "legacySpent": 1},
        "Cora Pearl": {"class": "HUNTER", "level": 12, "seen": 100, "specGroup": 1, "talents": ["7:1"], "legacySpent": 0}}}

    def test_altsforevers_set_in_use(self):
        found = saved.collect(self.AF, {}, label=str)
        self.assertEqual(found["Bram Stoker"], Talents((9, 0, 1), 17, 2))
        self.assertEqual(found["Cora Pearl"], Talents((), 2, 3), "nobody has seen a hunter's trees, but the points count")

    def test_our_own_addons_record(self):
        fas = {"chars": {"Ada Lovelace": {"level": 26, "seen": 50, "talents": [3, 0, 11], "legacyPoints": 1, "legacyLeft": 4},
                         "Dora Maar": {"level": 30, "seen": 50, "legacyPoints": 5},
                         "Emil Post": {"level": 30, "seen": 50, "talents": [1, 2]}}}
        self.assertEqual(saved.collect({}, fas, label=str), {
            "Ada Lovelace": Talents((3, 0, 11), 3, 4), "Dora Maar": Talents((), None, 0), "Emil Post": Talents()})

    def test_whoever_saw_them_last_knows_best(self):
        def ours(seen):
            return {"chars": {"Bram Stoker": {"level": 37, "seen": seen, "talents": [10, 0, 1], "legacyPoints": 3}}}
        self.assertEqual(saved.collect(self.AF, ours(200), label=str)["Bram Stoker"], Talents((10, 0, 1), 17, 0))
        self.assertEqual(saved.collect(self.AF, ours(99), label=str)["Bram Stoker"], Talents((9, 0, 1), 17, 2))

    def test_what_makes_no_sense_is_left_out(self):
        broken = {"legacyPool": "3", "talentTrees": [], "chars": {"Ada": {"talents": {"x": 4}, "level": "26", "legacySpent": -1}, "Bram": 7}}
        self.assertEqual(saved.collect(broken, {}, label=str), {"Ada": Talents()})


class InTheWindow(unittest.TestCase):
    POINTS = {"Ada": Talents((0, 0, 14), 3, 2), "Bram": Talents((27, 0, 0), 0, 2), "Cora": Talents((), 0, 0), "Dora": Talents((5, 0, 0), 16, 0)}

    def setUp(self):
        opened = realistic.window(self)
        self.ui = opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)
        self.app, self.gear = self.ui.app, self.ui.app.gear_tab
        self.assertEqual(self.app.loaded["talents"]["Ada"], Talents((0, 0, 17), 0, 0))
        self.app.loaded["talents"] = self.POINTS
        self.enterContext(patch.object(self.app.saving, "persist_settings"))

    def role(self, who):
        return self.gear.role_for(who, self.app.by_name[who]["class"])

    def test_the_role_follows_the_talents_until_one_is_picked(self):
        self.assertEqual([self.role(who) for who in ("Ada", "Bram", "Cora", "Dora")], ["Frost", "Elemental", "Damage", "Shadow"])
        with patch.object(self.gear, "load_roles", return_value={"Bram": "Restoration"}):
            self.assertEqual(self.role("Bram"), "Restoration")
        self.ui.notebook.select(self.gear.equip_frame)
        self.app.who.pick("Bram")
        until(self.ui, lambda: self.gear.role_var.get() == "Elemental")

    def test_the_page_about_the_list_says_why(self):
        with patch("forever_app.equipment.gearresults.GearResults.checks_itself", return_value=False):
            self.ui.notebook.select(self.gear.equip_frame)
            for who, why in (("Bram", "Elemental, from their talents: 27 Elemental."), ("Dora", "Shadow, the usual one for a Priest.")):
                self.app.who.pick(who)
                self.gear.planner.results[who, self.role(who), 5] = [], [], "11:02"
                self.gear.show_upgrades(who)
                self.gear.upgrade_note.open()
                self.assertIn("Role: " + why, self.ui.details.drawer_text.get("1.0", "end"))
            with patch.object(self.gear, "load_roles", return_value={"Dora": "Holy"}):
                self.gear.planner.results["Dora", "Holy", 5] = [], [], "11:02"
                self.gear.show_upgrades("Dora")
                self.gear.upgrade_note.open()
                self.assertIn("Role: Holy, picked by you.", self.ui.details.drawer_text.get("1.0", "end"))

    def test_one_line_for_everyone_and_a_page(self):
        box = self.ui.characters.todo
        self.ui.characters.fill_characters()
        iid, task = next((iid, t) for iid, t in box.lines.items() if t.kind == todo.POINTS)
        self.assertEqual((task.who, task.what, task.where), ("3 characters", "Spend their talent or Legacy points", "Bram, Dora, Ada"))
        box.open(iid)
        page = self.ui.details.drawer_text.get("1.0", "end")
        self.assertIn("Ada   level 26 Mage\n\t3 talent points and 2 Legacy points\n\tTalents so far: 14 Frost\n", page)
        self.assertIn("Dora   level 30 Priest\n\t16 talent points\n\tTalents so far: 5 Discipline\n", page)
        self.assertNotIn("Cora", page)
        self.app.who.choose_character("Bram")
        box.just_one.invoke()
        task = next(t for t in box.lines.values() if t.kind == todo.POINTS)
        self.assertEqual((task.who, task.what, task.where), ("Bram", "Spend 2 Legacy points", "Anywhere, once logged in"))


if __name__ == "__main__":
    unittest.main()
