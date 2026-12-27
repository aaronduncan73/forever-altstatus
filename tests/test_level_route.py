"""Offline path selection, action windows and real R3 journey ownership."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.quests import fastguide, stopjourneys, voidquest
from forever_altstatus.quests.levelling import Evaluation, Progress, choose
from tests.test_planning_catalogue import catalogue
from forever_altstatus.quests import experience
from forever_app.equipment.gearstate import GearState
from tests.reference_fixture import known


def path(*steps, role="damage"):
    doc = {"version": "test", "routes": {"Orc:WARRIOR:" + role: steps}}
    return choose((doc, {}), "Orc", "Warrior", "Damage", role)


def player(level=20):
    return Progress(level, 0, experience.XP_TO_LEVEL[level - 1], frozenset(), frozenset(), frozenset())


class LevelRoute(unittest.TestCase):
    def test_exact_keys_and_installed_priority(self):
        _, bundled = voidquest.fast_paths(None)
        local = dict(version="new", routes={"Orc:WARRIOR:tank": ["q|1|99"]})
        docs = local, bundled
        self.assertEqual(choose(docs, "Orc", "Warrior", "Tank").steps[0].quests, (99,))
        self.assertTrue(choose(docs, "Orc", "Warrior", "Tank", "damage").source.startswith("Bundled"))
        self.assertIn("Healer", choose(docs, "Troll", "Priest", "Healer").note)
        self.assertEqual(choose(docs, "Undead", "Mage", "Tank").role, "damage")
        self.assertFalse(choose(docs, "Human", "Warrior", "Tank").steps)

    def test_retired_ids_only_block_a_new_pickup_on_the_matching_snapshot(self):
        records = {1149: catalogue().records[1]}
        doc = dict(version="2026-11-26", routes={"Orc:WARRIOR:damage": ["q|20|1149|p:1150"]})

        def result(snapshot):
            choice = choose((doc, {}), "Orc", "Warrior", "Damage")
            return Evaluation(choice, snapshot, records, lambda _: True).resolve(True)

        current, visits = result(player())
        self.assertIsNone(current)
        self.assertIn("Forever catalogue", visits[0].reason)
        self.assertEqual(result(replace(player(), active={1149}))[0], 1)
        doc["version"] = "2026-12-10"
        self.assertEqual(result(player())[0], 1)

    def test_open_blocked_later_and_done(self):
        zx = catalogue()
        zx.rules = {6: {"sk": [356, 225]}}
        view = zx.route_view(set())
        choice = path("q|16|4", "q|20|2", "q|20|6", "q|20|1|p:8", "q|21|7",
                      "d|22|Cave|1411|350|520|5", "q|22|5", "q|23|3", "q|24|4", "q|25|1")
        p = player()

        def plan(snapshot, full=True):
            return Evaluation(choice, snapshot, view.records, lambda _: True).resolve(full)

        current, visits = plan(p)
        self.assertEqual(current, 4)
        self.assertEqual([v.state for v in visits[:6]],
                         ["Skippable", "Blocked", "Blocked", "Open", "Later", "Later"])
        self.assertIn("Quest 1", visits[1].reason)
        self.assertIn("Fishing 225", visits[2].reason)
        self.assertEqual(len(plan(p, False)[1]), 6)
        self.assertEqual(plan(replace(p, active={4}))[0], 1)
        current, visits = plan(replace(p, done={1}, active={8}))
        self.assertEqual(current, 2)
        self.assertEqual(visits[3].state, "Done")
        self.assertEqual(plan(p)[0], 4)

    def test_grind_percentage_and_level_windows(self):
        choice = path("g|1|1.15|100|1411|410|300|1|Wolf", "g|2|3.0|101|1411|300|300|2|Bear")
        def result(snapshot):
            return Evaluation(choice, snapshot, {}, None).resolve(True)
        self.assertEqual(result(player(1))[0], 1)
        self.assertEqual(result(replace(player(1), xp=60))[0], 2)
        self.assertEqual(result(replace(player(1), xp=None))[1][0].state, "Check XP")
        self.assertEqual(result(player(5))[1][0].state, "Skippable")

    def test_role_window_and_group_exception(self):
        records = catalogue().records
        records[1]["level"] = 22
        for role, index in (("damage", 1), ("tank", 2)):
            choice = path("q|20|1", "d|21|Cave|1411|1|2|1", role=role)
            self.assertEqual(Evaluation(choice, player(), records, lambda _: True).resolve()[0], index)

    def test_level_up_reopens_gates_but_keeps_the_hearth_spent(self):
        zx = catalogue()
        zx.records[3]["max_level"] = 20
        zx.records[2]["req"] = 21
        row = {"level": 20, "xp": 990, "max_xp": 1000, "class": "Warrior", "race": "Orc"}
        app = SimpleNamespace(by_name={"Ada": row}, factions={}, prof_rows={},
                              reps={}, quest_logs={"Ada": {1}}, loaded={}, quest_progress={"Ada": {1: 1}}, items=[],
                              gear_tab=SimpleNamespace(planner=GearState()),
                              reference=known(SimpleNamespace(completed={"Ada": set()}, db=None, zones={}), zx))
        guide = fastguide.Guide(app, "Ada", path("q|20|1", "q|20|3", "q|21|2"))
        current, entries = guide.resolve()
        self.assertEqual((current, entries[1].state, entries[2].state), (1, "Open", "Later"))
        with patch.object(guide.view, "quest_places", return_value=dict(end=None, do=(1, 2, 3, ""))):
            self.assertIsNone(guide.stop(entries[0]))
        planner = stopjourneys.QuestJourneys(None, zx.zone_name, 2, 20, set(), {"bags": {3: 1}})
        checks = []

        def estimate(*args, character, **kwargs):
            level = args[4]
            spent = "hearth" in character["used"]
            checks.append((level, spent, character["bags"][3]))
            leg = dict(kind="teleport", spell="hearth", cooldown=True, reagents=[(3, 1)])
            return dict(seconds=600 if spent else 60, legs=[] if spent else [leg])

        with patch("forever_app.maps.travel.plan", side_effect=estimate):
            stop = guide.stop(entries[0])
            trip = guide.estimate(stop, (1, 10, 20), planner)
            level, visit, following = guide.forecast(stop, trip)
        self.assertEqual(checks, [(20, False, 1), (21, True, 0)])
        self.assertEqual((level, visit.index, following.quest, following.hub["travel"]), (21, 3, 2, 10))
        self.assertEqual(guide.resolve()[0], 1)
        self.assertFalse(app.reference.plan.completed["Ada"])
        row.update(level=21, xp=50)
        app.quest_logs["Ada"].clear()
        app.reference.plan.completed["Ada"].add(1)
        self.assertEqual(fastguide.Guide(app, "Ada", guide.choice).resolve()[0], 3)
