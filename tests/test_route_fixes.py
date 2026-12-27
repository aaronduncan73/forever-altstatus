from collections import Counter
import unittest

from forever_app.professions import profplan, skillup


class RouteFixes(unittest.TestCase):
    def test_yields_and_attempts(self):
        route = profplan.Route("engineering")
        steps = {e["craft"]: e for e in route.plan}
        stock = Counter({"silver bar": 1})
        route.craft(stock, steps["Silver Contact"], 1, profplan.Ledger())
        self.assertEqual(stock["silver contact"], 5)
        for name, count, made in (("Rough Copper Bomb", 28, 56), ("Coarse Dynamite", 9, 18),
                                  ("Silver Contact", 8, 40), ("Iron Grenade", 3, 9),
                                  ("Hi-Explosive Bomb", 20, 80)):
            self.assertEqual(steps[name]["crafts"], count)
            self.assertEqual(steps[name]["yields"] * count, made)

    def test_pants_start_at_210(self):
        route = profplan.Route("leatherworking", to=250)
        steps = {e["craft"]: e for e in route.plan}
        self.assertEqual(steps["Nightscape Headband"]["to"], 210)
        self.assertEqual(steps["Nightscape Pants"]["from"], 210)
        self.assertEqual(profplan.demand(route, {}, 200).short["thick leather"], 480)
        self.assertEqual(profplan.demand(route, {}, 210).short["thick leather"], 420)

    def test_split_keeps_surplus(self):
        route = profplan.Route("enchanting")
        key = "lesser magic essence"
        self.assertTrue(route.make[key]["split"])
        stock = Counter({"greater magic essence": 1})
        ledger = profplan.Ledger()
        route.take(stock, key, 2, ledger)
        self.assertEqual(stock[key], 1)
        self.assertFalse(ledger.short)

    def test_trainer_recipe(self):
        lesson = skillup.load()["recipes"]["Tailoring"]["black mageweave leggings"]
        self.assertEqual(lesson["fee"], 3600)
