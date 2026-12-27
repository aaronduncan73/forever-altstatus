"""Default route behaviour. Set FDJ_DIR to run the optional installed-addon check."""
import math
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from forever_app.dungeons import journal, routeorder as ro, strategies
from forever_app.saved import addonsource


class Defaults(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(ro.label(True), "Default (authored by the Journal)")
        self.assertEqual(ro.label(False), "Default (estimated)")
        self.assertEqual(ro.label(True, True), "Default (estimated)")

    def test_order_preserves_unknowns_spots_and_transitions(self):
        pins = [(0, 0, "First"), (1, 1, "Second"), (1, 0, "First"), (0, 1, "Third")]
        start, end = [(.1, .1, "Entrance")], [(.9, .9, "To floor 2")]
        with patch.dict(ro.ORDER, {"Hall": {1: ["Second", "Unmatched"]}}), \
                patch.object(ro, "RETURN", {("Hall", 1)}):
            want = [pins[1], pins[0], pins[2], pins[3]]
            self.assertEqual(ro.visits("Hall", 1, start, pins), start + want + start)
            self.assertEqual(ro.visits("Hall", 1, [], pins), want)
            self.assertEqual(ro.visits("Hall", 1, start, pins, end), start + want + end)
            self.assertEqual(ro.visits("Hall", 2, [], pins), pins)

    def test_atlas_uses_own_pins_and_game_uses_matched_floor(self):
        key = ro.floor_key("atlas", 1, {})
        pins = [(1, 1, "3 Relic Guardian"), (0, 1, "4 Highland Horror")]
        self.assertEqual(ro.visits(ro.SITE, key, [], pins), pins[::-1])
        self.assertIsNone(ro.recorded(ro.SITE, "atlas", 1, pins))
        self.assertEqual(ro.floor_key("game", 4, {"journal_floor": 2}), 2)
        self.assertIsNone(ro.floor_key("game", 1, {}))

    def test_changed_map_falls_back_to_tracing(self):
        stops = [(0, 0, x) for x in ["Entrance", *ro.LOOP, "Entrance"]]
        self.assertIsNone(ro.recorded(ro.SITE, "journal", 1, stops))
        self.assertIsNone(ro.recorded(ro.SITE, "journal", 1, stops[1:]))

    def test_pins_off_the_path(self):
        pins = [(.6, .2, "22 The Black Forge"), (.4, .4, "16 Ambassador Flamelash"),
                (.4, .3, "17 Panzor the Invincible (Rare, Wanders)"), (.2, .9, "24 Overmaster Pyron")]
        got = [p[2][:2] for p in ro.visits("Blackrock Depths", "atlas:1", [], pins)]
        self.assertEqual(got, ["24", "16", "17"])

    def test_known_turns_replace_a_stray_leg_until_a_pin_moves(self):
        stops = [(.355, .160, "Entrance"), (.356, .715, "Tidemistress Ca'zass"), (.643, .339, "Overseer Wrex")]
        legs = [([(0, 0), (1, 1)], False)] * 2
        got = ro.with_turns("Alcaz Prison", 1, stops, legs)
        self.assertEqual(got[0], ([(.355, .160), (.356, .715)], True))
        self.assertEqual(got[1], ([(.356, .715), (.355, .340), (.643, .339)], True))
        moved = [*stops[:2], (.70, .339, "Overseer Wrex")]
        self.assertEqual(ro.with_turns("Alcaz Prison", 1, moved, legs)[1], legs[1])
        self.assertEqual(ro.with_turns("Alcaz Prison", None, stops, legs), legs)

    def test_known_turns_follow_the_order(self):
        for (name, key), rows in ro.TURNS.items():
            for start, a, end, b, turns in rows:
                with self.subTest(name=name, key=key, start=start):
                    self.assertTrue(all(0 <= v <= 1 for p in (a, *turns, b) for v in p))
                    self.assertFalse({start, end} & ro.ASIDE.get((name, key), set()))

    def test_installed_excavation(self):
        folder = Path(os.environ.get("FDJ_DIR", addonsource.FOLDER))
        if not (folder / "Data" / "Dungeons.lua").is_file():
            self.skipTest("Set FDJ_DIR to the installed ForeverDungeonJournal directory")
        j = journal.Journal(str(folder))
        j.chosen = {ro.SITE: "journal"}
        self.assertEqual(j.source(ro.SITE), "journal")
        self.assertTrue(Path(j.floors(ro.SITE)[0]["file"]).is_file())
        stops = j.stops(ro.SITE, 1)
        order = ["Saltspine", "Shadetooth", "Highland Horror", "Relic Guardian"]
        self.assertEqual([s[2] for s in stops], ["Entrance", *order, "Entrance"])
        self.assertEqual(strategies.boss_order(j, ro.SITE, []), order)
        legs = j.route(ro.SITE, 1)
        self.assertEqual(len(legs), 5)
        self.assertEqual([p[-1] for p, ok in legs if ok], [s[:2] for s in stops[1:]])
        self.assert_recorded_length(legs)

    def test_original_excavation_walk(self):
        points = [(.886, .258), (.555, .361), (.301, .494), (.087, .415), (.326, .686), (.886, .258)]
        stops = [(x, y, label) for (x, y), label in zip(points, ["Entrance", *ro.LOOP, "Entrance"])]
        legs = ro.recorded(ro.SITE, "journal", 1, stops)
        self.assertEqual([p[-1] for p, ok in legs if ok], points[1:])
        self.assert_recorded_length(legs)
        stops[4] = (.357215, .684877, "Relic Guardian")
        legs = ro.recorded(ro.SITE, "journal", 1, stops)
        self.assert_recorded_length(legs)
        self.assertEqual([p[-1] for p, ok in legs if ok], [s[:2] for s in stops[1:]])
        stops[4] = (.41, .684877, "Relic Guardian")
        self.assertIsNone(ro.recorded(ro.SITE, "journal", 1, stops))
        stops[4] = (.357215, .684877, "Relic Guardian")
        stops[1] = (.58, .361, "Saltspine")
        self.assertIsNone(ro.recorded(ro.SITE, "journal", 1, stops))

    def assert_recorded_length(self, legs):
        distance = sum(math.hypot((a-c)*1024, (b-d)*683) for pts, _ in legs
                       for (a, b), (c, d) in zip(pts, pts[1:]))
        self.assertLessEqual(distance, 2066 * 1.05)

    def test_reviewed_orders_are_sourced_and_unambiguous(self):
        self.assertEqual(set(ro.ORDER), set(ro.SOURCES))
        for name, floors in ro.ORDER.items():
            self.assertTrue(ro.SOURCES[name].startswith("https://"))
            for key, names in floors.items():
                with self.subTest(name=name, floor=key):
                    self.assertTrue(names)
                    self.assertEqual(len(names), len(set(names)))
                    self.assertTrue(all(n.strip() == n and n for n in names))

    def test_projected_and_numbered_maps_have_independent_orders(self):
        name = "Hall of Thanes"
        pins = [(0, 0, "3 Magmatus"), (1, 1, "2 Plunder")]
        self.assertEqual(ro.visits(name, "atlas:1", [], pins), pins)
        self.assertEqual(ro.visits(name, "atlas:1", [], pins[::-1]), pins)
        self.assertEqual(ro.visits(name, 1, [], pins[::-1]), pins[::-1])
        key = ro.floor_key("game", 7, {"journal_floor": 2})
        order = ro.arrange("Shadowfang Keep", key, ["Deathsworn Captain", "Odo the Blindwatcher"], str)
        self.assertEqual(order, ["Odo the Blindwatcher", "Deathsworn Captain"])

    def test_suggestions_do_not_reorder_a_personal_walk(self):
        name = "Dire Maul: East"
        j = journal.Journal("")
        j.chosen = {name: "journal"}
        pins = [dict(name="Zevrim Thornhoof", x=.2, y=.5, floor=2),
                dict(name="Hydrospawn", x=.8, y=.5, floor=2)]
        j.maps[name] = dict(floors=[{}, {"file": "second.png"}], bosses=pins)
        self.assertEqual([s[2] for s in j.stops(name, 2)], ["Hydrospawn", "Zevrim Thornhoof"])
        route = {"2": [[.2, .5], [.8, .5]]}
        self.assertEqual(strategies.boss_order(j, name, [], route), ["Zevrim Thornhoof", "Hydrospawn"])
        self.assertEqual(route, {"2": [[.2, .5], [.8, .5]]})
