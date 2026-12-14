import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import altstatus
import outdoor
import travel
import wowhead

from tools import make_voidquest
import voidquest as v


class Vendors(unittest.TestCase):
    def test_conversion(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / "ForeverRep.lua").write_text(
                'if something then return end\nVoidQuest.ForeverRepScanned = "today"\n'
                'VoidQuest.ForeverRep = {["Booty Bay"]={11,5,12,5,17,7,},}\n')
            (source / "ForeverTrainer.lua").write_text(
                'VoidQuest.TrainerSpells = {MAGE={{116,4,0,-1}}}\n'
                'VoidQuest.Trainers = {MAGE={{"Trainer",1429,0.2,0.3,"A"}}}\n')
            for filename in ("LICENSE", "NOTICE.txt"):
                (source / filename).write_text(filename)
            out = source / "data"
            make_voidquest.convert(source, out)
            import json
            self.assertEqual(json.loads((out / "reputation.json").read_text()),
                             {"scanned": "today", "factions": {
                                 "Booty Bay": {"5": [11, 12], "7": [17]}}})
            data = json.loads((out / "trainers.json").read_text())
            self.assertEqual(data["TrainerSpells"]["MAGE"], [[116, 4, 0, -1]])
            self.assertEqual(data["Trainers"]["MAGE"], [["Trainer", 1429, .2, .3, "A"]])
            self.assertEqual((out / "NOTICE.txt").read_text(), "NOTICE.txt")
            with self.assertRaises(ValueError):
                make_voidquest.array({1: 3, 3: 8})

    def test_marks_and_next_stock(self):
        for name in ("Argent Dawn", "Booty Bay"):
            self.assertIn(name, v.VENDORS)
            for reached, points in enumerate((2999, 3000, 9000, 21000, 42000)):
                rows = list(v.standings(name, points))
                self.assertEqual([gap == 0 for _, gap, _ in rows],
                                 [i < reached for i in range(4)])
            self.assertEqual(v.progress(name, 8999), "1 more to Honored")
            self.assertTrue(all(gap is None for _, gap, _ in v.standings(name, None)))
        self.assertEqual(v.progress("Azeroth Commerce Authority", 9000), "33,000 more to Exalted")
        self.assertIn("All listed", v.progress("Argent Dawn", 21000))

    def test_account_scope(self):
        unseen = v.unmet({101: "Booty Bay", 102: "Argent Dawn"}, {"Ada": {}, "Bram": {101: 0}})
        self.assertIn("Argent Dawn", unseen)
        self.assertNotIn("Booty Bay", unseen)


class Training(unittest.TestCase):
    def test_number_and_packing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {[8]={name="Ada"},[2]={name="Bram"}}')
            (folder / "DataStore_Spells.lua").write_text(
                'DataStore_Spells_Characters = {'
                '[2]={Spells={Arms={19968,25600}}},'
                '[8]={Spells={General={20736},Frost={29696},Fire={34048,36614}}}}')
            rows = altstatus.read(tmp, with_spells=True)
            self.assertEqual({r["name"]: r["known_spells"] for r in rows},
                             {"Ada": {81, 116, 133}, "Bram": {78, 100}})
            self.assertNotIn("known_spells", altstatus.read(tmp)[0])

    def test_missing_partial_or_different_format(self):
        records = [{"Spells": {"General": [20736]}}, {"Spells": {"Fire": [34048, "133|1"]}},
                   {"Spells": {"Fire": [36614]}}, {"Spells": {"Fire": [34048]}}]
        with patch.object(altstatus, "_sv_table", return_value={"DataStore_Spells_Characters": records}):
            self.assertEqual(altstatus._spellbooks(""), {4: {133}})
        groups = v.training({"class": "Mage", "race": "Human", "level": 14})
        self.assertFalse(groups["now"])
        self.assertTrue(groups["unknown"])

    def test_race_masks(self):
        self.assertTrue(v.eligible(0, 96))
        self.assertTrue(v.eligible(5, 3))
        self.assertFalse(v.eligible(5, 2))
        self.assertFalse(v.eligible(1, None))
        self.assertTrue(v.eligible(1 << 94, 95))
        self.assertFalse(v.eligible(1 << 94, 96))
        for mask, side in [(-1321907123, 1), (1309324210, 2)]:
            self.assertTrue(v.eligible(mask, side))
            self.assertFalse(v.eligible(mask, 3 - side))

    def test_two_classes_and_ten_levels(self):
        mage = v.training({"class": "Mage", "race": "Human", "level": 10, "known_spells": {116}})
        self.assertIn((116, 4, 0), mage["known"])
        self.assertIn((143, 6, 0), mage["now"])
        self.assertIn((3561, 20, 0), mage["later"])
        self.assertNotIn(3563, [s for s, _, _ in mage["later"]])
        self.assertTrue(all(10 < level <= 20 for _, level, _ in mage["later"]))
        warrior = v.training({"class": "Warrior", "race": "Human", "level": 12,
                              "known_spells": {100, 772}})
        self.assertIn((6546, 10, 0), warrior["now"])
        self.assertIn((284, 8, 78), warrior["blocked"])
        self.assertNotIn(284, [s for s, _, _ in warrior["now"]])

    def test_top_rank_only(self):
        warrior = v.training({"class": "Warrior", "race": "Human", "level": 24,
                              "known_spells": {1608}})
        self.assertTrue({284, 285, 1608}.issubset(s[0] for s in warrior["known"]))

    def test_faction_and_journey_cost(self):
        with patch.dict(v.TRAINERS, {"TEST": [
                ["Ada", 1429, .40, .50, "A"], ["Bram", 1429, .90, .90, "AH"],
                ["Bram", 1429, .80, .70, "H"]]}):
            choices = v.candidates("Test", 1)
            self.assertEqual([r[4] for r in choices], ["A", "AH"])
            self.assertEqual([r[4] for r in v.candidates("Test", 2)], ["AH", "H"])
        start = travel.to_world(1429, .41, .50)
        with patch.object(travel, "plan", side_effect=[{"seconds": 60}, {"seconds": 45}]) as plan:
            result = v.quickest(True, choices, start, "Elwynn", 1, 14, {2})
            self.assertEqual(result[0], choices[1])
            plan.assert_called_with(True, start, travel.to_world(1429, .90, .90),
                                    1, 14, None, "Elwynn", known={2})
            self.assertIsNone(v.quickest(True, choices, None, "", 1, 14, None))
            self.assertEqual(plan.call_count, 2)

    def test_bundled_locations(self):
        for trainers in v.TRAINERS.values():
            for _, mid, x, y, _ in trainers:
                self.assertEqual(outdoor.zone_id(outdoor.ZONES[mid][0]), mid)
                self.assertIsNotNone(travel.to_world(mid, x, y))

    def test_spell_names_separate_from_items(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(wowhead, "CACHE_FILE", str(Path(tmp) / "items")), \
                patch.object(wowhead, "SPELL_CACHE", str(Path(tmp) / "spells")), \
                patch.object(wowhead, "THROTTLE", 0), \
                patch.object(wowhead, "_get", return_value='{"name":"Frostbolt"}') as get:
            wowhead.save_cache({"116": {"name": "item"}})
            self.assertEqual(wowhead.prime([116, 116], spells=True), (1, 0, 0))
            self.assertEqual(wowhead.prime([116], spells=True), (0, 0, 1))
            get.assert_called_once_with("https://nether.wowhead.com/forever/tooltip/spell/116?locale=0")
            self.assertEqual(wowhead.load_cache(wowhead.SPELL_CACHE)["116"]["name"], "Frostbolt")
            self.assertEqual(wowhead.load_cache()["116"]["name"], "item")
            get.return_value = "{}"
            self.assertEqual(wowhead.prime([133], spells=True), (0, 1, 0))
            self.assertNotIn("133", wowhead.load_cache(wowhead.SPELL_CACHE))
