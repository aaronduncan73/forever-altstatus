"""The window's frame: tabs beside the details panel, dividers, text size and child windows."""
import tkinter as tk
from tkinter import ttk

import theme
import widgets


ROWS_KEPT = 4               # rows a list keeps when the window is small


def extent(pane):
    return pane.winfo_width() if str(pane.cget("orient")) == "horizontal" else pane.winfo_height()


def least_height(child, size):
    """What this part needs for its headings and a few rows, and never more than its fair part of the space."""
    need, trees = child.winfo_reqheight(), [child]
    while trees:
        widget = trees.pop()
        if isinstance(widget, ttk.Treeview):
            need -= max(0, int(str(widget.cget("height"))) - ROWS_KEPT) * theme.row_height()
        elif widget.winfo_manager() or widget is child:
            trees.extend(widget.winfo_children())
    return max(40, min(need, int(size * .42)))


class Tabs(ttk.Notebook):
    """The main tabs. `opened` runs as soon as the program opens one, so that what it does next finds the page drawn."""

    def opened(self):
        """Set by tabfills.TabFills."""

    def select(self, tab_id=None):
        selected = super().select(tab_id)
        if tab_id is not None:
            self.opened()
        return selected


class WindowLayout:
    """Own what is measured or resized together. `refresh` repaints every tab."""

    def __init__(self, app, refresh):
        self.app, self.refresh = app, refresh
        self.size_var = tk.IntVar(value=theme.SIZE)
        self.all_tables = []
        self.reflows = []                         # toolbars to arrange again when the text size changes
        self.least = {}                           # divider -> the least width of what is left of it, at text size 9
        # The dividers inside tabs come back where they were left (saved with
        # the window in altstatus-settings.json), once each tab is first shown.
        self.splits = {}                          # name -> [pane, shown yet]
        self.away = {}                            # name -> where(), while another tab is in view
        window = app.settings.get("window") or {}
        self.saved_sashes = dict(window.get("sashes") or {})        # distances, saved before v1.84
        self.sash_window = window.get("sash_window") or window.get("geometry")
        self.shares = {name: at for name, at in (window.get("shares") or {}).items()
                       if isinstance(at, list) and all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in at)}

        self.sorts = {name: order for name, order in (window.get("sorts") or {}).items() if isinstance(order, dict)}

        self.kept = {}                            # name -> the variable of a filter
        choices = window.get("choices")
        self.choices = choices if isinstance(choices, dict) else {}

        # The tabs on the left; the details panel (items, quests, places) opens
        # on the right of the same window rather than in windows of its own.
        self.main_split = ttk.PanedWindow(app.root, orient="horizontal")
        self.main_split.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        self.notebook = Tabs(self.main_split, style="Main.TNotebook")

        self.tab_style = ttk.Style(app.root)
        self.tab_rows = {}                        # notebook -> (space beside a label, its text size) as last set
        self.keep_labels(self.notebook)
        self.main_split.add(self.notebook, weight=1)
        theme.window_chrome(app.root)

    def measure(self, text, size=0, bold=False):
        return int(self.app.root.tk.call("font", "measure", theme.font(size, bold), text))

    def keep_labels(self, notebook):
        """The tabs of `notebook` keep their whole labels in a narrow window. It has a style of its own for that."""
        self.tab_rows[notebook] = None
        notebook.bind("<Configure>", lambda _event: self.fit_tabs(notebook), add="+")

    def fit_tabs(self, notebook):
        labels = [notebook.tab(t, "text") for t in notebook.tabs() if notebook.tab(t, "state") != "hidden"]
        if not labels or notebook.winfo_width() < 50:
            return
        width = notebook.winfo_width() - 16
        offset = 0
        used = sum(self.measure(label, offset, True) for label in labels)
        while used + 8 * len(labels) > width and theme.SIZE + offset > 9:
            offset -= 1
            used = sum(self.measure(label, offset, True) for label in labels)
        padding = max(1, min(16, (width - used) // (2 * len(labels)) - 3))
        if (padding, offset) != self.tab_rows[notebook]:
            self.tab_rows[notebook] = padding, offset
            self.tab_style.configure(notebook.cget("style") + ".Tab", padding=(padding, 6), font=theme.font(offset, True))

    def child_window(self, title, key=None):
        """A window that belongs to this one: same icon, same dark frame,
        kept above the main window and opened over it, Escape to close."""
        win = tk.Toplevel(self.app.root)
        win.title("%s  ·  %s" % (title, theme.APP_NAME))
        win.configure(bg=theme.BG)
        win.transient(self.app.root)
        try:
            win.iconphoto(False, self.app.root.app_icon)
        except (AttributeError, tk.TclError):
            pass
        win.geometry("+%d+%d" % (self.app.root.winfo_rootx() + 60, self.app.root.winfo_rooty() + 70))
        win.bind("<Escape>", lambda e: win.destroy())
        theme.window_chrome(win)
        return win

    def remember_split(self, name, pane, default=None, least=0, then=None):
        """Bring this divider back at the same share of the space, whatever the window's size is now, and call `then`.
        `least` is the width that what is left of it keeps, at text size 9."""
        self.splits[name] = [pane, False]
        if least:
            self.least[name] = least
        upright = str(pane.cget("orient")) == "vertical"

        def first_show():
            size = extent(pane)
            if self.splits[name][1] or not pane.winfo_ismapped():
                return
            if size < 100:
                self.app.callbacks.after(50, first_show)
                return
            self.splits[name][1] = True
            if name not in self.shares and self.saved_sashes.get(name):
                self.shares[name] = self.from_pixels(self.saved_sashes[name], size, upright)
            if self.shares.get(name):
                self.place_split(name, size, self.shares[name])
            elif default:
                default(size)
            pane.bind("<ButtonRelease-1>", lambda e: self.note_share(name), add="+")
            if upright:
                pane.bind("<Configure>", lambda e: self.app.callbacks.after_idle(self.resized, name), add="+")
                self.resized(name)
            if then:
                then()
        pane.bind("<Map>", lambda e: self.app.callbacks.after(50, first_show), add="+")
        self.hold_still(name, pane)

    def hold_still(self, name, pane):
        """ttk shares the space out again when what is in a pane changes while its tab isn't in view. Put the dividers
        back before the tab gets the size the window has now, and once more when it is drawn, if that is the same."""
        def leave(_event):
            if self.splits[name][1]:
                self.away[name] = self.where(name)

        def come_back(_event):
            size, places = self.away.get(name, (0, ()))
            if extent(pane) == size:
                for i, at in enumerate(places):
                    pane.sashpos(i, at)

        def in_view(event):
            come_back(event)
            if self.away.pop(name, None):
                self.app.callbacks.after_idle(self.resized, name)       # its text may be larger now
        pane.bind("<Unmap>", leave, add="+")
        pane.master.bind("<Map>", come_back, add="+")
        pane.bind("<Map>", in_view, add="+")

    def where(self, name):
        """(the space there is, where the dividers stand in it), or stood when the tab was left."""
        pane = self.splits[name][0]
        return self.away.get(name) or (extent(pane), [pane.sashpos(i) for i in range(len(pane.panes()) - 1)])

    def move_split(self, name, at):
        """Put a divider here, now or when its tab comes back into view."""
        if name in self.away:
            self.away[name][1][0] = at
        else:
            self.splits[name][0].sashpos(0, at)

    def from_pixels(self, positions, size, upright):
        """Shares from the distances older versions saved, using how big the window was then."""
        try:
            then = str(self.sash_window).split("+")[0].split("x")[upright]
            root = self.app.root
            size += int(then) - (root.winfo_height() if upright else root.winfo_width())
        except (ValueError, IndexError):
            pass
        return [at / size for at in positions if isinstance(at, (int, float))] if size > 100 else []

    def place_split(self, name, size, shares):
        """Put the dividers at their shares, if any. A list keeps a few rows, however small the window is."""
        pane = self.splits[name][0]
        upright = str(pane.cget("orient")) == "vertical"
        least = [least_height(pane.nametowidget(child), size) if upright else 40 for child in pane.panes()]
        if name in self.least:
            least[0] = min(self.px(self.least[name]), size // 2)
        for i in range(len(least) - 1):
            try:
                at = round(shares[i] * size) if shares and i < len(shares) else pane.sashpos(i)
                wanted = max(sum(least[:i + 1]), min(at, size - sum(least[i + 1:])))
                if wanted != pane.sashpos(i):
                    pane.sashpos(i, wanted)
            except (tk.TclError, ValueError, TypeError):
                pass

    def resized(self, name):
        """A level divider keeps to its place, and an upright one to its share."""
        pane = self.splits[name][0]
        if pane.winfo_exists() and pane.winfo_ismapped() and extent(pane) >= 100:
            upright = str(pane.cget("orient")) == "vertical"
            self.place_split(name, extent(pane), self.shares.get(name) if upright else None)

    def note_share(self, name):
        """Remember where the player left a divider."""
        size, places = self.where(name)
        if size >= 100:
            self.shares[name] = [round(at / size, 4) for at in places]

    def remember_choice(self, name, variable, allowed=(True, False)):
        """Open with a filter as it was left the last time."""
        saved = self.choices.get(name)
        if saved in allowed and type(saved) is type(allowed[0]):
            variable.set(saved)
        self.kept[name] = variable

    def chosen_filters(self):
        found = dict(self.choices)
        for name, variable in self.kept.items():
            try:
                found[name] = variable.get()
            except tk.TclError:                   # a number box that is empty just now
                pass
        return found

    def save_into(self, window):
        """Write the dividers, the lists' orders and the filters into the saved window settings."""
        window["choices"] = self.chosen_filters()
        window["shares"] = self.sash_shares()
        window["sorts"] = self.sorts | {table.kept_as: table.chosen for table in self.all_tables if table.chosen}
        # Tabs not opened since the update still wait to be converted.
        window["sashes"] = {name: at for name, at in self.saved_sashes.items() if name not in self.shares}
        if window["sashes"]:
            window["sash_window"] = self.sash_window
        else:
            window.pop("sash_window", None)

    def sash_shares(self):
        for name, (pane, shown) in self.splits.items():
            # An upright one is noted when it is dragged. Where it stands now may only suit a small window.
            if shown and (name not in self.shares or str(pane.cget("orient")) == "horizontal"):
                try:
                    self.note_share(name)
                except tk.TclError:
                    pass
        return dict(self.shares)

    def select_row(self, table, who):
        tree = table.tree
        for iid in tree.get_children():
            if tree.set(iid, "Character") == who:
                if tree.selection() != (iid,):
                    tree.selection_set(iid)
                    tree.focus(iid)
                    table.see(iid)
                break

    def px(self, n):
        """A canvas distance scaled to the text size (as drawn at size 9)."""
        return int(round(n * theme.SIZE / 9.0))

    def Table(self, *args, **kwargs):
        """A sortable, striped table: a notebook tab of its own, or inside
        another tab when given a parent (widgets.Table)."""
        table = widgets.Table(self.notebook, *args, **kwargs)
        self.all_tables.append(table)
        # Lists can share a title, so the first heading tells them apart.
        table.kept_as = "%s: %s" % (args[0], table.columns[0])
        table.start_sorted(self.sorts.get(table.kept_as) or {})
        return table

    def set_text_size(self, size):
        size = min(theme.SIZES, key=lambda s: abs(s - size))
        self.size_var.set(size)
        if size == theme.SIZE:
            return
        old = theme.SIZE
        theme.set_size(self.app.root, size)
        for notebook in self.tab_rows:
            self.fit_tabs(notebook)
        for reflow in self.reflows:
            self.app.callbacks.after_idle(reflow)
        for name, (_pane, shown) in self.splits.items():
            if shown and self.least.get(name):
                self.app.callbacks.after_idle(self.resized, name)
        for table in self.all_tables:
            table.rescale(size / float(old))
        self.app.settings["text_size"] = size
        self.app.saving.persist_settings()
        self.refresh()                        # the canvases redraw at the new size
        self.app.say("Text size %d." % size)

    def step_text_size(self, step):
        sizes = theme.SIZES
        i = sizes.index(theme.SIZE) if theme.SIZE in sizes else 1
        self.set_text_size(sizes[max(0, min(len(sizes) - 1, i + step))])
        return "break"
