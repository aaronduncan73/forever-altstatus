import unittest

from forever_app.dungeons import dungeonshare, instanceref, journal


class InstancePlanningTests(unittest.TestCase):
    def test_route_revisits_floor_and_preserves_teleport(self):
        j = journal.Journal.__new__(journal.Journal)
        leg = {"pts": {1: 0, 2: 0, 3: 1, 4: 1}}
        j.path_notes = {"gate": {"enUS": "Return for %s.", "questName": "Example"}}
        j.floor_paths = {"Run": {1: {1: dict(leg, to=2), 2: dict(leg, note="gate")},
                                 2: {1: dict(leg, to=1, teleport=True)}}}
        result = j.itinerary("Run")
        self.assertEqual([s["floor"] for s in result], [1, 2, 1])
        self.assertTrue(result[1]["teleport"])
        self.assertEqual(result[2]["instruction"], "Return for Example.")

    def test_named_route_survives_another_active_variant(self):
        entry = {"general": "Guild", "routes": {"1": [[0.1, 0.2]]}}
        dungeonshare.select_route_variant(entry, "Escort")
        self.assertEqual(entry["routes"], {})
        entry["routes"]["2"] = [[0.4, 0.6]]
        dungeonshare.select_route_variant(entry, "My route")
        self.assertEqual(entry["routes"], {"1": [[0.1, 0.2]]})
        self.assertEqual(entry["general"], "Guild")
        self.assertEqual(entry["route_variants"]["Escort"], {"2": [[0.4, 0.6]]})

    def test_raid_catalogue_rejects_legacy_loot(self):
        fake = {"raid": True, "forever": False, "name": "Onyxia",
                "bosses": [{"name": "Onyxia", "items": [99]}]}
        raids = instanceref.raid_entries(None, [fake])
        self.assertEqual([r["size"] for r in raids], [10, 20, 40])
        self.assertFalse(raids[-1]["fdj"]["bosses"][0]["loot"])
        merged = instanceref.raid_entries(None, [dict(fake, forever=True)])
        self.assertEqual(merged[-1]["fdj"]["bosses"][0]["loot"][0]["id"], 99)

    def test_readiness_distinguishes_observations(self):
        self.assertIn("bank", instanceref.amulet_status({"bank_slots": [[{"id": 16309}]]}, {}, set()))
        self.assertIn("unconfirmed", instanceref.amulet_status({}, {}, {6502}))
