"""Class quests that unlock something: the table, how far each character is, and where the program says so."""
import json
import time
import unittest
from unittest.mock import patch

from forever_altstatus import todo
from forever_altstatus.quests import classquests
from forever_altstatus.quests.classquests import DONE, LATER, OPEN, STARTED, UNLOCKS
from forever_app.equipment import gearplan
from forever_app.professions import whatstraining
from forever_app.quests import questdata
from tests import realistic

MATHIAS, KLAVEN = 2360, 2359
RACES = {"Warrior": "Human Orc Dwarf Undead Tauren Gnome Troll|Night Elf", "Paladin": "Human Dwarf", "Hunter": "Dwarf Orc Tauren Troll|Night Elf",
         "Rogue": "Human Dwarf Gnome|Night Elf", "Shaman": "Orc Tauren Troll", "Mage": "Human Gnome Undead Troll",
         "Warlock": "Human Gnome Orc Undead", "Druid": "Night Elf|Tauren"}


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zones = gearplan.ZoneXP("no game", questdata.BundledDB())
        cls.zones.quests()

    def hero(self, cls, race, level, done=(), log=(), spells=()):
        fits = self.zones.applies(cls, race)

        def record(quest):
            return self.zones.character_record(quest)
        return classquests.Hero(cls, level, record, lambda q: bool(record(q)) and fits(q, record(q)), set(done), set(log), set(spells))

    def one(self, key, *args, **more):
        hero = self.hero(*args, **more)
        return classquests.ways(hero, next(u for u in UNLOCKS if u.key == key))

    def test_every_spell_that_a_quest_teaches_is_accounted_for(self):
        taught = json.loads(whatstraining.BUNDLE.read_text("utf-8"))["quests"]
        known = {spell for unlock in UNLOCKS for spell in (*unlock.spells, *unlock.also)} | classquests.LEFT_OUT
        self.assertEqual({spell for spells in taught.values() for spell in spells} - known, set())
        self.assertEqual(len({unlock.key for unlock in UNLOCKS}), len(UNLOCKS))

    def test_every_quest_is_in_the_data_and_open_by_its_level(self):
        for unlock in UNLOCKS:
            for end in unlock.ends:
                with self.subTest(unlock=unlock.key, quest=end):
                    record = self.zones.character_record(end)
                    self.assertIsNotNone(record)
                    self.assertLessEqual(record["req"], unlock.level)

    def test_every_race_has_a_way_to_what_matters_most(self):
        for cls, races in RACES.items():
            for race in races.replace("|", " ").replace("Night Elf", "Night_Elf").split():
                found = {ways[0].unlock.key for ways in classquests.of(self.hero(cls, race.replace("_", " "), 60))}
                with self.subTest(cls=cls, race=race):
                    self.assertEqual({u.key for u in UNLOCKS if u.cls == cls and u.first} - found, set())

    def test_poisons_step_by_step(self):
        way = self.one("rogue-poisons", "Rogue", "Human", 21)[0]
        self.assertEqual((way.state, way.now, way.steps[-1]), (OPEN, MATHIAS, KLAVEN))
        self.assertEqual(self.one("rogue-poisons", "Rogue", "Human", 18)[0].state, LATER)
        way = self.one("rogue-poisons", "Rogue", "Human", 21, log=[MATHIAS])[0]
        self.assertEqual((way.state, way.now), (STARTED, MATHIAS))
        way = self.one("rogue-poisons", "Rogue", "Human", 21, done=[MATHIAS])[0]
        self.assertEqual((way.state, way.now), (STARTED, KLAVEN))
        for more in ({"done": [KLAVEN]}, {"spells": [2842]}):
            self.assertEqual(self.one("rogue-poisons", "Rogue", "Human", 21, **more)[0].state, DONE)

    def test_another_class_has_no_line(self):
        self.assertFalse([w for w in classquests.of(self.hero("Mage", "Human", 21)) if w[0].unlock.cls != "Mage"])


class InTheWindow(unittest.TestCase):
    def rogue(self, ui, level=21, spells=(1804,), done=(), log=()):
        """Ada as a rogue. -> her class quests"""
        app = ui.app
        app.by_name["Ada"].update({"class": "Rogue", "level": level, "known_spells": set(spells)})
        app.reference.plan.completed["Ada"] = set(done)
        app.quest_logs["Ada"], app.quest_progress["Ada"] = set(log), dict.fromkeys(log, 0)
        quests = ui.characters.class_quests
        quests.known.clear()
        quests.places.clear()
        ui.characters.fill_characters()
        return quests

    def page(self, ui):
        return ui.app.panel.drawer_text.get("1.0", "end")

    def lines(self, ui):
        return [task for task in ui.characters.todo.tasks if (task.who, task.kind) == ("Ada", todo.CLASS)]

    def test_the_to_do_list_asks_for_it_until_it_is_done(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            self.assertEqual(self.lines(ui), [])                # nothing says what she has learned
            self.rogue(ui)
            self.assertEqual([t.what for t in self.lines(ui)], ["Get Poisons: Mathias and the Defias"])
            self.assertIn("quest: Poisons", [a.short for a in ui.characters.found_for("Ada")])
            end = time.monotonic() + 10
            while not self.lines(ui)[0].where and time.monotonic() < end:
                ui.app.root.update()
                time.sleep(.01)
            self.assertIn("Master Mathias Shaw, Stormwind City", self.lines(ui)[0].where)
            self.rogue(ui, done=[MATHIAS])
            self.assertEqual([t.what for t in self.lines(ui)], ["Carry on for Poisons: Klaven's Tower"])
            for more in ({"spells": (2842,)}, {"done": [KLAVEN]}, {"level": 18}):
                self.rogue(ui, **more)
                self.assertEqual(self.lines(ui), [], more)

    def test_the_pages(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            quests = self.rogue(ui)
            quests.open("Ada")
            self.assertIn("\tPoisons   level 20  ·  Mathias and the Defias\n", self.page(ui))
            quests.open_one("Ada", "rogue-poisons")
            page = self.page(ui)
            for words in ("Instant Poison", "Lockpicking 80", "Anti-Venom", "1. Mathias and the Defias", "Klaven's Tower", "Put it first"):
                self.assertIn(words, page)
            quests.open("Bram")
            self.assertIn("Nothing is recorded", self.page(ui))

    def test_next_levels_says_what_to_have_ready(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            self.rogue(ui, level=18)
            ui.characters.coming_up.open("Ada")
            self.assertIn("Poisons  class quest, have ready: Lockpicking 80", self.page(ui).split("Level 20")[1].split("Level 21")[0])
            self.rogue(ui)
            ui.app.panel.nav["stack"].clear()
            ui.characters.coming_up.open("Ada")
            self.assertIn("Poisons  class quest of level 20: Mathias and the Defias", self.page(ui).split("Open now")[1])

    def test_spells_to_train_leads_to_the_quest(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            self.rogue(ui)
            ui.app.panel.open_training("Ada")
            self.assertIn("needs Poisons 1, from a class quest", self.page(ui))

    def test_what_next_names_it_and_hiding_takes_it_away(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            quests = self.rogue(ui)
            parts = []
            quests.on_route_page(parts, "Ada", ())
            self.assertIn("Class quest open: PoisonsPut it first", "".join(p[0] for p in parts).replace("  ·  ", "").replace("\n", ""))
            away = {(ui.app.who.char_key("Ada"), "%s:rogue-poisons" % todo.CLASS)}
            with patch.object(ui.characters.todo, "away", return_value=away):
                parts = []
                quests.on_route_page(parts, "Ada", ())
                self.assertEqual(parts, [])


class Followed(unittest.TestCase):
    def test_only_a_chosen_class_quest_is_in_the_route(self):
        zones = gearplan.ZoneXP("no game", questdata.BundledDB())
        zones.quests()
        self.assertNotIn(MATHIAS, zones._quests)
        self.assertIs(zones.with_followed(()), zones)
        self.assertIn(MATHIAS, zones.with_followed({MATHIAS})._quests)
        self.assertNotIn(MATHIAS, zones._quests)


if __name__ == "__main__":
    unittest.main()
