"""What an item is worth, what a vendor makes of it and what a craft earns, rule by rule (invented prices)."""
import datetime as dt
import unittest

from forever_altstatus.market import prices, profit

TODAY = dt.date(2026, 12, 20)
DAY = (TODAY - prices.SCAN_DAY_0).days


def record(*lows, ago=0, highs=None, listed=None, **more):
    """One price for each day up to `ago` days before today."""
    n = len(lows)
    days = [(TODAY - dt.timedelta(days=ago + n - 1 - i), low, (highs or lows)[i], (listed or [10] * n)[i]) for i, low in enumerate(lows)]
    return {"m": lows[-1] if lows else 5, "days": days, "today": TODAY, **more}


class Usual(unittest.TestCase):
    def test_the_middle_of_the_week(self):
        for lows, price in (((100, 900, 110), 110), ((100, 900, 110, 120), 115), ((100,), 100), ((900, *[100] * 7), 100), ((900, *[100] * 3, *[500] * 3), 500)):
            with self.subTest(lows):
                self.assertEqual(prices.usual_price(record(*lows)), price)

    def test_where_it_comes_from(self):
        """Eight days, the first of them too long ago. The last listing is dearer than the lowest of that day."""
        basis = prices.price_basis(record(1, 2, 3, 4, 5, 6, 7, 8, m=9))
        day = lambda ago: TODAY - dt.timedelta(days=ago)            # noqa: E731
        self.assertEqual(basis, {"price": 5, "days": 7, "first": day(6), "last": day(0), "seen": day(0), "ask": 9, "low": 8, "stale": False})
        self.assertEqual(prices.price_basis(record(3, 8, m=None))["ask"], 8)

    def test_not_seen_this_week(self):
        for ago, stale in ((6, False), (7, True)):
            basis = prices.price_basis(record(3, 8, ago=ago))
            self.assertEqual((basis["stale"], basis["days"], basis["price"], basis["seen"]), (stale, 1, 8, TODAY - dt.timedelta(days=ago)))

    def test_no_history(self):
        self.assertEqual(prices.price_basis({"m": 5}), {"price": 5, "days": 0, "first": None, "last": None, "seen": None, "ask": 5, "stale": False})

    def test_when_to_doubt_it(self):
        for found, why in ((record(100, 399), None), (record(100, 400), ("wild", 100, 400)), (record(100, 250, 400, 120), ("wild", 100, 400)),
                           (record(0, 3), None), (record(0, 4), ("wild", 0, 4)), (record(100), ("once", 100, 100)),
                           (record(100, ago=6), ("once", 100, 100)), (record(90, 100, ago=7), ("old", 100, 100)), (record(1, *[100] * 7), None)):
            with self.subTest(found["days"]):
                self.assertEqual(prices.doubt(found), why)

    def test_doubtful_gains_come_after_sound_ones_and_before_losses(self):
        order = sorted([(500000, True), (-3, True), (1, False), (-3, False), (70, False), (400, True)], key=lambda row: -prices.rank(*row))
        self.assertEqual(order[:4], [(70, False), (1, False), (500000, True), (400, True)])

    def test_the_change_of_a_week(self):
        for lows, change in (((100, 200, 300, 100), -.5), ((100, 150), .5), ((50, *[100] * 7, 120), .2), ((0, 5), None), ((100,), None)):
            with self.subTest(lows):
                found = prices.price_change(record(*lows)["days"])
                self.assertEqual(change, found if found is None else round(found, 6))

    def test_whether_it_sells(self):
        for lows, listed, word in (((5, 6, 7), (9, 8, 9), "yes"), ((5, 6, 7), (9, 9, 9), "slowly"), ((5, 5, 5), (9, 8, 7), "no sign"),
                                   ((5, 5, 6), (9, 8, 9), "slowly"), ((5, 6, 6, 6, 7), (9, 8, 7, 6, 5), "slowly"), ((5, 6), (9, 8), None),
                                   ((5, 6, 7), (None, 8, None), "slowly")):
            with self.subTest(lows=lows, listed=listed):
                self.assertEqual(prices.turnover(record(*lows, listed=listed)["days"]), (word, len(lows)))
        self.assertEqual(prices.turnover(record(1, 2, *[5] * 7)["days"]), ("no sign", 7))        # a week and no more


class Scans(unittest.TestCase):
    @staticmethod
    def auctionator(items, day=DAY, price=100):
        return {str(item): {"m": price, "h": {str(day): price}} for item in items}

    def test_a_few_searches_are_no_scan(self):
        whole = self.auctionator(range(1, 2001), DAY - 2)
        for searched, newest in ((499, DAY - 2), (500, DAY)):
            market = prices.scan({**whole, **self.auctionator(range(5001, 5001 + searched))})
            self.assertEqual((prices.last_scan(market) - prices.SCAN_DAY_0).days, newest)
            self.assertEqual({row["today"] for row in market.values()}, {prices.last_scan(market)})
        market = prices.scan({**self.auctionator(range(1, 4001), DAY - 2), **self.auctionator(range(5001, 5901))})        # broken off early
        self.assertEqual((prices.last_scan(market) - prices.SCAN_DAY_0).days, DAY - 2)

    def test_the_side_with_the_most_prices(self):
        big, small = {"1": {}, "2": {}}, {"1": {}}
        self.assertEqual(prices.by_side({"PvE Alliance": small, "PvP Alliance": big, "PvE Horde": small}), {"A": "PvP Alliance", "H": "PvE Horde"})
        self.assertEqual(prices.select({"a": small, "b": big}), ("b", big))
        self.assertEqual(prices.select({"a": small, "b": big}, "a"), ("a", small))
        self.assertEqual([prices.own(markets, "H") for markets in ({"A": 1}, {"A": 1, "": 2}, {"H": 3, "": 2})], [{}, 2, 3])

    def test_the_newest_day_of_two_accounts(self):
        old, new = record(70, 100, ago=1), record(50, 200)
        for first, second in (((5, {9: old}), (1, {9: new})), ((1, {9: new}), (5, {9: old}))):
            self.assertEqual(prices.market([first, second])[9]["m"], 200)
        self.assertEqual(prices.market([(1, {9: record(100)}), (5, {9: record(300)}), (3, {})])[9]["m"], 300)      # the later file of one day
        self.assertEqual(prices.market([(1, {}), (2, {9: old})]), {9: old})


class Vendors(unittest.TestCase):
    MARKET = {1: record(50), 2: record(90), 3: record(100), 4: record(10), 5: {"m": None, "days": []}}

    def test_cheaper_than_what_a_vendor_pays(self):
        found = prices.below_vendor(self.MARKET, {1: 60, 2: 190, 3: 100, 5: 7, 9: 1})
        self.assertEqual([(row["item"], row["ah"], row["pays"], row["gain"]) for row in found], [(2, 90, 190, 100), (1, 50, 60, 10)])

    def test_cheaper_than_what_a_vendor_asks(self):
        found = prices.cheaper_than_vendor(self.MARKET, {1: 60, 2: 190, 3: 100, 4: 0, 5: 7, 9: 1})
        self.assertEqual([(row["item"], row["saving"]) for row in found], [(2, 100), (1, 10)])

    def test_the_cheapest_quote_keeps_its_place(self):
        current, places = ({1, 2, 3}, {1: 10, 2: 10, 3: 10}), {1: "Ada's", 2: "Ada's", 3: "Ada's"}
        prices.merge_vendors(current, places, ({4}, {1: 9, 2: 10, 3: 8, 4: 7}), {1: "Bram's", 2: "Bram's", 4: "Bram's"})
        self.assertEqual(current, ({1, 2, 3, 4}, {1: 9, 2: 10, 3: 8, 4: 7}))
        self.assertEqual(places, {1: "Bram's", 2: "Ada's", 4: "Bram's"})

    def test_what_a_merchant_showed_wins(self):
        ids, asked = prices.vendor_quotes({1}, {"2": {"price": 100, "stackCount": 5}, 3: {"price": 7, "hasExtendedCost": True}, 4: {"price": 9}, "x": {}},
                                          [4, "y"], {"2": {"price": 60, "stack": 5}, 6: {"price": 0}, 7: {"price": 8}, "z": {"price": 1}})
        self.assertEqual((ids, asked), ({1, 2, 3, 7}, {2: 12, 4: 9, 7: 8}))

    def test_from_the_words_of_a_tooltip(self):
        cache = {"5": {"lines": ["Sword", "Sell Price: 1 64", "Sell Price: 9"]}, "6": {"lines": ["Sell Price: 1 2 3"]}, "7": {"lines": None}, "x": {"lines": ["Sell Price: 5"]}, "8": 3}
        self.assertEqual(prices.vendor_sell_prices(cache), {5: 164, 6: 10203})


class Crafts(unittest.TestCase):
    """A bag of 2 cloth and 1 thread. The auction house keeps 5 of every 100."""

    @staticmethod
    def recipe(*reagents, item=10, spell=77, made=1, name="Linen Bag", **more):
        return {"name": name, "item": item, "spell": spell, "made": made, "colour": 3, "reagents": [(i, n, 0) for i, n in reagents], **more}

    def rows(self, recipes, vendor=(), **market):
        found = profit.crafting_profit({who: {"Tailoring": {"recipes": rows}} for who, rows in recipes.items()},
                                       {10: record(1000), 11: record(400), 1: record(100), 2: record(50), **market}, {i for i, _ in vendor}, dict(vendor))
        return [(row["item"], row["cost"], row["profit"], [who for who, _ in row["makers"]], row.get("variant")) for row in found]

    def test_a_reagent_costs_what_the_vendor_asks(self):
        """Also when the auction house is cheaper: a vendor always has it. One without a price leaves the cost open."""
        recipe = self.recipe((1, 2), (2, 1))
        self.assertEqual(self.rows({"Ada": [recipe]}), [(10, 250, 700, ["Ada"], None)])
        self.assertEqual(self.rows({"Ada": [recipe]}, vendor=[(2, 80)]), [(10, 280, 670, ["Ada"], None)])
        self.assertEqual(self.rows({"Ada": [recipe]}, vendor=[(2, None)]), [(10, 250, 700, ["Ada"], None)])
        self.assertEqual(self.rows({"Ada": [self.recipe((1, 2), (99, 1))]}), [(10, None, None, ["Ada"], None)])

    def test_the_best_first_and_the_open_ones_last(self):
        found = self.rows({"Ada": [self.recipe((99, 1), item=10), self.recipe((1, 1), item=11), self.recipe((1, 9), item=2, spell=5)]})
        self.assertEqual([(item, gain) for item, _cost, gain, *_ in found], [(11, 280), (2, 47.5 - 900), (10, None)])

    def test_two_recipes_for_one_item(self):
        """Everybody who knows the same one is on one line. A half-read one joins the one it must be, by its spell."""
        first, other = self.recipe((1, 2)), self.recipe((2, 1), spell=78)
        self.assertEqual(self.rows({"Bram": [first], "Ada": [first]}), [(10, 200, 750, ["Ada", "Bram"], None)])
        self.assertEqual(self.rows({"Ada": [first], "Bram": [other]}), [(10, 50, 900, ["Bram"], "Variant 2"), (10, 200, 750, ["Ada"], "Variant 1")])
        half = {**self.recipe((1, 1), spell=78), "partial": True}
        self.assertEqual(self.rows({"Ada": [first], "Bram": [other], "Cora": [half]})[0][3], ["Bram", "Cora"])
        lost = {**half, "spell": None}
        self.assertEqual([(cost, who, variant) for _i, cost, _p, who, variant in self.rows({"Ada": [first], "Bram": [other], "Cora": [lost]})],
                         [(50, ["Bram"], "Variant 3"), (200, ["Ada"], "Variant 2"), (None, ["Cora"], "Definition unknown")])

    def test_what_a_flip_must_earn(self):
        """At least double the price, and 10 silver: 5 of every 100 go to the auction house."""
        self.assertEqual([profit.clears_thresholds(sells, 1000, 1, 900) for sells in (1999, 2000)], [False, True])
        self.assertEqual([profit.clears_thresholds(sells, 1000, 0, 900) for sells in (1999, 2000)], [False, True])
        self.assertEqual([profit.clears_thresholds(sells, 1000, 1, 0) for sells in (1999, 2000)], [False, True])
        self.assertEqual([profit.possible_flip(*sale, 1, 900) for sale in ((None, 5), (947, None), (948, None), (2000, 250), (1999, 250))],
                         [False, False, True, True, False])
        found = profit.above_vendor({1: record(2000), 2: record(9000), 3: record(1999), 4: record(9000)}, {1: 1000, 2: 1000, 3: 1000, 4: 0, 5: 1}, 1, 900)
        self.assertEqual([(row["item"], row["profit"], row["markup"]) for row in found], [(2, 7550, 8), (1, 900, 1)])

    def test_the_settings_of_a_flip(self):
        self.assertEqual([profit.flip_limits(saved) for saved in ({}, {"flip_markup": "50", "flip_min_profit": 2.5}, {"flip_markup": -1, "flip_min_profit": -1},
                                                                  {"flip_markup": "x", "flip_min_profit": None})],
                         [(1, 1000), (.5, 250), (0, 0), (1, 1000)])

    def test_what_a_recipe_has_to_earn_back(self):
        self.assertEqual([profit.repaid(*sale) for sale in ((1000, 300), (900, 300), (0, 300), (None, 300), (1000, 0), (1000, -5), (1000, None))],
                         [4, 3, None, None, None, None, None])


if __name__ == "__main__":
    unittest.main()
