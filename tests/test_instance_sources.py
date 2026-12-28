"""Instance readers and scoring with a synthetic AtlasLoot installation."""
import base64
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_app.dungeons import atlasloot, defaultstrategies
from forever_app.saved import addonsource
from forever_app.dungeons.dungeonloot import LootSearch
from forever_app.dungeons.dungeonnotes import DungeonNotes
from forever_app.dungeons.tab_dungeons import DungeonTab
from forever_app.equipment.gearstate import GearState
from forever_app.quests.referencedata import ReferenceData, read
from tests import realistic
from tests.window_fixture import opened


class InstanceSources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        game = Path(tmp.name)
        self.addons = game / "Interface/AddOns"
        self.atlas = self.addons / "AtlasLootClassic_DungeonsAndRaids/data.lua"
        self.atlas.parent.mkdir(parents=True)
        self.atlas.write_text('data["Cave"] = {\n ContentType = DUNGEON_FOREVER,\n'
                              ' LevelRange = {10,16,24},\n\t\t{ name = "Bram", {1, 900}, },\n}\n'
                              'data["Onyxia"] = {\n ContentType = RAID_FOREVER,\n'
                              '\t\t{ name = "Onyxia", {1, 901}, },\n}\n')
        self.app = Mock()
        self.app.sv_dir = str(game / "WTF/Account/Ada/SavedVariables")
        self.app.game_addons = str(self.addons)
        self.app.gear_tab.planner = GearState()
        self.app.loaded = {"completed": {"Ada": set()}}
        self.app.who.visible.return_value = ["Ada"]
        self.app.by_name = {"Ada": dict(level=20, race="Human", **{"class": "Mage"})}
        self.app.equipment = {}
        self.app.gear_tab.art = {}
        self.app.internet.auto_var.get.return_value = False
        self.app.gear_tab.role_for.return_value = "Frost"
        self.app.gear_tab.levels_ahead.return_value = 0
        self.app.gear_tab.load_raw_roles.return_value = {}
        self.tab = DungeonTab(self.app, None)
        self.tab.book.the_journal = lambda: None
        # A damaged copy of the program: neither QuestieDB nor the bundled quest data.
        self.bundle = patch("forever_app.quests.questdata.BundledDB", side_effect=FileNotFoundError)
        self.bundle.start()
        self.addCleanup(patch.stopall)
        self.read()

    def read(self):
        with patch("forever_app.program.errlog.note"):
            self.app.reference = ReferenceData(self.app, read(self.app.sv_dir, self.app.loaded))
        return self.app.reference.loot

    def test_atlas_only_scores_and_keeps_quest_reader_empty(self):
        from forever_ui.jobs import Slot
        tab = self.tab
        cave, = tab.index.dungeon_list()
        self.assertIsNone(self.app.reference.plan)
        self.assertEqual(tab.quests.quests_of(cave), [])
        self.assertEqual(tab.loot.bosses_of(tab.index.raid_list()[-1])[0]["loot"][0]["id"], 901)
        tab.loot.dj_fits, tab.loot.dj_later, tab.loot.dj_scored, tab.loot.loot_gains = {}, {}, {}, {}
        tab.dungeon_state = {"picked": None}
        tab.loot.loot_search, tab.loot.dj_loot_note = Slot(), Mock()
        request = LootSearch(tab)
        with patch("forever_app.program.background.Thread"), patch("forever_app.equipment.gearsearch.wowhead") as web, patch("forever_app.dungeons.dungeonloot.wowhead") as shown, \
                patch("forever_app.equipment.itemstats.ItemDB", side_effect=FileNotFoundError):
            web.load_cache.return_value = {"900": {"lines": ["Cloak", "Back", "+4 Intellect"]}}
            shown.load_cache = web.load_cache
            request.run(cave)
            found = request.work()
            self.assertFalse(tab.loot.dj_fits)
            request.finish(found, None)
        self.assertGreater(tab.loot.dj_fits["Cave"]["Ada"][900], 0)
        self.assertIsNone(self.app.reference.plan)
        self.assertIsNone(tab.loot.loot_search.owner)

    def test_quest_rewards_require_quest_data(self):
        cave, = self.tab.index.dungeon_list()
        journal = dict(cave, fdj=dict(bosses=[], quests=[dict(id=12, name="Trial", faction="Both",
                       classes=None, reward_items=[{"id": 902}])]))
        self.assertEqual(set(self.tab.loot.dungeon_sources(journal, "Ada", set())), {900})     # what only AtlasLoot lists
        path = addonsource.reference(self.addons, "QuestieDB")
        path.parent.mkdir()
        path.write_text("## Interface: 16001\n## X-Quest-7-S: %s\n" % base64.b64encode(b"\xa2\x01eTrial\x04\x05").decode())
        self.assertIsNotNone(self.read().db)
        self.assertIn(902, self.tab.loot.dungeon_sources(journal, "Ada", set()))
        self.assertNotIn(902, self.tab.loot.dungeon_sources(journal, "Ada", {12}))
        zx = SimpleNamespace(dungeon_quests=lambda *a, **kw: [(12, "ready")],
                             info=lambda _: dict(name="Trial"), db=SimpleNamespace(rewards_of=lambda _: [902]))
        self.app.reference.zones = zx
        self.assertEqual(set(self.tab.loot.dungeon_sources(cave, "Ada", set())), {900, 902})

    def test_bundled_quest_data_stands_in_for_questiedb(self):
        self.bundle.stop()
        plan = self.read()
        self.assertTrue(plan.db.bundled)
        self.assertEqual(plan.missing, [])
        found = plan.candidates("Ada", "Mage", "Human", 20)
        self.assertEqual([s["kind"] for s in found[900]], ["dungeon"])
        self.assertTrue(any(s["kind"] == "quest" for rows in found.values() for s in rows))

    def test_no_sources(self):
        """A damaged copy of the program."""
        self.atlas.unlink()
        with patch.object(atlasloot, "BUNDLED", self.addons / "loot.json"):
            self.assertIn("AtlasLoot", self.read().missing)
        self.assertEqual(self.tab.index.dungeon_list(), [])

    def test_the_drops_that_come_with_the_program(self):
        """For players without AtlasLoot, or with one for another game."""
        classic = 'data["Cave"] = {\n ContentType = DUNGEON_CONTENT,\n LevelRange = {10,16,24},\n\t\t{ name = "Bram", {1, 900}, },\n}\n'
        for text in (None, classic):
            with self.subTest(text):
                self.atlas.write_text(text) if text else self.atlas.unlink()
                self.assertNotIn("AtlasLoot", self.read().missing)
                names = [e["name"] for e in self.tab.index.dungeon_list()]
                self.assertIn("The Deadmines", names)
                self.assertNotIn("Cave", names)
                self.assertGreater(len(self.tab.index.raid_list()[0]["fdj"]["bosses"]), 5)

    def test_a_questie_without_quests_is_said_to_be_unreadable(self):
        """Its next version may keep them in another way. The program's own quests are better than none."""
        self.bundle.stop()
        path = addonsource.reference(self.addons, "QuestieDB")
        path.parent.mkdir()
        path.write_text("## Interface: 16001\n")
        self.assertTrue(self.read().db.bundled)
        self.assertIn("No quests found in QuestieDB", str(self.app.reference.failed))


class Bundled(unittest.TestCase):
    def test_every_dungeon_goes_by_the_name_that_its_strategy_has(self):
        places = atlasloot.bundled()
        dungeons = [p for p in places if not p["raid"]]
        self.assertEqual([p["name"] for p in dungeons if not defaultstrategies.strategy(p["name"])], [])
        self.assertEqual(len({p["key"] for p in places}), len(places))
        for place in places:
            enter, low, high = place["levels"]
            self.assertTrue(enter <= low <= high and place["bosses"], place["name"])

    def test_stratholme_is_two_dungeons(self):
        sides = {p["name"]: {b["name"] for b in p["bosses"]} for p in atlasloot.bundled() if p["name"].startswith("Stratholme")}
        self.assertEqual(sides["Stratholme: Living"] & sides["Stratholme: Undead"], atlasloot.BOTH_SIDES)
        self.assertIn("Baron Rivendare", sides["Stratholme: Undead"])
        self.assertIn("Balnazzar", sides["Stratholme: Living"])

    def test_a_boss_is_called_as_in_the_journal_and_can_be_met(self):
        """AtlasLoot has blanks around some names, and lists the bosses of an event that isn't on."""
        blocks = "".join('\t\t{ name = AL["%s"], npcID = %d, %s {1, 90%d}, },\n' % (name, npc, more, npc) for npc, (name, more) in enumerate((
            ("High Interrogator Gerstahn ", ""), ("Sever", 'specialType = "scourgeInvasion",'), ("Trash Mobs", ""))))
        (cave,) = atlasloot.instances('data["Cave"] = {\n ContentType = DUNGEON_CONTENT,\n LevelRange = {10,16,24},\n' + blocks + "}\n", {})
        self.assertEqual([(b["name"], b["items"]) for b in cave["bosses"]], [("High Interrogator Gerstahn", [900]), ("Trash", [902])])
        self.assertFalse({"Scorn", "Sever", "Trash Mobs"} & {b["name"].strip() for p in atlasloot.bundled() for b in p["bosses"]})

    def test_an_installed_copy_gives_the_same_names(self):
        text = "".join('data["%s"] = {\n ContentType = DUNGEON_FOREVER,\n LevelRange = {1,2,3},\n\t\t{ name = "Bram", {1, 900}, },\n}\n' % key
                       for key in ("DireMaulEast", "TheTempleOfAtal'Hakkar", "Stratholme", "TheDrownedCity"))
        self.assertEqual([p["name"] for p in atlasloot.instances(text, {})],
                         ["Dire Maul: East", "Sunken Temple", "Stratholme: Living", "Stratholme: Undead", "The Drowned City"])


class WithoutAnyAddon(unittest.TestCase):
    def test_the_first_dungeons_and_their_maps(self):
        """Somebody too low for all of them sees which come first, with Atlas's map and the bosses on it."""
        with realistic.sample() as saved:
            shutil.rmtree(saved.parents[3] / "Interface/AddOns/ForeverDungeonJournal")
            with opened(self, saved) as ui:
                self.look(ui)

    def look(self, ui):
        tab = ui.dungeons
        for row in ui.app.by_name.values():
            row["level"] = 6
        ui.notebook.select(tab.dungeon_frame)
        tab.index.fill_dungeons()
        self.assertEqual({e["levels"][0] for e in tab.index.dungeon_rows.values()}, {10})
        self.assertIn("the first ones open at level 10", tab.dungeon_note.cget("text"))
        entry = next(e for e in tab.index.dungeon_rows.values() if e["name"] == "The Deadmines")
        self.assertEqual(tab.book.map_source(entry["name"]), "atlas")
        self.assertIn("Edwin VanCleef", {b["name"] for b in tab.loot.bosses_of(entry)})
        self.assertEqual([label for _x, _y, label in tab.book.the_journal().stops("Hall of Thanes", 1)][:2], ["Entrance", "1 Faldrim Anvilmar"])

    def test_notes_from_before_the_wings_had_these_names(self):
        app = Mock()
        book = DungeonNotes(SimpleNamespace(app=app))
        book.saved_notes = {"Dire Maul East": {"general": "Bring water"}, "Uldaman": {}}
        self.assertEqual(book.note_entry("Dire Maul: East"), {"general": "Bring water"})
        self.assertEqual(set(book.saved_notes), {"Dire Maul: East", "Uldaman"})
        self.assertEqual(book.note_entry("Maraudon"), {})
