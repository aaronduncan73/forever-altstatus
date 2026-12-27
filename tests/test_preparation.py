import tempfile
import unittest
from unittest.mock import Mock

from forever_app.saved import altdata
from forever_app.equipment.gearplan import ZoneXP
from forever_app.dungeons import preparation
from forever_app.saved import inventory


class Preparation(unittest.TestCase):
    def setUp(self):
        self.z = z = ZoneXP.__new__(ZoneXP)
        z.db = Mock()
        z.db.other_faction.return_value = False
        z.records = {i: dict(name=str(i), req=i, races=0, classes=0, pre_all=[i-1] if i > 1 else [],
                          pre_any=[], parent=None, start_with=None) for i in range(1, 6)}

    def check(self, targets, done, log):
        return preparation.chains(self.z, targets, "Mage", "Human", 4, done, log)

    def test_chain_and_shared_step_after_refresh(self):
        paths, active = self.check([4, 5], {1}, {2})
        self.assertEqual(active, {2})
        self.assertEqual([r[2] for r in paths[1][1]],
                         ["done", "in log", "not yet · earlier quest",
                          "not yet · earlier quest", "not yet · level 5"])
        self.assertEqual(self.check([4, 5], {1, 2}, set())[1], {3})
        self.assertFalse(self.check([4, 5], {4}, set())[1])

    def test_parallel_and_alternative_prerequisites(self):
        q = self.z.records
        q[2]["pre_all"] = []
        q[3].update(pre_any=[2, 1], pre_all=[])
        self.assertEqual(self.check([3], {1}, set())[1], {3})
        q[3].update(pre_any=[], pre_all=[1, 2])
        self.assertEqual(self.check([3], set(), set())[1], {1, 2})
        q[1]["pre_all"] = [3]
        self.assertEqual(self.check([3], set(), set())[1], {2})

    def test_preparation_ignores_xp_and_budget_but_uses_travel(self):
        z = self.z
        z.zone_name = str
        tasks = [dict(zone_id=i, where=(20, 20), xp=0, minutes=4) for i in range(1, 8)]
        result = z.plan_route("Mage", "Human", 60, set(), set(), where=(8, 0, 0),
                              tasks=tasks, journey=lambda pos, h: abs(pos[0]-h["zone_id"]))
        self.assertEqual([h["zone_id"] for h in result["stops"]], list(range(7, 0, -1)))

    def test_amulet_even_without_journal_quests(self):
        self.z.dungeon_quests = lambda *args, **kw: []
        for race, target in [("Human", 6502), ("Orc", 6602)]:
            result = preparation.guide(self.z, dict(name="Onyxia's Lair", raid="ONYXIA", key="ony"),
                                       {"race": race, "class": "Warrior", "level": 60}, {target},
                                       set(), set(), {"bank_slots": [[{"id": 16309}]]}, {})
            self.assertEqual(result["paths"][0][0], target)
            self.assertIn("bank", result["items"][0][2])

    def scarlet(self, name, bags):
        return list(preparation.bring(self.z, name, set(), bags, {}, set()))

    def test_scarlet_key_is_found_on_the_keyring(self):
        bags = {"bag_slots": [[None]], "keyring_slots": [None, {"id": 7146}]}
        for name in ("Scarlet Monastery: Armory", "Scarlet Monastery: Cathedral", "Stratholme: Living"):
            (item, _label, status), = self.scarlet(name, bags)
            self.assertEqual((item, status), (7146, "on the keyring"))
        self.assertEqual(self.scarlet("Scarlet Monastery: Library", bags), [])

    def test_keyring_is_kept_apart_from_the_bags(self):
        """Forever's order: backpack, four bags, reagent bag, keyring."""
        folder = self.enterContext(tempfile.TemporaryDirectory())    # no saved files: only what is observed
        key = {1: {}, 2: {"itemID": 7146, "itemCount": 1}}
        bags = {1: {1: {}}, 2: {}, 3: {}, 4: {}, 5: {}, 6: {}, 7: key}
        observed = {"Ada-Realm": (c := {"bags": bags}, inventory.containers(c))}
        record = altdata.collect_bags(folder, observed=observed)["Ada"]
        self.assertEqual([s and s["id"] for s in record["keyring_slots"]], [None, 7146])
        self.assertEqual(len(record["bag_slots"]), 5)
        del bags[7]
        observed = {"Ada-Realm": (c, inventory.containers(c))}
        self.assertNotIn("keyring_slots", altdata.collect_bags(folder, observed=observed)["Ada"])

    def test_missing_scarlet_key_says_where_it_comes_from(self):
        for bags, start in ((None, "bags not recorded"),
                            ({"bag_slots": [[None]]}, "not in bags · keyring not recorded"),
                            ({"bag_slots": [[None]], "keyring_slots": [None]}, "not found at last logout")):
            status = self.scarlet("Scarlet Monastery: Armory", bags)[0][2]
            self.assertTrue(status.startswith(start), status)
            self.assertIn("Doan's Strongbox", status)

    def test_barrows_optional_door_and_hand_in(self):
        z = self.z
        z.dungeon_quests = lambda *args, **kw: []
        z.db.npc_places.return_value = [(618, 52.93, 40.41)]
        for i in (96265, 96266):
            z.records[i] = dict(z.records[1], name="Secret of the Barrow Deeps")
        result = preparation.guide(z, dict(name="Barrow Deeps", raid="BARROW", key="barrow"),
                                   {"race": "Human", "class": "Mage", "level": 60},
                                   set(), {96265}, {96265}, {}, {})
        self.assertEqual(result["actions"], {96265: ("Hand in", (618, 52.93, 40.41, "Thera Duskwhisper"))})
        self.assertIn("earlier", result["paths"][0][1][-1][2])

    def test_in_log_outdoor_objective_and_instance_boundary(self):
        z = self.z
        z.dungeon_quests = lambda *args, **kw: [(2, "earlier")]
        z.instance_of = lambda zone: zone == 2
        z.quest_places = lambda i: {"do": (i, 40, 50), "end": (3, 20, 10, "Giver")}
        z.db._small.return_value = {11: 123}
        z.db.item.return_value = {"name": "Sample"}
        z._field = lambda *_: []
        def guide(done, log, ready):
            return preparation.guide(z, dict(name="Example", key="ex"),
                                     {"race": "Human", "class": "Mage", "level": 17},
                                     done, log, ready, {"bag_slots": [[{"id": 123}]]}, {})
        self.assertEqual(guide(set(), {1}, set())["actions"], {1: ("Objective", (1, 40, 50))})
        inside = guide({1}, {2}, set())
        self.assertEqual(inside["actions"], {2: ("Inside instance", None)})
        self.assertEqual(inside["items"][0][-1], "in bags")
        self.assertEqual(guide({1}, {2}, {2})["actions"][2][0], "Hand in")
        self.assertEqual(guide({1, 2}, set(), set())["actions"], {})
