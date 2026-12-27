"""Links in a text can be followed with the mouse and with the keyboard."""
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from forever_app.window import theme
from forever_ui import textlinks
from forever_ui.textlinks import beside


class Arrows(unittest.TestCase):
    #        0  1  2  3  4  5  6
    LINES = [2, 2, 2, 5, 7, 7, 9]

    def test_left_and_right_follow_the_reading_order_and_stop_at_the_ends(self):
        self.assertEqual([beside(self.LINES, n, "Right") for n in range(7)], [1, 2, 3, 4, 5, 6, None])
        self.assertEqual([beside(self.LINES, n, "Left") for n in range(7)], [None, 0, 1, 2, 3, 4, 5])

    def test_up_and_down_go_to_the_same_place_in_the_nearest_line_with_links(self):
        self.assertEqual([beside(self.LINES, n, "Down") for n in range(7)], [3, 3, 3, 4, 6, 6, None])
        self.assertEqual([beside(self.LINES, n, "Up") for n in range(7)], [None, None, None, 0, 3, 3, 4])
        self.assertEqual(beside([1, 1, 2, 2], 1, "Down"), 3)


class Text(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        fonts = patch.multiple(theme, _ROOT=[], _FONTS={})
        fonts.start()
        self.addCleanup(fonts.stop)
        self.before = tk.Entry(self.root)
        self.before.pack()
        self.text = tk.Text(self.root, width=40, height=10, wrap="word", state="disabled")
        self.text.pack()
        self.followed = []
        self.links = textlinks.of(self.text)

    def write(self, *lines):
        """Each line is words, and a word in [brackets] is a link."""
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.links.clear()
        for line in lines:
            for n, words in enumerate(line.replace("]", "[").split("[")):
                self.links.insert(words, "", (lambda name=words: self.followed.append(name)) if n % 2 else None)
            self.text.insert("end", "\n")
        self.text.configure(state="disabled")
        self.root.update()

    def press(self, *keys):
        for key in keys:
            self.links.move(Mock(keysym=key))

    def marked(self):
        ranges = self.text.tag_ranges("picked")
        return self.text.get(*ranges) if ranges else None

    def at(self, words):
        """A mouse event over these words."""
        x, y, width, height = self.text.bbox(self.text.search(words, "1.0"))
        return Mock(x=x + width // 2, y=y + height // 2, x_root=0, y_root=0)

    def test_tab_stops_once_however_many_links_there_are(self):
        self.write("Nothing to follow")
        self.assertEqual(self.before.tk_focusNext(), self.before)
        self.write("Go [here] or [there]", "and [back]")
        self.assertEqual(self.before.tk_focusNext(), self.text)
        self.assertEqual(self.text.tk_focusNext(), self.before)

    def test_a_long_text_without_links_can_be_reached_to_scroll_it(self):
        self.write(*["Line"] * 30)
        self.assertEqual(self.before.tk_focusNext(), self.text)
        self.links.arrive()
        self.press("Down")
        self.assertGreater(self.text.yview()[0], 0)
        self.assertIsNone(self.marked())

    def test_arrows_mark_a_link_and_enter_follows_it(self):
        self.write("Go [here] or [there]", "Then", "[back]")
        self.links.press()                       # the keyboard isn't here
        self.assertEqual((self.marked(), self.followed), (None, []))
        self.links.arrive()
        seen = [self.marked()]
        for key in ("Right", "Right", "Right", "Left", "Up", "Down"):
            self.press(key)
            seen.append(self.marked())
        self.assertEqual(seen, ["here", "there", "back", "back", "there", "there", "back"])
        self.links.press()
        self.assertEqual(self.followed, ["back"])

    def test_the_first_arrow_shows_where_it_is(self):
        self.write("Go [here] or [there]")
        self.press("Right")
        self.assertEqual(self.marked(), "here")

    def test_going_down_passes_no_text_by(self):
        self.write("[First]", *["Words to read"] * 40, "[Last]")
        self.links.arrive()
        tops, presses = [self.text.yview()[0]], 0
        while self.marked() != "Last":
            self.press("Down")
            tops.append(self.text.yview()[0])
            presses += 1
            self.assertLess(presses, 30)
        page = 10 / 42
        self.assertTrue(all(0 <= b - a < page for a, b in zip(tops, tops[1:])), tops)
        self.links.edge(Mock(keysym="Home"))
        self.assertEqual((self.marked(), self.text.yview()[0]), ("First", 0))

    def test_it_goes_on_from_what_is_in_view(self):
        self.write(*("[Link %d]" % n for n in range(50)))
        self.links.arrive()
        self.text.yview_moveto(.5)
        self.press("Down")
        self.assertEqual(self.marked(), "Link 25")

    def test_a_new_drawing_keeps_the_count_and_leaves_no_old_link(self):
        self.write("[One] [Two] [Three]")
        self.links.arrive()
        self.press("Right", "Right")
        self.write("[Uno] [Due]")
        self.assertEqual(self.marked(), "Due")
        self.links.press()
        self.assertEqual(self.followed, ["Due"])
        self.write("Nothing left")
        self.assertIsNone(self.marked())
        self.links.press()
        self.assertEqual(self.followed, ["Due"])

    def test_a_click_follows_and_the_keyboard_goes_on_from_there(self):
        self.write("Go [here] or [there]", "Then", "[back]")
        self.links.click(self.at("Then"))
        self.assertEqual(self.followed, [])
        self.links.click(self.at("there"))
        self.assertEqual(self.followed, ["there"])
        self.links.arrive()
        self.press("Down")
        self.assertEqual(self.marked(), "back")

    def test_the_mouse_shows_a_hand_and_what_the_link_has_to_say(self):
        self.write("Go")
        self.text.configure(state="normal")
        tell = Mock(return_value=(["A sword"], "red"))
        self.text.insert("end", "sword", self.links.add(Mock(), tell))
        self.root.update()
        with patch.object(self.links, "tooltip") as tooltip:
            for _ in range(2):
                self.links.point(self.at("sword"))
            self.assertEqual(self.text.cget("cursor"), "hand2")
            tooltip.show.assert_called_once()
            self.assertEqual(tooltip.show.call_args.args[1:], (["A sword"], "red"))
            self.links.point(self.at("Go"))
            self.assertEqual(self.text.cget("cursor"), "arrow")
            tooltip.hide.assert_called()

    def test_the_mark_goes_when_the_keyboard_does(self):
        self.write("Go [here]")
        self.links.arrive()
        with patch.object(self.text, "tk", Mock(wraps=self.text.tk)) as tcl:
            tcl.call = Mock(side_effect=lambda *a: "" if a == ("focus",) else self.root.tk.call(*a))
            self.links.depart()                 # another program has it
            self.assertEqual(self.marked(), "here")
            tcl.call.side_effect = lambda *a: str(self.before) if a == ("focus",) else self.root.tk.call(*a)
            self.links.depart()
            self.assertIsNone(self.marked())


if __name__ == "__main__":
    unittest.main()
