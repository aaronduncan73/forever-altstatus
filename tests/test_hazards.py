"""Hazards and saved journeys: what a rule closes, for whom, and what is kept on disk."""
from dataclasses import replace
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from forever_app.maps import maprules, travel, walknet
from forever_altstatus.journeys import book
from forever_altstatus.journeys.book import Book, Named
from forever_altstatus.journeys.edits import Editor, Problem, Trip, approach
from forever_altstatus.journeys.hazards import AREA, BLOCK, CIRCLE, LINE, PREFER, STRONG, Guard, Rule, levels
from forever_ui.hazard_edit import HazardEdit, HazardLayer, HazardPanel
from tests.test_route_edit import BOUNDS, GOAL, START, journey, network

HILL = Rule("hill", "Ogres", CIRCLE, 0, ((0, 500),), 60)           # on the straight path, clear of the road
CLIFF = Rule("cliff", "Cliff", LINE, 0, ((-50, 400), (50, 400)), strength=BLOCK)     # across the path only


def guarded(*rules, net=None, leaving=()):
    return walknet.guarded({0: net or network()}, {0: Guard(tuple(rules), frozenset(leaving))})


def walked(nets, start=START, goal=GOAL):
    found = nets[0].route(3, start, goal)
    return found and round(found[0])


def planned(nets, start=START, goal=GOAL):
    om = SimpleNamespace(docks={3: []}, stops={}, landings={}, travel={}, schedule={}, paths=(), times={},
                         flight_points=lambda side: ())
    return travel.plan(om, (0, *start), (0, *goal), nets=nets)


class Rules(unittest.TestCase):
    def test_level_ranges(self):
        rule = replace(HILL, levels=levels("40", 50))
        self.assertEqual([rule.state(v)[0] for v in (39, 40, 45, 50, 51)], [False, True, True, True, False])
        self.assertTrue(replace(HILL, levels=levels(20, 20)).state(20)[0])
        self.assertFalse(replace(HILL, levels=levels(1, 20)).state(21)[0])
        self.assertIsNone(rule.state(None)[0])
        self.assertTrue(HILL.state(None)[0])
        self.assertFalse(replace(HILL, on=False).state(40)[0])
        self.assertIsNone(levels("", " "))
        for low, high in ((50, 40), (0, 5), (5, 61), ("x", 5), (5, ""), (1.5, 3)):
            with self.assertRaises(ValueError):
                levels(low, high)

    def test_a_piece_with_both_ends_outside_cannot_pass_through(self):
        for rule in (replace(HILL, strength=BLOCK),
                     Rule("a", "Square", AREA, 0, ((-60, 440), (60, 440), (60, 560), (-60, 560)), strength=BLOCK)):
            guard = Guard((rule,))
            self.assertIsNone(guard.toll((0, 0), (0, 1000)))
            self.assertEqual(guard.toll((300, 0), (300, 1000)), 0)
            self.assertEqual(guard.toll((0, 0), (0, 430)), 0)

    def test_a_barrier_closes_the_marked_direction(self):
        right_to_left = replace(CLIFF, way=-1)
        self.assertEqual([Guard((r,)).toll(*ends) is None for r in (CLIFF, right_to_left, right_to_left.reverse())
                          for ends in (((0, 300), (0, 500)), ((0, 500), (0, 300)))],
                         [True, True, True, False, False, True])

    def test_a_point_on_the_barrier_is_crossed_once(self):
        there, back = ((0, 300), (0, 400), (0, 500)), ((0, 500), (0, 400), (0, 300))
        guard = Guard((replace(CLIFF, strength=STRONG),))
        self.assertEqual((guard.along(there), guard.along(back)), (600, 600))


class Walking(unittest.TestCase):
    def test_a_soft_rule_favours_the_detour_and_never_changes_yards(self):
        self.assertEqual(walked(guarded(HILL)), 1600)
        self.assertEqual(walked(guarded(replace(HILL, strength=PREFER))), 1000)      # not worth the way round
        self.assertEqual(walked(guarded()), 1000)
        only = network(closed={(4, 5)})             # no road: the soft rule still lets it through
        self.assertEqual(walked(guarded(HILL, net=only)), 1000)
        self.assertIsNone(walked(guarded(replace(HILL, strength=BLOCK), net=only)))

    def test_the_part_of_a_path_before_a_barrier_stays_open(self):
        nets = guarded(CLIFF)
        self.assertEqual(walked(nets), 1600)
        self.assertEqual(walked(nets, START, (0, 380)), 380)
        self.assertEqual(walked(nets, (0, 300), (0, 420)), 300 + 1600 + 580)

    def test_one_way_cliffs_hold_in_the_whole_plan(self):
        down = replace(CLIFF, way=-1)
        for nets, out, home in ((guarded(down), 1600, 1000), (guarded(down.reverse()), 1000, 1600)):
            for a, b, yards in ((START, GOAL, out), (GOAL, START, home)):
                self.assertEqual(walked(nets, a, b), yards)
                self.assertEqual(round(planned(nets, a, b)["legs"][-1]["yards"]), yards)

    def test_a_gap_between_two_barriers_is_the_only_way(self):
        left = Rule("l", "West cliff", LINE, 0, ((-900, 400), (-20, 400)), strength=BLOCK)
        right = Rule("r", "East cliff", LINE, 0, ((20, 400), (900, 400)), strength=BLOCK)
        self.assertEqual(walked(guarded(left, right)), 1000)
        self.assertIsNone(walked(guarded(left, right, CLIFF)))
        self.assertIsNone(planned(guarded(left, right, CLIFF)))         # nor on a straight guess
        self.assertEqual(walked(guarded(left, right, replace(CLIFF, on=True, strength=PREFER))), 1000)

    def test_getting_to_the_network_respects_barriers(self):
        wall = Rule("w", "Wall", LINE, 0, ((-20, -500), (-20, 1500)), strength=BLOCK)
        self.assertIsNone(walked(guarded(wall), (-40, 100)))
        self.assertIsNone(planned(guarded(wall), (-40, 100)))
        self.assertIsNotNone(walked(guarded(replace(wall, way=-1)), (-40, 100)) or
                             walked(guarded(replace(wall, way=1)), (-40, 100)))

    def test_leaving_a_closed_area_is_a_choice_and_only_outwards(self):
        town = Rule("town", "Town", CIRCLE, 0, (START,), 100, BLOCK)
        self.assertIsNone(planned(guarded(town)))
        nets = guarded(town, leaving={"town"})
        self.assertEqual(round(planned(nets)["legs"][-1]["yards"]), 1000)
        self.assertIsNone(planned(nets, GOAL, START))

    def test_the_edge_of_a_closed_destination(self):
        nets = guarded(Rule("camp", "Camp", CIRCLE, 0, (GOAL,), 100, BLOCK))
        spot = approach(nets[0], 3, GOAL)
        self.assertAlmostEqual(math.dist(spot, GOAL), 101, delta=1)
        self.assertEqual(round(planned(nets, START, spot)["legs"][-1]["yards"]), round(math.dist(START, spot)))

    def test_waypoints_and_closed_ways_name_the_rule(self):
        closed = replace(HILL, strength=BLOCK)
        net = guarded(closed)[0]
        editor = Editor(journey(net), net, 3)
        with self.assertRaisesRegex(Problem, "inside “Ogres”"):
            editor.solve(Trip(((0, 500),)))
        net = guarded(CLIFF, net=network(closed={(4, 5)}))[0]
        editor = Editor(journey(network()), net, 3)
        with self.assertRaisesRegex(Problem, "“Cliff” closes the way"):
            editor.solve(Trip(((0, 700),)))

    def test_city_streets_keep_to_the_rules(self):
        nets = travel.walknets(None)
        if 0 not in nets or not nets[0].cities:
            self.skipTest("no recorded streets")
        a, b = (travel.to_world(1453, x/100, y/100) for x, y in ((62, 72), (50, 50)))
        length, path = nets[0].route(3, a[1:], b[1:])
        spot = path[len(path)//2]
        rule = Rule("s", "Street", CIRCLE, 0, (spot,), 15, BLOCK)
        net = walknet.guarded(nets, {0: Guard((rule,))})[0]
        around = net.route(3, a[1:], b[1:])
        self.assertGreater(around[0], length)
        self.assertEqual(net.guard.along(around[1]), 0)
        self.assertEqual(nets[0].route(3, a[1:], b[1:])[0], length)       # the shared network is untouched


class Stored(unittest.TestCase):
    def setUp(self):
        self.book = Book((replace(HILL, levels=(30, 40)), replace(CLIFF, way=1)),
                         (Named("n", "Down the cliff", (0, *START), (0, *GOAL), "Here", "There",
                                ((300.0, 400.0),), True, 12, "Mind the ogres", (HILL,)),))

    def test_round_trip_and_reverse(self):
        doc = json.loads(json.dumps(book.document(self.book)))
        self.assertEqual(book.parse(doc), self.book)
        there = self.book.journeys[0]
        back = there.back()
        self.assertEqual((back.start, back.end, back.start_name), (there.end, there.start, "There"))
        self.assertNotEqual(back.id, there.id)
        self.assertEqual(len(self.book.put("journeys", back).drop("journeys", "n").journeys), 1)

    def test_bad_files_are_refused(self):
        for path, value in ((("version",), 3), (("hazards", 0, "levels"), [40, 30]), (("hazards", 0, "radius"), 0),
                            (("hazards", 0, "points"), [[1, float("inf")]]), (("hazards", 0, "way"), 1),
                            (("hazards", 1, "id"), "hill"), (("hazards", 1, "points"), [[0, 0]]),
                            (("journeys", 0, "end"), [1, 0, 0]), (("journeys", 0, "quest"), "12")):
            doc = json.loads(json.dumps(book.document(self.book)))
            at = doc
            for key in path[:-1]:
                at = at[key]
            at[path[-1]] = value
            with self.subTest(path), self.assertRaises(ValueError):
                book.parse(doc)

    def test_saving_reopening_and_a_damaged_file(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(maprules.ownfiles, "HERE", folder), \
                patch.object(maprules.errlog, "note"):
            app = SimpleNamespace(commands=Mock(), saving=SimpleNamespace(persist=lambda _label, data, write: write(data)))
            rules = maprules.MapRules()
            rules.app = app
            rules.load_rules()
            self.assertEqual(rules.book, Book())
            self.assertTrue(rules.keep_book(self.book))
            self.assertEqual(maprules.load(folder), self.book)
            path = Path(folder) / book.FILE
            path.write_text("{broken")
            self.assertEqual(maprules.load(folder), Book())
            self.assertEqual(path.with_suffix(".damaged.json").read_text(), "{broken")

    def test_who_a_rule_applies_to(self):
        rules = maprules.MapRules()
        rules.book, rules.allowed = self.book, {"trip": maprules.Allowed(frozenset({"hill"}))}
        self.assertEqual([r.id for r in rules.guards(35)[0].rules], ["hill", "cliff"])
        self.assertEqual([r.id for r in rules.guards(41)[0].rules], ["cliff"])
        self.assertEqual([r.id for r in rules.guards(None)[0].rules], ["cliff"])
        self.assertIn("“Ogres”", rules.unchecked({})[0][0])
        self.assertEqual(rules.unchecked({"level": 35}), [])
        self.assertEqual(rules.guards(35, "trip")[0].leaving, {"hill"})
        self.assertEqual(rules.guards(35, "other")[0].leaving, frozenset())
        self.assertEqual(rules.guards(35, rules=()), {})

    def test_a_saved_walk_starts_where_it_was_saved(self):
        rules, named = maprules.MapRules(), self.book.journeys[0]
        nets = {0: network()}
        om = SimpleNamespace(docks={3: []}, stops={}, landings={}, travel={}, schedule={}, paths=(), times={},
                             flight_points=lambda side: ())

        def plan(start, goal):
            return travel.plan(om, start, goal, level=1, nets=nets)

        near = rules.saved_route(om, named, (0, 5, 5), plan, nets, 3, 7)
        self.assertEqual([leg["yards"] for leg in near["legs"]], [1000])
        far = rules.saved_route(om, named, (0, 300, 0), plan, nets, 3, 7)
        self.assertEqual([round(leg["yards"]) for leg in far["legs"]], [300, 1000])
        self.assertEqual(far["legs"][0]["to"], "Here")
        self.assertAlmostEqual(far["seconds"], 1300/7)


class Drawing(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as err:
            self.skipTest(str(err))
        self.addCleanup(self.root.destroy)
        self.saved, self.deleted = Mock(), Mock()
        self.edit = HazardEdit(0, (HILL,), 35, self.saved, self.deleted)
        self.canvas = tk.Canvas(self.root, width=600, height=600)
        self.layer = HazardLayer(self.canvas, self.edit, BOUNDS, lambda: (0, 0, 600, 600))

    def click(self, x, y, to=None):
        at = SimpleNamespace
        used = self.layer.press(at(x=x, y=y))
        if to:
            self.layer.drag(at(x=to[0], y=to[1]))
        self.layer.release(at(x=x, y=y) if not to else at(x=to[0], y=to[1]))
        return used

    def test_a_barrier_from_clicks_to_storage(self):
        self.assertFalse(self.click(10, 10))        # nothing is being drawn
        panel = HazardPanel(self.root, self.edit)
        self.edit.begin(LINE)
        self.click(100, 100)
        self.layer.double(None)
        self.assertIn("two points", self.edit.message)
        self.click(200, 100)
        self.layer.double(None)
        self.assertEqual(len(self.edit.draft.points), 2)
        self.click(200, 100, to=(300, 150))         # take hold of its corner
        self.assertEqual(self.edit.draft.points[1], tuple(round(v, 1) for v in self.layer.locate(300, 150)))
        panel.turn(1)
        self.assertTrue(self.canvas.find_withtag("hazard"))
        panel.low.set("5")
        panel.save()
        self.saved.assert_not_called()
        panel.high.set("9")
        panel.name.set("Ledge")
        panel.save()
        rule = self.saved.call_args[0][0]
        self.assertEqual((rule.name, rule.levels, rule.way, rule.strength), ("Ledge", (5, 9), 1, BLOCK))
        self.assertEqual(len(panel.list.get_children()), 2)

    def test_circles_cancel_and_delete(self):
        self.edit.begin(CIRCLE)
        self.click(300, 300, to=(301, 300))
        self.assertIsNone(self.edit.draft)          # too small to mean it
        self.click(300, 300, to=(360, 300))
        self.assertAlmostEqual(self.edit.draft.radius, 120, delta=1)
        self.assertTrue(self.layer.cancel())
        self.assertFalse(self.layer.cancel())
        self.edit.select("hill")
        self.edit.remove()
        self.deleted.assert_called_once_with(HILL)
        self.assertEqual(self.edit.rules, ())


if __name__ == "__main__":
    unittest.main()
