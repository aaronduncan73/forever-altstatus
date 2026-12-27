from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from forever_app.saved import altdata


class Recipes(TestCase):
    @patch.object(altdata, "wowhead_names", return_value={})
    def test_per_profession_and_confirmed_empty(self, _names):
        sample = str(Path(__file__).parent / "sample-sv")
        other = {"chars": {"Ada Lovelace": {"profs": {"Cooking": 30},
                 "recipes": {"Cooking": {"bread": 2}}}}}
        fas = altdata.load_companion(sample)

        def read(af, companion):
            return altdata.collect_recipes(sample, af, companion)[0].get("Ada", {})

        both = read(other, fas)
        self.assertEqual(set(both), {"Cooking", "Tailoring"})
        vest = next(r for r in both["Tailoring"]["recipes"] if r["item"] == 2568)
        self.assertEqual(vest["spell"], 2385)
        self.assertFalse(vest["partial"])
        self.assertIn("Tailoring", read({}, fas))
        self.assertEqual(set(read(other, {})), {"Cooking"})
        ada = fas["chars"]["Ada Lovelace"]
        ada["recipes"] = {}
        self.assertIn("Cooking", read(other, fas))
        ada.update(professions={}, professionsAt=100)
        self.assertFalse(read(other, fas))

    def test_permutations_and_variants(self):
        def maker(reagents, made=1, partial=False):
            return {"Alchemy": {"recipes": [dict(item=801, name="Potion", made=made, spell=55,
                                                 partial=partial, reagents=reagents)]}}

        makers = [("Ada", maker([])), ("Bram", maker([(44, 2, 0)]))]

        def profit(entries):
            return altdata.crafting_profit(dict(entries), {801: {"m": 10000}}, {44}, {44: 1000})

        self.assertEqual(profit(makers), profit(makers[::-1]))
        result, = profit(makers)
        self.assertEqual(result["profit"], 7500)
        self.assertEqual(len(result["makers"]), 2)
        makers[0] = ("Ada", maker([(44, 3, 0)], partial=True))
        self.assertEqual(profit(makers)[0]["profit"], 7500)
        for recipe in (maker([(44, 3, 0)]), maker([(44, 2, 0)], made=2)):
            makers[0] = ("Ada", recipe)
            self.assertEqual(profit(makers), profit(makers[::-1]))
            self.assertEqual({r["variant"] for r in profit(makers)}, {"Variant 1", "Variant 2"})
