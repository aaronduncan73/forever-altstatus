from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from forever_app.equipment import gearplan
from forever_app.quests import voidquest


class Rules(unittest.TestCase):
    def setUp(self):
        zx = self.zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        zx.db = Mock()
        zx.db.other_faction.return_value = False
        zx.records = zx._quests = {1: dict(name="Ada", level=18, zone=12, req=15, races=0,
                                        classes=0, exclusive=[], repeatable=False, special=False,
                                        starter=True, pre_all=[40], pre_any=[], parent=0, next=0,
                                        until=0, start_with=0, breadcrumb_for=0, max_level=0)}

    def available(self, rule, done=(), active=(), **kw):
        self.zx.rules = {1: rule} if rule is not None else {}
        view = self.zx.route_view(active, **kw)
        todo, _ = view.open_quests("Mage", "Human", 20, set(done))
        return 1 in todo and todo[1]["req"] <= 20 and view.ready(todo[1], set(done))

    def test_literal_override_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ForeverRules.lua"
            path.write_text("VoidQuest.ForeverRules = {\n[2]={ml=55,pa={3,4}},\n}\n")
            rows = voidquest.rules(path)
            self.assertEqual(rows[2], {"ml": 55, "pa": [3, 4]})
            self.assertIn(6, rows)
            path.write_text("VoidQuest.ForeverRules = {\n[2]={pa=1},\n}\n")
            self.assertEqual(voidquest.rules(path)[2]["ml"], 20)
        self.assertFalse(self.available(None))
        self.assertTrue(self.available({"lv": 20}))
        self.assertFalse(self.available({"lv": 24}))
        self.assertEqual(self.zx.records[1]["pre_all"], [40])

    def test_quests_that_players_took_all_the_same(self):
        rows = voidquest.rules(Path("no such file"))
        self.assertTrue(self.available(rows[287], done=[420]))
        self.assertTrue(self.available(rows[990]))
        self.assertEqual(rows[631]["ml"], 27)
        self.assertEqual(rows[990]["ml"], 15)
        self.assertTrue(voidquest.load("rules")["287"]["db"])       # the bundled copy stays as it came

    def test_all_and_any(self):
        rule = dict(pa=[2, 3], py=[4, 5])
        self.assertFalse(self.available(rule, [2, 4]))
        self.assertFalse(self.available(rule, [2, 3]))
        self.assertTrue(self.available(rule, [2, 3, 5]))

    def test_closed(self):
        for rule in (dict(c=1), dict(r=2), dict(xl=19), dict(ml=21), dict(hol=True)):
            self.assertFalse(self.available(rule), rule)
        self.assertTrue(self.available(dict(c=128, r=1, ml=20, xl=20)))
        for rule in (dict(ex=[2]), dict(bf=2)):
            self.assertFalse(self.available(rule, done=[2]))
            self.assertFalse(self.available(rule, active=[2]))
        self.assertTrue(self.available(dict(db=2), active=[2]))
        self.assertFalse(self.available(dict(db=2), done=[2]))

    def test_skill_reputation_and_spell(self):
        rule = dict(sk=[171, 50], rp=[87, 3000], rx=[21, -6000], sp=14)
        state = dict(skills={"Alchemy": (50, 75)}, reps={87: 3000, 21: -6000}, spells={14})
        self.assertTrue(self.available(rule, **state))
        for field, value in (("skills", {}), ("reps", {87: 2999, 21: -6000}),
                             ("reps", {87: 3000, 21: -5999}), ("spells", set())):
            self.assertFalse(self.available(rule, **dict(state, **{field: value})))
        self.assertFalse(self.available(dict(sp=-14), **state))
        self.assertTrue(self.available(dict(sp=-15), **state))
