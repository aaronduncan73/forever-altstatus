"""Following a character changes the top of the drawer, never its depth."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from forever_app.panel import panelpages
from forever_app.panel.panelpages import Page
from forever_app.characters.tab_characters import CharactersTab


class FollowTests(unittest.TestCase):
    def setUp(self):
        self.stack = [Page(("item", 1), "Item", None)]
        self.panel = SimpleNamespace(nav={"stack": self.stack, "open": True}, editing_form=lambda: False)

    def show(self, who, follow=True):
        def again(other):
            self.stack.append(Page(("page", other), other, None, other))
        self.stack.append(Page(("page", who), who, None, who, follow=again if follow else None))

    def test_the_page_is_replaced(self):
        self.show("Ada")
        panelpages.follow_character(self.panel, "Bram")
        self.assertEqual([p.key for p in self.stack], [("item", 1), ("page", "Bram")])

    def test_their_page_below_is_not_shown_twice(self):
        self.show("Bram")
        self.show("Ada")
        panelpages.follow_character(self.panel, "Bram")
        self.assertEqual([p.key for p in self.stack], [("item", 1), ("page", "Bram")])

    def test_other_pages_and_a_closed_drawer_are_left_alone(self):
        self.show("Ada", follow=False)
        panelpages.follow_character(self.panel, "Bram")
        self.show("Ada")
        for blocked in (dict(open=False), dict(open=True)):
            self.panel.nav.update(blocked)
            self.panel.editing_form = lambda now=blocked["open"]: now       # a note is being written
            panelpages.follow_character(self.panel, "Bram")
        self.assertEqual([p.key for p in self.stack], [("item", 1), ("page", "Ada"), ("page", "Ada")])


class QuestLogTests(unittest.TestCase):
    def follow(self, top):
        text = Mock()
        text.mark_names.return_value = ["quest_log"]
        text.compare.return_value = False
        text.yview.return_value = top
        tab = SimpleNamespace(open_character=Mock(), app=SimpleNamespace(panel=SimpleNamespace(drawer_text=text, nav={})))
        CharactersTab.follow_character(tab, "Bram")
        return tab.open_character

    def test_the_log_stays_on_show(self):
        self.follow((.4, .9)).assert_called_once_with("Bram", show_log=True)

    def test_the_summary_stays_at_the_top(self):
        self.follow((0, .2)).assert_called_once_with("Bram", show_log=False)
