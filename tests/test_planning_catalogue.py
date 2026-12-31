"""Small offline decision catalogue. Expected answers captured at 4b13596."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.equipment import gearplan
from forever_altstatus.quests import routes
from forever_app.quests import stopjourneys
from forever_app.equipment.gearstate import GearState
from tests.reference_fixture import known


def catalogue():
    zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
    zx.zones = {1: "Westfall", 2: "Duskwood", 3: "Elwynn Forest", 4: "Redridge Mountains",
                5: "Loch Modan", 6: "Wetlands", 7: "Dun Morogh"}
    zx.parent, zx.instances, zx.instance_names = {}, {9}, {9: "Cave"}
    zx._followers = None
    zx.db = SimpleNamespace(other_faction=lambda *_: False, _safe=lambda _key: None, elites=lambda *_: [], work=lambda *_: None)
    zx.rules, zx.raid_quests = {}, {5: {"needs": "Molten Core"}}
    records = {i: dict(name=f"Quest {i}", zone=i, level=20, req=16, races=0, classes=0,
                       pre_all=[], pre_any=[], exclusive=[], repeatable=False, special=False,
                       starter=True, parent=0, next=0, until=0, start_with=0,
                       breadcrumb_for=0, max_level=0) for i in range(1, 10)}
    records[2].update(pre_all=[1])
    records[3].update(exclusive=[4])
    records[4].update(exclusive=[3])
    records[7].update(req=21)
    records[8].update(zone=1)
    zx.records = zx._quests = records
    zx.base_xp = {i: (20, xp) for i, xp in enumerate(
        [0, 1200, 800, 750, 700, 650, 640, 600, 300, 500])}
    zx.quest_places = lambda i: dict(start=(records[i]["zone"], 12 if i == 8 else 10, 20, "Ada"),
                                    end=(6, 65, 70, "Bram"), do=None)
    return zx


def route():
    return catalogue().plan_route("Mage", "Human", 20, set(), {9}, where=(1, 10, 20),
                                  finished={9}, rewards={5: 20})


def upgrades(prefs=None, unknown=False):
    plan = gearplan.Planner.__new__(gearplan.Planner)
    tips = {i: ["Test", slot, kind, "+%d Stamina" % n] for i, slot, kind, n in [
        (1, "One-Hand", "Mace", 10), (2, "Off Hand", "Shield", 5),
        (3, "One-Hand", "Mace", 20), (4, "Two-Hand", "Staff", 27),
        (5, "Finger", "", 4), (6, "Finger", "", 6), (7, "Finger", "", 10)]}
    worn = {16: 88 if unknown else 1, 17: 2, 11: 5, 12: 6}
    found = {i: [dict(kind=k, name=k)] for i, k in [(3, "quest"), (4, "crafted"), (7, "dungeon")]}
    rows, places, current = plan.upgrades("Shaman", 30, "Damage", worn, tips, found, prefs=prefs)
    return [(r["item"], r["slot_id"], r["gain"], r["base"]) for r in rows], [
        p["name"] for p in places], plan.unknown_slots


# Bram in the Wetlands takes them all, so the XP comes when the route gets to him.
# 117 minutes. Stop by stop it took 128 for the same XP: three ways between Wetlands and the south instead of two.
EXPECTED = [("Westfall", 10, 20, [1], 0), ("Elwynn Forest", 10, 20, [3], 0), ("Wetlands", 65, 70, [1, 3, 9], 2450),
            ("Wetlands", 10, 20, [6], 0), ("Duskwood", 10, 20, [2], 0), ("Loch Modan", 10, 20, [5], 0),
            ("Wetlands", 65, 70, [2, 5, 6], 2100)]
BLOCKED = [(2, "Quest 2", [("Quest 1", 1)]), (7, "Quest 7", [("level 21", None)])]
GEAR = ([(4, 16, 7.199999999999999, 9.0), (3, 16, 6.0, 6.0), (7, 11, 3.6, 2.4)],
        ["crafted", "quest", "dungeon"], [])
UNKNOWN = ([(7, 11, 3.6, 2.4)], ["dungeon"], [16])


class PlanningCatalogue(unittest.TestCase):
    def test_same_quest_two_characters(self):
        from forever_altstatus.quests import eligibility

        zx = catalogue()
        zx.rules = {1: {"sk": [356, 225]}}
        ada = zx.route_view(set(), {"Fishing": (225, 225)})
        bram = zx.route_view(set(), {"Fishing": (150, 225)})
        for view, state in ((ada, "open"), (bram, "locked"), (ada, "open")):
            self.assertEqual(eligibility.status(1, view.info(1), 20, set()), state)
            self.assertEqual(1 in view.open_quests("Mage", "Human", 20, set())[1], state == "open")
        self.assertNotIn("gate", zx.info(1))
        self.assertEqual(eligibility.status(1, bram.info(1), 20, set(), {1}), "log")
        for level, state in ((20, "level"), (21, "open")):
            self.assertEqual(eligibility.status(7, ada.info(7), level, set()), state)

    def test_character_view_reaches_every_consumer(self):
        from forever_app.dungeons.dungeonquests import DungeonQuests
        from forever_altstatus.quests.destination import resolve
        from forever_app.dungeons import preparation
        from forever_app.panel.questdetails import QuestChain
        from forever_app.quests import queststops

        zx = catalogue()
        zx.rules = {1: {"sk": [356, 225]}}
        zx.chain_line = lambda *args: [(1, 1, "")]
        zx.other_endings = lambda *args: []
        row = {"class": "Mage", "race": "Human", "level": 20}
        zones_tab = SimpleNamespace(zone_upgrades=lambda _: ({}, {}))
        app = SimpleNamespace(zones_tab=zones_tab, by_name={"Ada": row, "Bram": row},
                              prof_rows={"Ada": {"Fishing": (225, 225)}}, factions={}, reps={},
                              quest_progress={}, quest_logs={}, loaded={}, items=[],
                              gear_tab=SimpleNamespace(planner=GearState()),
                              reference=known(SimpleNamespace(db=None, zones={}, completed={"Ada": set(), "Bram": set()}), zx))
        tab = DungeonQuests(SimpleNamespace(app=app, book=SimpleNamespace(the_journal=lambda: None),
                                            index=SimpleNamespace(faction_of=lambda _: "A", can_enter=lambda *_: True)))
        tab.item_name = str
        for who, expected in (("Ada", True), ("Bram", False)):
            view = zx.route_view(set(), app.prof_rows.get(who))
            zones = view.for_character("Mage", "Human", 20, 0, set())
            self.assertEqual(any(q[0] == 1 for z in zones for q in z["quests"]), expected)
            paths, frontier = preparation.chains(view, [1], "Mage", "Human", 20, set(), set())
            self.assertEqual(1 in frontier, expected, paths)
            quest = dict(id=1, faction="Both", classes=None, requires=1)
            self.assertEqual(tab.quest_state(quest, who)[0] == "can take it", expected)
            chain = QuestChain(tab)
            chain.run(1, who, set(), set(), guidance=False)
            steps = queststops.steps(chain, who, zx.info(1))
            self.assertEqual(resolve(1, steps, {}).kind == "giver", expected)
            result = zx.plan_route("Mage", "Human", 20, set(), set(), skills=app.prof_rows.get(who))
            self.assertEqual(any(q["id"] == 1 for s in result["stops"] for q in s["quests"]), expected)

    def test_log_conflict_uses_the_initial_character_view(self):
        zx = catalogue()
        args = ("Mage", "Human", 20, set(), {3})

        def first_options():
            r = zx.plan_route(*args, where=(1, 10, 20), rewards={4: 5})
            return {q["id"] for s in r["stops"][:1] + r["others"] for q in s["quests"]}

        # The legacy no-rule catalogue excludes after turn-in. Forever rules
        # already filter conflicting offers in the initial character view.
        self.assertIn(4, first_options())
        zx.rules = {4: {"ex": [3]}}
        self.assertNotIn(4, first_options())

    def test_five_stops(self):
        result = route()
        actual = [(s["zone"], s["x"], s["y"], [q["id"] for q in s["quests"]], s["xp"])
                  for s in result["stops"]]
        self.assertEqual(actual, EXPECTED)
        self.assertEqual(result["stops"][2]["unlocks"], [(2, "Quest 2")])
        self.assertEqual(result["blocked"], BLOCKED)
        rewards = {q["id"]: q["upgrade"] for s in result["stops"] + result["others"] for q in s["quests"]}
        self.assertEqual(rewards[5], 0)

    def test_hands_rings_and_crafting(self):
        self.assertEqual(upgrades(), GEAR)
        self.assertEqual(upgrades(unknown=True), UNKNOWN)

    def test_preference_only_changes_ranking(self):
        zx = catalogue()
        prefs = {"main": {"hand": "one"}}
        choices, picks = [], []
        for policy in (None, prefs):
            rows, _, _ = upgrades(policy)
            choices.append(rows[0][0])
            result = zx.plan_route("Shaman", "Orc", 20, set(), {9}, finished={9},
                                   rewards={rows[0][0]: rows[0][2]})
            available = {q["id"] for s in result["stops"][:1] + result["others"] for q in s["quests"]}
            picks.append(next(q["id"] for s in result["stops"] for q in s["quests"] if q["upgrade"]))
            self.assertEqual(available, {1, 3, 4, 5, 6, 9})          # 8 gives too little for the time
            self.assertEqual(result["blocked"], BLOCKED)
        self.assertEqual(choices, [4, 3])
        self.assertEqual(picks, [4, 3])

    def test_alternate_spends_only_selected_hearth(self):
        zx = catalogue()
        journey = stopjourneys.QuestJourneys(None, zx.zone_name, 1, 20, set())
        leg = dict(kind="teleport", cooldown=True, spell="hearth", reagents=[])
        seen = []

        def estimate(*args, character, **kwargs):
            spent = "hearth" in character["used"]
            seen.append(spent)
            return dict(seconds=600 if spent else 60, legs=[] if spent else [leg])

        with patch("forever_app.maps.travel.plan", side_effect=estimate):
            result = zx.plan_route("Mage", "Human", 20, set(), set(), where=(7, 10, 20),
                                   first=(5, (5,)), journey=journey, time=routes.Time(stops=2))
        self.assertTrue(result["chosen"])
        self.assertEqual([s["travel"] for s in result["stops"]], [1, 10, 10])    # the last hands them in
        self.assertGreaterEqual(seen.count(False), 2)
        self.assertTrue(seen[-1])
        self.assertEqual([bool(s.get("journey", {}).get("legs")) for s in result["stops"]], [True, False, False])
        self.assertEqual(journey.character["used"], {})                 # each route it compares has a hearthstone of its own
