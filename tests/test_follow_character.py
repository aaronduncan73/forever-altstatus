"""Following a character changes the top of the drawer, never its depth."""
import unittest
from unittest.mock import Mock

import navigation


class FollowTests(unittest.TestCase):
    def setUp(self):
        self.stack = [(("item", 1), "Item", None)]
        self.nav = {"stack": self.stack, "open": True}
        self.text = Mock()
        self.text.mark_names.return_value = ["quest_log"]
        self.text.compare.return_value = False
        self.text.yview.return_value = (0.4, 0.9)

    def change(self, kind):
        self.stack.append(((kind, "Ada"), "Ada", None))

        def show(who, show_log=False):
            self.stack.append(((kind, who), who, None))

        route, character = Mock(side_effect=show), Mock(side_effect=show)
        navigation.follow_character(self.nav, "Bram", self.text, route, character)
        self.assertEqual(len(self.stack), 2)
        self.assertEqual(self.stack[0][0], ("item", 1))
        return route, character

    def test_route(self):
        route, character = self.change("next")
        self.assertEqual(self.stack[-1][0], ("next", "Bram"))
        route.assert_called_once_with("Bram")
        character.assert_not_called()

    def test_visible_log(self):
        _, character = self.change("char")
        self.assertEqual(self.stack[-1][0], ("char", "Bram"))
        character.assert_called_once_with("Bram", show_log=True)

    def test_summary_stays_at_top(self):
        self.text.yview.return_value = (0, 0.2)
        _, character = self.change("char")
        character.assert_called_once_with("Bram", show_log=False)

    def test_quest_and_closed_drawer_are_left_alone(self):
        for kind in ("quest", "next"):
            self.nav["open"] = kind == "quest"
            for callback in self.change(kind):
                callback.assert_not_called()
            self.assertEqual(self.stack.pop()[0], (kind, "Ada"))
