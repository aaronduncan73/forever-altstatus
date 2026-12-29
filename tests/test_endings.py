"""Green gear with a random ending: each "of the Bear" at its own price, wherever it is valued."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ahprice
from forever_app.market import marketsalvage
from forever_app.saved import accounts, altdata, inventoryfacts
from forever_altstatus.makeroom import SELL, Around, Item, Room
from forever_altstatus.market import auctionator, prices
from forever_altstatus.saved import cbor, endings, mail
from forever_altstatus.saved.luatext import literal
from tests import realistic, test_accounts

MAIL, LINEN = 900003, 2589
BEAR, OWL, WOLF, STAMINA = 12722, 12691, 12726, 12690
# In the shape of Auctionator's own list: "of Stamina" is in there twice, and an older scan went by the other one
LIST = '''Names = {
"of the Bear",
"of Stamina",
"of the Owl",
"of the Wolf",
"of Stamina",
}
Numbers = {
[12722] = 1, --of the Bear
[12691] = 3, --of the Owl
[12726] = 4, --of the Wolf
[12690] = 5, --of Stamina
[12999] = 77,
}
'''
NUMBERS = {BEAR: (1,), OWL: (3,), WOLF: (4,), STAMINA: (2, 5)}
WORDS = {BEAR: "of the Bear", OWL: "of the Owl", WOLF: "of the Wolf", STAMINA: "of Stamina"}


def link(item, ending=None, name="Rat-Gnawed Mail"):
    more = ":::1:%d:::::" % ending if ending else ":::::::::"
    return "|cnIQ2:|Hitem:%d::::::::20:1489%s|h[%s]|h|r" % (item, more, name + (" " + WORDS[ending] if ending else ""))


def record(price, *days):
    return {"m": price, "h": {str(day): price for day in days}}


def listed(sv):
    folder = sv.parents[3] / "Interface" / "AddOns" / "Auctionator" / "Data_Forever"
    folder.mkdir(parents=True)
    (folder / "Suffixes.lua").write_text(LIST)


def scanned(sv, realm="PvE Alliance", **prices):
    """Auctionator's file with these prices."""
    blob = "".join("\\%03d" % byte for byte in cbor.packed({key.replace("_", ":"): value for key, value in prices.items()}))
    (sv / "Auctionator.lua").write_text('\nAUCTIONATOR_PRICE_DATABASE = {\n["__dbversion"] = 8,\n["%s"] = {\n"%s",\n},\n}\n' % (realm, blob),
                                        encoding="latin-1")


class Links(unittest.TestCase):
    def test_the_ending_is_the_bonus_in_the_link(self):
        self.assertEqual(endings.bonuses(link(MAIL, BEAR)), [BEAR])
        self.assertEqual(endings.bonuses("item:6268::::::::13:1488:::2:12728:99"), [12728, 99])
        self.assertEqual(endings.kind(MAIL, link(MAIL, BEAR)), (MAIL, BEAR))
        for plain in (link(MAIL), "", None, 7, "item:6268", "item:6268::::::::13:1488:::x:12728", "|Hquest:5|h"):
            self.assertEqual((endings.bonuses(plain), endings.kind(MAIL, plain)), ([], MAIL))

    def test_a_kind_and_its_words(self):
        self.assertEqual([endings.number(kind) for kind in (MAIL, (MAIL, BEAR))], [MAIL, MAIL])
        self.assertEqual(endings.of({"id": MAIL, "link": link(MAIL, OWL)}), (MAIL, OWL))
        self.assertEqual(endings.of({"id": MAIL, "kind": (MAIL, OWL)}), (MAIL, OWL))
        self.assertEqual(endings.of({"id": LINEN}), LINEN)
        self.assertEqual([endings.plain(name) for name in ("Sage's Cloak of the Owl", "Ring of the Moon of Stamina", "Linen Cloth")],
                         ["Sage's Cloak", "Ring of the Moon", "Linen Cloth"])
        self.assertEqual(endings.words({"id": MAIL, "kind": (MAIL, OWL), "item": "Rat-Gnawed Mail of the Owl"}), " of the Owl")
        self.assertEqual(endings.words({"id": 5, "kind": 5, "item": "Ladle of the Deep Shelf"}), "")


class Auctionator(unittest.TestCase):
    """What it saves under "gr:<item>:<number>"."""

    def test_its_own_numbers(self):
        self.assertEqual(auctionator.endings(LIST), NUMBERS)
        self.assertEqual(auctionator.keys((MAIL, STAMINA), NUMBERS), ["gr:900003:2", "gr:900003:5"])
        self.assertEqual([auctionator.keys(kind, NUMBERS) for kind in (MAIL, (MAIL, 5))], [[], []])
        self.assertEqual(auctionator.endings("nothing of the kind"), {})

    def test_reading_on_past_those_that_nobody_has(self):
        def whole(price):
            return {"m": price, "h": {"2551": price, "2552": price}, "l": {"2552": price - 1}, "a": {"2552": 300}}
        saved = {"900003": whole(140), "gr:900003:1": whole(90000), "gr:900003:3": whole(140), "gr:900003:4": {"m": 7}, "7": whole(5)}
        seen = set()
        read = cbor.tables(cbor.packed(saved), auctionator.past_endings(seen, {"gr:900003:1"}))
        self.assertEqual(saved.pop("gr:900003:3"), whole(140))
        self.assertEqual(read, saved)                   # the fourth has another shape, so it is read like the rest
        self.assertEqual((seen, auctionator.varied(saved)), ({"900003"}, {"900003"}))

    def test_one_record_by_itself(self):
        blocks = [cbor.packed({"gr:15231:14": record(6, 9), "1": record(2, 9)}), cbor.packed({"gr:15231:1": record(5, 9)})]
        self.assertEqual(auctionator.one(blocks, "gr:15231:1"), record(5, 9))           # not the longer one, which starts the same
        self.assertEqual(auctionator.one(blocks, "gr:15231:14"), record(6, 9))
        self.assertIsNone(auctionator.one(blocks, "gr:15231:2"))
        self.assertIsNone(auctionator.one([blocks[1][:-3]], "gr:15231:1"))              # cut short
        self.assertEqual(auctionator.one([blocks[1][:-3], blocks[1]], "gr:15231:1"), record(5, 9))


class Prices(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sv = Path(folder.name) / "WTF" / "Account" / "ONE" / "SavedVariables"
        self.sv.mkdir(parents=True)
        listed(self.sv)

    def read(self, *kinds):
        market, found = altdata.collect_prices(self.sv, kinds)
        return market["A"], found["A"]

    def test_its_own_ending_or_else_the_cheapest(self):
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_1": record(9000, 9), "gr_900003_3": record(140, 9), "2589": record(5, 9)})
        market, own = self.read((MAIL, BEAR), (MAIL, WOLF), LINEN)
        self.assertEqual(list(own), [(MAIL, BEAR)])
        self.assertEqual([prices.usual_price(prices.of(kind, market, own)) for kind in ((MAIL, BEAR), (MAIL, WOLF), MAIL, LINEN)],
                         [9000, 140, 140, 5])
        self.assertEqual([(prices.doubt(prices.of(kind, market, own)) or [None])[0] for kind in ((MAIL, WOLF), MAIL)], ["varied"] * 2)
        self.assertNotIn("varied", own[MAIL, BEAR])
        self.assertNotIn("varied", market[LINEN])

    def test_the_newer_of_two_numbers_for_one_name(self):
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_2": record(300, 5), "gr_900003_5": record(700, 8, 9)})
        self.assertEqual(self.read((MAIL, STAMINA))[1][MAIL, STAMINA]["m"], 700)
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_2": record(300, 9), "gr_900003_5": record(700, 5, 6)})
        os.utime(self.sv / "Auctionator.lua", (1000, 1000))     # it is as long as the first, and Windows can give both one time
        self.assertEqual(self.read((MAIL, STAMINA))[1][MAIL, STAMINA]["m"], 300)

    def test_old_ones_are_judged_by_the_whole_scan(self):
        """An ending last listed three weeks ago has no price "now", though it is the newest thing known about that ending."""
        scanned(self.sv, **{"900003": record(140, 30), "gr_900003_1": record(9000, 9), "2589": record(5, 30)})
        market, own = self.read((MAIL, BEAR))
        self.assertEqual(own[MAIL, BEAR]["today"], market[LINEN]["today"])
        self.assertEqual(prices.doubt(own[MAIL, BEAR])[0], "old")

    def test_a_new_ending_is_looked_up_in_the_same_scan(self):
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_1": record(9000, 9), "gr_900003_3": record(400, 9)})
        with patch.object(auctionator, "decode", wraps=auctionator.decode) as decode:
            first, own = self.read((MAIL, BEAR))
            self.assertEqual(set(own), {(MAIL, BEAR)})
            again, own = self.read((MAIL, BEAR), (MAIL, OWL))
            self.assertEqual({kind: found["m"] for kind, found in own.items()}, {(MAIL, BEAR): 9000, (MAIL, OWL): 400})
            self.assertEqual((decode.call_count, again is first), (1, True))

    def test_without_auctionators_list(self):
        (self.sv.parents[3] / "Interface/AddOns/Auctionator/Data_Forever/Suffixes.lua").unlink()
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_1": record(9000, 9)})
        market, own = self.read((MAIL, BEAR))
        self.assertEqual((own, prices.of((MAIL, BEAR), market, own)["m"]), ({}, 140))

    def test_on_the_command_line(self):
        scanned(self.sv, **{"900003": record(140, 9), "gr_900003_1": record(9000, 9), "2589": record(5, 9)})
        (self.sv / "Syndicator.lua").write_text("SYNDICATOR_DATA = " + literal({"Characters": {"Ada-Default": {"bags": [[
            {"itemID": MAIL, "itemCount": 1, "itemLink": link(MAIL, ending), "quality": 2, "isBound": False} for ending in (BEAR, WOLF)]]}}}))
        with patch("sys.argv", ["price", "--sv", str(self.sv), "--holdings", "--json"]), redirect_stdout(StringIO()) as out:
            ahprice.main()
        self.assertEqual([(row["name"], row["each_copper"]) for row in json.loads(out.getvalue())["items"]],
                         [("Rat-Gnawed Mail of the Bear", 9000), ("Rat-Gnawed Mail of the Wolf", 140)])

    def test_every_accounts_scan_counts_for_a_piece(self):
        """The piece is on one account, and the auction house was scanned on the other."""
        with tempfile.TemporaryDirectory() as home:
            folders = accounts.siblings(test_accounts.fixture(home))
            held, seen = (Path(folder) for _name, folder in folders)
            listed(seen)
            scanned(seen, **{"900003": record(140, 9), "gr_900003_1": record(9000, 9)})
            (held / "Syndicator.lua").write_text("SYNDICATOR_DATA = " + literal({"Characters": {"Ada North-Default": {
                "bags": [[{"itemID": MAIL, "itemCount": 1, "itemLink": link(MAIL, BEAR), "quality": 2, "isBound": False}]]}}}))
            row, = (row for row in accounts.load(folders)["items"] if row["id"] == MAIL)
            self.assertEqual((row["item"], row["unit"]), ("Rat-Gnawed Mail of the Bear", 9000))


class Stacks(unittest.TestCase):
    def test_a_letter_for_each_ending(self):
        """Two pieces with one number in the mailbox: neither gets the other's days."""
        letters = [{"item_id": MAIL, "name": "Rat-Gnawed Mail " + WORDS[ending], "count": 1, "money": 0, "left": left, "returned": False,
                    "sender": sender, "quality": 2, "link": link(MAIL, ending), "read": True}
                   for ending, left, sender in ((BEAR, 3.0, "Cora"), (OWL, 20.0, "Dora"))]
        stacks = [{"id": MAIL, "count": 1, "quality": 2, "name": "Rat-Gnawed Mail " + WORDS[ending], "bound": False,
                   "link": link(MAIL, ending), "left": None} for ending in (OWL, BEAR)]
        self.assertEqual({endings.of(cell): (cell["sender"], cell["left"]) for cell in mail.mail_cells(letters, stacks)},
                         {(MAIL, BEAR): ("Cora", 3.0), (MAIL, OWL): ("Dora", 20.0)})

    def test_make_room_sells_each_where_it_brings_more(self):
        around = Around("Ada", 30, asks={(1, BEAR): 9000, 1: 60}, vendor={1: 100})
        lines = Room(around).advise([Item(1, "Vest " + WORDS[n], 1, 1, quality=2, ending=n) for n in (BEAR, OWL)])
        self.assertEqual({(line.action, line.item.ending, line.why) for line in lines},
                         {(SELL, BEAR, "at the auction house"), (SELL, OWL, "to any vendor")})


HELD = {"Ada Lovelace": BEAR, "Bram Stoker": BEAR, "Cora Pearl": OWL, "Dora Maar": WOLF}


def with_endings(sv):
    """Ada and Bram have one of the Bear, Cora one of the Owl, and Dora one of the Wolf, which nobody sells."""
    listed(sv)
    saved = realistic.syndicator()
    for name, ending in HELD.items():
        character = saved["Characters"][name + "-PvE"]
        character["bags"][1][3] = dict(realistic.stack(MAIL), itemLink=link(MAIL, ending))
    (sv / "Syndicator.lua").write_text("SYNDICATOR_DATA = " + literal(saved), encoding="utf-8")
    (sv / "Auctionator.lua").write_text(realistic.auctions(**{"gr:900003:1": 90000, "gr:900003:3": 14000}), encoding="latin-1")


class InTheWindow(unittest.TestCase):
    """The same price for a piece on every page."""

    def test_each_at_the_price_of_its_ending(self):
        with realistic.window(self, with_endings) as ui:
            app = ui.app
            bear, owl, wolf = ((MAIL, ending) for ending in (BEAR, OWL, WOLF))
            text = {kind: altdata.price_text(app.auctions.usual(kind)) + app.auctions.doubt(kind) for kind in (bear, owl, wolf)}
            self.assertEqual(text, {bear: "8g 99s 97c", owl: "1g 39s 97c", wolf: "1g 39s 97c ?"})
            tree = ui.items.items_tab.tree
            self.assertEqual({kind: (tree.set(row, "Item"), tree.set(row, "Each")) for row, kind in ui.items.item_rows.items()
                              if endings.number(kind) == MAIL and tree.set(row, "Item") != "Rat-Gnawed Mail"},
                             {kind: ("Rat-Gnawed Mail " + WORDS[kind[1]], words) for kind, words in text.items()})
            tab = app.market_tab
            tab.market_view.set("Selling")
            tab.fill_market()
            tree = tab.market_tab.tree
            selling = {kind: (tree.set(row, "Count"), tree.set(row, "Each")) for row, (kind, _craft) in tab.market_rows.items()}
            self.assertEqual({kind: selling[kind] for kind in text}, {bear: ("2", text[bear]), owl: ("1", text[owl]), wolf: ("1", text[wolf])})
            for who, kind in (("Ada", bear), ("Cora", owl), ("Dora", wolf)):
                app.bags_tab.open_baganator(who)
                slot = next(s for _where, s in inventoryfacts.placed(app.bags[who]) if endings.of(s) == kind)
                lines = []
                app.bags_tab._item_lines(lines, slot)
                self.assertIn("Usually %s each at the auction house" % text[kind], lines)

    def test_the_items_own_page_names_them(self):
        with realistic.window(self, with_endings) as ui:
            app = ui.app
            app.panel.open_item(MAIL)
            shown = app.panel.drawer_text.get("1.0", "end")
            for words in ("Ada: 1 of the Bear in bags", "Dora: 1 of the Wolf in bags", "Of the Bear: usually 8g 99s 97c",
                          "Of the Owl: usually 1g 39s 97c", "The cheapest ending: usually 1g 39s 97c ?"):
                self.assertIn(words, shown)
            self.assertNotIn("Of the Wolf: usually", shown)
            app.market_tab.reveal((MAIL, BEAR))
            self.assertIn("Rat-Gnawed Mail of the Bear  -  usually 8g 99s 97c", app.market_tab.chart_title.cget("text"))
            app.market_tab.show_chart(MAIL)
            self.assertIn("Rat-Gnawed Mail, its cheapest ending", app.market_tab.chart_title.cget("text"))
            app.market_tab.open_market_item((MAIL, WOLF))
            shown = app.panel.drawer_text.get("1.0", "end")
            self.assertTrue(shown.startswith("Rat-Gnawed Mail of the Wolf\n"), shown[:80])
            self.assertIn("each ending has a price of its own, and this is that of the cheapest", shown)

    def test_found_by_its_full_name(self):
        with realistic.window(self, with_endings) as ui:
            found = [(item, name) for item, name in ui.search.item_entries() if item == MAIL]
            self.assertEqual(Counter(found), Counter([(MAIL, "Rat-Gnawed Mail"), *((MAIL, "Rat-Gnawed Mail " + WORDS[n]) for n in (BEAR, OWL, WOLF))]))

    def test_sold_or_disenchanted(self):
        with realistic.window(self, with_endings) as ui:
            app = ui.app
            for who in app.by_name:
                app.prof_rows.setdefault(who, {})["Enchanting"] = (225, 300)
            salvage = marketsalvage.Salvage(app.market_tab)
            sells = {endings.of(slot): salvage.sells(slot) for _where, slot in inventoryfacts.placed(app.bags["Ada"]) if slot["id"] == MAIL}
            self.assertEqual(sells, {(MAIL, BEAR): (89997 * .95, "")})
            room = {line.item.kind: line for line in app.bags_tab.room.lines("Ada")}
            self.assertAlmostEqual(room[MAIL, BEAR].worth, 89997 * .95)


if __name__ == "__main__":
    unittest.main()
