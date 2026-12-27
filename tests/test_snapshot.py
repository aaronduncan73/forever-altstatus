from functools import partial
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import altgui
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_app.saved.snapshot import Callbacks, Snapshot


class SnapshotTests(unittest.TestCase):
    def test_only_publication_invalidates_data_and_old_results(self):
        data = {"Ada": 17}
        snap = Snapshot(data)
        cache, view = {"Ada": 1}, {"Ada": 2}
        snap.register_cache(cache)
        snap.register_cache(view, view=True)
        late = []
        old = snap.guard(late.append)
        snap.view_changed()
        self.assertEqual(cache, {"Ada": 1})
        self.assertFalse(view)
        view["Ada"] = 2
        snap.on_reset(lambda: late.append((snap.epoch, snap.data["Ada"])))
        snap.publish({"Ada": 18})
        self.assertFalse(cache)
        self.assertFalse(view)
        old("late")
        self.assertEqual(late, [(1, 18)])           # a reset finds the new data

    def test_named_replacement_idle_and_destroy(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs Tk display")
        timers = Callbacks(root)
        calls = []
        timers.after(0, calls.append, 1, name="watch")
        timers.after(0, calls.append, 2, name="watch")
        timers.after_idle(calls.append, 3)
        timers.after(0, calls.append, 4, name="cancel")
        timers.cancel("cancel")
        root.update()
        self.assertEqual(calls, [2, 3])
        timers.after(4000, calls.append, 5)
        root.destroy()
        self.assertTrue(timers.closed)
        self.assertFalse(timers._jobs)
        self.assertIsNone(timers.after(0, calls.append, 6))

    def test_f5_reloads_and_clears_a_registered_cache(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs Tk display")
        seen = {}
        cache = {"result": 42}
        publish = Snapshot.publish

        def check(snap, fresh):
            snap.register_cache(cache)
            publish(snap, fresh)
            seen["epoch"] = snap.epoch

        mainloop = tk.Tk.mainloop

        def run(root):
            def start():
                root.focus_force()
                root.event_generate("<F5>")
                poll()

            def poll():
                if seen:
                    root.quit()
                else:
                    root.after(20, poll)

            timeout = root.after(8000, root.quit)
            root.after(100, start)
            mainloop(root)
            root.after_cancel(timeout)
            root.destroy()

        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        with tempfile.TemporaryDirectory() as tmp, patch.object(Snapshot, "publish", check), \
                patch.object(tk.Tk, "mainloop", run), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts):
            (Path(tmp)/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            altgui.launch(tmp)
        self.assertEqual(seen.get("epoch"), 1)
        self.assertFalse(cache)


class WorkerViews(unittest.TestCase):
    def test_copy_isolates_lazy_indices_without_copying_the_database(self):
        from types import SimpleNamespace
        from forever_app.saved.snapshot import worker_view
        source = SimpleNamespace(db=SimpleNamespace(meta={}, _items={}, _quests={}, _factions={}, _starters={}))
        private = worker_view(source)
        private.db._items[1] = "local"
        self.assertFalse(source.db._items)
        self.assertIs(private.db.meta, source.db.meta)


class DisplayNames(unittest.TestCase):
    def test_late_fetch_cannot_name_items_in_another_snapshot(self):
        from unittest.mock import MagicMock
        from forever_app.start.appcore import App
        from forever_app.online.artworkui import ArtworkLoader
        from tools.smoke_package import sample
        from forever_app.saved import altdata

        with tempfile.TemporaryDirectory() as tmp:
            data = altdata.load_all(str(sample(Path(tmp))))
        data["item_names"] = {}
        app = App(Snapshot(data))
        app.read_data()
        app.gear_tab, app.professions_tab, app.market_tab = MagicMock(), MagicMock(), MagicMock()
        app.bags_tab, app.dungeons_tab, app.fills = MagicMock(), MagicMock(), MagicMock()
        app.gear_tab.art = {}
        app.callbacks = MagicMock()
        app.say = MagicMock()
        loader = ArtworkLoader(app, None)
        loader._build_queue()
        with patch("forever_app.program.background.Thread") as thread, patch("forever_app.online.artworkui.wowhead") as wow:
            wow.prime.return_value = (1, 0, 0)
            wow.load_cache.return_value = {"12": {"name": "Cloth"}}
            for late in (True, False):
                loader.run_fetch([12], False, True)
                thread.call_args.kwargs["target"]()
                if late:
                    app.snapshot.publish(dict(data, item_names={}))
                    app.read_data()
                finish, *args = app.callbacks.post.call_args.args
                finish(*args)
                self.assertEqual(app.item_names, {} if late else {12: "Cloth"})
                self.assertEqual(app.snapshot.data["item_names"], {})
                self.assertFalse(app.downloads.fetch_busy())


class Publication(unittest.TestCase):
    def setUp(self):
        from forever_app.saved import altdata
        from forever_app.start.appcore import App
        from forever_app.start.mainwindow import MainWindow
        from tools.smoke_package import sample
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            self.data = altdata.load_all(str(sample(Path(tmp))))
        self.app = App(Snapshot(self.data))
        self.app.read_data()
        self.app.game_addons, self.app.settings = None, {}
        self.view = MainWindow(self.app)
        self.view.say = Mock()
        self.view.mark_new_data = Mock()
        self.view.repaint = Mock()

    @patch("forever_app.program.errlog.note")
    def test_invalid_input_keeps_data_names_epoch_and_cache(self, _log):
        cache = {"Ada": 1}
        self.app.snapshot.register_cache(cache)
        names = self.app.item_names
        for bad in (dict(self.data, characters=[]), dict(self.data, vendor=()),
                    dict(self.data, characters=[self.data["characters"][0]] * 2)):
            self.view.apply(bad)
            self.assertIs(self.app.loaded, self.data)
            self.assertIs(self.app.item_names, names)
            self.assertEqual(self.app.snapshot.epoch, 0)
            self.assertEqual(cache, {"Ada": 1})
            self.assertIn("previous data", self.view.say.call_args.args[0])
        self.view.repaint.assert_not_called()

    @patch("forever_app.professions.whatstraining.load", return_value={})
    @patch("forever_app.program.errlog.note")
    def test_combined_reload_fails_then_retries_in_one_publication(self, _log, _training):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from tools.smoke_package import sample

        self.view.busy, self.view.watch = {"loading": False}, {}
        self.view.refresh_button = Mock()
        self.app.callbacks = Mock()
        self.app.characters_tab = Mock()
        self.app.reference = Mock()
        self.app.reference.read_again.return_value = None       # no other addon changed
        pending = []
        self.app.callbacks.post.side_effect = lambda fn, *args, **_drop: pending.append(partial(fn, *args))
        with tempfile.TemporaryDirectory() as tmp, patch("forever_app.program.background.Thread") as thread:
            thread.side_effect = lambda target, daemon: SimpleNamespace(start=target)
            self.app.folders = [(n, str(sample(Path(tmp) / n))) for n in ("A", "B")]
            required = Path(self.app.folders[1][1]) / "DataStore_Characters.lua"
            original = required.read_bytes()
            required.unlink()
            self.view.reload()
            pending.pop()()
            self.assertIs(self.app.loaded, self.data)
            self.assertEqual(self.app.snapshot.epoch, 0)
            self.view.repaint.assert_not_called()
            self.assertIn("previous data", self.view.say.call_args.args[0])
            required.write_bytes(original)
            self.view.reload()
            self.assertIs(self.app.loaded, self.data)
            pending.pop()()
            self.assertEqual(self.app.snapshot.epoch, 1)
            self.assertEqual(set(self.app.by_name), {"Ada (A)", "Ada (B)", "Bram (A)", "Bram (B)"})
            self.view.repaint.assert_called_once()
            self.assertFalse(self.view.busy["loading"])

    @patch("forever_app.professions.whatstraining.load", return_value={})
    @patch("forever_app.program.errlog.note")
    def test_failed_repaint_keeps_complete_new_bindings(self, _log, _training):
        self.view.repaint.side_effect = RuntimeError("paint failed")
        fresh = dict(self.data, item_names={12: "Cloth"})
        self.view.apply(fresh)
        self.assertEqual(self.app.snapshot.epoch, 1)
        self.assertIs(self.app.loaded, fresh)
        self.assertIs(self.app.snapshot.data, fresh)
        self.assertEqual(self.app.item_names, {12: "Cloth"})
        self.assertIsNot(self.app.item_names, fresh["item_names"])
        self.assertIn("New data loaded", self.view.say.call_args.args[0])
