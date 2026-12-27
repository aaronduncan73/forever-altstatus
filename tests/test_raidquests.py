import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from forever_altstatus.saved import companion as companion_data
from forever_app.dungeons import raidquests
from forever_app.equipment import gearplan


class RaidGates(unittest.TestCase):
    def setUp(self):
        self.rows = {1: {"needs": "A+B"}, 2: {"needs": "A/B"}, 3: {"needs": "A"},
                     4: {"needs": "A+B", "after": 3}, 5: {"needs": "A/B+C"}}
        self.open = {"A": time.time() + 120}

    def test_both_either_and_combined(self):
        def gate(i, done=()):
            return raidquests.missing(self.rows, i, done, self.open)
        self.assertEqual(gate(1), "B")
        self.assertEqual(gate(2), "")
        self.assertEqual(gate(5), "C")
        self.open["B"] = time.time() + 120
        self.assertEqual(gate(1), "")

    def test_expired_and_unrelated_do_not_grant_access(self):
        self.assertEqual(raidquests.missing(self.rows, 1, {3}, {"A": 1}), "A and B")
        self.assertEqual(raidquests.missing(self.rows, 4, {3}), "B")
        self.assertEqual(raidquests.missing(self.rows, 1, {3}, rules={1: {"pa": [3]}}), "B")
        self.assertEqual(raidquests.missing(self.rows, 3, {2}, rules={3: {"pa": [2]}}), "A")
        fas = {"chars": {"Ada": {"raidLockouts": {**self.open, "B": 1, "C": "bad"}},
                         "Bram": {"raidLockouts": []}}}
        self.assertEqual(companion_data.lockouts(fas), {"Ada": self.open})

    def test_installed_override_and_bundled_chain(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ForeverRaidQuests.lua"
            p.write_text('VoidQuest.ForeverRaidQuests = { [6643]="Custom" }')
            rows = raidquests.load(p)
            self.assertEqual(rows[6643]["needs"], "Custom")
            self.assertEqual(raidquests.missing(rows, 7493, {7490}), "")
            self.assertEqual(raidquests.missing(rows, 7493, {7495}), "Onyxia's Lair")
            p.write_text("invalid")
            self.assertEqual(raidquests.load(p)[6643]["needs"], "Molten Core")

    @patch("forever_app.equipment.gearplan.worth_fetching", return_value=True)
    def test_equipment_keeps_other_source_for_same_item(self, _):
        p = gearplan.Planner.__new__(gearplan.Planner)
        p._reward_ids, p.completed, p.dungeons = [100], {}, []
        p.raid_quests, p.instance_zones, p.zones = self.rows, set(), {}
        p._gear = lambda i, *_: {"quest_rewards": [3, 9]}
        p.db = Mock()
        p.db.quest.return_value = {"level": 17}
        p.db.other_faction.return_value = False
        p.lockouts = {"Bram": self.open}
        def ids(who):
            return [s["id"] for s in p.candidates(who, "Mage", "Human", 17)[100]]
        self.assertEqual(ids("Ada"), [9])
        self.assertEqual(ids("Bram"), [3, 9])
