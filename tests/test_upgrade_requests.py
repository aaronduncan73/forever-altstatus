"""Drive the upgrade worker and completion independently, without network or Tk."""
from unittest import TestCase
from unittest.mock import Mock, patch

import gearplan
from forever_ui.jobs import Slot
from gearresults import UpgradeSearch
from snapshot import Snapshot
from gearstate import GearState
from tests.reference_fixture import unread


class Requests(TestCase):
    def start(self):
        tab = Mock()
        tab.art = {}
        tab.upgrades = Slot()
        tab.picked_character.return_value = "Ada"
        tab.app.by_name = {"Ada": {"class": "Mage", "race": "Human", "level": 20, "copper": 0}}
        tab.app.who.visible.return_value = ["Ada"]
        tab.app.equipment = {}
        tab.app.loaded = tab.app.auctions.table.return_value = {}
        tab.app.snapshot = Snapshot({})
        tab.app.dungeons_tab.book.the_journal.return_value = None
        tab.app.held.reach.return_value = []
        tab.planner = GearState()
        tab.app.reference = unread()
        tab.app.gear_tab = tab
        tab.role_for.return_value = "Frost"
        tab.role2_for.return_value = None
        tab.preferences.return_value = {}
        tab.levels_ahead.return_value = 0
        tab.app.recipes = tab.app.prof_rows = {}
        request = UpgradeSearch(tab)
        with patch("background.Thread"):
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

    def test_older_score_cannot_replace_newer_result(self):
        self.addCleanup(gearplan.apply_weights, {})
        for change in ("weights", "preference", "role", "range"):
            request = self.start()
            tab = request.tab
            if change == "weights":
                gearplan.apply_weights({"Mage": {"Frost": {"int": 17}}})
                gearplan.apply_weights({})  # equal values do not revive an old request
                self.assertGreater(gearplan.SCORING_REVISION, request.revision)
            elif change == "preference":
                tab.preferences.return_value["main"] = {"hand": "two"}
                self.assertEqual(request.prefs, {})
            elif change == "role":
                tab.role_for.return_value = "Fire"
            else:
                tab.levels_ahead.return_value = 3
            key = ("Ada", "Frost", 0)
            tab.planner.results[key] = "new"
            request.finish(([], [], 0, None), None)
            self.assertEqual(tab.planner.results[key], "new")
            self.assertIsNone(tab.upgrades.owner)
            tab.find_upgrades.assert_called_once_with("Ada", download=True)
            request.finish(None, ValueError("late"))
            tab.find_upgrades.assert_called_once()

    def test_stale_results_cannot_unlock_or_report(self):
        for refresh in (False, True):
            request = self.start()
            tab = request.tab
            if refresh:
                tab.app.snapshot.publish({})
            else:
                tab.upgrades.start(object())
            tab.reset_mock()
            request.report("late")
            request.finish(None, ValueError("late"))
            tab.upgrade_note.configure.assert_not_called()
            if refresh:
                self.assertIsNone(tab.upgrades.owner)
                tab.upgrade_button.state.assert_called_once_with(["!disabled"])
                tab.app.zones_tab.release_zone_upgrade.assert_called_once()
            else:
                self.assertIsNotNone(tab.upgrades.owner)
                tab.upgrade_button.state.assert_not_called()
                tab.app.zones_tab.release_zone_upgrade.assert_not_called()
            tab.app.callbacks.post.assert_not_called()

    def test_worker_publishes_only_at_completion(self):
        request = self.start()
        tab = request.tab
        with patch("gearplan.Planner") as factory, patch("gearplan.crafted_catalog", return_value={}), \
                patch("itemstats.update_item_db", return_value="fresh"), patch("itemstats.ItemDB"), \
                patch("gearsearch.wowhead"), patch("gearresults.wowhead") as web:
            plan = factory.return_value
            plan.candidates.return_value = {}
            plan.missing = []
            plan.upgrades.return_value = ([], [], {})
            web.load_cache.return_value = {"12": {"name": "Cloth"}}
            tab.app.item_names = {}
            tab.app.recipes = tab.app.prof_rows = {}
            found = request.work()
            self.assertEqual(tab.planner, GearState())
            request.finish(found, None)
            self.assertIs(tab.app.reference.plan, plan)
            self.assertIsNotNone(tab.planner.itemdb)
            self.assertIsNone(tab.upgrades.owner)
            self.assertEqual(tab.app.item_names[12], "Cloth")


    def test_dungeon_result_cannot_publish_after_preference_change(self):
        from dungeonloot import LootSearch
        from tab_dungeons import DungeonTab

        tab = DungeonTab(Mock(), None)
        tab.app.by_name = {"Ada": {"class": "Mage"}}
        tab.app.who.visible.return_value = ["Ada"]
        tab.app.who.char_key.return_value = "guid"
        saved = {"_prefs": {"guid": {"main": {"hand": "one"}}}}
        tab.app.gear_tab.load_raw_roles.return_value = saved
        tab.loot.sync_dungeon_scores()
        worker = LootSearch(tab)
        worker.name, worker.download = "Cave", False
        worker.revision = gearplan.SCORING_REVISION
        worker.request = tab.loot.score_request(worker.name)
        tab.index.picked_entry = Mock(return_value={"name": "Cave"})
        tab.loot.check_loot = Mock()
        tab.loot.loot_search = Slot()
        tab.loot.loot_search.start(worker)
        saved["_prefs"]["guid"]["main"]["hand"] = "two"
        tab.loot.sync_dungeon_scores()
        tab.loot.dj_fits["Cave"] = "current"
        worker.finish(({}, {}, {}), None)
        self.assertEqual(tab.loot.dj_fits, {"Cave": "current"})
        self.assertIsNone(tab.loot.loot_search.owner)
        tab.loot.check_loot.assert_called_once_with({"name": "Cave"})
