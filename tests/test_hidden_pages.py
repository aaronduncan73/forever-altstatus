"""What arrives while a page is hidden is there when the page is opened."""
import time
import unittest

import realistic


class HiddenPages(unittest.TestCase):
    def wait(self, ui, ready, seconds=10):
        until = time.monotonic() + seconds
        while time.monotonic() < until and not ready():
            ui.app.root.update()
            time.sleep(.01)
        self.assertTrue(ready())

    def test_zones_draws_what_was_read_behind_another_tab(self):
        with realistic.window(self) as ui:
            zones = ui.app.zones_tab
            who = ui.app.who.picked()
            ui.commands.run("tab:Equipment")
            zones.zone_state["obj"] = None                      # a first start: only Equipment read the quest data
            for publish in (lambda: zones.renew(who), lambda: zones.when_read(lambda: None), lambda: zones.show_zones(who)):
                publish()
                self.wait(ui, lambda: not zones.zone_state.get("loading"))
                self.assertFalse(zones.zone_tab.tree.get_children())
                ui.commands.run("tab:Zones")
                self.wait(ui, lambda: zones.zone_tab.tree.get_children())
                ui.commands.run("tab:Equipment")
                zones.zone_state["obj"] = None
                zones.start_page(who)


if __name__ == "__main__":
    unittest.main()
