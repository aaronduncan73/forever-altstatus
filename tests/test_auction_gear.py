"""Upgrades that are for sale at the auction house."""
import datetime as dt
import time
import unittest
from unittest.mock import patch

from forever_altstatus.equipment import forsale
from forever_app.equipment import heldgear
from tests import realistic

DAY = dt.date(2026, 12, 24)


def listing(price, ago=0):
    day = DAY - dt.timedelta(ago)
    return {"m": price, "today": DAY, "days": [(day, price, price, 1)]}


class Offers(unittest.TestCase):
    def test_listed_lately_and_within_the_purse(self):
        market = {1: listing(50), 2: listing(500), 3: listing(50, ago=9), 4: {"m": 5}}
        self.assertEqual(list(forsale.offers(market, 100)), [1])
        self.assertEqual(list(forsale.offers(market, None)), [1, 2])

    def test_the_level_has_to_be_known(self):
        found = forsale.offers({n: listing(5) for n in (1, 2, 3)}, 100)
        self.assertEqual(list(forsale.wearable_soon(found, {1: 20, 2: None, 3: 40}.get, 25)), [1])


class InTheWindow(unittest.TestCase):
    def test_a_list_of_its_own(self):
        with realistic.window(self) as ui, patch("forever_app.online.wowhead.prime", return_value=(0, 0)), \
                patch("forever_app.equipment.itemstats.update_item_db", return_value="failed"):
            gear = ui.app.gear_tab
            ui.app.auctions.table()[900002] = listing(1234)
            self.assertGreater(heldgear.purse(ui.app, "Ada"), 1234)
            ui.who.choose_character("Ada")
            gear.show_character("Ada")
            gear.find_upgrades("Ada")
            end = time.monotonic() + 20
            while gear.upgrades.owner and time.monotonic() < end:
                ui.app.root.update()
                time.sleep(.01)
            self.assertEqual(gear.upgrade_note.words.cget("text"),
                             "The items' stats couldn't be downloaded, so better gear for Ada can't be looked for yet")
            gear.upgrade_note.open()
            self.assertIn("1 more is for sale within", ui.details.drawer_text.get("1.0", "end"))
            self.assertNotIn("Auction house: 12s 34c", self.sources(gear))
            gear.source_var.set("Auction house")
            gear.show_upgrades("Ada")
            self.assertEqual(self.sources(gear), ["Auction house: 12s 34c"])
            self.assertEqual(gear.upgrade_note.words.cget("text"), "1 upgrade for sale up to level 31")
            gear.upgrade_note.open()
            self.assertIn("this week's Auctionator scans", ui.details.drawer_text.get("1.0", "end"))
            self.assertFalse(gear.places_tab.tree.get_children())

    @staticmethod
    def sources(gear):
        tree = gear._upgrade_table.tree
        return [tree.set(iid, "Source") for iid in tree.get_children()]


if __name__ == "__main__":
    unittest.main()
