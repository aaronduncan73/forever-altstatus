"""The dungeon map and the bag pictures from the keyboard."""
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from forever_ui.canvaskeys import RING, beside
from tests import realistic


class BesideTests(unittest.TestCase):
    GRID = [(x * 50, y * 50, x * 50 + 40, y * 50 + 40) for y in range(2) for x in range(3)]

    def test_every_place_can_be_reached_and_the_ends_stop(self):
        now, seen = 0, [0]
        for _ in range(7):
            now = beside(self.GRID, now, "Right")
            seen.append(now)
        self.assertEqual(seen, [0, 1, 2, 3, 4, 5, 5, 5])
        self.assertEqual(beside(self.GRID, 0, "Left"), 0)

    def test_up_and_down_keep_to_the_column(self):
        self.assertEqual([beside(self.GRID, i, "Down") for i in range(6)], [3, 4, 5, 3, 4, 5])
        self.assertEqual(beside(self.GRID, 4, "Up"), 1)
        self.assertEqual(beside(self.GRID[:4], 2, "Down"), 3)       # a short last row


class WindowTests(unittest.TestCase):
    ACTIONS = {"<Right>": "move", "<Left>": "move", "<Down>": "move", "<Return>": "press"}

    def press(self, ui, keys, *names):
        """What the keys do, called directly: Windows gives them only to the window in front, which on a computer in
        use may be another one."""
        keys.enter()
        for name in names:
            self.assertTrue(keys.canvas.bind(name), name)
            getattr(keys, self.ACTIONS[name])(SimpleNamespace(keysym=name.strip("<>")))
            ui.app.root.update()

    def wait(self, ui, ready):
        end = time.monotonic() + 5
        while not ready() and time.monotonic() < end:
            ui.app.root.update()
            time.sleep(.01)
        self.assertTrue(ready())

    def test_bags(self):
        with realistic.window(self) as ui:
            bags = ui.bags
            ui.notebook.select(bags.bag_frame)
            ui.app.root.update()
            self.press(ui, bags.slot_keys)
            self.assertTrue(bags.inv_canvas.find_withtag(RING))
            # Asked for, not still open: the page redraws itself once its size settles, which closes a tooltip. A mouse
            # that stands over the picture then gets one of its own, so only what the keys ask for counts.
            with mock.patch.object(ui.app.tooltip, "show") as shown:
                self.press(ui, bags.slot_keys, "<Right>")
            asked = [call for call in shown.call_args_list if isinstance(call.args[0], SimpleNamespace)]
            self.assertEqual(len(asked), 1, shown.call_args_list)
            cells = [cell[0] for cell in bags.hit_cells.values()]
            bags.slot_keys.at = next(i for i, item in enumerate(cells) if item)
            item = cells[bags.slot_keys.at]
            self.press(ui, bags.slot_keys, "<Return>")
            self.assertEqual(ui.details.nav["stack"][-1].key, ("item", item))
            bags.draw_inventory()
            self.assertTrue(bags.inv_canvas.find_withtag(RING))
            self.press(ui, bags.row_keys, "<Down>", "<Down>", "<Return>")
            self.assertEqual(ui.who.picked(), ui.who.visible()[2])
            bags.slot_keys.blur()
            self.assertFalse(bags.inv_canvas.find_withtag(RING))

    def test_factions(self):
        with realistic.window(self) as ui:
            tab = ui.reputation
            ui.notebook.select(tab.rep_frame)
            ui.app.root.update()
            for everyone in (True, False):
                tab.everyone.set(everyone)
                tab.fill_reputation()
                tab.keys.at = 0
                self.press(ui, tab.keys, "<Down>")
                self.assertTrue(tab.rep_canvas.find_withtag(RING))
                self.press(ui, tab.keys, "<Return>")
                self.assertEqual(ui.details.nav["stack"][-1].key[0], "reputation")
                self.assertIn(tab.rows[1][0][0], ui.details.drawer_text.get("1.0", "2.0"))

    def test_dungeon_map(self):
        with realistic.window(self) as ui:
            tab = ui.dungeons
            ui.notebook.select(tab.dungeon_frame)
            ui.app.root.update()
            for page, canvas in ((tab.routes.dj_map_page, tab.routes.dj_map),
                                 (tab.strategy.strategy_page, tab.strategy.strategy_map)):
                tab.dj_pages.select(page)
                self.wait(ui, canvas.winfo_ismapped)        # nothing is drawn on a page not yet on screen
                tab.routes.draw_map()
                first = min(canvas.bosses_drawn, key=lambda boss: boss[0])
                self.press(ui, canvas.keys)
                self.assertTrue(canvas.find_withtag(RING))
                tab.dungeon_state["boss"] = None
                self.press(ui, canvas.keys, "<Left>", "<Return>")
                self.assertIn(tab.dungeon_state["boss"], tab.routes.map_state["markers"], first)


if __name__ == "__main__":
    unittest.main()
