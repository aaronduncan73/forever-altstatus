"""Preferred crafts: where they fit in a levelling route, and choosing them in the window."""
import tempfile
import unittest

from forever_app.professions import profplan
from forever_altstatus.professions import preferred
from tests import realistic

WOOLEN = dict(reagents={"Bolt of Woolen Cloth": 3, "Fine Thread": 1}, makes="Woolen Bag", yields=1)
SILK = dict(reagents={"Bolt of Silk Cloth": 3}, makes="Small Silk Pack", yields=1)


def ranges(route):
    return [(e["from"], e["to"], e["craft"]) for e in route.plan if e["kind"] != "extra"]


class Rules(unittest.TestCase):
    def route(self, to=150):
        return profplan.Route("tailoring", to=to)

    def woolen(self, route, until="yellow", **facts):
        return route.pick("Woolen Bag", **WOOLEN, **dict(dict(levels=(60, 85, 95, 105), learn=60, until=until), **facts))

    def test_nothing_preferred_leaves_every_route_alone(self):
        for key in profplan.R.ROUTES:
            route, plain = profplan.Route(key), profplan.Route(key)
            self.assertEqual(route.prefer([], 1), [])
            self.assertEqual((route.plan, route.make), (plain.plan, plain.make))

    def test_tools_are_marked_before_shortening_the_guide(self):
        tools = {s["craft"] for data in profplan.R.ROUTES.values() for s in data["steps"] if s.get("tool")}
        self.assertEqual(tools, {"Runed Copper Rod", "Runed Silver Rod", "Runed Golden Rod",
                                 "Runed Truesilver Rod", "Runed Arcanite Rod", "Arclight Spanner",
                                 "Gyromatic Micro-Adjustor"})
        route = self.route(to=96)  # The guide's 95-100 step is cut short by the target.
        self.assertEqual(route.plan[-1]["crafts"], 1)
        route.prefer([self.woolen(route, until="grey")], 95)
        self.assertIn((95, 96, "Woolen Bag"), ranges(route))

    def test_it_stays_inside_its_colours_and_leaves_no_gap(self):
        for until, end in (("orange", 85), ("yellow", 95), ("grey", 105)):
            route = self.route()
            pick = self.woolen(route, until)
            self.assertEqual(route.prefer([pick], 1), [pick])
            rows = ranges(route)
            self.assertIn((60, end, "Woolen Bag"), rows)
            self.assertEqual([r[1] for r in rows[:-1]], [r[0] for r in rows[1:]])
            self.assertEqual((rows[0][0], rows[-1][1]), (1, 150))

    def test_it_starts_from_the_characters_rank(self):
        route = self.route()
        route.prefer([self.woolen(route)], 72)
        self.assertIn((72, 95, "Woolen Bag"), ranges(route))
        self.assertIn((55, 72, "Bolt of Woolen Cloth"), ranges(route))

    def test_the_number_of_crafts_follows_the_colours(self):
        pick = self.woolen(self.route(), "grey")
        self.assertEqual(preferred.crafts(pick, 60, 85), 25)
        self.assertEqual(preferred.crafts(pick, 85, 88), 4)         # three in four give a point
        self.assertEqual(preferred.crafts(pick, 95, 100), 20)       # one in four

    def test_the_likelier_then_the_cheaper_goes_first(self):
        route = self.route()
        dear = self.woolen(route, cost=50)
        cheap = route.pick("Red Bag", {"Wool Cloth": 1}, "Red Bag", 1, levels=(60, 80, 95, 105), learn=60, until="yellow", cost=5)
        route.prefer([dear, cheap], 1)
        rows = ranges(route)
        self.assertIn((60, 80, "Red Bag"), rows)                    # both orange: the cheaper
        self.assertIn((80, 85, "Woolen Bag"), rows)                 # still orange when the other is yellow
        self.assertIn((85, 95, "Red Bag"), rows)

    def test_bolts_a_replaced_step_would_have_left_are_still_counted(self):
        route = self.route()
        route.prefer([self.woolen(route, "grey")], 60)
        result = profplan.plan(route, "Ada", profplan.Holdings([]), 60)
        step = next(s for s in result["steps"] if s["entry"]["craft"] == "Woolen Bag")
        self.assertEqual(step["forecast"].made["bolt of woolen cloth"], 3 * step["count"])
        self.assertGreater(result["rest"].short["wool cloth"], 0)

    def test_something_later_steps_need_can_still_be_made(self):
        route = profplan.Route("engineering", to=100)
        made = {e["makes"]: e for e in route.plan if e["kind"] == "step"}
        wanted = {k for e in route.plan for k in e["reagents"]}
        gone = next(k for k in made if k in wanted)
        pick = route.pick("Toy", {"Copper Bar": 1}, "Toy", 1, levels=(1, 200, 210, 220), learn=1, until="grey")
        pick = preferred.Pick(pick.entry, (1, made[gone]["to"], made[gone]["to"], made[gone]["to"]), 1, "orange")
        route.prefer([pick], 1)
        later = {k for e in route.plan for k in e["reagents"]}
        self.assertTrue(gone not in later or gone in route.make)

    def test_bags(self):
        for name in ("Linen Bag", "Small Silk Pack", "Red Mageweave Bag", "Runecloth Bag"):
            self.assertTrue(preferred.is_bag(name), name)
        for name in ("Felcloth Bag", "Core Felcloth Bag", "Cenarion Herb Bag", "Mooncloth Bag", "Soul Pouch", "Packed Snow Hat"):
            self.assertFalse(preferred.is_bag(name), name)

    def test_saved_only_when_something_is_chosen(self):
        with tempfile.TemporaryDirectory() as folder:
            data = profplan.load_plans(folder)
            data["plans"] = {"Player-1": {"Tailoring": {"target": 150}}}
            data["preferred"] = {"Player-1": {"Tailoring": {"crafts": {}, "usual": True}}}
            profplan.save_plans(folder, data)
            self.assertEqual(profplan.load_plans(folder)["preferred"], {})
            data["preferred"]["Player-1"]["Tailoring"] = {"crafts": {"3757": "yellow"}, "usual": False}
            profplan.save_plans(folder, data)
            self.assertEqual(profplan.load_plans(folder)["preferred"], data["preferred"])


class Window(unittest.TestCase):
    WHO = "Ada"

    def prepare(self, ui):
        app = ui.app
        app.prof_rows.setdefault(self.WHO, {})["Tailoring"] = (60, 150)
        app.item_names.update({5762: "Woolen Bag", 4245: "Small Silk Pack", 4305: "Bolt of Silk Cloth", 2997: "Bolt of Woolen Cloth",
                               2321: "Fine Thread", 4238: "Linen Bag", 5763: "Red Woolen Bag"})
        def facts(item, skill, levels, reagents, source="trainer"):
            return dict(item=item, profession="Tailoring", skill=skill, levels=levels, made=1, reagents=reagents,
                        recipe_item=None, recipe_name="", source=source, fee=None)
        app.catalog.update({
            3757: facts(5762, 60, (60, 85, 95, 105), [(2997, 3), (2321, 1)]),
            3813: facts(4245, 125, (125, 140, 150, 160), [(4305, 3)]),
            6688: facts(5763, 65, (65, 90, 100, 110), [(2997, 4)], source="drops"),
            9999: facts(4238, 45, None, [(2996, 3)])})
        app.recipes.setdefault(self.WHO, {})["Tailoring"] = {"skill": 60, "max": 150, "read_at": 60, "recipes": [
            {"spell": 3757, "name": "Woolen Bag", "category": "Bags", "category_order": 1, "colour": 0, "grey": None, "item": 5762,
             "made": 1, "reagents": [(2997, 3, 0), (2321, 1, 0)], "can_make": 0, "partial": False},
            {"spell": 9999, "name": "Linen Bag", "category": "Bags", "category_order": 1, "colour": 3, "grey": None, "item": 4238,
             "made": 1, "reagents": [(2996, 3, 0)], "can_make": 0, "partial": False}]}
        ui.notebook.select(ui.professions.prof_frame)
        ui.professions.pick(self.WHO, "Tailoring")
        return ui.professions, ui.professions.preferred

    def names(self, tab):
        return [tab.recipe_tab.tree.item(i, "values")[0] for i in tab.recipe_tab.tree.get_children()]

    def test_from_the_list_to_the_plan_and_back(self):
        with realistic.window(self) as ui:
            tab, mine = self.prepare(ui)
            panel = ui.details.drawer_text
            rows = {r["name"]: (r, who, prof) for r, who, prof in tab.recipe_rows.values()}
            tab.open_plan(self.WHO, "Tailoring")
            before = panel.get("1.0", "end")
            self.assertIn("Choose crafts", before)
            self.assertNotIn("Woolen Bag", before)

            menu = mine.menu(*rows["Woolen Bag"])
            self.assertEqual([m[0] for m in menu[:3]], ["Prefer in plans while orange", "Prefer in plans while orange or yellow",
                                                        "Prefer in plans until grey"])
            menu[1][1]()
            self.assertIn("★ Woolen Bag", self.names(tab))
            text = panel.get("1.0", "end")          # the open plan follows by itself
            self.assertIn("In this plan: Woolen Bag.", text)
            self.assertRegex(text, r"About .* than the usual route|About the same as the usual route")
            self.assertRegex(text, r"60–95  (?s:.*?)Woolen Bag × 39\n")

            self.assertEqual(tab.load_plan_data()["preferred"][self.WHO]["Tailoring"]["crafts"], {"3757": "yellow"})
            mine.switch(self.WHO, "Tailoring", True)
            text = panel.get("1.0", "end")
            self.assertIn("this is the usual route", text)
            self.assertNotRegex(text, r"Woolen Bag ×")
            mine.switch(self.WHO, "Tailoring", False)
            self.assertRegex(panel.get("1.0", "end"), r"Woolen Bag ×")
            mine.menu(*rows["Woolen Bag"])[3][1]()
            self.assertNotIn("★ Woolen Bag", self.names(tab))
            self.assertEqual(panel.get("1.0", "end"), before)

    def test_unknown_levels_say_why(self):
        with realistic.window(self) as ui:
            tab, mine = self.prepare(ui)
            row = next(r for r in tab.recipe_rows.values() if r[0]["name"] == "Linen Bag")
            menu = mine.menu(*row)
            self.assertEqual(len(menu), 1)
            self.assertIn("aren't known", menu[0][0])
            menu[0][1]()

    def test_choosing_bags(self):
        with realistic.window(self) as ui:
            tab, mine = self.prepare(ui)
            panel = ui.details.drawer_text
            mine.open(self.WHO, "Tailoring")
            text = panel.get("1.0", "end")
            for word in ("Woolen Bag", "Small Silk Pack", "Red Woolen Bag", "Prefer bags", "From a recipe"):
                self.assertIn(word, text)
            mine.prefer_bags(self.WHO, "Tailoring")
            self.assertEqual(set(mine.chosen(self.WHO, "Tailoring")), {3757, 3813, 6688})
            self.assertIn("\nChosen\n★ Woolen Bag", panel.get("1.0", "end"))
            tab.open_plan(self.WHO, "Tailoring")
            text = panel.get("1.0", "end")
            self.assertIn("In this plan: Woolen Bag, Small Silk Pack.", text)
            self.assertIn("Red Woolen Bag isn't used: they need its recipe first.", text)
            mine.clear(self.WHO, "Tailoring")
            self.assertEqual(mine.chosen(self.WHO, "Tailoring"), {})


if __name__ == "__main__":
    unittest.main()
