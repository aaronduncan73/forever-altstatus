"""What next uses the very same journey for scoring and directions."""
import math
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from forever_app.equipment import gearplan
from forever_app.maps import outdoor, travel
from forever_app.quests import routeui, stopjourneys
from forever_app.saved import altdata
from forever_altstatus.quests import routes


SAMPLE = str(Path(__file__).parent / "sample-sv")


class WhatNext(unittest.TestCase):
    def setUp(self):
        self.om = travel.OpenMap(None)
        self.zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        self.zx.zones = {1: "Elwynn Forest", 2: "Westfall", 3: "Loch Modan"}
        self.level = altdata.load_companion(SAMPLE)["chars"]["Ada Lovelace"]["level"]
        self.pos = (1, 42, 62)
        self.hub = dict(zone_id=2, zone="Westfall", x=42, y=50)
        self.plan = stopjourneys.QuestJourneys(self.om, self.zx.zone_name, 1, self.level, None)

    def test_selected_leg_uses_the_original_time_and_flight(self):
        minutes = self.zx.travel_minutes(self.pos, self.hub, self.plan)
        route = self.hub["journey"]
        self.assertAlmostEqual(minutes, sum(leg["seconds"] for leg in route["legs"]) / 60)
        lines = self.plan.directions(self.hub)
        self.assertEqual(lines, travel.describe(self.om, route, "Westfall", compact=True))
        self.assertIn("Head north-west to Stormwind City.", lines)
        self.assertIn("Head west.", lines)
        self.assertIn("Fly from Stormwind", " ".join(lines))

    def test_learn_is_retained(self):
        known = {node for node, name, _, _ in self.om.flight_points(1) if name == "Sentinel Hill"}
        plan = stopjourneys.QuestJourneys(self.om, self.zx.zone_name, 1, self.level, known)
        self.zx.travel_minutes(self.pos, self.hub, plan)
        self.assertIn("Learn the Stormwind flight path", " ".join(plan.directions(self.hub)))

    def test_no_directions_for_rough_or_legacy_estimates(self):
        self.zx.travel_minutes(self.pos, self.hub, self.plan)
        for pos, fn, expected in [
                (None, self.plan, self.zx.ZONE_CHANGE / 2),
                ((1, None, None), self.plan, self.zx.ZONE_CHANGE),
                ((2, 42, 60), lambda *_: None, 10 * self.zx.TRAVEL_PER_UNIT),
                (self.pos, lambda *_: None, self.zx.ZONE_CHANGE),
                (self.pos, lambda *_: 4.5, 4.5)]:
            self.assertAlmostEqual(self.zx.travel_minutes(pos, self.hub, fn), expected)
            self.assertEqual(self.plan.directions(self.hub), [])

    def test_a_way_inside_a_zone_takes_as_long_as_the_zone_is_wide(self):
        """Ten percent of the map is 350 yards in Westfall and 1,000 in The Barrens."""
        self.zx.zones[4], self.zx.zones[5] = "Westfall", "The Barrens"
        plan = stopjourneys.QuestJourneys(self.om, self.zx.zone_name, 1, 20, set())
        for zone, name in ((4, "Westfall"), (5, "The Barrens")):
            mid, hub = outdoor.zone_id(name), dict(zone_id=zone, x=60, y=50)
            yards = math.dist(travel.to_world(mid, .5, .5)[1:], travel.to_world(mid, .6, .5)[1:])
            self.assertAlmostEqual(self.zx.travel_minutes((zone, 50, 50), hub, plan), yards * travel.DETOUR / travel.RUN / 60)

    def test_a_chosen_stop_follows_the_road(self):
        """The way from Darkshire to Stranglethorn was one line across the mountains."""
        self.zx.zones[4], self.zx.zones[5] = "Duskwood", "Stranglethorn Vale"
        start = self.om.find("Darkshire")
        x, y = travel.to_zone(outdoor.zone_id("Duskwood"), *start)
        pos, hub = (4, x * 100, y * 100), dict(zone_id=5, x=45, y=10)
        goal = travel.to_world(outdoor.zone_id("Stranglethorn Vale"), .45, .10)
        bend = start[1], goal[2]        # the road goes round a corner
        spots = [start[1:], bend, goal[1:]]
        ways = [(i, i + 1, math.dist(spots[i - 1], spots[i]), math.dist(spots[i - 1], spots[i]), 15) for i in (1, 2)]
        net = travel.WalkNet([None, *(p[0] for p in spots)], [None, *(p[1] for p in spots)], ways)
        plan = stopjourneys.QuestJourneys(self.om, self.zx.zone_name, 1, 29, set(), nets={0: net})
        guess = self.zx.travel_minutes(pos, hub, plan)
        self.assertNotIn("path", hub["journey"]["legs"][0])
        routes.Journey.bind(self.zx.travel_minutes, plan).accept(hub, pos)
        leg, = hub["journey"]["legs"]
        self.assertTrue(any(math.dist(bend, p) < 1 for p in leg["path"]))
        self.assertGreater(hub["travel"], guess)
        self.assertAlmostEqual(hub["travel"], hub["journey"]["seconds"] / 60)
        for spot, end in ((start, "start"), (goal, "end")):
            self.assertLess(math.dist(spot[1:], leg[end][1:]), 1)

    def test_grid_caches_both_plans_and_misses(self):
        with patch.object(travel, "plan", wraps=travel.plan) as search:
            first = self.plan(self.pos, self.hub)
            self.assertIs(first, self.plan((1, 43, 63), dict(self.hub, x=43)))
            self.assertEqual(search.call_count, 1)
        with patch.object(travel, "plan", return_value=None) as search:
            for _ in range(2):
                self.assertIsNone(self.plan((3, 21, 22), self.hub))
            self.assertEqual(search.call_count, 1)

    def test_bram_starts_at_origin_then_previous_stop(self):
        log = {event["Quest"] for event in altdata.collect_journeys(SAMPLE)["Bram"]
               if event.get("SubType") == "Accept"}
        self.assertEqual(log, {7, 33})
        zx = self.zx
        zx.instances, zx.parent, zx._needed_by = set(), {}, {}
        zx.records = {qid: dict(zone=z, name=str(qid), level=10) for qid, z in [(7, 2), (33, 3)]}
        zx.quests = lambda: []
        zx.open_quests = lambda *_: ({}, set())
        zx.xp_at = lambda qid, _: 2000 if qid == 7 else 500
        zx.quest_places = lambda qid: {"do": (zx.records[qid]["zone"], 42, 50, ""),
                                       "end": None, "start": None}
        args = ("Mage", "Human", self.level, set(), log)
        stops = zx.plan_route(*args, where=self.pos, journey=self.plan)["stops"]
        self.assertEqual([h["zone_id"] for h in stops], [2, 3])
        self.assertEqual(stops[0]["journey"], self.plan(self.pos, stops[0]))
        self.assertEqual(stops[1]["journey"], self.plan((2, 42, 50), stops[1]))
        self.assertTrue(all(self.plan.directions(h) for h in stops))
        fallback = zx.plan_route(*args, where=self.pos)["stops"]
        self.assertTrue(all("journey" not in h for h in fallback))

    def test_ready_hand_in_next_to_you_comes_first(self):
        # Ada stands at the giver of a finished quest worth modest XP, while
        # a richer stop waits in another zone: the hand-in still goes first.
        zx = self.zx
        zx.instances, zx.parent, zx._needed_by = set(), {}, {}
        zx.records = {qid: dict(zone=z, name=str(qid), level=10, req=1)
                   for qid, z in [(11, 1), (21, 2), (22, 2), (23, 2)]}
        zx.quests = lambda: []
        zx.open_quests = lambda *_: ({}, set())
        zx.xp_at = lambda qid, _: 400 if qid == 11 else 3000
        spots = {11: (1, 42.1, 62.1, "Ada's giver"), 21: (2, 40, 40, ""),
                 22: (2, 41, 41, ""), 23: (2, 42, 42, "")}
        zx.quest_places = lambda qid: {"do": spots[qid], "end": spots[qid],
                                       "start": spots[qid]}
        stops = zx.plan_route("Mage", "Human", self.level, set(), {11, 21, 22, 23},
                              where=self.pos, finished={11})["stops"]
        self.assertEqual(stops[0]["zone_id"], 1)
        self.assertEqual([e["id"] for e in stops[0]["quests"]], [11])
        self.assertTrue(stops[0]["quests"][0]["ready"])
        self.assertLessEqual(stops[0]["minutes"], 2)

    def test_crossing_and_full_map_keep_the_same_transport(self):
        self.zx.zones[4] = "Darkshore"
        h = dict(self.hub, zone_id=4, zone="Darkshore")
        self.zx.travel_minutes(self.pos, h, self.plan)
        brief = " ".join(self.plan.directions(h))
        full = " ".join(travel.describe(self.om, h["journey"], h["zone"]))
        self.assertIn("Take the boat", brief)
        self.assertIn("Auberdine", brief)
        self.assertIn("Auberdine", full)
        self.assertIn("yards", full)
        self.assertNotIn("yards", brief)

    def test_unmapped_zone_never_claims_a_planned_walk(self):
        self.zx.zones[4] = "Unknown"
        h = dict(self.hub, zone_id=4, zone="Unknown")
        with patch.object(travel, "plan") as search:
            self.assertEqual(self.zx.travel_minutes(self.pos, h, self.plan), self.zx.ZONE_CHANGE)
            self.assertFalse(self.plan.directions(h))
            search.assert_not_called()

    def stock(self, places, xp):
        """A reader with one quest for each of `places`."""
        zx = self.zx
        zx.instances, zx.parent, zx._needed_by = set(), {}, {}
        zx.records = {qid: dict(zone=place[0], name=str(qid), level=5, req=1) for qid, place in places.items()}
        zx.quests = lambda: []
        zx.open_quests = lambda *_: ({}, set())
        zx.xp_at = lambda qid, _: xp[qid]
        zx.quest_places = lambda qid: {"do": (*places[qid], ""), "end": None, "start": None}
        return zx

    def test_a_new_character_stays_in_their_zone(self):
        zx = self.stock({1: (1, 45, 60), 2: (2, 42, 50)}, {1: 400, 2: 700})
        for level, first in ((8, 1), (30, 2)):
            route = zx.plan_route("Mage", "Human", level, set(), {1, 2}, where=(1, 50.0, 50.0), journey=lambda *_: 2.0, time=routes.Time(stops=1))
            self.assertEqual(route["stops"][0]["zone_id"], first, level)

    def test_the_way_across_the_sea_is_never_guessed(self):
        self.zx.zones[4] = "Teldrassil"
        far, near = dict(self.hub, zone_id=4), dict(self.hub)
        for pos in (self.pos, (1, None, None)):
            self.assertIsNone(self.zx.travel_minutes(pos, far, lambda *_: None))
            self.assertEqual(self.zx.travel_minutes(pos, near, lambda *_: None), self.zx.ZONE_CHANGE)
        zx = self.stock({1: (1, 45, 60), 2: (4, 42, 50)}, {1: 100, 2: 9000})
        route = zx.plan_route("Mage", "Human", 30, set(), {1, 2}, where=self.pos)
        self.assertEqual([h["zone_id"] for h in route["stops"] + route["others"]], [1])

    def test_preparation_lists_a_task_across_the_sea_last_without_a_time(self):
        self.zx.zones[4] = "Teldrassil"
        tasks = [dict(id=n, name=str(n), level=5, zone_id=zone, where=(42, 50), xp=10, minutes=5, status="take", ready=False, upgrade=0,
                      hard=False, action="Do", **{"from": "", "to": ""}) for n, zone in ((1, 4), (2, 2))]
        route = self.zx.plan_route("Mage", "Human", 30, set(), set(), where=self.pos, tasks=tasks)
        self.assertEqual([h["travel"] for h in route["stops"]], [self.zx.ZONE_CHANGE, None])
        parts = []
        routeui.stops(parts, route, None, Mock(), print)
        self.assertIn("across the sea, travel time not known", "".join(p[0] for p in parts))

    def test_ten_starts_forced_fourth_then_suggested(self):
        zx = self.zx
        ids = set(range(1, 15))
        zx.instances, zx.parent, zx._needed_by = set(), {}, {}
        zx.records = {i: dict(zone=i, name=str(i), level=10) for i in ids}
        zx.quests = lambda: []
        zx.open_quests = lambda *_: ({}, set())
        zx.xp_at = lambda i, _: 1000 * (16 - i)
        zx.quest_places = lambda i: {"do": (i, 42, 50, ""), "end": None, "start": None}
        args = ("Mage", "Human", self.level, set(), ids)
        zx.raid_quests = {1: {"needs": "Molten Core"}}
        default = zx.plan_route(*args)
        self.assertEqual(zx.plan_route(*args, rewards={1: 999}), default)
        allowed = zx.plan_route(*args, rewards={1: 999}, lockouts={"Molten Core": 9999999999})
        self.assertEqual(allowed["stops"][0]["quests"][0]["upgrade"], 999)
        self.assertEqual(len(default["others"]), 10)
        self.assertEqual([h["zone_id"] for h in default["others"]], list(range(2, 12)))
        selected = default["others"][3]
        custom = zx.plan_route(*args, first=selected)
        self.assertTrue(custom["chosen"])
        self.assertEqual(custom["stops"][0]["key"], selected["key"])
        self.assertEqual(custom["stops"][1]["zone_id"], 1)
        self.assertNotIn(selected["key"], [h["key"] for h in custom["others"]])
        self.assertEqual(zx.plan_route(*args, first=None), default)
        self.assertEqual(zx.plan_route(*args, first=("gone", ())), default)
