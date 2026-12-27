"""Stops, bend handles, direction marks and route-local smoothing."""
from copy import deepcopy
import tempfile
import unittest
from unittest.mock import Mock

from forever_app.dungeons import dungeonshare as ds, floorpath, journal
from forever_app.dungeons.floorrender import FloorRender


class FloorPath(unittest.TestCase):
    def test_one_stroke_per_floor_and_only_arrival_arrows(self):
        tab = Mock()
        tab.app.layout.px.side_effect = int
        render = FloorRender(tab)
        render.planning = False
        render.entry = {"name": "Ada"}
        render.smooth = True
        render.enabled = {"route"}
        render.at = lambda x, y: (x*960, y*640)
        render.radius = 3
        render.journal = Mock()
        render.journal.floors.return_value = [{}, {}]
        render.journal.markers.return_value = {"bosses": [
            dict(name="Bram", floor=1, x=.4, y=.2)]}
        for floor in (1, 2):
            render.floor = floor
            render.canvas = Mock()
            render.stops = [(i/50, .2) for i in range(45)]
            render.legs = [(render.stops, True)]
            tab.routes.dj_edit.get.return_value = floor == 2
            render.path()
            render.canvas.create_line.assert_called_once()
            self.assertEqual(render.canvas.create_oval.call_count, 45 if floor == 2 else 0)
            tags = [c.kwargs["tags"] for c in render.canvas.create_polygon.call_args_list]
            self.assertEqual(tags.count("arrival"), 2 if floor == 1 else 1)
            self.assertIn("direction", tags)

    def test_spline_interpolates_even_repeated_knots(self):
        points = [(0, 0), (4, 8), (4, 8), (10, 0), (5, 15)]
        path = list(floorpath.spline(points, True))
        self.assertGreater(len(path), len(points))
        self.assertEqual([p for p, index in path if index is not None], points)
        self.assertEqual([p for p, _ in floorpath.spline(points, False)], points)

    def test_smoothing_stays_with_its_variant_and_old_notes_round_trip(self):
        old = {"routes": {"1": [[.2, .3], [.4, .5]]}}
        with tempfile.TemporaryDirectory() as folder:
            journal.save_notes(folder, {"Ada": old})
            self.assertEqual(journal.load_notes(folder), {"Ada": old})
            local = deepcopy(old)
            ds.set_smooth(local, True)
            ds.select_route_variant(local, "Bram")
            self.assertFalse(ds.smooth(local))
            journal.save_notes(folder, {"Ada": local})
            local = journal.load_notes(folder)["Ada"]
            ds.select_route_variant(local, "My route")
            self.assertTrue(ds.smooth(local))
            ds.set_smooth(local, False)
            self.assertNotIn("smooth", local)
