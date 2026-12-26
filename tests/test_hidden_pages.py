"""What arrives while a page is hidden is there when the page is opened."""
import unittest

import realistic


class HiddenPages(unittest.TestCase):
    def test_zones_draws_what_came_behind_another_tab(self):
        with realistic.window(self) as ui:
            zones, who = ui.app.zones_tab, ui.app.who.picked()
            rows = zones.zone_tab.tree.get_children
            ui.commands.run("tab:Zones")
            self.assertTrue(rows())
            ui.commands.run("tab:Equipment")
            zones.start_page(who)
            zones.renew(who)
            self.assertFalse(rows())
            ui.commands.run("tab:Zones")
            self.assertTrue(rows())


if __name__ == "__main__":
    unittest.main()
