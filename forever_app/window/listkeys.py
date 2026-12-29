"""The keyboard in a list: a ring and a row to start from when Tab comes to it, page keys, Enter and the menu key."""
from collections.abc import Callable
import tkinter as tk

from forever_app.window import theme


def menu_keys(widget):
    """What opens the menu of the thing the keyboard is on."""
    return "<Shift-F10>", "<App>" if widget.tk.call("tk", "windowingsystem") == "win32" else "<Menu>"


def holder(root):
    """The control that has the keyboard, or None."""
    try:
        return root.focus_get()
    except KeyError:            # an open drop-down list, which tkinter doesn't know
        return None


def go_to(widget):
    """Move the keyboard as Tab would, so that the control shows that it is there."""
    widget.tk.call("tk::TabToWindow", widget)


class ListKeys:
    """For one Treeview. Set `open(row)` for Enter, and `popup(row, x, y)` for the menu key: a menu just below the row."""

    EDGES = (("height", dict(relwidth=1)), ("height", dict(relwidth=1, rely=1, anchor="sw")),
             ("width", dict(relheight=1)), ("width", dict(relheight=1, relx=1, anchor="ne")))

    def __init__(self, tree):
        self.tree = tree
        self.open: Callable | None = None
        self.popup: Callable | None = None
        self.ring = ()
        tree.bind("<<TraverseIn>>", self.arrive, add="+")
        tree.bind("<FocusOut>", self.depart, add="+")
        tree.bind("<Return>", self.press, add="+")
        tree.bind("<Down>", lambda _e: tree.after_idle(self.whole), add="+")
        for key in ("Home", "End", "Prior", "Next"):
            tree.bind("<%s>" % key, self.jump, add="+")
        for key in ("Prior", "Next"):
            tree.bind("<Alt-%s>" % key, lambda _e: None)        # the character before or after this one
        for key in menu_keys(tree):
            tree.bind(key, self.press_menu)

    def arrive(self, _event=None):
        """The arrow keys do nothing in a list with no row to start from."""
        self.ring = self.ring or [tk.Frame(self.tree, bg=theme.LINK) for _ in self.EDGES]
        for line, (thin, edge) in zip(self.ring, self.EDGES):
            line.place({**edge, thin: theme.dense(2)})
        if not self.tree.focus():
            self.start(*self.tree.selection()[:1])

    def depart(self, _event=None):
        for line in self.ring:
            line.place_forget()

    def start(self, *row):
        """Pick a row, or the first."""
        for iid in row or self.tree.get_children("")[:1]:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.see(iid)

    def see(self, iid):
        """Bring a whole row into view."""
        self.tree.see(iid)
        self.tree.after_idle(self.whole, iid)

    def whole(self, iid=None):
        """Tk is content with the edge of the last row in view. Without `iid` it is about the row the keyboard is on."""
        if not self.tree.winfo_exists():        # closed before the window was idle
            return
        iid = iid or self.tree.focus()
        box = self.tree.bbox(iid) if iid and self.tree.exists(iid) else ""
        if box and box[1] + box[3] > self.tree.winfo_height() and self.tree.identify_row(box[1] - 2):
            self.tree.yview_scroll(1, "units")

    def shown(self, parent=""):
        """Every row that is not inside a closed group, from the top."""
        for iid in self.tree.get_children(parent):
            yield iid
            if self.tree.item(iid, "open"):
                yield from self.shown(iid)

    def jump(self, event):
        """Tk has nothing for Home and End, and scrolls by a page without taking the row along."""
        rows, (first, last) = list(self.shown()), self.tree.yview()
        if rows:
            now = rows.index(self.tree.focus()) if self.tree.focus() in rows else 0
            page = max(1, round((last - first) * len(rows)) - 1)
            there = {"Home": 0, "End": len(rows) - 1, "Prior": now - page, "Next": now + page}[event.keysym]
            self.start(rows[max(0, min(len(rows) - 1, there))])
        return "break"

    def first(self):
        """From a Find box above the list: down to the first row."""
        go_to(self.tree)
        self.start()

    def press(self, _event=None):
        if self.open and self.tree.focus():
            self.open(self.tree.focus())

    def press_menu(self, _event=None):
        iid = self.tree.focus()
        if self.popup and iid:
            self.tree.see(iid)
            x, y, width, height = self.tree.bbox(iid) or (0, 0, 0, 0)
            self.popup(iid, self.tree.winfo_rootx() + x + min(width, 24), self.tree.winfo_rooty() + y + height)
        return "break"
