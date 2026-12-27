import unittest

from forever_app.equipment import gearsets


class GearSets(unittest.TestCase):
    def test_source_types_and_faction(self):
        for code, label, target in (
                ("q|9", "Quest 9", ("quest", 9)), ("r|7", "Raid quest", ("quest", 7)),
                ("d|Bram|Place|15.2", "15.2%", ("boss", "Place", "Bram")),
                ("v|Ada|Officer|Rank 5|A", "Officer · Rank 5", ("npc", "Ada")),
                ("p|Bram|Officer|AH", "PvP vendor", ("npc", "Bram")),
                ("t|Ada|A", "T0.5", ("npc", "Ada")), ("c|Tailoring", "Tailoring", None),
                ("b|3|Box", "Box", ("item", 3))):
            title, dest = gearsets.source(code, "A")
            self.assertIn(label, title)
            self.assertEqual(dest, target)
        for code in ("v|Ada|||H", "p|Ada||H", "t|Ada|H"):
            self.assertIsNone(gearsets.source(code, "A"))

    def test_character_ownership_and_unique_pieces(self):
        worn = {"Ada": {"slots": {8: {"item_id": 16682}}}}
        items = [dict(character="Ada", where=place, id=item)
                 for place, item in (("bags", 16683), ("bank", 16684), ("mail", 16685), ("bags", 16682))]
        items.append(dict(character="Bram", where="bags", id=16686))
        stock = gearsets.holdings("Ada", worn, items)
        self.assertEqual(stock, {16682: "equipped, bags", 16683: "bags", 16684: "bank", 16685: "mail"})
        row = next(r for r in gearsets.choices("Mage") if r[0] == 181)
        self.assertEqual(gearsets.progress(row, stock), "4/8 owned")
        self.assertNotIn(row, gearsets.choices("Warrior"))

    def test_versions_and_catalogue(self):
        rows = gearsets.catalogue()
        self.assertEqual(len(set(map(gearsets.label, rows))), len(rows))
        versions = [gearsets.label(row) for row in rows if row[0] == 1667]
        self.assertTrue(any("Feline" in label for label in versions))
        self.assertTrue(any("Astral" in label for label in versions))
        self.assertEqual(len(rows), 131)
