"""The bundled quest data answers in the same rows as an installed QuestieDB."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from forever_app.equipment import gearplan
from forever_app.maps import outdoor
from forever_app.quests import questdata, questiedb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import make_elites  # noqa: E402
import make_questdata  # noqa: E402

SMALL = {
    "zones": {"12": "Elwynn Forest", "14": "Durotar"}, "parent": {"100004": 12}, "instances": {"100018": "The Deadmines"},
    "npcs": {"5": ["Kobold", "", {"12": [[10, 10], [30, 30]]}], "-100000": ["Ada", "A", {"12": [[48.1, 42.8]]}],
             "-100001": ["Bram", "H", {"14": [[50, 50]]}], "-7": ["The old well", "", {"12": [[20, 60]]}]},
    "objects": {"9": ["Crate", {"12": [[40, 41]]}]},
    "items": {"70": ["Candle", -1, 0, 0, [5], [9]], "80": ["Oak Staff", 2, 15, 10, [], []]},
    "quests": {
        "1": {"name": "Candles", "level": 10, "req": 8, "xp": 800, "zone": 100004, "side": "A", "next": 2,
              "start": ["npc", -100000], "end": ["npc", -100000], "goals": {"item": [70], "credit": [-7]}},
        "2": {"name": "The Staff", "level": 12, "req": 8, "xp": 900, "zone": 12, "side": "A", "any": [1],
              "rewards": [80], "rep": [[72, 100]], "given": [70], "start": ["npc", -100000]},
        "3": {"name": "Van Cleef", "level": 22, "req": 14, "xp": 2000, "zone": 100018, "side": "A",
              "start": ["npc", -100000]},
        "4": {"name": "Far Away", "level": 10, "req": 8, "xp": 700, "zone": 14, "side": "H", "start": ["npc", -100001]},
        "5": {"name": "Daily Bread", "level": 10, "req": 8, "xp": 100, "zone": 12, "again": True,
              "start": ["object", 9]},
        "6": {"name": "No Level", "xp": 500, "zone": 12, "start": ["npc", -100000]},
        "7": {"name": "At the Top", "level": 60, "req": 55, "xp": 100, "zone": 12, "start": ["npc", -100000]}}}


def small():
    with patch("forever_app.quests.voidquest.load", return_value=SMALL):
        return questdata.BundledDB()


class Rows(unittest.TestCase):
    def setUp(self):
        self.db = small()
        with patch.object(gearplan, "quest_rules", return_value=({}, {})):
            self.zx = gearplan.ZoneXP(None, self.db)
        self.zx.quests()

    def test_quest_window(self):
        found = self.db.quest_details(1, self.zx.zones)
        self.assertEqual((found["name"], found["level"], found["req"]), ("Candles", 10, 8))
        self.assertEqual(found["starts"], [("npc", -100000, "Ada", "Elwynn Forest")])
        self.assertEqual(found["targets"], [("item", 70, "Candle"), ("credit", -7, "The old well")])
        self.assertEqual(found["next"], [(2, "The Staff")])
        self.assertEqual(self.db.quest_details(2)["pre"], [(1, "Candles")])
        self.assertEqual(self.db.quest_details(2)["rep"], [(72, 100)])
        self.assertIsNone(self.db.quest_details(99))

    def test_items(self):
        self.assertEqual(self.db.item_sources(70), {"vendors": [], "drops": [5], "objects": [9], "quests": []})
        self.assertEqual(self.db.rewards_of(2), [80])
        self.assertEqual(self.db.item(80)["req_level"], 10)
        self.assertIsNone(self.db.item(81))

    def test_places(self):
        places = self.zx.quest_places(1)
        self.assertEqual(places["start"], (12, 48.1, 42.8, "Ada"))
        self.assertEqual(places["do"][0], 12)

    def test_zone_totals(self):
        def ids(race, level=9):
            return {qid for zone in self.zx.for_character("Mage", race, level, 0, set()) for qid, *_ in zone["quests"]}
        # The subzone counts for its zone. Dungeon, repeatable and other-side quests, and one
        # whose level isn't known, are left out.
        self.assertEqual(ids("Human"), {1, 2})
        self.assertEqual(ids("Orc"), {4})
        self.assertEqual(self.zx.instance_of(self.zx.records[3]["zone"]), 100018)
        self.assertEqual([q for q, _ in self.zx.dungeon_quests("The Deadmines", "Mage", "Human", 20, set())], [3])

    def test_level_60_quests_give_more_below_60(self):
        self.assertEqual(self.zx.base_xp[7], (60, 900))
        self.assertEqual(self.zx.base_xp[1], (10, 800))

    def test_source_names(self):
        self.assertEqual(questiedb.source(self.db), "VoidQuest")
        self.assertEqual(questiedb.source(None), "Questie")

    def test_damaged_copy(self):
        with patch("forever_app.quests.voidquest.load", return_value={}), self.assertRaises(FileNotFoundError):
            questdata.BundledDB()


class Choice(unittest.TestCase):
    def test_installed_questiedb_comes_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            sv = str(Path(tmp) / "WTF/Account/Ada/SavedVariables")
            self.assertTrue(questdata.quest_reader(sv).bundled)
            toc = Path(tmp) / "Interface/AddOns/QuestieDB/QuestieDB.toc"
            toc.parent.mkdir(parents=True)
            toc.write_text("## Interface: 16001\n")
            self.assertFalse(questdata.quest_reader(sv).bundled)


class Bundle(unittest.TestCase):
    """The shipped file itself."""
    @classmethod
    def setUpClass(cls):
        cls.db = questdata.BundledDB()
        cls.data = cls.db.data

    def test_every_reference_resolves(self):
        data, places = self.data, {**self.data["zones"], **self.data["parent"], **self.data["instances"]}
        for number, q in data["quests"].items():
            self.assertTrue(q.get("zone", 0) == 0 or str(q["zone"]) in places, number)
            for end in ("start", "end"):
                if end in q:
                    kind, who = q[end]
                    self.assertTrue(str(who) in data["npcs" if kind == "npc" else "objects"], number)
            for item in q.get("rewards", ()):
                self.assertTrue(str(item) in data["items"], number)
        for name, _, places_ in data["npcs"].values():
            self.assertTrue(name)
            self.assertTrue(all(zone in data["zones"] for zone in places_))

    def test_quests_that_need_an_elite(self):
        self.assertEqual(self.db.elites(176, "A"), [("Hogger", 11)])
        self.assertEqual((self.db.elites(94670, "A"), self.db.elites(94670, "H")), ([("Buzzbeak", 41)], []))
        self.assertEqual(self.db.elites(2, "A"), [])
        listed = self.db.listed
        self.assertGreater(len(listed["quests"]), 400)
        self.assertLess(len(set(listed["quests"]) - set(self.data["quests"])), len(listed["quests"]) / 3)
        self.assertTrue(set(listed["sides"].values()) <= {"A", "H"})

    def test_the_list_of_elites_by_side(self):
        elites = {(1, "A"): [("Hogger", 11)], (2, "A"): [("Ada", 9)], (2, "H"): [("Ada", 9)], (3, "H"): [("Bram", None)],
                  (4, "A"): [("Edwin", 21)]}
        db = SimpleNamespace(elites=lambda qid, side: elites.get((qid, side), []),
                             other_faction=lambda qid, horde: qid == 1 and horde)
        records = {qid: {"zone": 100018 if qid == 4 else 12} for qid in (1, 2, 3, 4, 5)}
        zx = SimpleNamespace(db=db, records=records, instance_of=lambda zone: zone == 100018)
        self.assertEqual(make_elites.gather(zx),
                         ({1: [("Hogger", 11)], 2: [("Ada", 9)], 3: [("Bram", None)]}, {3: "H"}))

    def test_zones_have_maps(self):
        for number, name in self.data["zones"].items():
            if int(number) < make_questdata.OWN or int(number) - make_questdata.OWN in outdoor.ZONES:
                self.assertTrue(outdoor.zone_id(name), name)

    def test_entrances_are_in_the_right_zone(self):
        zones = self.db.zone_names()
        doors = {name: zones[found[0][0]] for name, found in self.db.geography().entrances.items()}
        for name, zone in {"Wailing Caverns": "The Barrens", "Onyxia's Lair": "Dustwallow Marsh", "Uldaman": "Badlands",
                           "Stormwind Stockade": "Stormwind City", "Deadmines": "Westfall"}.items():
            self.assertEqual(doors[name], zone)


class Convert(unittest.TestCase):
    def test_reward_names_only_when_they_match(self):
        names = make_questdata.names_of
        self.assertEqual(names("Bread; choose: Hat / Boots", [1, 2, 3]), {1: "Bread", 2: "Hat", 3: "Boots"})
        self.assertEqual(names("choose: Hat / Boots", [2, 3]), {2: "Hat", 3: "Boots"})
        self.assertEqual(names("unsplit: Hat / Boots", [2, 3]), {2: "Hat", 3: "Boots"})
        self.assertEqual(names("Salt, Pepper and Spice, Oil", [1, 2]), {})
        self.assertEqual(names("", []), {})


if __name__ == "__main__":
    unittest.main()
