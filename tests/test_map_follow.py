"""Drawer ownership and debounce without a Tk display or game installation."""
import unittest
from unittest.mock import Mock

from forever_app.maps.outdoor import MapFollower


class Timer:
    def __init__(self):
        self.jobs = {}

    def after(self, delay, callback):
        assert delay == 150
        self.jobs[callback] = callback
        return callback

    def after_cancel(self, job):
        del self.jobs[job]

    def tick(self):
        callbacks = list(self.jobs)
        self.jobs.clear()
        for callback in callbacks:
            callback()


class MapFollowTests(unittest.TestCase):
    def setUp(self):
        self.timer = Timer()
        self.map = (("outdoor", "Westfall", None, None, None, "zone"), "Map", Mock())
        self.stack = [self.map]
        self.nav = {"open": True, "stack": self.stack}
        self.draw = Mock()
        self.follow = MapFollower(self.timer, self.nav, self.draw)

    def test_only_last_row_draws(self):
        for zone in ("Duskwood", "Redridge Mountains", "Elwynn Forest"):
            self.follow.select("zone", zone)
        self.assertEqual(len(self.timer.jobs), 1)
        self.draw.assert_not_called()
        self.timer.tick()
        self.draw.assert_called_once_with(zone="Elwynn Forest", who=None, follow="zone")

    def test_return_to_current_or_empty_cancels_pending(self):
        for zone in (None, "Westfall"):
            self.follow.select("zone", "Duskwood")
            self.follow.select("zone", zone)
            self.timer.tick()
        self.draw.assert_not_called()

    def test_non_list_map_and_other_list_do_not_follow(self):
        self.follow.select("instance", "Wailing Caverns")
        self.stack[-1] = (self.map[0][:-1], "Linked map", Mock())
        self.follow.select("zone", "Duskwood")
        self.timer.tick()
        self.draw.assert_not_called()

    def test_navigation_invalidates_late_callback_even_for_identical_key(self):
        detail = (("quest", 1), "Quest", Mock())
        for stack in ([], [detail], [self.map, detail], [tuple(list(self.map))]):
            self.stack[:] = [self.map]
            self.follow.select("zone", "Duskwood")
            self.stack[:] = stack
            self.timer.tick()
        self.draw.assert_not_called()

    def test_closed_drawer_and_back(self):
        self.follow.select("zone", "Duskwood")
        self.nav["open"] = False
        self.timer.tick()
        self.draw.assert_not_called()
        self.nav["open"] = True
        self.stack.append((("item", 1), "Item", Mock()))
        self.follow.select("zone", "Duskwood")
        self.timer.tick()
        self.draw.assert_not_called()
        self.stack.pop()
        self.follow.select("zone", "Duskwood")
        self.timer.tick()
        self.draw.assert_called_once()

    def test_new_instance_keeps_directions_but_recalculates_entrance(self):
        who = object()
        self.stack[-1] = (("outdoor", None, "Barrow Deeps", who, 2, "instance"), "Map", Mock())
        self.follow.select("instance", "Barrow Deeps")
        self.timer.tick()
        self.draw.assert_not_called()
        self.follow.select("instance", "Hyjal Summit")
        self.follow.select("zone", "Duskwood")
        self.timer.tick()
        self.draw.assert_called_once_with(instance="Hyjal Summit", who=who, follow="instance")
