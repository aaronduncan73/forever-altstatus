"""Upgrades are looked for without a press, from saved details when nothing may be downloaded."""
import time
import unittest
from unittest.mock import patch

from forever_app.equipment import itemstats
from forever_app.online import wowhead
from tests import realistic


class OwnCheckTests(unittest.TestCase):
    def wait(self, ui, done):
        end = time.time() + 20
        while not done() and time.time() < end:
            ui.app.root.update()
            time.sleep(.01)
        self.assertTrue(done())

    def open(self, ui, saved):
        """The Equipment tab, with details for every item (or none) already saved."""
        lines = {i: ["Test Cape", "Back", "+40 Stamina", "+40 Agility"] for i in range(1, 60000)} if saved else {}
        self.enterContext(patch.object(wowhead, "load_cache", lambda: {str(i): {"lines": t} for i, t in lines.items()} or
                                       {"1": {"lines": None}}))
        prime = self.enterContext(patch.object(wowhead, "prime"))
        update = self.enterContext(patch.object(itemstats, "update_item_db"))
        ui.notebook.select(ui.equipment.equip_frame)
        ui.app.root.update()
        self.wait(ui, lambda: ui.equipment.tried and not ui.equipment.upgrades.owner)
        prime.assert_not_called()
        update.assert_not_called()

    def test_saved_details_are_enough(self):
        with realistic.window(self) as ui:
            self.open(ui, saved=True)
            who = ui.who.picked()
            self.assertIn(who, {key[0] for key in ui.equipment.planner.results})
            self.assertTrue(ui.equipment.upgrade_note.checked)
            ui.who.pick("Dora")
            self.wait(ui, lambda: "Dora" in {key[0] for key in ui.equipment.planner.results})
            ui.notebook.select(ui.zones.zone_frame)
            self.wait(ui, lambda: ui.zones.zone_rows and "Upgrades" not in ui.zones.zone_tab.hidden)

    def test_an_answer_from_too_little_is_not_shown(self):
        with realistic.window(self) as ui:
            self.open(ui, saved=False)
            self.assertFalse(ui.equipment.planner.results)
            self.assertTrue(ui.equipment.upgrade_note.words.cget("text").startswith("Press Find upgrades"))
            ui.notebook.select(ui.zones.zone_frame)
            self.wait(ui, lambda: ui.zones.zone_rows)
            self.assertIn("Upgrades", ui.zones.zone_tab.hidden)
            self.assertIn("Upgrade", ui.zones.zone_quests.hidden)
            self.assertNotIn("Upgrades", ui.zones.zone_tab.tree.cget("displaycolumns"))


if __name__ == "__main__":
    unittest.main()
