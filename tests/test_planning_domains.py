"""Behaviour at the boundary between the existing readers and planning code."""
import unittest
from unittest.mock import Mock

from forever_app.equipment import gearplan
from forever_altstatus.quests import ranking
from tests.drawn import draw_map


class RoutePlanning(unittest.TestCase):
    def setUp(self):
        reader = self.reader = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        reader.instances, reader.parent = set(), {}
        reader.zones = {1: "First", 2: "Second", 3: "Third"}
        reader.records = {
            i: dict(name=str(i), zone=i, level=14, req=1, pre_all=[], pre_any=[],
                    parent=None, start_with=None)
            for i in reader.zones}
        reader._quests = reader.records
        reader.open_quests = lambda *_: ({}, set(reader.records))
        reader.xp_at = lambda qid, _: 6000 // qid
        reader.quest_places = Mock(side_effect=lambda qid: {
            "start": (qid, 10, 10, "Giver"), "end": None, "do": None})

    def test_progress_and_location_cache_are_per_run(self):
        reader = self.reader
        reader.records[3]["pre_all"] = [1]
        reader.records[1]["exclusive"], reader.records[2]["exclusive"] = [2], [1]
        done, log = set(), set()
        result = reader.plan_route("Mage", "Human", 14, done, log)
        self.assertEqual([s["zone_id"] for s in result["stops"]], [1, 3])
        self.assertEqual(result["stops"][0]["unlocks"], [(3, "3")])
        self.assertEqual((done, log), (set(), set()))
        asked = reader.quest_places.call_count
        reader.plan_route("Mage", "Human", 14, done, log)
        self.assertEqual(reader.quest_places.call_count, 2 * asked)

    def test_alternatives_share_no_mutable_entries_with_later_stops(self):
        result = self.reader.plan_route("Mage", "Human", 14, set(), set())
        self.assertEqual(self.reader.quest_places.call_count, 3)
        alternative = result["others"][0]["quests"][0]
        later = result["stops"][1]["quests"][0]
        self.assertEqual(alternative, later)
        self.assertIsNot(alternative, later)

    def test_pickups_respect_conflicts_and_time_log_quests_are_retained(self):
        quests = [dict(id=i, status="log" if i == 1 else "take",
                       xp=600 * i, minutes=10) for i in range(1, 5)]
        selected = ranking.select_quests(quests, 20, lambda a, b: (a, b) == (4, 1))
        self.assertEqual([row["id"] for row in selected], [1, 3])
        self.assertEqual(ranking.select_quests(quests, 0, lambda *_: False), quests[:1])

    def test_scoring_bonus_is_not_displayed_as_earned_xp(self):
        quest = dict(xp=100, ready=True, minutes=1, upgrade=1)
        hub = dict(zone_id=1, quests=[quest] * 4)
        self.assertTrue(ranking.score_stop(hub, 55, 200, str))
        self.assertEqual(hub["minutes"], 5)
        self.assertEqual(hub["rate"], 400)
        self.assertEqual(hub["score"], 725)


class EquipmentComparison(unittest.TestCase):
    def test_place_ranking_precedes_display_cap(self):
        plan = gearplan.Planner.__new__(gearplan.Planner)
        capes = {1: ["Fine", "Back", "+5 Intellect"], 2: ["Plain", "Back", "+3 Intellect"]}
        found = {i: [dict(kind="dungeon", name=name)] for i, name in [(1, "A"), (2, "B")]}
        rows, places, _ = plan.upgrades("Mage", 20, "Frost", {}, capes, found, per_slot=1)
        self.assertEqual([row["item"] for row in rows], [1])
        self.assertEqual([place["name"] for place in places], ["A", "B"])

    def test_missing_main_hand_prevents_off_hand_recommendation(self):
        plan = gearplan.Planner.__new__(gearplan.Planner)
        tips = {9: ["Shield", "Off Hand", "Shield", "+8 Stamina"]}
        args = ("Warrior", 40, "Damage")
        self.assertTrue(plan.upgrades(*args, {}, tips, {9: []})[0])
        self.assertEqual(plan.upgrades(*args, {16: 88}, tips, {9: []})[0], [])
        self.assertEqual(plan.unknown_slots, [16])


class OutdoorDrawing(unittest.TestCase):
    def test_empty_journey_and_mutable_layer_selection(self):
        from forever_app.maps import outdoor, travel

        zone = outdoor.zone_id("Elwynn Forest")
        om = travel.OpenMap(None)
        selected = {"flights", "zones"}
        expected = draw_map(None, om, zone, 320, layers=frozenset(selected))
        actual = draw_map(None, om, zone, 320, journey={"legs": []}, layers=selected)
        self.assertEqual(actual.info, expected.info)
        self.assertEqual(actual.tobytes(), expected.tobytes())
        self.assertEqual(selected, {"flights", "zones"})

    def test_airship_destination_uses_route_endpoint(self):
        from forever_altstatus.maps.landmarks import dock_label

        om, zones = Mock(), Mock()
        om.place_name.return_value = "Nearest flight master"
        zones.zone_id.side_effect = {"East": 3, "West": 7}.get
        text = dock_label(om, zones, lambda *_: 7, "airship", "East - West", (1, 2, 3), (0, 2, 3))
        self.assertEqual(text, "Airship to East")


class JourneyTransfers(unittest.TestCase):
    def test_grid_matches_exhaustive_order_for_mixed_stops(self):
        import random
        from forever_altstatus.journeys.network import transfers, yards

        rng = random.Random(19)
        points = {("fad"[i % 3], i): (i % 2, rng.randint(-1400, 1400), rng.randint(-1400, 1400))
                  for i in range(150)}
        expected = []
        for src, a in points.items():
            if src[0] == "d":
                continue
            for dst, b in points.items():
                if dst != src and dst[0] != "a" and a[0] == b[0] and yards(a, b) < 700:
                    expected.append((src, dst))
        self.assertEqual(list(transfers(points, 700)), expected)

    def test_exact_limit_excluded_and_adjacent_negative_cell_included(self):
        from forever_altstatus.journeys.network import transfers

        points = {("a", 1): (0, -1, -1), ("d", 2): (0, 699, -1), ("d", 3): (0, 0, 0)}
        self.assertEqual(list(transfers(points, 700)), [(("a", 1), ("d", 3))])
