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

from forever_app.program import errlog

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
        errlog.note()
        return None
    for nb in notebooks(root):
        keeper.watch(nb)
    if user32 is None:
        try:
            keeper.shield = MoveShield(root, keeper.park_hwnd)
        except Exception:
            errlog.note()
            keeper.shield = None
    destroy = root.destroy

    def destroy_released():
        keeper.release()
        destroy()
    root.destroy = destroy_released
    return keeper


class MoveShield:
    """While the window is being dragged, set its whole contents aside so
    Windows only slides the picture it already has; put them back the moment
    the drag ends. Only for moves: resizing still lays the controls out live.

    Works by listening to the window's own Windows messages (a subclass of
    Tk's frame window): SC_MOVE starts a move, WM_ENTERSIZEMOVE and
    WM_EXITSIZEMOVE bracket it."""

    WM_SYSCOMMAND = 0x0112
    WM_ENTERSIZEMOVE = 0x0231
    WM_EXITSIZEMOVE = 0x0232
    WM_NCDESTROY = 0x0082
    SC_MOVE = 0xF010

    def __init__(self, root, park_hwnd):
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        self.u = u
        LRESULT = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, ctypes.c_uint,
                                          wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowLongPtrW.restype = ctypes.c_void_p
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        u.CallWindowProcW.restype = LRESULT
        u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint,
                                      wintypes.WPARAM, wintypes.LPARAM]
        u.GetWindow.restype = wintypes.HWND
        u.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
        u.GetParent.restype = wintypes.HWND
        u.GetParent.argtypes = [wintypes.HWND]
        u.SetParent.restype = wintypes.HWND
        u.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
        u.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_uint]
        self.park = park_hwnd
        self.frame = u.GetParent(root.winfo_id()) or root.winfo_id()
        self.moving = False
        self.away = []
        self.proc = self.WNDPROC(self.handle)       # keep it alive
        self.prev = u.SetWindowLongPtrW(self.frame, -4, ctypes.cast(self.proc, ctypes.c_void_p))

    def handle(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self.WM_SYSCOMMAND and (wparam & 0xFFF0) == self.SC_MOVE:
                self.moving = True
                try:
                    return self.u.CallWindowProcW(self.prev, hwnd, msg, wparam, lparam)
                finally:
                    self.moving = False
                    self.shield(False)
            if msg == self.WM_ENTERSIZEMOVE and self.moving:
                self.shield(True)
            elif msg == self.WM_EXITSIZEMOVE:
                self.shield(False)
            elif msg == self.WM_NCDESTROY:
                self.shield(False)
                self.u.SetWindowLongPtrW(hwnd, -4, self.prev)
        except Exception:
            errlog.note()
        return self.u.CallWindowProcW(self.prev, hwnd, msg, wparam, lparam)

    def shield(self, on):
        if on and not self.away:
            child = self.u.GetWindow(self.frame, 5)          # GW_CHILD
            kids = []
            while child:
                kids.append(child)
                child = self.u.GetWindow(child, 2)           # GW_HWNDNEXT
            for kid in kids:
                self.u.SetParent(kid, self.park)
            self.away = kids
        elif not on and self.away:
            kids, self.away = self.away, []
            for kid in reversed(kids):
                self.u.SetParent(kid, self.frame)
            # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME
            self.u.RedrawWindow(self.frame, None, None, 0x1 | 0x4 | 0x80 | 0x100 | 0x400)
