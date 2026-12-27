"""Offline SkillUp cost, data provenance and installation checks."""
from datetime import date
import json
from pathlib import Path
import tempfile
import unittest

from forever_app.professions import profplan, skillup


class PlanPrices(unittest.TestCase):
    def setUp(self):
        self.route = profplan.Route("alchemy", to=90)
        self.data = skillup.load()

    def test_fees_and_sources(self):
        self.assertEqual([skillup.rank_fee(self.data, "Alchemy", x)
                          for x in (75, 150, 225)], [450, 5000, 45000])
        self.assertIsNone(skillup.rank_fee(self.data, "Cooking", 150))
        sources = self.data["sources"]
        self.assertEqual(skillup.drop_source(sources["14504"], str), "world drop · chance unknown")
        self.assertIn("14266 (0.84%)", skillup.drop_source(sources["2700"], str))
        for blocked in ("566779", "566786", "Heavy Thorium Vein", "Demonsage"):
            self.assertNotIn(blocked, json.dumps(self.data))

    def test_vendor_before_auction_and_saved_quote_before_base(self):
        batch = profplan.Ledger()
        batch.buy["empty vial"] = 3
        batch.short["silverleaf"] = 2
        market = {3371: {"m": 60}, 1: {"m": 600, "days": [
            (date(2026, 12, i), p, p, 1) for i, p in enumerate((120, 90, 600), 1)]}}
        ids = {"empty vial": 3371, "silverleaf": 1}

        def price(seen):
            return skillup.price_batch(self.route, batch, self.data, ids, seen, market)

        self.assertEqual(price({}), ({"vendor": 12, "auction": 240}, []))
        self.assertEqual(price({3371: 3})[0]["vendor"], 9)
        del market[1]
        self.assertEqual(price({})[1], ["Silverleaf"])

    def test_partial_plan_and_known_recipe(self):
        result = profplan.plan(self.route, "Ada", profplan.Holdings({}), 70)
        gates = profplan.training(70, 90, 75, 20)
        known = ["Elixir of Minor Fortitude"]
        partial = skillup.estimate(result, gates, self.data, {}, {}, {}, known)
        self.assertIsNone(partial["average"])
        self.assertEqual(partial["lessons"], 0)
        priced = skillup.estimate(result, gates, self.data, {"earthroot": 1, "peacebloom": 2},
                                  {}, {1: {"m": 120}, 2: {"m": 35}}, [])
        self.assertEqual(priced["total"], 450 + 225 + 23 * (240 + 35 + 4))
        self.assertEqual(priced["average"], priced["total"] / 20)

    def test_stock_and_intermediates_count_once(self):
        batch = profplan.Ledger()
        batch.used.update({"silverleaf": 1, "fire oil": 5})
        batch.drawn["silverleaf"] = 1
        batch.made["fire oil"] = 5
        costs, missing = skillup.price_batch(self.route, batch, self.data, {"silverleaf": 1},
                                             {}, {1: {"m": 9}})
        self.assertEqual((costs, missing), ({"auction": 9}, []))


class Installed(unittest.TestCase):
    def test_newer_only_and_bad_file_falls_back(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path) / "SkillUpForever"
            data = folder / "Data"
            data.mkdir(parents=True)
            toc = folder / "SkillUpForever.toc"
            for name in skillup.FILES:
                (data / (name + ".lua")).write_text("-- wow_classic_beta 1.60.1.71346\n")
            toc.write_text("## Version: 1.23.1")
            newer = dict(skillup.load(), vendors={"empty vial": [3371, 8]})
            with patch.object(skillup, "convert", return_value=newer) as convert:
                self.assertFalse(skillup.load(path).get("installed"))
                convert.assert_not_called()
                toc.write_text("## Version: 1.100.0")
                self.assertEqual(skillup.load(path)["vendors"]["empty vial"][1], 8)
                convert.assert_called_once()
            (data / "Vendor.lua").write_text("invalid")
            self.assertEqual(skillup.load(path)["vendors"]["empty vial"][1], 4)
