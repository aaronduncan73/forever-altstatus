"""The dungeon map and the bag pictures from the keyboard."""
import unittest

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
    def press(self, ui, canvas, *keys):
        canvas.focus_force()
        ui.app.root.update()
        for key in keys:
            canvas.event_generate(key)
            ui.app.root.update()

    def test_bags(self):
        with realistic.window(self) as ui:
            bags = ui.bags
            ui.notebook.select(bags.bag_frame)
            ui.app.root.update()
            self.press(ui, bags.inv_canvas)
            self.assertTrue(bags.inv_canvas.find_withtag(RING))
            self.press(ui, bags.inv_canvas, "<Right>")
            self.assertIsNotNone(ui.app.tooltip.window)
            cells = [cell[0] for cell in bags.hit_cells.values()]
            bags.slot_keys.at = next(i for i, item in enumerate(cells) if item)
            item = cells[bags.slot_keys.at]
            self.press(ui, bags.inv_canvas, "<Return>")
            self.assertEqual(ui.details.nav["stack"][-1].key, ("item", item))
            bags.draw_inventory()
            self.assertTrue(bags.inv_canvas.find_withtag(RING))
            self.press(ui, bags.bag_canvas, "<Down>", "<Down>", "<Return>")
            self.assertEqual(ui.who.picked(), ui.who.visible()[2])
            self.assertFalse(bags.inv_canvas.find_withtag(RING))

    def test_dungeon_map(self):
        with realistic.window(self) as ui:
            tab = ui.dungeons
            ui.notebook.select(tab.dungeon_frame)
            ui.app.root.update()
            for page, canvas in ((tab.routes.dj_map_page, tab.routes.dj_map),
                                 (tab.strategy.strategy_page, tab.strategy.strategy_map)):
                tab.dj_pages.select(page)
                ui.app.root.update()
                tab.routes.draw_map()
                first = min(canvas.bosses_drawn, key=lambda boss: boss[0])
                self.press(ui, canvas)
                self.assertTrue(canvas.find_withtag(RING))
                tab.dungeon_state["boss"] = None
                self.press(ui, canvas, "<Left>", "<Return>")
                self.assertIn(tab.dungeon_state["boss"], tab.routes.map_state["markers"], first)


if __name__ == "__main__":
    unittest.main()
