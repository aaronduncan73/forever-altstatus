"""Exercise the real toolbar and Equipment page, including stacked controls."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import altgui
from forever_app.program import ownfiles
from forever_app.window import theme


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class LargeText(unittest.TestCase):
    def test_equipment_controls_fit(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs a display")
        settings = dict(text_size=max(theme.SIZES), setup_shown=True,
                        auto_download=False, check_updates_on_start=False, portraits=False)
        # The main app caches Tk fonts. Never leak a destroyed root into other UI tests.
        isolated = patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY)
        isolated.start()
        self.addCleanup(isolated.stop)

        def check(root):
            try:
                root.geometry("1280x850+0+0")
                tabs = next(w for w in descendants(root) if isinstance(w, ttk.Notebook)
                            and any(w.tab(t, "text") == "Equipment" for t in w.tabs()))
                tabs.select(next(t for t in tabs.tabs() if tabs.tab(t, "text") == "Equipment"))
                ready = tk.BooleanVar(root)
                root.after(150, ready.set, True)
                root.wait_variable(ready)
                root.update_idletasks()
                bars = [w for w in descendants(root) if w.winfo_name() in
                        ("toolbar", "upgrade_bar")]
                self.assertEqual(len(bars), 2)
                for bar in bars:
                    for w in bar.winfo_children():
                        if isinstance(w, ttk.Frame):
                            continue
                        self.assertTrue(w.winfo_viewable(), str(w))
                        self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), str(w))
                        self.assertEqual(w.winfo_containing(w.winfo_rootx() + w.winfo_width() // 2,
                                                           w.winfo_rooty() + w.winfo_height() // 2), w)
                label = next(w for w in descendants(root)
                             if isinstance(w, ttk.Label) and w.cget("text") == "Search")
                self.assertTrue(label.winfo_viewable())
                self.assertGreaterEqual(label.winfo_width(), label.winfo_reqwidth())
            finally:
                # Cancel in Tcl only: after_cancel() on the root would delete
                # callbacks a child widget registered, and destroy() then fails.
                for event in root.tk.call("after", "info"):
                    root.tk.call("after", "cancel", event)
                root.destroy()

        with tempfile.TemporaryDirectory() as folder, patch.object(tk.Tk, "mainloop", check), \
                patch.object(ownfiles, "load_settings", return_value=settings), \
                patch.object(ownfiles, "save_settings"), patch.object(ownfiles, "HERE", folder):
            (Path(folder) / "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{ name="Ada", BaseInfo=3117 }}')
            altgui.launch(folder)
