import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from forever_app.characters.alerts import AlertCells


class AlertCellTests(unittest.TestCase):
    def setUp(self):
        self.tree = t = Mock()
        t.identify_region.return_value = "cell"
        t.column.return_value = "Alerts"
        t.bbox.return_value = (20, 4, 500, 30)
        t.set.return_value = "Ada"
        t.tk.call.side_effect = lambda *args: len(args[-1]) * 9
        self.follow = Mock()
        self.cells = AlertCells(t, Mock(), self.follow)
        self.cells.rows["Ada"] = [("bad", "mail", "mail soon", ("mail", "Ada")),
                                  ("bad", "bags", "two slots", ("bags", "Ada"))]
        self.event = SimpleNamespace(x=20 + 2 + 7 * 9, y=13)
        font = patch("forever_app.characters.alerts.theme.font", return_value="sample")
        font.start()
        self.addCleanup(font.stop)

    def test_second_and_other_column(self):
        self.cells.hover(self.event)
        self.cells.tooltip.show.assert_called_once_with(self.event, ["two slots"])
        self.assertEqual(self.cells.click(self.event), "break")
        self.follow.assert_called_once_with("Ada", ("bags", "Ada"))
        self.tree.column.return_value = "Parked"
        self.assertIsNone(self.cells.click(self.event))
        self.assertEqual(self.follow.call_count, 1)

    def test_rest_only_and_single_link_padding(self):
        self.cells.rows["Ada"][1] = ("warn", "rested full", "full", ("char", "Ada"))
        self.cells.click(self.event)
        self.follow.assert_not_called()
        self.event.x = 430
        self.cells.click(self.event)
        self.follow.assert_called_once_with("Ada", ("mail", "Ada"))
        self.cells.clear()
        self.cells.click(self.event)
        self.assertEqual(self.follow.call_count, 1)
