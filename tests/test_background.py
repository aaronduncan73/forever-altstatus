"""A started job always answers, on the window's side."""
import sys
import unittest
from unittest.mock import Mock, patch

from forever_altstatus import turns
from forever_app.program import background


class Inline:
    def __init__(self, target, daemon):
        self.start = target


@patch("forever_app.program.background.Thread", Inline)
class Jobs(unittest.TestCase):
    def test_a_result(self):
        window, done, dropped = Mock(), Mock(), Mock()
        background.start(window, lambda: 5, done, dropped=dropped)
        handler, value = window.post.call_args.args
        done.assert_not_called()                # only when the window gets to it
        self.assertEqual((handler, value), (done, 5))
        window.post.call_args.kwargs["on_drop"]()
        dropped.assert_called_once_with(5)

    @patch("forever_app.program.background.errlog.note")
    def test_a_failure_is_logged_and_told(self, note):
        window, failed = Mock(), Mock()
        background.start(window, lambda: 1 / 0, Mock(), failed)
        handler, error = window.post.call_args.args
        self.assertIs(handler, failed)
        self.assertIsInstance(error, ZeroDivisionError)
        note.assert_called_once_with()

    @patch("forever_app.program.background.errlog.note")
    def test_a_failure_nobody_waits_for(self, note):
        window = Mock()
        background.start(window, lambda: 1 / 0, Mock())
        window.post.assert_not_called()
        note.assert_called_once_with()


class Turns(unittest.TestCase):
    """How long a thread may go on while another one waits. The window is quick only beside short turns or beside a worker that rests."""

    def setUp(self):
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())
        sys.setswitchinterval(.0001)
        self.turns = background.Turns(.004)

    def turn(self):
        return round(sys.getswitchinterval() * 1000, 3)

    def test_long_only_while_every_worker_rests(self):
        with self.turns.at_work(rests=True):
            self.assertEqual(self.turn(), 4)
            with self.turns.at_work():
                self.assertEqual(self.turn(), .1)
                with self.turns.at_work(rests=True):
                    self.assertEqual(self.turn(), .1)
            self.assertEqual(self.turn(), 4)
        self.assertEqual(self.turn(), .1)

    def test_short_again_after_a_failure(self):
        with self.assertRaises(ValueError), self.turns.at_work(rests=True):
            raise ValueError
        self.assertEqual(self.turn(), .1)

    def test_another_change_meanwhile_stays(self):
        with self.turns.at_work(rests=True):
            sys.setswitchinterval(.005)
        self.assertEqual(self.turn(), 5)

    @patch("forever_app.program.background.Thread", Inline)
    def test_only_a_job_that_says_so_rests(self):
        seen = []

        def work():
            due = turns._mine.due
            seen.append((due is not None, self.turn()))
        with patch.object(background, "at_work", self.turns.at_work):
            background.start(Mock(), work, Mock())
            background.start(Mock(), work, Mock(), rests=True)
        self.assertEqual(seen, [(False, .1), (True, 4)])


class Rests(unittest.TestCase):
    def test_every_few_milliseconds_and_never_on_the_windows_own_thread(self):
        clock = [0.0]

        def work():
            for _ in range(10):
                clock[0] += .001
                turns.rest()
            return "made"
        with patch.object(turns, "WORK", .0025), patch.object(turns.time, "perf_counter", lambda: clock[0]), patch.object(turns.time, "sleep") as sleep:
            work()
            sleep.assert_not_called()
            self.assertEqual(turns.resting(work), "made")
            self.assertEqual(sleep.call_count, 3)                 # after 3, 6 and 9 ms
            sleep.reset_mock()
            work()
            sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
