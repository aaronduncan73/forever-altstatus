"""The window's frame: tabs beside the details panel, dividers, text size and child windows."""
import tkinter as tk
from tkinter import ttk

import theme
import widgets


class WindowLayout:
    """Own what is measured or resized together. `refresh` repaints every tab."""

    def __init__(self, app, refresh):
        self.app, self.refresh = app, refresh
        self.size_var = tk.IntVar(value=theme.SIZE)
        self.all_tables = []
        # The dividers inside tabs come back where they were left (saved with
        # the window in altstatus-settings.json), once each tab is first shown.
        self.splits = {}                          # name -> [pane, shown yet]
        self.saved_sashes = dict((app.settings.get("window") or {}).get("sashes") or {})

        # The tabs on the left; the details panel (items, quests, places) opens
        # on the right of the same window rather than in windows of its own.
        self.main_split = ttk.PanedWindow(app.root, orient="horizontal")
        self.main_split.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        self.notebook = ttk.Notebook(self.main_split, style="Main.TNotebook")

        # Keep all top-level labels readable without compressing nested tabs.
        self.tab_style = ttk.Style(app.root)
        self.tab_padding = None
        self.notebook.bind("<Configure>", self.fit_tabs)
        self.main_split.add(self.notebook, weight=1)
        theme.window_chrome(app.root)

    def measure(self, text, size=0, bold=False):
        return int(self.app.root.tk.call("font", "measure", theme.font(size, bold), text))

    def fit_tabs(self, _event=None):
        labels = [self.notebook.tab(t, "text") for t in self.notebook.tabs()]
        if not labels:
            return
        width = self.notebook.winfo_width() - 16
        offset = 0
        used = sum(self.measure(label, offset, True) for label in labels)
        while used + 8 * len(labels) > width and theme.SIZE + offset > 9:
            offset -= 1
            used = sum(self.measure(label, offset, True) for label in labels)
        padding = max(1, min(16, (width - used) // (2 * len(labels)) - 3))
        if (padding, offset) != self.tab_padding:
            self.tab_padding = padding, offset
            self.tab_style.configure("Main.TNotebook.Tab", padding=(padding, 6), font=theme.font(offset, True))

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

    def remember_split(self, name, pane, default=None):
        self.splits[name] = [pane, False]

        def first_show(_event=None):
            size = pane.winfo_width() if str(pane.cget("orient")) == "horizontal" \
                else pane.winfo_height()
            if size < 100:
                self.app.callbacks.after(50, first_show)
                return
            pane.unbind("<Map>")
            self.splits[name][1] = True
            positions = self.saved_sashes.get(name)
            if isinstance(positions, list) and positions:
                for i, at in enumerate(positions[:len(pane.panes()) - 1]):
                    try:
                        pane.sashpos(i, max(40, min(int(at), size - 40)))
                    except (tk.TclError, ValueError, TypeError):
                        pass
            elif default:
                default(size)
        pane.bind("<Map>", lambda e: self.app.callbacks.after(50, first_show))

    def sash_positions(self):
        out = dict(self.saved_sashes)
        for name, (pane, shown) in self.splits.items():
            if shown:
                try:
                    out[name] = [pane.sashpos(i) for i in range(len(pane.panes()) - 1)]
                except tk.TclError:
                    pass
        return out

    def select_row(self, table, who):
        tree = table.tree
        for iid in tree.get_children():
            if tree.set(iid, "Character") == who:
                if tree.selection() != (iid,):
                    tree.selection_set(iid)
                    tree.focus(iid)
                    tree.see(iid)
                break

    def select_in(self, listbox, name):
        names = listbox.get(0, "end")
        if name in names:
            at = names.index(name)
            listbox.selection_clear(0, "end")
            listbox.selection_set(at)
            listbox.see(at)

    def px(self, n):
        """A canvas distance scaled to the text size (as drawn at size 9)."""
        return int(round(n * theme.SIZE / 9.0))

    def Table(self, *args, **kwargs):
        """A sortable, striped table: a notebook tab of its own, or inside
        another tab when given a parent (widgets.Table)."""
        table = widgets.Table(self.notebook, *args, **kwargs)
        self.all_tables.append(table)
        return table

    def set_text_size(self, size):
        size = min(theme.SIZES, key=lambda s: abs(s - size))
        self.size_var.set(size)
        if size == theme.SIZE:
            return
        old = theme.SIZE
        theme.set_size(self.app.root, size)
        self.fit_tabs()
        for reflow in (self.app.gear_tab.wrap_roles, self.app.gear_tab.wrap_sources, self.app.zones_tab.wrap_zones):
            self.app.callbacks.after_idle(reflow)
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
