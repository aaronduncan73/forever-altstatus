"""Drive the upgrade worker and completion independently, without network or Tk."""
from unittest import TestCase
from unittest.mock import Mock, patch

import gearplan
from gearresults import UpgradeSearch
from snapshot import Snapshot


class Requests(TestCase):
    def start(self):
        tab = Mock()
        tab.art = {}
        tab.fetching = {"busy": False}
        tab.app.by_name = {"Ada": {"class": "Mage", "race": "Human", "level": 20}}
        tab.app.equipment = {}
        tab.app.loaded = {}
        tab.app.snapshot = Snapshot({})
        tab.planner = {"obj": None, "results": {}}
        tab.role_for.return_value = "Frost"
        tab.role2_for.return_value = None
        tab.preferences.return_value = {}
        tab.levels_ahead.return_value = 0
        tab.app.recipes = tab.app.prof_rows = {}
        request = UpgradeSearch(tab)
        with patch("gearresults.threading.Thread"):
            request.run("Ada")
        return request

    def test_inflight_weights(self):
        request = self.start()
        self.addCleanup(gearplan.apply_weights, {})
        plan = gearplan.Planner.__new__(gearplan.Planner)
        found = {900: [{"kind": "dungeon", "name": "Test", "boss": "X"}]}
        tips = {900: ["Silk Cape", "Back", "+4 Intellect", "Requires Level 10"]}
        def score(planner):
            return planner.upgrades("Mage", 20, "Frost", {}, tips, found)[0][0]["gain"]
        before = score(plan)
        gearplan.apply_weights({"Mage": {"Frost": {"int": 17}}})
        self.assertNotEqual(score(plan), before)
        self.assertEqual(score(request.scorer(plan)), before)
        self.assertEqual(gearplan.ROLE_WEIGHTS["Mage"]["Frost"]["int"], 17)

    def test_stale_results_cannot_unlock_or_report(self):
        for refresh in (False, True):
            request = self.start()
            tab = request.tab
            if refresh:
                tab.app.snapshot.publish({})
            else:
                tab.fetching["upgrade"] = object()
            tab.reset_mock()
            request.report("late")
            request.finish(None, ValueError("late"))
            self.assertTrue(tab.fetching["busy"])
            tab.upgrade_note.configure.assert_not_called()
            tab.upgrade_button.state.assert_not_called()
            tab.app.zone_button.state.assert_not_called()
            tab.app.callbacks.after.assert_not_called()

    def test_worker_publishes_only_at_completion(self):
        request = self.start()
        tab = request.tab
        with patch("gearplan.Planner") as factory, patch("gearplan.crafted_catalog", return_value={}), \
                patch("gearplan.update_item_db", return_value="fresh"), patch("gearplan.ItemDB"), \
                patch("altgui.wowhead") as web:
            plan = factory.return_value
            plan.candidates.return_value = {}
            plan.missing = []
            plan.upgrades.return_value = ([], [], {})
            web.load_cache.return_value = {"12": {"name": "Cloth"}}
            tab.app.item_names = {}
            tab.app.upgrade_hooks = []
            tab.app.recipes = tab.app.prof_rows = {}
            request.work()
            self.assertEqual(tab.planner, {"obj": None, "results": {}})
            _, callback, *args = tab.app.callbacks.after.call_args.args
            callback(*args)
            self.assertIs(tab.planner["obj"], plan)
            self.assertIn("itemdb", tab.planner)
            self.assertFalse(tab.fetching["busy"])
            self.assertEqual(tab.app.item_names[12], "Cloth")
