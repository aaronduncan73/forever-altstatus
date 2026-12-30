"""Dragging a walk to another way: the planning, the history and the mouse."""
from concurrent.futures import Future
import math
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from forever_app.maps import mapview, travel
from forever_altstatus.journeys import edits
from forever_altstatus.journeys.edits import Editor, Problem, Trip
from forever_ui.route_edit import WalkBar, WalkEdit, WalkLayer
from forever_ui.visits import Visit
from forever_app.quests.zonemaps import ZoneMaps

try:
    from PIL import Image
except ImportError:
    Image = None

START, GOAL = (0, 0), (0, 1000)
BOUNDS = 0, -500, -100, 700, 1100


def network(closed=()):
    """A path straight over the hills, a road round them at X 300 and an island at X 600."""
    spots = {1: START, 2: (0, 500), 3: GOAL, 4: (300, 0), 5: (300, 500), 6: (300, 1000), 7: (600, 0), 8: (600, 300)}
    edges = [(1, 2, 1.0), (2, 3, 1.0), (1, 4, .8), (4, 5, .8), (5, 6, .8), (6, 3, .8), (7, 8, 1.0)]
    X, Y = ([None] + [spots[i][axis] for i in range(1, 9)] for axis in (0, 1))
    return travel.WalkNet(X, Y, [(a, b, math.dist(spots[a], spots[b]), rate*math.dist(spots[a], spots[b]), 15)
                                 for a, b, rate in edges if (a, b) not in closed])


def journey(net, earlier=()):
    yards, path = net.route(3, START, GOAL)
    walk = dict(kind="walk", start=(0, *START), end=(0, *GOAL), yards=yards, path=path, seconds=yards/7)
    legs = [*earlier, walk]
    return dict(legs=legs, seconds=sum(leg["seconds"] for leg in legs), speed=7, kinds={})


class Planning(unittest.TestCase):
    def setUp(self):
        self.net = network()
        self.flight = dict(kind="fly", seconds=100, yards=5000)
        self.journey = journey(self.net, [self.flight])
        self.editor = Editor(self.journey, self.net, 1)

    def test_a_dropped_point_is_followed_and_the_rest_stays(self):
        plan = self.editor.solve(Trip(((310, 400),)))
        self.assertEqual(plan.trip.points, ((300, 400),))       # on the road, not where it was dropped
        self.assertEqual(plan.journey["legs"][-1]["yards"], 1600)
        self.assertEqual(plan.journey["seconds"], 100 + 1600/7)
        self.assertIs(plan.journey["legs"][0], self.flight)
        self.assertEqual(self.journey["legs"][-1]["yards"], 1000)       # the planned journey is untouched
        moved = self.editor.solve(plan.trip.insert(1, (300, 900)))
        self.assertEqual(moved.trip.points[0], plan.trip.points[0])
        self.assertIs(moved.pieces[0], plan.pieces[0])
        self.assertEqual(self.editor.solve(moved.trip.remove(0)).trip.points, ((300, 900),))

    def test_no_line_is_drawn_through_blocked_ground(self):
        for point, words in (((600, 100), "No way on foot"), ((-400, 500), "No known path")):
            with self.assertRaisesRegex(Problem, words):
                self.editor.solve(Trip((point,)))

    def test_preferring_roads_is_a_choice_and_never_time(self):
        net = self.net          # hills dear enough that the road nearly wins already
        net.C = net.P = [length*(.8 if cost < length else 1.2) for cost, length in zip(net.C, net.L)]
        editor = Editor(journey(net), net, 1)
        self.assertEqual(editor.solve(Trip()).journey["legs"][-1]["yards"], 1000)
        plan = editor.solve(Trip(roads=True))
        self.assertEqual(plan.journey["legs"][-1]["yards"], 1600)
        self.assertEqual(plan.journey["seconds"], 1600/7)

    def test_a_useful_shortcut_is_kept_when_roads_are_preferred(self):
        self.assertEqual(self.editor.solve(Trip(roads=True)).journey["legs"][-1]["yards"], 1000)

    def test_city_streets_are_not_priced_as_open_ground(self):
        dear = edits._dearer(self.net, streets=1)
        self.assertEqual(dear.P[0], self.net.C[0]*edits.OFF_ROAD)
        self.assertEqual(dear.P[1:], self.net.C[1:])

    def test_only_a_walk_on_known_paths_can_be_changed(self):
        for legs in ([], [self.flight], [dict(kind="walk", yards=5)]):
            self.assertIsNone(edits.last_walk(dict(legs=legs)))
        self.assertIsNone(edits.last_walk(None))


class Edited(unittest.TestCase):
    """A walk whose work waits until the test finishes it."""

    def setUp(self):
        self.jobs, self.kept, self.open = [], [], True
        self.edit = self.make(network())

    def make(self, net):
        return WalkEdit(Editor(journey(net), net, 1), lambda work, done: self.jobs.append((work, done)),
                        lambda: self.open, self.kept.append)

    def finish(self):
        work, done = self.jobs.pop(0)
        done(work())


class History(Edited):
    def test_undo_reset_and_failure(self):
        edit = self.edit
        edit.change(Trip(((300, 400),)), 0)
        self.assertTrue(edit.busy)
        self.finish()
        self.assertIn("1,600 yards", edit.message)
        self.assertIn("86 s longer than before", edit.message)
        first = edit.plan
        edit.change(first.trip.insert(1, (600, 100)))
        self.finish()
        self.assertIs(edit.plan, first)
        self.assertIn("The walk is unchanged.", edit.message)
        edit.reset()
        self.assertEqual(edit.plan.trip, Trip())
        edit.undo()
        self.assertIs(edit.plan, first)
        edit.undo()
        self.assertEqual((edit.plan.trip, edit.before), (Trip(), []))
        self.assertEqual(self.kept[-1], Trip())

    def test_late_results_never_replace_the_current_walk(self):
        edit = self.edit
        edit.change(Trip(((300, 400),)))
        edit.change(Trip(((300, 700),)))
        self.finish()
        self.assertEqual(edit.plan.trip, Trip())
        self.finish()
        self.assertEqual(edit.points, ((300, 700),))
        edit.change(Trip(((300, 100),)))
        edit.hold()                             # another drag has begun
        self.finish()
        self.assertEqual(edit.points, ((300, 700),))

    def test_nothing_is_worked_out_for_an_old_map(self):
        self.open = False
        self.edit.change(Trip(((300, 400),)))
        self.assertEqual(self.jobs, [])
        self.assertIn("Open the map again", self.edit.message)

    def test_a_late_result_for_a_closed_map_is_dropped(self):
        jobs, timers, visit = [], [], Visit()
        maps = SimpleNamespace(map_worker=Mock(submit=lambda run: jobs.append((Future(), run)) or jobs[-1][0]),
                               app=SimpleNamespace(callbacks=Mock(after=lambda _ms, fn: timers.append(fn))))
        self.edit.submit = lambda work, done: ZoneMaps.map_task(maps, work, done, visit)
        self.edit.change(Trip(((300, 400),)))
        jobs[0][0].set_result(jobs[0][1]())
        visit.end()
        timers[0]()
        self.assertEqual(self.edit.plan.trip, Trip())


@unittest.skipUnless(Image, "needs Pillow")
class Mouse(Edited):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        self.addCleanup(self.root.destroy)
        super().setUp()
        self.box = [0, 0, 600, 600]

    def layer(self):
        canvas = tk.Canvas(self.root, width=600, height=600)
        canvas.pack()
        layer = WalkLayer(canvas, self.edit, BOUNDS, lambda: self.box)
        layer.draw()
        return layer

    def drag(self, layer, start, end, let_go=True):
        at = SimpleNamespace
        used = layer.press(at(x=start[0], y=start[1]))
        layer.drag(at(x=end[0], y=end[1]))
        if let_go:
            layer.release(at(x=end[0], y=end[1]))
        return used

    def test_drag_the_line_then_its_handle_at_any_zoom(self):
        layer = self.layer()
        self.assertFalse(self.drag(layer, (20, 20), (90, 90)))       # empty ground stays with the map
        self.assertEqual(self.jobs, [])
        self.assertTrue(self.drag(layer, layer.place((0, 400)), layer.place((290, 400))))
        self.finish()
        self.assertEqual([round(v) for v in self.edit.points[0]], [300, 400])
        self.box[:] = -300, -100, 1800, 1800
        self.drag(layer, layer.place((300, 700)), layer.place((310, 900)))
        self.finish()
        self.drag(layer, layer.place(self.edit.points[0]), layer.place((300, 200)))
        self.finish()
        self.assertEqual([[round(v) for v in p] for p in self.edit.points], [[300, 200], [300, 900]])
        self.edit.undo()
        self.assertEqual(round(self.edit.points[0][1]), 400)

    def test_a_click_selects_and_escape_gives_up_the_drag(self):
        layer = self.layer()
        bar = WalkBar(self.root, self.edit)
        self.edit.change(Trip(((300, 400),)))
        self.finish()
        spot = layer.place(self.edit.points[0])
        self.drag(layer, spot, (spot[0]+2, spot[1]))
        self.assertEqual((self.jobs, self.edit.selected), ([], 0))
        self.assertFalse(layer.cancel())
        self.drag(layer, spot, (spot[0]+50, spot[1]), let_go=False)
        self.assertTrue(layer.canvas.find_withtag("preview"))
        self.assertTrue(layer.cancel())
        self.assertFalse(layer.canvas.find_withtag("preview"))
        bar.buttons["Remove waypoint"].invoke()
        self.finish()
        self.assertEqual(self.edit.points, ())
        bar.buttons["Add waypoint"].invoke()
        click = SimpleNamespace(x=layer.place((300, 600))[0], y=layer.place((300, 600))[1])
        self.assertTrue(layer.press(click) and layer.release(click))
        self.finish()
        self.assertEqual([round(v) for v in self.edit.points[0]], [300, 600])
        bar.destroy()
        self.assertEqual(len(self.edit.listeners), 1)

    def test_large_map_shares_the_walk_and_still_pans_and_copies(self):
        image = Image.new("RGB", (600, 600))
        image.info["bounds"] = BOUNDS
        self.root.geometry("700x700")
        self.root.update()
        view = mapview.LargeMap(self.root, "Hills", lambda done, _visit: None, walk=self.edit)
        self.root.update()
        view.loaded((image, (0, 0, 1, 1), None))
        at, layer = SimpleNamespace, view.layer.layers[-1]
        x, y = layer.place((0, 400))
        view.start(at(x=x, y=y))
        with patch.object(view, "clipboard_append") as copied:
            view.release(at(x=x, y=y))
        copied.assert_called_once()                     # a plain click, even on the walk
        view.panning = True
        left = view.box[0]
        view.start(at(x=x, y=y))
        view.drag(at(x=x+30, y=y))
        view.release(at(x=x+30, y=y))
        self.assertEqual((view.box[0], self.jobs), (left + 30, []))
        view.panning = False
        x, y = layer.place((0, 400))
        view.start(at(x=x, y=y))
        view.drag(at(x=x, y=y-60))
        view.escape(None)
        self.assertIs(self.root._large_map, view)       # the first Escape only ends the drag
        view.escape(None)
        self.assertIsNone(self.root._large_map)
        self.assertEqual(self.edit.listeners, {})


if __name__ == "__main__":
    unittest.main()
