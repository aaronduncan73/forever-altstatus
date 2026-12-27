"""How to sell it: the price, how low it may go, and how many to start with."""
import datetime as dt
import unittest

from forever_altstatus.market import selling
from forever_altstatus.market.profit import net
from tests.realistic import window


def scans(*days, ask=None):
    """(day of the month, cheapest listing, how many listed)"""
    seen = [(dt.date(2026, 12, day), low, low, listed) for day, low, listed in days]
    return {"m": ask or seen[-1][1], "days": seen, "today": seen[-1][0]}


BUSY = scans((12, 1400, 25), (15, 2000, 35), (17, 2400, 27), (18, 2395, 18))


class Offers(unittest.TestCase):
    def test_just_under_the_cheapest(self):
        found = selling.offer(BUSY, 177)
        self.assertEqual((found.price, found.cheapest, found.listed, found.seen), (2394, 2395, 18, dt.date(2026, 12, 18)))
        self.assertAlmostEqual(found.profit, 2394 * .95 - 177)

    def test_the_lowest_price_just_pays(self):
        for cost in (1, 95, 177, 950, 12345):
            low = selling.lowest(cost)
            self.assertGreaterEqual(net(low), cost - 1e-6)
            self.assertLess(net(low - 1), cost)
        self.assertEqual(selling.offer(BUSY, 190, made=2).lowest, 100)

    def test_how_many(self):
        self.assertAlmostEqual(selling.gone_a_day(BUSY), 17 / 6)
        self.assertEqual(selling.offer(BUSY, 177).first, 3)
        self.assertEqual(selling.offer(BUSY, 177, made=2).first, 4)             # whole crafts
        crowd = scans((12, 1400, 900), (15, 2000, 500), (17, 2400, 700), (18, 2395, 100))
        self.assertEqual(selling.offer(crowd, 177).first, selling.MOST)
        still = scans((12, 2000, 9), (15, 2000, 5), (18, 2000, 1))
        self.assertEqual(selling.offer(still, 177).first, 1)
        self.assertEqual(selling.offer(scans((18, 2000, 9)), 177).first, 1)

    def test_an_odd_listing_is_no_guide(self):
        self.assertEqual(selling.offer(scans((15, 1000, 9), (17, 1000, 9), (18, 9000, 1)), 177).price, 1000)

    def test_a_loss_or_no_price(self):
        self.assertFalse(selling.offer(BUSY, 2300).pays)
        unknown = selling.offer(BUSY, None)
        self.assertEqual((unknown.lowest, unknown.profit, unknown.pays), (None, None, True))
        self.assertIsNone(selling.offer({}, 177))


class InTheWindow(unittest.TestCase):
    def test_the_lines(self):
        with window(self) as ui:
            market, item = ui.app.market_tab, 2589
            market.table = {item: BUSY}
            craft = {"item": item, "profession": "Tailoring", "recipe": "Vest", "made": 1, "sells": 2000, "cost": 177, "profit": 1823,
                     "reagents": [(2320, 3, 9, "vendor")], "makers": [("Ada", 3)], "learners": [], "source": None, "recipe_item": None}

            def told(**changes):
                market.open_market_item(item, {**craft, **changes})
                return ui.app.panel.drawer_text.get("1.0", "end")
            text = told()
            for words in ("How to sell it  ·  20s 97c profit each", "List at\t23s 94c\tcheapest was 23s 95c, 18 Dec",
                          "Lowest price\t1s 87c", "Start with\t3\t18 listed, about 3 a day sell or expire",
                          "Each takes\t3 Coarse Thread  (1s 77c)", "Put the materials for 3 on the shopping list"):
                self.assertIn(words, text)
            self.assertNotIn("Cheapest listing when last seen", text)
            loss = told(cost=2300, profession="Cooking")
            self.assertIn("at a loss right now", loss)
            self.assertNotIn("Start with", loss)
            self.assertIn("a reagent has no price", told(cost=None, profession="Alchemy"))


if __name__ == "__main__":
    unittest.main()
