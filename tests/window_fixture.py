"""A real Tk controller in a caller-owned root. No mainloop interception."""
from contextlib import contextmanager
import gc
import tkinter as tk
from unittest.mock import patch

import altgui
import progressui
import theme


@contextmanager
def opened(test, folder):
    """Fonts belong to a root, so the next test must not find this one's."""
    with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
            patch.object(progressui, "path", lambda: str(folder) + "/progress.json"):
        yield from _opened(test, folder)


def _opened(test, folder):
    try:
        root = tk.Tk()
    except tk.TclError:
        test.skipTest("Needs a Tk display")
    errors = []
    root.report_callback_exception = lambda kind, error, tb: errors.append(error)
    close = None
    try:
        window, close = altgui.create_window(root, str(folder))
        root.update()
        yield window
        if errors:
            raise errors[0]
    finally:
        if close:
            close()
        try:
            root.destroy()
        except tk.TclError:
            pass
        for job in root.tk.call("after", "info"):
            root.tk.call("after", "cancel", job)
        root = window = close = None
        gc.collect()        # here, not later on some worker thread, which Tcl doesn't allow
