"""A recipe is the same recipe whichever addon saved it, and never one of a profession that was given up (invented recipes)."""
import unittest

from forever_altstatus.professions import recipes

VEST, CLOTH, THREAD = 2568, 2996, 2320
FACTS = {"name": "Brown Linen Vest", "item": VEST, "made": 2, "partial": False}
STOCK = {"Ada": {CLOTH: 7, THREAD: 9}}                      # cloth for three, thread for nine
NEEDS = [(CLOTH, 2, 7), (THREAD, 1, 9)]


def short(name):
    return name.split()[0]


class Sources(unittest.TestCase):
    def one(self, found, prof="Tailoring"):
        recipe, = found["Ada"][prof]["recipes"]
        self.assertEqual({key: recipe[key] for key in FACTS}, FACTS)
        self.assertEqual((recipe["reagents"], recipe["can_make"]), (NEEDS, 3))
        return recipe

    def companion(self, at=50, colour=2, known=None, **record):
        saved = {"at": at, "list": {3915: {"name": "Brown Linen Vest", "item": VEST, "made": 2, "category": 5, "colour": colour,
                                           "reagents": {1: {1: CLOTH, 2: 2}, 2: {1: THREAD, 2: 1}}}}, **record}
        return recipes.learned({}, {"categories": {5: {"order": 3, "name": "Cloth"}}}, {"Ada": {"recipes": {"Tailoring": saved}}},
                               {"Ada": {"Tailoring": (50, 75)} if known is None else known}, {}, STOCK, short)

    def alts_forever(self, colour=1, rank=50, professions=None, **more):
        person = {"profs": {"Tailoring": rank}, "profMax": {"Tailoring": 75}, "crafts": {"Tailoring": {VEST: "brown linen vest"}},
                  "recipes": {"Tailoring": {"brown linen vest": colour}}, "recipesAt": {"Tailoring": 99}, "bags": {CLOTH: 4, THREAD: 9}, "bank": {CLOTH: 3}, **more}
        saved = {"chars": {"Ada Lovelace": person}, "recipeCategories": {5: "3;Cloth"},
                 "recipeInfo": {"Tailoring": {"brown linen vest": f"70;Brown Linen Vest;,{CLOTH}:2,{THREAD}:1;3915;5;0;2"}}}
        return recipes.learned(saved, {}, {}, {"Ada": {"Tailoring": (rank, 75)}} if professions is None else professions, {}, {}, short)

    def datastore(self, colour=3, learned=1, levels=(1, 40, 55, 70), trade=3908, professions=None, skip=None):
        packed = 3915 << 7 | learned << 2 | colour
        saved = [("Ada", {"Professions": {1: {"Name": "Tailoring", "Categories": {1: [4, 5]}, "Crafts": {5: [packed]}}}})]
        info = {3915: {"name": "Brown Linen Vest", "item": VEST, "made": 2, "reagents": [(CLOTH, 2), (THREAD, 1)], "levels": levels, "trade": trade}}
        return recipes.from_datastore(saved, {"Ada": {"Tailoring": (50, 75)}} if professions is None else professions, skip or {}, {5: "Cloth"}, info, STOCK)

    def test_the_same_from_all_three(self):
        found = [self.companion(), self.alts_forever(), self.datastore()]
        for source in found:
            recipe = self.one(source)
            self.assertEqual(recipe["category"], "Cloth")
            self.assertEqual((recipe["spell"], source["Ada"]["Tailoring"]["skill"], source["Ada"]["Tailoring"]["max"]), (3915, 50, 75))
        self.assertEqual([source["Ada"]["Tailoring"]["recipes"][0]["category_order"] for source in found], [3, 3, 1])

    def test_the_colour(self):
        """What the game said counts only at the skill it was said at. Where the levels are known, they decide."""
        self.assertEqual([self.one(self.companion(at=at))["colour"] for at in (50, 49)], [2, None])
        self.assertIsNone(self.one(self.companion(colour=4))["colour"])
        self.assertEqual([self.one(self.alts_forever(rank=rank))["colour"] for rank in (69, 70)], [1, 3])
        self.assertIsNone(self.one(self.alts_forever(colour=7))["colour"])
        self.assertEqual([recipes.colour_at((1, 40, 55, 70), skill) for skill in (1, 39, 40, 54, 55, 69, 70, 300)], [0, 0, 1, 1, 2, 2, 3, 3])
        self.assertEqual([self.one(self.datastore(levels=levels))["colour"] for levels in ((1, 40, 55, 70), None)], [1, 3])

    def test_a_profession_that_was_given_up(self):
        self.assertEqual(self.companion(known={}), {})
        self.assertEqual(self.alts_forever(professions={"Ada": {}})["Ada"], {})
        self.assertEqual(self.datastore(professions={"Ada": {}}), {})
        self.assertEqual(self.datastore(trade=2259), {})                    # its spells were left behind in another one's list
        self.assertEqual(self.datastore(learned=0), {})
        self.assertEqual(self.datastore(skip={"Ada": {"Tailoring"}}), {})   # somebody else has read it

    def test_nothing_known_about_it(self):
        recipe, = self.alts_forever(recipes={"Tailoring": {"odd vest": True}})["Ada"]["Tailoring"]["recipes"]
        self.assertEqual((recipe["name"], recipe["item"], recipe["made"], recipe["partial"], recipe["can_make"], recipe["category_order"]), ("Odd Vest", None, 1, True, None, 9999))
        saved = [("Ada", {"Professions": {1: {"Name": "Tailoring", "Crafts": {5: [77 << 7 | 4 | 2]}}}})]
        recipe, = recipes.from_datastore(saved, {"Ada": {"Tailoring": (50, 75)}}, {}, {}, {}, {})["Ada"]["Tailoring"]["recipes"]
        self.assertEqual((recipe["name"], recipe["made"], recipe["colour"], recipe["partial"], recipe["category_order"]), ("Recipe 77", 1, 2, True, 9999))


class Ranks(unittest.TestCase):
    def test_who_is_asked_first(self):
        """The companion, then Alts Forever, Altoholic and Skillet. A read that found nothing is an answer too."""
        order, ranks, from_skillet = recipes.ranks(
            {"Ada": {"professions": {"Tailoring": {"rank": 50, "max": 75}, "Cooking": {}}}, "Bram": {"professionsAt": 5}, "Cora": {}},
            {"chars": {"Ada X": {"profs": {"Mining": 9}}, "Cora X": {"profs": {"Mining": 9, "Fishing": 3}, "profMax": {"Mining": 75}}, "Dora X": None}},
            {"Bram": {"Mining": (1, 75)}, "Dora": {"Alchemy": (5, 75)}}, {"Dora": {}, "Emma": {"Skinning": (2, 75)}}, short, ("Fishing", "Cooking"))
        self.assertEqual(ranks, {"Ada": {"Tailoring": (50, 75), "Cooking": (0, 0)}, "Bram": {}, "Cora": {"Mining": (9, 75), "Fishing": (3, 0)},
                                 "Dora": {"Alchemy": (5, 75)}, "Emma": {"Skinning": (2, 75)}})
        self.assertEqual(order, ["Alchemy", "Mining", "Skinning", "Tailoring", "Fishing", "Cooking"])
        self.assertEqual(from_skillet, ["Emma"])


if __name__ == "__main__":
    unittest.main()
