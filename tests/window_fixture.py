"""A real Tk controller in a caller-owned root. No mainloop interception."""
from contextlib import contextmanager
import tkinter as tk

import altgui


@contextmanager
def opened(test, folder):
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
