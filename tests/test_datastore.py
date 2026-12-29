"""Altoholic packs a bag slot, and a bag, into one number each (made-up values)."""
import unittest

from forever_altstatus.saved import datastore


class PackedBags(unittest.TestCase):
    def test_bag_slot(self):
        link = "|cnIQ2:|Hitem:6948::::::::28:1489:::::::::|h[Hearthstone]|h|r"
        bag = {"items": {1: 6948 * 65536 + 3}, "links": {1: link}}
        self.assertEqual(datastore.slot(bag, 1), {"id": 6948, "count": 3, "quality": 2, "name": "Hearthstone", "link": link,
                                                  "bound": None})       # Altoholic doesn't say: unknown
        self.assertIsNone(datastore.slot(bag, 2))

    def test_bag_size(self):
        info = 1 + (16 << 3) + (5 << 10)            # rarity 1, 16 slots, 5 free
        summary, slots = datastore.bag_contents({"info": info}, "bag")
        self.assertEqual((summary["slots"], len(slots)), (16, 16))
