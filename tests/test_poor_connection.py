"""A site that doesn't answer is left alone for a while, and saved details are shown first."""
import time
import unittest
from unittest.mock import patch
import urllib.error

from forever_app.equipment import itemstats
from forever_app.online import wowhead
from forever_app.program import network
from tests import realistic

REFUSED = urllib.error.URLError("refused")


class Rest(unittest.TestCase):
    def setUp(self):
        network.configure({})
        self.addCleanup(network.configure, {})

    def ask(self, answer):
        with patch("urllib.request.urlopen", side_effect=answer) as opened:
            try:
                network.read("wowhead", "https://example.org", {})
            except OSError as err:
                return err, opened.call_count
        return None, opened.call_count

    def test_three_failures_in_a_row_are_enough(self):
        for _ in range(network.GIVE_UP):
            self.assertFalse(network.resting("wowhead"))
            self.assertIs(self.ask(REFUSED)[0], REFUSED)
        err, connections = self.ask(REFUSED)
        self.assertIsInstance(err, network.Unreachable)
        self.assertEqual(connections, 0)
        self.assertIn("Can't reach Wowhead", network.message("wowhead"))
        self.assertTrue(network.allowed("wowhead"))
        self.assertFalse(network.resting("items"))
        network.try_again("wowhead")
        self.assertEqual(self.ask(REFUSED)[1], 1)

    def test_after_the_rest_one_failure_is_enough(self):
        for _ in range(network.GIVE_UP):
            self.ask(REFUSED)
        with patch("forever_app.program.network.time.monotonic", return_value=time.monotonic() + network.REST + 1):
            self.assertEqual(self.ask(REFUSED)[1], 1)
            self.assertTrue(network.resting("wowhead"))

    def test_any_answer_means_the_site_is_there(self):
        gone = urllib.error.HTTPError("https://example.org", 404, "gone", {}, None)
        for answer in (REFUSED, REFUSED, gone, REFUSED, REFUSED):
            self.ask(answer)
        self.assertFalse(network.resting("wowhead"))


class SavedFirst(unittest.TestCase):
    def wait(self, ui, done):
        end = time.time() + 20
        while not done() and time.time() < end:
            ui.app.root.update()
            time.sleep(.01)
        self.assertTrue(done())

    def test_upgrades_show_while_the_download_is_still_waiting(self):
        saved = {str(i): {"lines": ["Test Cape", "Back", "+40 Stamina", "+40 Intellect"]} for i in range(1, 60000)}
        waiting = {"on": True}

        def prime(_ids, **_options):
            while waiting["on"]:
                time.sleep(.01)
            return 0, 3, 0
        with realistic.window(self) as ui, patch.object(wowhead, "load_cache", lambda: dict(saved)), \
                patch.object(wowhead, "prime", prime), patch.object(itemstats, "update_item_db", return_value="fresh"):
            gear = ui.equipment
            for name, shown in ui.who.shown.items():
                shown.set(name == "Dora")
            ui.who.refresh()
            self.assertIsNone(ui.who.current_character())          # nobody chosen yet: the first one shown
            who = ui.who.picked()
            ui.notebook.select(gear.equip_frame)
            ui.app.root.update()
            self.wait(ui, lambda: gear.tried and not gear.upgrades.owner)
            gear.planner.results.clear()
            gear.show_upgrades(who)
            gear.press_find()
            self.wait(ui, lambda: gear.planner.results)
            self.assertTrue(gear.upgrades.owner)
            self.assertIn("still looking for more", gear.upgrade_note.words.cget("text"))
            gear.fill_equipment()                                 # as when new pictures have come in
            self.assertTrue(gear.upgrades.owner)
            table = gear._upgrade_table.tree
            table.selection_set(table.get_children()[1])
            waiting["on"] = False
            self.wait(ui, lambda: not gear.upgrades.owner)
            self.assertNotIn("still looking", gear.upgrade_note.words.cget("text"))
            self.assertRegex(gear.upgrade_note.checked, r"^\d\d:\d\d$")
            self.assertEqual(table.selection(), (table.get_children()[1],))


if __name__ == "__main__":
    unittest.main()
