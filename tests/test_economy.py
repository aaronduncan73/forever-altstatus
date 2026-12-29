"""Observable economy contracts on synthetic saved files and two realms."""
import subprocess
import sys
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from forever_app.saved import accounts, altdata, belongings
from forever_altstatus.market import prices
from forever_altstatus.professions import addons
from forever_app.professions import profplan
from tools.smoke_package import sample, sample_market


def fixture(root):
    sv = sample(root)
    sample_market(sv)
    (sv / "DataStore_Mails.lua").write_text("DataStore_Mails_Characters={}")
    (sv / "Syndicator.lua").write_text(
        'SYNDICATOR_DATA={Characters={Ada={bags={{{itemID=2589,itemCount=8,'
        'itemLink="|Hitem:2589:0|h[Linen Cloth]|h"},{itemID=6948,isBound=true},'
        '{itemID=9001}}},mail={{itemID=2589,itemCount=2}}}}}')
    (sv / "ForeverAltStatus.lua").write_text(
        'ForeverAltStatusDB={chars={Ada={professions={Tailoring={rank=55,max=75}},'
        'recipes={Tailoring={at=55,list={[2385]={name="Vest",item=2568,made=2,'
        'reagents={{2589,2},{2320,1}}}}}}}},vendor={[2320]={price=10}}}')
    data = root / "Interface/AddOns/SkillUpForever/Data"
    data.mkdir(parents=True)
    (data / "Recipes.lua").write_text(
        "ns.RecipeData = {\n\t[2385] = { skillLine = 197, reagents = { { itemID = 2589, quantity = 2 }, "
        "{ itemID = 2320, quantity = 1 } }, output = { itemID = 2568, quantity = 2 } },\n}\n")
    return sv


def cli(sv, *args):
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1]/"altstatus.py"),
                           "price", "--sv", str(sv), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=30, check=True)
    return proc.stdout, proc.stderr


class Economy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sv = fixture(Path(tmp.name))

    def test_craft_through_reservation_and_profit(self):
        data = altdata.load_all(self.sv)
        self.assertEqual(data["catalog"][2385]["reagents"], [(2589, 2), (2320, 1)])
        stock = profplan.Holdings(data["items"])
        reserved = stock.earmarks({"Ada": {"linen cloth": 4}, "Bram": {"linen cloth": 8}})
        self.assertEqual(reserved["Ada"]["Ada"]["linen cloth"], 4)
        self.assertEqual(reserved["Bram"]["Ada"]["linen cloth"], 6)
        self.assertEqual(stock.owned("Ada")["linen cloth"], 10)
        row, = altdata.crafting_profit(data["recipes"], data["markets"][""], *data["vendor"],
                                       data["catalog"], data["prof_rows"])
        self.assertEqual((row["made"], row["sells"], row["cost"], row["profit"]), (2, 380, 31, 349))
        self.assertEqual(row["reagents"], [(2320, 1, 10, "vendor"), (2589, 2, 10.5, "ah")])
        self.assertEqual(altdata.price_text(row["profit"]), "3s 49c")
        self.assertEqual(self.render(row, data["markets"][""]), ("3s 80c", "31c", "3s 49c"))

    def render(self, row, market):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from forever_app.market.tab_market import MarketTab

        tab = MarketTab(SimpleNamespace(market=market), None)
        tab.market_tab, tab.market_rows = Mock(), {}
        with patch.object(tab, "people_text", return_value="Ada"), \
                patch.object(tab, "names_picture", return_value=None), \
                patch.object(tab, "under_vendor", return_value=False):
            tab._craft_row(row, "Vest")
        return tab.market_tab.add.call_args.args[0][4:7]

    def test_per_profession_sources_and_confirmed_empty(self):
        (self.sv / "Skillet.lua").write_text(
            'SkilletDB={tradeSkills={Ada={{name="Tailoring",rank=9,maxRank=75}}}}')
        (self.sv / "DataStore_Crafts.lua").write_text(
            'DataStore_Crafts_Characters={{Professions={{Name="Tailoring",Crafts={{305284}}}},Ranks={4915220}}}')
        af = {"chars": {"Ada": {"profs": {"Tailoring": 35}, "recipes": {"Tailoring": {"vest": 1}}}}}
        def rank(other, current):
            return altdata.collect_professions(self.sv, other, current)[1]["Ada"]["Tailoring"][0]
        self.assertEqual(rank(af, altdata.load_companion(self.sv)), 55)
        self.assertEqual(rank(af, {}), 35)
        self.assertEqual(rank({}, {}), 20)
        self.assertEqual(altdata.collect_recipes(self.sv, {}, {})[0]["Ada"]["Tailoring"]["recipes"][0]["spell"], 2385)
        empty = {"chars": {"Ada": {"professionsAt": 1, "professions": {}}}}
        self.assertFalse(altdata.collect_recipes(self.sv, af, empty)[0].get("Ada"))
        (self.sv / "DataStore_Crafts.lua").unlink()
        self.assertEqual(rank({}, {}), 9)

    def test_single_and_combined_zero_and_absent(self):
        left = altdata.load_all(self.sv)
        rows = accounts.merge([("A", left)], {"A": 1})["items"]
        self.assertEqual([(r["id"], r["where"], r["value"]) for r in rows],
                         [(2589, "bags", 84), (6948, "bags", None), (9001, "bags", None), (2589, "mail", 21)])
        self.assertEqual(altdata.coverage(rows), "Priced subtotal 1s 05c · 2 of 4 stacks priced")
        combined = accounts.merge([("A", left), ("B", altdata.load_all(self.sv))], {"A": 1, "B": 2})
        self.assertEqual(altdata.coverage(combined["items"]), "Priced subtotal 2s 10c · 4 of 8 stacks priced")
        self.assertEqual([r["character"] for r in combined["items"]], ["Ada (A)"] * 4 + ["Ada (B)"] * 4)
        self.assertEqual([r["value"] for r in combined["items"]], [84, None, None, 21] * 2)
        self.assertEqual([altdata.price_text(r["value"]) for r in rows], ["84c", "no price", "no price", "21c"])

    def test_one_link_scan_and_container_pass(self):
        from forever_app.saved import inventory
        with patch.object(belongings, "syndicator_names", wraps=belongings.syndicator_names) as links, \
                patch.object(inventory, "containers", wraps=inventory.containers) as containers:
            altdata.load_all(self.sv)
        links.assert_called_once()
        containers.assert_called_once()

    def test_bank_fallback_keeps_numbered_slots_without_duplicates(self):
        (self.sv / "DataStore_Containers.lua").write_text(
            "DataStore_Containers_Characters={{Containers={[6]={info=32,items={[3]=169672708}}}}}")
        for tabs, expected in (("", 4), ("{slots={}}", 4), ("{slots={{}}}", 0),
                               ("{slots={[3]={itemID=2589,itemCount=2}}}", 2)):
            (self.sv / "Syndicator.lua").write_text(
                "SYNDICATOR_DATA={Characters={Ada={bankTabs={" + tabs + "}}}}")
            data = altdata.load_all(self.sv)
            bank = [row for row in data["items"] if row["where"] == "bank"]
            self.assertEqual(sum(row["count"] for row in bank), expected)
            if expected:
                slots = data["bags"]["Ada"]["bank_slots"][0]
                self.assertEqual(slots[:2], [None, None])
                self.assertEqual(slots[2]["count"], expected)

    def test_one_catalogue_per_refresh_with_isolated_trainer_overlays(self):
        import shutil
        other = self.sv.parents[1] / "B" / "SavedVariables"
        shutil.copytree(self.sv, other)
        (self.sv / "SkillUpForever.lua").write_text(
            "SkillUpForeverDB={trainer={Tailoring={[2385]={77,35}}}}")
        folders = [("A", str(self.sv)), ("B", str(other))]
        with patch.object(addons, "skillup_data", wraps=addons.skillup_data) as build:
            plain = accounts.load(folders)["catalog"][2385]
            first = accounts.load(folders[::-1])["catalog"][2385]
            self.assertEqual(build.call_count, 2)
        self.assertEqual((plain["fee"], first["fee"], first["skill"]), (None, 77, 35))

    def test_scan_basis_ties_and_stale(self):
        record = altdata.collect_prices(self.sv)[0][""][2589]
        day = record["today"]
        self.assertEqual((record["m"], altdata.usual_price(record)), (12, 10.5))
        stale = dict(record, today=day.replace(year=day.year + 1))
        self.assertTrue(altdata.price_basis(stale)["stale"])
        self.assertEqual(altdata.usual_price(stale), 11)
        other = dict(record, m=19)
        for stamp, expected in ((1, 12), (2, 19)):
            merged = prices.market([(1, {2589: record}), (stamp, {2589: other})])
            self.assertEqual(merged[2589]["m"], expected)
        next_day = day.replace(year=day.year + 1)
        mixed = prices.market([(1, {2589: record}), (2, {1: {"m": 5, "days": [(next_day, 5, 5, 1)]}})])
        self.assertEqual(mixed[2589]["today"], next_day)
        self.assertEqual(record["today"], day)

    def test_real_cli_realms_and_coverage(self):
        out, err = cli(self.sv, "--holdings", "--csv")
        self.assertEqual(err, "")
        self.assertEqual(out.splitlines(), ["id,name,quantity,each_copper,total_copper",
                                            "2589,Linen Cloth,10,10,105"])
        out, err = cli(self.sv, "--holdings", "--coverage", "--json")
        self.assertEqual(err, "3 of 4 stacks priced · 1 unpriced\n")
        self.assertEqual([item["id"] for item in json.loads(out)["items"]], [2589, 6948])
        out, err = cli(self.sv, "--realm", "Bram", "--holdings", "--json")
        self.assertEqual((json.loads(out)["total_copper"], err), (70, ""))
        out, err = cli(self.sv, "2589", "9001", "--json")
        self.assertEqual([item.get("last_min") for item in json.loads(out)["items"]], [12, None])

    def test_decode_count_scope_and_replacement(self):
        import os
        import shutil
        from forever_altstatus.market import auctionator
        other = self.sv.parents[1] / "B" / "SavedVariables"
        shutil.copytree(self.sv, other)
        folders = [("A", self.sv), ("B", other)]
        with patch.object(auctionator, "decode", wraps=auctionator.decode) as decode:
            accounts.load(folders)
            self.assertEqual(decode.call_count, 2)
            accounts.load(folders)
            self.assertEqual(decode.call_count, 2)
            self.assertEqual(altdata.collect_prices(other)[0][""][2589]["m"], 12)
            path = self.sv / "Auctionator.lua"
            before = path.stat()
            updated = path.read_bytes().replace(br"\012\097\104", br"\013\097\104")
            self.assertNotEqual(updated, path.read_bytes())
            path.write_bytes(updated)
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 2_000_000_000))
            self.assertEqual(altdata.collect_prices(self.sv)[0][""][2589]["m"], 13)
            self.assertEqual(altdata.collect_prices(other)[0][""][2589]["m"], 12)

    def test_damaged_block_keeps_quotes_and_warns_again_on_cached_refresh(self):
        from forever_app.start.mainwindow import MainWindow
        from unittest.mock import Mock
        import shutil

        other = self.sv.parents[1] / "B" / "SavedVariables"
        shutil.copytree(self.sv, other)
        path = self.sv / "Auctionator.lua"
        path.write_bytes(path.read_bytes().replace(b"  },", b'    "\\028",\n  },', 1))
        folders = [("A", self.sv), ("B", other)]
        for _ in range(2):
            data = accounts.load(folders)
            self.assertEqual(data["markets"][""][2589]["m"], 12)
            self.assertEqual(len(data["market_warnings"]), 1)
            self.assertIn("A:", data["market_warnings"][0])
            window = Mock()
            window.app.loaded, window.app.characters, window.app.folders = data, [], folders
            MainWindow.describe_load(window, "Refreshed.")
            self.assertIn("incomplete", window.say.call_args.args[0])
        out, err = cli(self.sv, "2589", "--json")
        self.assertEqual(json.loads(out)["items"][0]["last_min"], 12)
        self.assertIn("skipped a damaged block in Ada", err)
        sample_market(self.sv)
        self.assertFalse(accounts.load(folders).get("market_warnings"))

    def test_holdings_uses_one_decode_and_the_requested_realm(self):
        import ahprice
        from contextlib import redirect_stdout
        from forever_altstatus.market import auctionator
        from io import StringIO
        with patch.object(auctionator, "decode", wraps=auctionator.decode) as decode, \
                patch("sys.argv", ["price", "--sv", str(self.sv), "--holdings", "--json", "--realm", "Bram"]), \
                redirect_stdout(StringIO()) as out:
            ahprice.main()
        decode.assert_called_once()
        self.assertEqual(json.loads(out.getvalue())["total_copper"], 70)

    def test_fee_and_thresholds_include_the_boundary(self):
        from forever_altstatus.market import profit

        limits = profit.flip_limits({"flip_markup": 100, "flip_min_profit": 9})
        self.assertEqual(limits, (1, 900))
        for price, qualify in ((1999, False), (2000, True)):
            self.assertEqual(profit.possible_flip(price, 250, *limits), qualify)
            self.assertEqual(bool(profit.above_vendor({1: {"m": price}}, {1: 1000}, *limits)), qualify)
        self.assertEqual(profit.flip_limits({"flip_markup": "bad", "flip_min_profit": None}), (1, 1000))

    def test_vendor_only_reprice_and_unknown(self):
        data = altdata.load_all(self.sv)
        for charged, expected in (({2320: 4, 2589: 8}, 360), ({2320: 7, 2589: 8}, 357), ({2320: 7}, None)):
            row, = altdata.crafting_profit(data["recipes"], {2568: {"m": 200}}, set(charged), charged)
            self.assertEqual(row["profit"], expected)
            self.assertEqual(row["reagents"][-1][-1], "vendor" if expected else None)
            if expected is None:
                self.assertIsNone(row["cost"])
                self.assertEqual(self.render(row, data["markets"][""]), ("3s 80c", "?", "?"))
                self.assertEqual(altdata.price_text(row["profit"]), "no price")
