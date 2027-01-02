"""The trainers in a profession plan: one who teaches the recipe, and the way there once."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_altstatus.professions.practice import Craft, Stretch
from forever_app.maps import outdoor, services, travel
from forever_app.professions import skillup
from forever_app.professions.lessonways import LessonWays, main_parts
from forever_app.program import ownfiles
from tests.window_fixture import opened

TRIP = "Boat to Auberdine, fly to Rut'theran Village, portal to Darnassus"
MAGE = {"class": "Mage", "level": 40, "known_spells": [3565], "bags": {17031: 3}}


class TheTrip(unittest.TestCase):
    def setUp(self):
        self.om = travel.OpenMap(None)

    def words(self, start, craft, character=None):
        data = skillup.load()
        lesson = data["recipes"]["Alchemy"][craft]
        access = services.Access(self.om, self.om.find(start), 1, character or {"class": "Warrior", "level": 40})
        place = access.visit(access.trainers("Alchemy", teachers=skillup.teachers(data, lesson), skill=lesson["skill"])[0])
        return main_parts(place["journey"], place["mid"])

    def test_main_parts(self):
        self.assertEqual(self.words("Stormwind City", "mana potion"), TRIP)
        self.assertEqual(self.words("Stormwind City", "mana potion", MAGE), "Teleport to Darnassus")
        self.assertEqual(self.words("Stormwind City", "fire oil"), "")          # the map is enough in the same city
        self.assertEqual(self.words("Goldshire", "fire oil"), "Walk north to Stormwind City")

    def test_no_way_known(self):
        self.assertEqual(main_parts(None, outdoor.zone_id("Darnassus")), "")


class ThePlan(unittest.TestCase):
    def plan(self, ui, prof, target):
        ui.professions.plan_data["data"]["plans"].setdefault("Ada", {})[prof] = {"target": target, "status": "confirmed"}
        ui.details.close_drawer()
        ui.professions.open_plan("Ada", prof)
        return self.shown(ui)

    def shown(self, ui):
        return ui.details.drawer_text.get("1.0", "end")

    def block(self, text, start):
        """The lines from this one to the end of its step."""
        self.assertIn(start, text)
        return text[text.index(start):].split("\n\n")[0]

    def test_in_the_window(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ownfiles, "HERE", folder), \
                patch.object(ownfiles, "save_settings"), patch.object(ownfiles, "load_settings", return_value=dict(
                    setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False)):
            Path(folder, "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada", BaseInfo=3092, zone="Stormwind City"}}')
            Path(folder, "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Ada={level=40,pos={map=1453,x=.62,y=.72},professions={'
                'Alchemy={rank=141,max=150},Tailoring={rank=121,max=150},Leatherworking={rank=101,max=150},'
                'Cooking={rank=20,max=75}}}}}')
            with opened(self, folder) as ui:
                for check in (self.the_way, self.its_directions, self.one_visit, self.turned_away, self.cooking):
                    with self.subTest(check.__name__):
                        check(ui)

    def the_way(self, ui):
        text = self.plan(ui, "Alchemy", 300)
        top, steps = text.split("\nSteps\n")
        self.assertNotIn("Ainethil", top.split("Nearest trainer")[0])
        self.assertEqual(steps.count(TRIP), 1)
        self.assertEqual(steps.count("assume that all friendly flight points are known"), 1)
        potion = self.block(steps, "Learn Mana Potion")
        self.assertIn("Ainethil", potion)
        self.assertRegex(potion, r"Darnassus  54\.9, 24\.0   ·   about \d+ min")
        self.assertIn("The same way as for the Expert rank.", potion)          # it needs 160, and that trip is before 150
        self.assertNotIn("Directions", self.block(steps, "Stonescale Oil × "))       # the same trainer as for the rank before
        nothing = next(b for b in steps.split("\n\n") if "Elixir of Greater Intellect × 12" in b)
        self.assertNotIn("Map", nothing.split("Ready")[0].split("Buy")[0].split("Short")[0])        # learned already

    def its_directions(self, ui):
        self.plan(ui, "Alchemy", 300)
        panel, words = ui.details, ui.details.drawer_text

        def press(label):
            words.yview(words.search(label, "1.0"))
            top = words.index("@0,0")
            tag = next(t for t in words.tag_names(words.search(label, "1.0")) if t in words.rich_links.targets)
            panel.open_link(words.rich_links.targets[tag])
            self.assertEqual(words.index("@0,0"), top)
        press("Directions")
        access = ui.app.routes.access_for("Ada")
        place = access.visit(panel.profession_trainers("Ada", "Alchemy", "Expert")[0])
        lines = travel.describe(access.om, place["journey"], "Ainethil")
        self.assertIn(TRIP + "  ·  Hide directions\n" + "\n".join(lines) + "\n", self.shown(ui))
        self.assertEqual(len(panel.nav["stack"]), 1)
        press("Hide directions")
        self.assertNotIn(lines[0], self.shown(ui))

    def one_visit(self, ui):
        steps = self.plan(ui, "Tailoring", 225).split("\nSteps\n")[1]
        pack = self.block(steps, "Learn Small Silk Pack")
        self.assertIn("Georgio Bolero", pack)
        self.assertNotIn("Directions", pack)                            # in the same city
        self.assertIn("Train it on the same visit as Small Silk Pack, from Georgio Bolero.", steps)
        # The Master Tailor turns away a skill of 190, which the recipe asks for. The step is made at 200.
        self.assertNotIn("teaches", self.block(steps, "Learn Black Mageweave Shoulders"))

    def turned_away(self, ui):
        belt = self.block(self.plan(ui, "Leatherworking", 150), "Learn Dark Leather Belt")
        self.assertIn("Telonis in Darnassus teaches it, but only from a skill of 125.", belt)
        self.assertNotIn("Map", belt.split("Ready")[0].split("Short")[0])

    def cooking(self, ui):
        """The plans that no guide covers say it in the same way."""
        ways, parts = LessonWays(ui.professions, "Ada", "Cooking"), []
        name, taught = next((lesson["name"], lesson) for lesson in ways.data["recipes"]["Cooking"].values()
                             if "fee" in lesson and ui.details.profession_trainers(
                                 "Ada", "Cooking", None, skillup.teachers(ways.data, lesson), 50))
        craft = Craft(name, taught["skill"], (1, 45, 65, 85), (), None, taught["fee"], "Trainer: somebody")
        ui.professions.practice.step(parts, Stretch(50, 60, craft), {}, {}, ways)
        words = "".join(part[0] for part in parts)
        self.assertIn(f"Learn {name}", words)
        self.assertIn("   ·   ", words)
        self.assertEqual(len(ways.visits), 1)

    def test_nobody_counts_on_an_optional_trip(self):
        ways = LessonWays.__new__(LessonWays)
        ways.level, far, near = 20, {"npc": 2}, {"npc": 1}
        visit = SimpleNamespace(npc=2, skill=150, level=0, lesson="Fire Oil")
        ways.visits = [visit]
        self.assertEqual(ways.choose([near, far], 140, 0), (far, visit))        # they go there anyway
        self.assertEqual(ways.choose([near, far], 155, 0), (near, None))        # too early on that visit
        self.assertEqual(ways.choose([near, far], 140, 35), (near, None))
        visit.skill = -1                                                       # only for an optional craft
        self.assertEqual(ways.choose([near, far], 140, 0), (near, None))


if __name__ == "__main__":
    unittest.main()
