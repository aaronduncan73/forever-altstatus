"""Keep the window quick to drag on Windows.

Every ttk control is a real Windows child window from the moment it is
built, and Windows slows down moving the main window by every child window
it holds, shown or not. The app builds all its tabs at start-up, so the
tabs you aren't looking at made dragging lag.

So the pages of each notebook that aren't showing are moved, as real
windows only, under a hidden parking window. Tk still owns them and keeps
them up to date; when a page is shown again it goes back under its
notebook before it is drawn. Nothing changes on other systems.
"""

import sys
import tkinter as tk
from tkinter import ttk

ENABLED = sys.platform == "win32"


class TabPark:
    def __init__(self, root, user32=None):
        if user32 is None:
            import ctypes
            user32 = ctypes.windll.user32
            user32.SetParent.restype = ctypes.c_void_p
            user32.SetParent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.RedrawWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.c_void_p, ctypes.c_uint]
        self.user32 = user32
        self.root = root
        self.park = tk.Toplevel(root)
        self.park.withdraw()
        self.park.update_idletasks()
        self.park_hwnd = self.park.winfo_id()
        self.home = {}          # page widget -> its notebook's window
        self.parked = set()
        self.seen = set()

    def watch(self, notebook):
        """Look after every page of this notebook (and pages added later
        through Refresh: call again, it skips pages it already knows)."""
        for page in notebook.winfo_children():
            if page in self.seen or isinstance(page, tk.Toplevel):
                continue
            self.seen.add(page)
            self.home[page] = notebook.winfo_id()
            page.bind("<Map>", lambda e, p=page: e.widget is p and self.back(p), add="+")
            page.bind("<Unmap>", lambda e, p=page: e.widget is p and self.later(p), add="+")
            page.bind("<Destroy>", lambda e, p=page: e.widget is p and self.forget(p), add="+")
            if not page.winfo_ismapped():
                self.away(page)

    def later(self, page):
        # The notebook unmaps the old page before mapping the new one; wait
        # until it settles so a page shown again at once is never moved.
        self.root.after_idle(lambda: self.away(page))

    def away(self, page):
        try:
            if page in self.parked or not page.winfo_exists() or page.winfo_ismapped():
                return
            self.user32.SetParent(page.winfo_id(), self.park_hwnd)
            self.parked.add(page)
        except tk.TclError:
            pass

    def back(self, page):
        if page not in self.parked:
            return
        self.parked.discard(page)
        try:
            hwnd = page.winfo_id()
            self.user32.SetParent(hwnd, self.home[page])
            # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW
            self.user32.RedrawWindow(hwnd, None, None, 0x1 | 0x4 | 0x80 | 0x100)
        except tk.TclError:
            pass

    def forget(self, page):
        self.parked.discard(page)
        self.seen.discard(page)
        self.home.pop(page, None)

    def release(self):
        """Put every page back before the window closes, so Windows and Tk
        take them down in the order Tk expects."""
        for page in list(self.parked):
            self.back(page)


def notebooks(widget):
    if isinstance(widget, ttk.Notebook):
        yield widget
    for child in widget.winfo_children():
        yield from notebooks(child)


def install(root, user32=None):
    """Start looking after every notebook in the window. Returns the
    keeper (or None off Windows, or if it can't start)."""
    if not ENABLED and user32 is None:
        return None
    try:
        keeper = TabPark(root, user32)
    except Exception:
        return None
    for nb in notebooks(root):
        keeper.watch(nb)
    destroy = root.destroy

    def destroy_released():
        keeper.release()
        destroy()
    root.destroy = destroy_released
    return keeper
