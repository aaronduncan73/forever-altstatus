"""A started job always answers, on the window's side."""
import unittest
from unittest.mock import Mock, patch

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


if __name__ == "__main__":
    unittest.main()
