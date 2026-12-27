"""Headless Professions bar and recipe display regressions."""
import unittest

from forever_app.professions import profplan
from forever_app.saved import altdata


class ProfessionDisplayTests(unittest.TestCase):
    def test_plan_sync_without_route_never_keeps_previous_profession(self):
        for name in ("Mining", "Herbalism", "Skinning", "Fishing"):
            for previous in ("", "Tailoring"):
                with self.subTest(profession=name, previous=previous):
                    value, message = profplan.plan_sync(name, previous)
                    self.assertEqual(value, name)
                    self.assertIn(name, message)
                    self.assertIsNone(profplan.route_key(value))

    def test_plan_sync_restores_supported_choice_and_has_no_implicit_default(self):
        self.assertEqual(profplan.plan_sync("Alchemy", "Cooking"), ("Alchemy", ""))
        self.assertEqual(profplan.plan_sync("First Aid", "Tailoring"), ("First Aid", ""))
        self.assertEqual(profplan.plan_sync(None, "Tailoring"), ("Tailoring", ""))
        name, message = profplan.plan_sync(None)
        self.assertEqual(name, "")
        self.assertTrue(message)

    def test_unknown_count_is_distinct_from_zero(self):
        self.assertEqual(altdata.recipe_capacity(None), ("—", None))
        self.assertEqual(altdata.recipe_capacity(0), (0, 0))
        self.assertEqual(altdata.recipe_capacity(12), (12, 12))

    def test_incomplete_price_has_one_consistent_label(self):
        self.assertEqual(altdata.recipe_vendor_cost(120, True), "1s 20c")
        self.assertEqual(altdata.recipe_vendor_cost(120, False), "1s 20c + ?")
        self.assertEqual(altdata.recipe_vendor_cost(0, False), "?")
