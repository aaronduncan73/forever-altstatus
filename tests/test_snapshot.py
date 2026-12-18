import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import altgui
import theme
from snapshot import Callbacks, Snapshot


class SnapshotTests(unittest.TestCase):
    def test_only_publication_invalidates_data_and_old_results(self):
        data = {"Ada": 17}
        snap = Snapshot(data)
        cache, view = {"Ada": 1}, {"Ada": 2}
        snap.register_cache(cache)
        snap.register_cache(view, view=True)
        filled = []
        snap.register_tab("first", lambda: filled.append(snap.data["Ada"]))
        snap.register_tab("second", lambda: filled.append("second"))
        old = snap.guard(filled.append)
        snap.refill()
        self.assertEqual(cache, {"Ada": 1})
        self.assertFalse(view)
        snap.publish({"Ada": 18})
        self.assertFalse(cache)
        old("late")
        snap.refill(published=True)
        self.assertEqual(filled, [17, "second", 18, "second"])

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
                patch.multiple(altgui, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts):
            (Path(tmp)/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            altgui.launch(tmp)
        self.assertEqual(seen.get("epoch"), 1)
        self.assertFalse(cache)
