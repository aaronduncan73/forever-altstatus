import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from forever_app.quests import itemquests
from forever_app.saved import inventoryfacts
from forever_altstatus.quests.leftovers import reasons
from tests.reference_fixture import known


class Leftovers(unittest.TestCase):
    def setUp(self):
        self.index = ({1: [10, 11], 2: [10]}, {10: "Fishing"}, set(), {})

    def test_every_use_must_be_closed(self):
        self.assertFalse(reasons(1, self.index, set(), {10}, 1, 1))
        self.assertFalse(reasons(2, self.index, {10}, {10}, 1, 1))
        self.assertFalse(reasons(3, self.index, set(), {10}, 1, 1))
        self.assertIn("Fishing", reasons(2, self.index, set(), {10}, 1, 1)[0])
        self.index[2].add(10)
        self.assertFalse(reasons(2, self.index, set(), {10}, 1, 1))

    def test_unavailable(self):
        for rule in ({"r": 2}, {"c": 2}, {"ex": [10]}):
            self.index[3][11] = rule
            self.assertEqual(len(reasons(1, self.index, set(), {10}, 1, 1)), 2)
        for rule in ({"r": 1}, {"c": 1}, {"ml": 60}, {"ex": [12]}):
            self.index[3][11] = rule
            self.assertFalse(reasons(1, self.index, set(), {10}, 1, 1))

    def test_only_quest_items_with_known_log(self):
        app = Mock(loaded={"completed": {"Ada": {10}}}, quest_logs={"Ada": set()},
                   quest_progress={}, by_name={"Ada": {}},
                   bags={"Ada": {"bank_slots": [[{"id": 2, "bound": True}]]}})
        app.reference = known()
        app.gear_tab.art = {"cache": {}}
        items = {2: {"class": 7}}
        app.inventory.get.return_value = items, self.index
        self.assertFalse(inventoryfacts.leftovers(app, "Ada", None))
        items[2]["class"] = 12
        self.assertIn(2, inventoryfacts.leftovers(app, "Ada", None))
        app.quest_progress["Ada"] = {10: 0}
        self.assertFalse(inventoryfacts.leftovers(app, "Ada", None))
        app.quest_progress.clear()
        app.loaded["quest_partial"] = {"Ada": True}
        self.assertFalse(inventoryfacts.leftovers(app, "Ada", None))

    def test_late_result_cannot_publish(self):
        app = SimpleNamespace(snapshot=Mock(), callbacks=Mock(), bags={}, sv_dir="", reference=known(loot=Mock()))
        with patch("forever_app.program.background.Thread"):
            facts = inventoryfacts.InventoryFacts(app)
            callback = Mock()
            facts.get(callback)
            token = facts.job.owner
            facts.reset()
            facts.finish(token, ({}, self.index))
            callback.assert_not_called()
            self.assertIsNone(facts.result)

    def test_standalone_executable_without_data(self):
        db = Mock()
        with tempfile.TemporaryDirectory() as tmp, patch("forever_app.quests.voidquest.load", return_value={}):
            self.assertIsNone(itemquests.load(tmp))
            self.assertEqual(inventoryfacts.read(tmp, frozenset({159}), db), ({}, None))
        db.item.assert_not_called()

    def test_local_tables_and_incomplete_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ForeverItemQuests.lua"
            self.assertIn(159, itemquests.load(tmp)[0])
            path.write_text("VoidQuest.ForeverItemQuests = {\n[159]={7},\n}\n"
                            "VoidQuest.ForeverItemGiven = {\n[159]={9},\n}\n", encoding="utf8")
            with self.assertRaises(ValueError):
                itemquests.load(tmp)
            with path.open("a", encoding="utf8") as out:
                out.write("VoidQuest.ForeverRepeatable = {\n[8]=true,\n}\n")
            uses, _, flags, _ = itemquests.load(tmp)
            self.assertEqual(uses[159], [7, 9])
            self.assertIn(8, flags)
