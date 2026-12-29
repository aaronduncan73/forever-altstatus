"""One price for each item, from the character's own side, and how old it is."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.market import auctions
from forever_app.saved import accounts, altdata
from forever_altstatus.market import auctionator, prices
from forever_altstatus.saved import cbor
from tests import realistic

START = prices.SCAN_DAY_0
LINEN = 2589


def scans(days, ask=100):
    """Auctionator's records for {day: how many different items that day saw}."""
    out = {}
    for day, items in days.items():
        for item in range(items):
            out.setdefault(str(item), {"m": ask, "h": {}})["h"][str(day)] = ask + day
    return out


def on(day):
    return START + dt.timedelta(days=day)


class LastScan(unittest.TestCase):
    def test_looking_up_a_few_items_is_not_a_scan(self):
        market = prices.scan(scans({10: 600, 12: 620, 17: 2}))
        self.assertEqual(prices.last_scan(market), on(12))
        self.assertEqual({record["today"] for record in market.values()}, {on(12)})
        self.assertEqual(market[0]["days"][-1][0], on(17))

    def test_one_broken_off_early_is_not_either(self):
        self.assertEqual(prices.last_scan(prices.scan(scans({10: 4000, 12: 700}))), on(10))
        self.assertEqual(prices.last_scan(prices.scan(scans({10: 4000, 12: 1200}))), on(12))

    def test_without_a_full_scan_the_newest_price_counts(self):
        market = prices.scan(scans({10: 30, 12: 3}))
        self.assertIsNone(prices.last_scan(market))
        self.assertEqual({record["today"] for record in market.values()}, {on(12)})
        self.assertIsNone(prices.last_scan({}))

    def test_the_week_behind_a_price_ends_with_that_scan(self):
        """A search five days later used to push most of the week's scans out of sight."""
        raw = scans({6: 600, 8: 600, 12: 600, 17: 2})
        raw["5"]["h"].update({"6": 100, "8": 900, "12": 100})
        self.assertEqual(prices.doubt(prices.scan(raw)[5]), ("wild", 100, 900))

    def test_every_account_counts(self):
        full, search = prices.scan(scans({10: 600, 12: 600})), prices.scan(scans({17: 3}))
        both = prices.market([(1, full), (2, search)])
        self.assertEqual({record["today"] for record in both.values()}, {on(12)})
        self.assertEqual({record["today"] for record in search.values()}, {on(17)})     # its own stays as it was
        self.assertIs(prices.market([(1, full), (2, {})]), full)
        self.assertEqual(prices.market([]), {})


class Sides(unittest.TestCase):
    def test_from_the_name_auctionator_gives_them(self):
        realms = {"PvE Alliance": {1: 1, 2: 2}, "PvP Alliance": {1: 9}, "PvE Horde": {1: 5}, "Old Realm": {1: 7}}
        self.assertEqual(prices.by_side(realms), {"A": "PvE Alliance", "H": "PvE Horde", "": "Old Realm"})

    def test_a_file_with_both_sides_as_the_game_writes_it(self):
        """The game doesn't indent, so the "}," after the first side was taken for the end of all prices."""
        def side(ask):
            return "".join("\\%03d" % byte for byte in cbor.packed({"2589": {"m": ask}}))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Auctionator.lua"
            for last in ("\r\nAUCTIONATOR_SAVEDVARS = {\r\n}\r\n", "\r\n", ""):
                path.write_bytes(('\r\nAUCTIONATOR_PRICE_DATABASE = {\r\n["__dbversion"] = 8,\r\n["PvE Alliance"] = {\r\n"%s",\r\n["serialized"] = true,'
                                  '\r\n},\r\n["PvE Horde"] = {\r\n"%s",\r\n["serialized"] = true,\r\n},\r\n}%s' % (side(45), side(80), last)).encode())
                self.assertEqual(auctionator.decode(path, self.fail), {"PvE Alliance": {"2589": {"m": 45}}, "PvE Horde": {"2589": {"m": 80}}})
            path.write_bytes(path.read_bytes()[:-1])
            self.assertRaises(ValueError, auctionator.decode, path, self.fail)

    def test_never_the_other_side(self):
        self.assertEqual(prices.own({"A": {1: 1}, "H": {1: 5}}, "H"), {1: 5})
        self.assertEqual(prices.own({"A": {1: 1}}, "H"), {})
        self.assertEqual(prices.own({"": {1: 7}}, "H"), {1: 7})


class InTheWindow(unittest.TestCase):
    def two_sides(self, ui):
        """Bram joins the Horde, where linen costs more."""
        app = ui.app
        app.by_name["Bram"]["race"] = "Orc"
        linen = app.auctions.table("Ada")[LINEN]
        dearer = {LINEN: dict(linen, m=700, days=[(linen["today"], 700, 700, 3)])}
        app.loaded["markets"]["H"] = dearer
        accounts.price(app.loaded)
        return app

    def test_the_same_number_on_every_page(self):
        with realistic.window(self) as ui:
            app = ui.app
            usual = altdata.price_text(app.auctions.usual(LINEN, "Ada"))
            self.assertNotEqual(usual, altdata.price_text(app.auctions.table()[LINEN]["m"]))        # not the last listing
            row = next(i for i, item in ui.items.item_rows.items() if item == LINEN)
            self.assertEqual(ui.items.items_tab.tree.set(row, "Each"), usual)
            tab = app.market_tab
            tab.market_view.set("Selling")
            tab.fill_market()
            row = next(i for i, (item, _craft) in tab.market_rows.items() if item == LINEN)
            self.assertEqual(tab.market_tab.tree.set(row, "Each"), usual)
            app.panel.open_item(LINEN)
            self.assertIn("Usual price " + usual, app.panel.drawer_text.get("1.0", "end"))
            who = next(r["character"] for r in app.items if r["id"] == LINEN)
            self.assertEqual(altdata.price_text(app.bags_tab.bag_prices(who)[LINEN]), usual)

    def test_each_side_has_its_own(self):
        with realistic.window(self) as ui:
            app = self.two_sides(ui)
            each = {row["character"]: row["unit"] for row in app.items if row["id"] == LINEN}
            self.assertEqual(each["Bram"], 700)
            self.assertTrue(all(unit < 100 for who, unit in each.items() if who != "Bram"), each)
            ui.notebook.select(ui.market.market_frame)
            app.root.update()
            ui.who.pick("Ada")
            self.assertGreater(len(app.market_tab.table), 1)
            ui.who.pick("Bram")
            self.assertEqual(set(app.market_tab.table), {LINEN})
            self.assertIn("Horde", app.market_tab.age_label.cget("text"))

    def test_how_old_they_are(self):
        with patch.object(prices, "WHOLE", 1), realistic.window(self) as ui:
            app, tab = ui.app, ui.app.market_tab
            last = app.auctions.scanned()
            with patch.object(auctions, "today", lambda: last + dt.timedelta(days=5)):
                tab.fill_market()
                self.assertEqual((tab.age_label.cget("text"), str(tab.age_label.cget("style"))),
                                 ("Last full scan 5 days ago", "Small.TLabel"))
            with patch.object(auctions, "today", lambda: last + dt.timedelta(days=8)):
                tab.fill_market()
                self.assertEqual((tab.age_label.cget("text"), str(tab.age_label.cget("style"))),
                                 ("Last full scan 8 days ago", "Aged.TLabel"))
                ui.items.fill_items()
                self.assertIn("last full scan 8 days ago", ui.items.items_tab.footer.cget("text").lower())
                ui.notebook.select(ui.bags.bag_frame)
                app.root.update()
                self.assertIn("last full scan 8 days ago", ui.bags.bag_worth.cget("text"))

    def test_only_searches_so_far(self):
        with realistic.window(self) as ui:
            last = max(r["today"] for r in ui.app.auctions.table().values())
            with patch.object(auctions, "today", lambda: last + dt.timedelta(days=3)):
                self.assertEqual(ui.app.auctions.age(), "no full scan yet, newest price 3 days ago")
            ui.app.loaded["markets"].clear()
            self.assertEqual(ui.app.auctions.age(), "")


if __name__ == "__main__":
    unittest.main()
