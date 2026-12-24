"""Auction prices that may be far out."""
import datetime as dt
import unittest

from forever_altstatus.market import prices
from tests import realistic


class Doubt(unittest.TestCase):
    """Prices that may be far out carry a mark, and don't lead the list."""

    @staticmethod
    def record(*lows, ago=0):
        day = dt.date(2026, 12, 24)
        return {"m": lows[-1], "today": day, "days": [(day - dt.timedelta(ago + len(lows) - 1 - n), low, low, 5)
                                                      for n, low in enumerate(lows)]}

    def test_kinds(self):
        self.assertIsNone(prices.doubt(self.record(100, 130, 390)))
        self.assertEqual(prices.doubt(self.record(500, 290000)), ("wild", 500, 290000))
        self.assertEqual(prices.doubt(self.record(700)), ("once", 700, 700))
        self.assertEqual(prices.doubt(self.record(100, 110, ago=9)), ("old", 110, 110))
        self.assertIsNone(prices.doubt({"m": 5}))

    def test_doubtful_gains_come_after_sound_ones(self):
        rows = [(9e6, True), (3, False), (-2, False), (500, True), (-90, True)]
        self.assertEqual(sorted(rows, key=lambda r: -prices.rank(*r)),
                         [(3, False), (9e6, True), (500, True), (-2, False), (-90, True)])

    def test_marked_in_the_window(self):
        with realistic.window(self) as ui:
            tab = ui.app.market_tab
            tab.market_learn.set(False)
            ui.app.market[2568]["days"] = ui.app.market[2568]["days"][-1:]
            tab.fill_market()
            shown = {tab.market_rows[i][0]: tab.market_tab.tree.item(i) for i in tab.market_tab.tree.get_children()}
            self.assertTrue(any(str(v).endswith(" ?") for v in shown[2568]["values"]))
            self.assertIn("doubt", shown[2568]["tags"])
            self.assertFalse(any(str(v).endswith(" ?") for v in shown[2996]["values"]))
            tab.open_market_item(2568, None)
            self.assertIn("Doubtful price: seen on only one", ui.app.panel.drawer_text.get("1.0", "end"))

    def test_no_known_way_to_learn_comes_last(self):
        with realistic.window(self) as ui:
            tab, learn = ui.app.market_tab, ui.app.professions_tab.learn
            ui.app.market[77] = {"m": 900}
            sold = {"item": 2568, "makers": [], "source": "a recipe item", "recipe_item": 77, "profit": 300}
            lost = dict(sold, recipe_item=78, profit=9000)
            self.assertEqual(learn.price(sold, set()), (True, 900))
            self.assertEqual(learn.price(lost, set()), (False, None))
            self.assertEqual(learn.price(lost, {78}), (True, 0))
            self.assertEqual(learn.price({"source": "trainer", "fee": 50}, set()), (True, 50))
            tab._with_ways([sold, lost])
            self.assertEqual(tab._repaid(sold), (3, "3 sales"))
            self.assertEqual(tab._repaid(lost), (None, ""))
            self.assertGreater(tab._worth(sold, True), tab._worth(lost, False))
            self.assertGreater(tab._worth(lost, False), 0)

    def test_when_a_recipe_pays_for_itself(self):
        with realistic.window(self) as ui:
            tab = ui.app.market_tab
            ui.app.vendor_prices[77] = 1000
            self.assertEqual(tab.paid_back({"recipe_item": 77, "profit": 300}), ", paid back after 4 crafts")
            self.assertEqual(tab.paid_back({"recipe_item": 77, "profit": -3}), "")


if __name__ == "__main__":
    unittest.main()
