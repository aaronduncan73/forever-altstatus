"""Instance readers and scoring with a synthetic AtlasLoot installation."""
import base64
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import addonsource
from dungeonloot import LootSearch
from tab_dungeons import DungeonTab
from gearstate import GearState
from referencedata import ReferenceData, read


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
        self.bundle = patch("questdata.BundledDB", side_effect=FileNotFoundError)
        self.bundle.start()
        self.addCleanup(patch.stopall)
        self.read()

    def read(self):
        with patch("errlog.note"):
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
        with patch("background.Thread"), patch("gearsearch.wowhead") as web, patch("dungeonloot.wowhead") as shown, \
                patch("itemstats.ItemDB", side_effect=FileNotFoundError):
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
        self.assertFalse(self.tab.loot.dungeon_sources(journal, "Ada", set()))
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
        self.atlas.unlink()
        self.assertIn("AtlasLoot", self.read().missing)
        self.assertEqual(self.tab.index.dungeon_list(), [])

    def test_a_questie_without_quests_is_said_to_be_unreadable(self):
        """Its next version may keep them in another way. The program's own quests are better than none."""
        self.bundle.stop()
        path = addonsource.reference(self.addons, "QuestieDB")
        path.parent.mkdir()
        path.write_text("## Interface: 16001\n")
        self.assertTrue(self.read().db.bundled)
        self.assertIn("No quests found in QuestieDB", str(self.app.reference.failed))
