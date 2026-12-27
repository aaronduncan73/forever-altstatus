"""Deterministic handoff and cancellation tests. No delays or real network."""
from threading import Thread, get_ident
from unittest import TestCase
from unittest.mock import Mock, patch

from forever_ui.jobs import Mailbox, Slot
from forever_app.saved.snapshot import Callbacks, Snapshot
from forever_app.equipment.gearresults import UpgradeSearch
from forever_app.equipment.gearstate import GearState
from tests.reference_fixture import known


class Jobs(TestCase):
    def test_thread_boundary_and_close_during_drain(self):
        root = Mock()
        timers = Callbacks(root)
        calls = []
        main = get_ident()

        def produce():
            timers.post(lambda: calls.append(get_ident()))
            timers.post(timers.close)
            timers.post(calls.append, "late", on_drop=lambda: calls.append("dropped"))

        thread = Thread(target=produce)
        thread.start()
        thread.join()
        root.after.assert_not_called()
        self.assertFalse(calls)
        timers.poll()
        timers.post(calls.append, "closed", on_drop=lambda: calls.append("cleaned"))
        self.assertEqual(calls, [main, "dropped", "cleaned"])
        root.after.assert_not_called()

    def test_replacement_and_epoch_change(self):
        tab = Mock()
        tab.upgrades = Slot()
        tab.planner = GearState()
        tab.app.reference = known()
        tab.app.snapshot = Snapshot({})
        tab.app.by_name = {w: {"class": "Mage", "race": "Human", "copper": 0} for w in ("Ada", "Bram")}
        tab.app.equipment = tab.app.loaded = tab.app.quest_logs = tab.app.auctions.table.return_value = {}
        tab.worn.return_value = {1: {"item_id": 5}}
        tab.app.who.visible.return_value = ["Ada", "Bram"]
        tab.app.who.char_key.side_effect = lambda who: who
        tab.preferences.return_value = {}
        hook = Mock()
        tab.app.dungeons_tab.index.dungeon_hook = hook
        box = Mailbox()
        tab.app.callbacks.post = box.post

        def start(who):
            tab.picked_character.return_value = who
            request = UpgradeSearch(tab)
            with patch("forever_app.program.background.Thread"):
                request.run(who)
            return request

        for refresh in (False, True):
            first = start("Ada")
            second = start("Bram")
            tab.reset_mock()
            box.post(first.report, "obsolete")
            box.post(first.finish, None, ValueError())
            box.post(first.finish, (), None)
            box.drain()
            self.assertIs(tab.upgrades.owner, second)
            tab.upgrade_note.say.assert_not_called()
            tab.upgrade_button.state.assert_not_called()
            hook.assert_not_called()
            box.post(second.report, "current")
            if refresh:
                tab.app.snapshot.publish({})
            box.post(second.finish, None, ValueError())
            box.post(first.finish, None, ValueError())
            box.post(second.finish, None, ValueError())
            box.drain()
            self.assertIsNone(tab.upgrades.owner)
            tab.upgrade_button.state.assert_called_once_with(["!disabled"])
            tab.app.zones_tab.release_zone_upgrade.assert_called_once()
            if refresh:
                tab.upgrade_note.say.assert_not_called()
                hook.assert_not_called()
            else:
                tab.upgrade_note.say.assert_any_call("current")
                hook.assert_called_once_with("Bram")
                hook.reset_mock()

    def test_independent_slots_and_late_cleanup(self):
        left, right = Slot(), Slot()
        a, b = object(), object()
        left.start(a)
        right.start(a)
        left.start(b)
        self.assertFalse(left.finish(a))
        self.assertTrue(right.finish(a))
        self.assertIs(left.owner, b)
        left.clear()
        self.assertFalse(left.finish(b))

    def test_close_with_running_and_queued_map(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Event
        from tests.test_safe_saving import window

        def check(ui):
            started, release = Event(), Event()
            done = Mock()

            def hold():
                started.set()
                return release.wait(10)

            try:
                ui.zones.map_task(hold, done)
                self.assertTrue(started.wait(5))
                queued = ui.zones.map_worker.submit(done)
                ui.equipment.upgrades.start(object())
                ui.dungeons.loot.loot_search.start(object())
                ui.app.callbacks.post(done)
                self.assertTrue(ui.on_close())
                self.assertTrue(queued.cancelled())
                ui.dispose()
                self.assertFalse(ui.app.callbacks._jobs)
                self.assertIsNone(ui.equipment.upgrades.owner)
                self.assertIsNone(ui.dungeons.loot.loot_search.owner)
                ui.app.callbacks.post(done)
                ui.app.callbacks.poll()
                done.assert_not_called()
            finally:
                release.set()
                ui.zones.map_worker.shutdown(wait=True)

        with TemporaryDirectory() as tmp:
            window(self, Path(tmp), check)
