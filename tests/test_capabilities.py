import tempfile
from pathlib import Path
import unittest

from forever_app.saved import addonsource
from forever_app.start import capabilities as cap


class Capabilities(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.people = {"Ada": dict(account="A", known_spells=[1], source="Altoholic")}
        self.data = dict(equipment={"Ada": {"slots": {1: 1}}}, bags={"Ada": {"bank_slots": [[]]}},
                         completed={"Ada": {1}}, completion_sources={"Ada": {"Companion": 1}},
                         prof_rows={"Ada": [1]}, recipes={"Ada": [1]}, markets={"A": {1: {"m": 1}}},
                         legacy={"active": True})

    def install(self, name):
        path = self.home / addonsource.REFERENCES.get(name, (name + "/" + name + ".toc",))[0]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("## Interface: 16001")

    def rows(self):
        return {r.title: r for r in cap.rows(self.home, self.data, self.people, {"classes": {}})}

    def test_atlas_only(self):
        self.install("AtlasLootClassic")
        self.assertEqual(self.rows()["Dungeon loot"].state, "Ready")
        self.assertEqual(self.rows()["Upgrades"].state, "Ready")
        self.assertEqual(self.rows()["Upgrades"].source, "Bundled quest data + AtlasLoot")

    def test_all_and_no_auctionator(self):
        for key in (*addonsource.REFERENCES, "ForeverAltStatus", "Auctionator", "Altoholic"):
            self.install(key)
        self.assertEqual({r.state for r in self.rows().values()}, {"Ready"})
        (self.home / "Auctionator/Auctionator.toc").unlink()
        row = self.rows()["Market prices"]
        self.assertEqual(row.state, "Partial")
        self.assertIn("earlier install", row.source)
        self.assertEqual(row.action, "Auctionator")
        self.data["markets"] = {}
        self.assertEqual(self.rows()["Market prices"].state, "Missing")

    def test_altoholic_only_and_retained_questie(self):
        self.install("Altoholic")
        self.data.update(markets={}, completed={}, completion_sources={}, legacy={})
        rows = self.rows()
        self.assertEqual(rows["Characters and gear"].state, "Ready")
        self.assertEqual(rows["What next"].source, "Bundled quest data")
        self.assertEqual(rows["What next"].state, "Partial")          # no completed quests yet
        self.assertEqual((rows["Upgrades"].state, rows["Upgrades"].source), ("Ready", "Bundled quest data + bundled drops"))
        self.assertEqual((rows["Dungeon loot"].state, rows["Dungeon loot"].source), ("Ready", "Bundled drops"))
        self.assertEqual(rows["Completed quests"].action, "ForeverAltStatus")
        self.assertEqual(rows["Gear sets"].state, "Ready")
        self.data.update(completed={"Ada": {1}}, completion_sources={"Ada": {"Questie": 1}})
        (self.home / "Questie.lua").write_text("QuestieDB={}")
        (self.home / "QuestieDB").mkdir()
        self.assertFalse(cap.installed(self.home, "QuestieDB"))
        self.assertIn("earlier install", self.rows()["Completed quests"].source)
        self.install("QuestieDB")
        self.assertEqual(self.rows()["Upgrades"].source, "QuestieDB + bundled drops")
        self.people["Bram"] = dict(account="B")
        self.assertEqual(self.rows()["Train now"].gaps, (("B", "Bram"),))
        self.assertEqual(self.rows()["Bank"].gaps, (("B", "Bram"),))
