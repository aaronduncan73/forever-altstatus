"""Window layout, menus, refresh and shutdown. Imported after Tk is available."""
from commands import Registry
import altgui
import tkinter as tk
from tkinter import ttk
import datetime as dt
import os
import threading
from functools import partial
import whatstraining
import networkui
import questnotes
import accounts
import theme
import widgets
import errlog
import flightlog
import identity
import tabpark
from altdata import load_all, newest_logout
from details import quest_record


class MainWindow:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app):
        self.app = app

    def build(self):
        self._build_identity()
        self._build_toolbar()
        self._build_save_banner()
        self._build_layout()
        self._build_help()
        self._build_selection()
        self._build_tabs()
        self._build_data_menu()
        self._build_view_menu()
        self._build_help_menu()
        self._build_settings()
        self._build_start()

    def dispose(self):
        """Release a window once. Saving and destroying the root belong to the caller."""
        self.app.callbacks.close()

    def _build_identity(self):
        self.app.char_key = self.char_key
        self.app.owner_of = self.owner_of
        self.app.by_label = self.by_label
        self.app.by_key = self.by_key

    def _build_toolbar(self):
        networkui.Internet(self.app)

        # ---- which characters are shown, on every tab at once -----------------
        self.shown = {name: tk.BooleanVar(value=True) for name in self.app.order}

        self.commands = Registry(self.app.root)
        self.app.commands = self.commands
        self.menubar = widgets.MenuBar(self.app.root)          # dark, unlike Windows' own menu bar
        self.app.menubar = self.menubar
        self.menubar.pack(side="top", fill="x")
        self.picker = tk.Menu(self.menubar, tearoff=False)
        self.menubar.add_cascade(label="Characters", menu=self.picker)

        self.toolbar = ttk.Frame(self.app.root, name="toolbar")
        self.app.toolbar = self.toolbar
        self.toolbar.pack(fill="x", padx=12, pady=(10, 0))
        ttk.Label(self.toolbar, text=theme.APP_NAME, style="Title.TLabel").pack(side="left")
        self.loaded_label = ttk.Label(self.toolbar, padding=(14, 4, 0, 0), style="Dim.TLabel")
        self.loaded_label.pack(side="left")
        self.refresh_button = ttk.Button(self.toolbar, text="Refresh (F5)")
        self.refresh_button.pack(side="right")
        update_bar = widgets.UpdateBar(self.app.root, self.toolbar)
        self.app.update_bar = update_bar

        # The status line is packed first, at the bottom, so a tall tab can
        # never push it out of the window.
        self.status = ttk.Label(self.app.root, anchor="w", padding=(12, 4), style="Dim.TLabel")
        self.status.pack(side="bottom", fill="x")
        self.status_detail = {"lines": None}

        self.app.say = self.say

    def _build_save_banner(self):
        # Pending values use disk keys (GUIDs), so F5 can relabel them safely.
        self.pending_writes = {}
        self.app.pending_writes = self.pending_writes
        self.save_bar = ttk.Frame(self.app.root)
        self.save_warning = ttk.Label(self.save_bar, foreground=theme.BAD, padding=(12, 3))
        self.save_warning.pack(side="left")
        self.discard_button = ttk.Button(self.save_bar, text="Discard and close",
                                    command=lambda: self.on_close(discard=True))
        self.retry_button = ttk.Button(self.save_bar, text="Retry save", command=self.retry_writes)
        self.retry_button.pack(side="right")

        self.app.track_save = self.track_save
        self.app.persist = self.persist
        self.app.persist_settings = self.persist_settings

    def _build_layout(self):
        # The tabs on the left; the details panel (items, quests, places) opens
        # on the right of the same window rather than in windows of its own.
        self.main_split = ttk.PanedWindow(self.app.root, orient="horizontal")
        self.app.main_split = self.main_split
        self.main_split.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        self.notebook = ttk.Notebook(self.main_split, style="Main.TNotebook")

        # Keep all top-level labels readable without compressing nested tabs.
        self.tab_style = ttk.Style(self.app.root)
        self.tab_padding = None

        self.app.measure = self.measure

        self.notebook.bind("<Configure>", self.fit_tabs)
        self.main_split.add(self.notebook, weight=1)
        theme.window_chrome(self.app.root)

        self.app.child_window = self.child_window
        self.app.local_names = self.local_names

    def _build_help(self):
        tooltip = widgets.Tooltip(self.app.root)
        self.app.tooltip = tooltip
        hide_tip, show_tip, bind_tip = tooltip.hide, tooltip.show, tooltip.bind
        self.app.bind_tip = bind_tip
        self.app.hide_tip = hide_tip
        self.app.show_tip = show_tip
        self.status.bind("<Enter>", lambda e: self.status_detail["lines"] and show_tip(
            e, [self.status.cget("text")] + list(self.status_detail["lines"])))
        self.status.bind("<Leave>", hide_tip)

        # How each tab works, shown by hovering the gold "?" in the toolbar
        # rather than written under every table.
        self.tab_help = {}

        self.app.add_help = self.add_help

        self.KEYS_HELP = ["", "Keys", "F5 re-read the saved files  ·  Ctrl+1 to Ctrl+9 switch tabs",
                     "Ctrl+K search everything  ·  Ctrl+F search items  ·  Ctrl+C copy rows",
                     "Escape close the details panel  ·  Alt+Left back in it"]

        widgets.help_button(self.toolbar, tooltip, self.current_help, self.current_title).pack(
            side="right", padx=(0, 10), ipady=3)

    def _build_selection(self):
        STALE_SECONDS = 7 * 24 * 3600        # a week since logout: data may be old
        self.app.STALE_SECONDS = STALE_SECONDS

        self.app.visible = self.visible
        self.app.reveal_owner = self.reveal_owner

        # The dividers inside tabs come back where they were left (saved with
        # the window in altstatus-settings.json), once each tab is first shown.
        self.splits = {}                          # name -> [pane, shown yet]
        self.saved_sashes = dict((self.app.settings.get("window") or {}).get("sashes") or {})

        self.app.remember_split = self.remember_split

        # Only user choices publish a key. Rebuilding a hidden tab must not
        # turn its temporary first-row fallback into a new shared selection.
        self.focus = {"key": self.app.settings.get("current_character"), "equip": None, "zones": None}
        self.app.focus = self.focus
        self.app.choose_character = self.choose_character
        self.app.current_character = self.current_character
        self.app.select_row = self.select_row
        self.app.select_in = self.select_in
        self.app.px = self.px
        self.app.Table = self.Table

        self.all_tables = []

    def _build_tabs(self):
        from navigation import Navigation
        from tab_characters import CharactersTab
        from tab_equipment import EquipmentTab
        from detailspanel import DetailsPanel
        from routepanel import RoutePanel
        from tab_zones import ZonesTab
        from tab_dungeons import DungeonTab
        from tab_professions import ProfessionsTab
        from tab_reputation import ReputationTab
        from tab_bags import BagsTab
        from tab_items import ItemsTab
        from tab_market import MarketTab
        from tab_legacy import LegacyTab
        from itemlinks import ItemLinks
        from tablinks import TabLinks

        self.characters = CharactersTab(self.app, self.notebook)
        self.characters.build()
        self.equipment = EquipmentTab(self.app, self.notebook)
        self.equipment.build()
        self.details = DetailsPanel(self.app, self.notebook)
        self.details.build()
        self.routeui = RoutePanel(self.app, self.notebook)
        self.routeui.build()
        self.zones = ZonesTab(self.app, self.notebook)
        self.zones.build()
        self.dungeons = DungeonTab(self.app, self.notebook)
        self.dungeons.build()
        self.professions = ProfessionsTab(self.app, self.notebook)
        self.professions.build()
        self.reputation = ReputationTab(self.app, self.notebook)
        self.reputation.build()
        self.bags = BagsTab(self.app, self.notebook)
        self.bags.build()
        self.items = ItemsTab(self.app, self.notebook)
        self.items.build()
        self.market = MarketTab(self.app, self.notebook)
        self.market.build()
        self.legacy = LegacyTab(self.app, self.notebook)
        self.legacy.build()

        self.app.links = TabLinks(self.app, self.notebook, self.details, self.dungeons, self.zones)
        self.app.item_links = ItemLinks(self.app, self)
        nav = Navigation(self.app, self.notebook)
        for tab in (self.characters, self.equipment, self.zones, self.dungeons, self.professions,
                    self.reputation, self.bags, self.items, self.market, self.legacy):
            tab.bind_navigation(nav)
        self.build_picker()

    def _build_data_menu(self):
        # ---- Data menu: fill the icon and tooltip cache from Wowhead ----------
        self.data_menu = tk.Menu(self.menubar, tearoff=False)
        self.app.data_menu = self.data_menu
        self.menubar.add_cascade(label="Data", menu=self.data_menu)

        # ---- which WoW folder and account -------------------------------------
        self.reopen = {"sv": None}

        self.account_var = None

        self.commands.menu(self.data_menu, "folder", label="Choose WoW folder...", command=self.choose_folder)

        self.commands.menu(self.data_menu, "migrate", label="Bring settings from another copy...", command=self.bring_settings)
        self.commands.menu(self.data_menu, "flights", label="Flight times…", command=self.flight_times,
                           aliases=("inflight", "flight timings"))
        self.commands.menu(self.data_menu, "altoholic",
                      label="Check Altoholic installation", command=partial(self.app.check_required, True))
        self.commands.menu(self.data_menu, "install", aliases=("addon", "fas"),
                      label="Install companion addon", command=self.app.install_companion)
        self.available = accounts.siblings(self.app.sv_dir)
        self.active_account = accounts.COMBINED if self.app.combined else os.path.normcase(self.app.sv_dir)
        if len(self.available) > 1 or (self.app.show_account and self.available):
            account_menu = tk.Menu(self.data_menu, tearoff=False)
            self.account_var = tk.StringVar(value=self.active_account)
            for account, folder in self.available:
                self.commands.menu(account_menu, "account:" + folder, kind="radiobutton",
                                              label=account, value=os.path.normcase(folder), variable=self.account_var,
                    command=lambda f=folder: self.switch_to(f))
            if len(self.available) > 1:
                account_menu.add_separator()
                self.commands.menu(account_menu, "combined", kind="radiobutton",
                              label=accounts.ALL, value=accounts.COMBINED, variable=self.account_var,
                                             command=lambda: self.switch_to(accounts.Combined(self.app.sv_dir)))
            self.data_menu.add_cascade(label="Account", menu=account_menu)
        self.data_menu.add_separator()

        self.commands.menu(self.data_menu, "share", label="Share my notes…", command=self.notes_sheet)
        self.commands.menu(self.data_menu, "import_notes", label="Import notes…", command=lambda: self.notes_sheet(False))
        self.data_menu.add_separator()

    def _build_view_menu(self):
        # ---- View menu: text size ----------------------------------------------
        self.view_menu = tk.Menu(self.menubar, tearoff=False)
        self.app.view_menu = self.view_menu
        self.menubar.add_cascade(label="View", menu=self.view_menu)
        self.size_var = tk.IntVar(value=theme.SIZE)
        self.app.size_var = self.size_var
        self.app.set_text_size = self.set_text_size

        self.commands.menu(self.view_menu, "larger", keys=("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"),
                      label="Larger text", accelerator="Ctrl++",
                              command=lambda: self.step_text_size(1))
        self.commands.menu(self.view_menu, "smaller", keys=("<Control-minus>", "<Control-KP_Subtract>"),
                      label="Smaller text", accelerator="Ctrl+-",
                              command=lambda: self.step_text_size(-1))
        self.commands.menu(self.view_menu, "normal", keys=("<Control-Key-0>",),
                      label="Normal text size", accelerator="Ctrl+0",
                              command=lambda: self.set_text_size(9))
        self.view_menu.add_separator()
        for size in theme.SIZES:
            self.commands.menu(self.view_menu, "text:%d" % size, kind="radiobutton",
                          label="Text size %d" % size, variable=self.size_var,
                                      value=size, command=lambda s=size: self.set_text_size(s))

        self.app.character_columns(self.view_menu)

    def _build_help_menu(self):
        import helpui
        self.help_menu, self.open_setup_check = helpui.build(self.app, self.notebook)

        import artworkui
        artworkui.build(self.app, self.notebook)

        # ---- Refresh: re-read every file without restarting -------------------
        self.busy = {"loading": False}

        self.watch = {"loaded": self.sv_stamp(), "seen": None, "new": False}
        self.autorefresh_var = tk.BooleanVar(value=bool(self.app.settings.get("auto_refresh", True)))
        self.app.autorefresh_var = self.autorefresh_var
        self.app.toggle_autorefresh = self.toggle_autorefresh
        self.app.reload = self.reload

        self.refresh_button.configure(command=self.reload)
        self.commands.menu(self.data_menu, "reload", index=0, keys=("<F5>",), aliases=("reload",),
                      label="Refresh from the saved files", accelerator="F5",
                                 command=self.reload)

    def _build_settings(self):
        self.commands.menu(self.data_menu, "autorefresh", kind="checkbutton", index=1,
                      label="Refresh when the game saves new data",
                                     variable=self.autorefresh_var, command=self.toggle_autorefresh)
        self.data_menu.insert_separator(2)

        import settingsui
        settingsui.build(self.app, self.notebook)

        # ---- remember where the window was ------------------------------------
        saved_tab = (self.app.settings.get("window") or {}).get("tab")
        for tab_id in self.notebook.tabs():
            if self.notebook.tab(tab_id, "text") == (self.app.bag_label if saved_tab == "Bags" else saved_tab):
                self.notebook.select(tab_id)

        self.app.on_close = self.on_close

    def _build_start(self):
        self.app.root.protocol("WM_DELETE_WINDOW", self.on_close)

        from searchui import SearchBar
        self.search = SearchBar(self.app, self.notebook)
        self.search.build()

        self.refresh()
        self.app.refresh_notice()
        self.app.check_required()
        self.describe_load("Read the saved files.")
        self.app.callbacks.after(500, self.app.fetch_missing_names)
        self.app.callbacks.after(4000, self.watch_files, name="watch")
        tabpark.install(self.app.root)       # hidden tabs out of the way: quick window drags
        if not self.app.settings.get("setup_shown"):
            self.app.callbacks.after(1200, lambda: self.app.open_setup_check(first=True))

    # ---- who a saved setting belongs to (identity.py) -------------------
    def char_key(self, who):
        return identity.key(self.app.by_name, who)

    def owner_of(self, saved):
        return identity.owner(self.app.by_name, saved)

    def by_label(self, mapping):
        return identity.by_label(self.app.by_name, mapping)

    def by_key(self, mine, rest):
        return identity.by_key(self.app.by_name, mine, rest)

    def say(self, text, detail=None):
        """One short line at the bottom; anything longer shows on hover."""
        self.status.configure(text=text)
        self.status_detail["lines"] = detail

    def track_save(self, label, data, writer, ok):
        if ok is False:
            self.pending_writes[label] = (data, writer)
        else:
            self.pending_writes.pop(label, None)
        if self.pending_writes:
            self.save_warning.configure(text="Couldn’t save " + ", ".join(self.pending_writes) +
                                   ". Changes kept here. Retry before closing.")
            self.save_bar.pack(side="bottom", fill="x", before=self.main_split)
        else:
            self.discard_button.pack_forget()
            self.save_bar.pack_forget()
        return ok is not False

    flights_read = None

    def flight_times(self):
        import flightsui
        return flightsui.open_window(self.app)

    def persist(self, label, data, writer):
        try:
            result = writer(data)
        except OSError:
            errlog.note()
            result = False
        return self.track_save(label, data, writer, result)

    def retry_writes(self, *, closing=False):
        for label, (data, writer) in list(self.pending_writes.items()):
            if closing and label == "dungeon notes":  # already flushed
                continue
            self.persist(label, data, writer)
        return not self.pending_writes

    @staticmethod
    def write_settings(data):
        return altgui.save_settings(data)

    def persist_settings(self):
        return self.persist("settings", self.app.settings, self.write_settings)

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

    def add_help(self, frame, section, text):
        lines = self.tab_help.setdefault(str(frame), [])
        if lines:
            lines.append("")
        if section:
            lines.append(section)
        lines += widgets.wrap(text, 78)

    def current_help(self):
        lines = self.tab_help.get(self.notebook.select(), [])
        return lines + self.KEYS_HELP if lines else []

    def current_title(self):
        try:
            return "How the %s tab works" % self.notebook.tab(self.notebook.select(), "text")
        except tk.TclError:
            return "How this tab works"

    def reveal_owner(self, owner):
        who = owner if owner in self.shown else self.owner_of(owner)
        if who in self.shown and not self.shown[who].get():
            self.shown[who].set(True)
            self.refresh()
        return who

    def visible(self):
        return [n for n in self.app.order if self.shown[n].get()]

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

    def choose_character(self, who, *, follow=True):
        if who in self.visible():
            self.app.upgrade_selection(who)
            self.focus["key"] = self.char_key(who)
            if follow:
                self.follow_quest(who)
                self.app.follow_drawer(who)

    def follow_quest(self, who):
        nav = self.app.nav
        if not nav["open"] or not nav["stack"]:
            return
        key = nav["stack"][-1][0]
        if key[0] == "fast" and key[1] != who:
            nav["stack"].pop()
            self.app.open_levelling(who, key[2])
            return
        if key[0] not in ("quest", "quest_trip") or key[-1] == who:
            return
        if self.app.editing_form():
            return
        if key[0] == "quest_trip":
            nav["stack"].pop()
        nav["stack"].pop()
        self.app.open_quest(key[1], who=who)

    def current_character(self, current=None, everyone=None):
        return identity.shared_pick(self.app.by_name, self.focus["key"], self.visible(), current, everyone)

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

    def refresh(self, *, published=False):

        self.app.legacy_dirty = True
        self.app.snapshot.refill(published=published)
        self.app.mark_empty_tabs()
        self.app.callbacks.after_idle(self.keep_flights, name="flights")

    def keep_flights(self):
        """Copy newly timed flights out of the addon's saved data, once for each time it is read."""
        if self.flights_read is self.app.loaded:
            return
        self.flights_read = self.app.loaded
        try:
            flightlog.keep((self.app.loaded.get("flights") or {}).get("flights"))
        except (OSError, ValueError, RecursionError):
            errlog.note()       # the addon still has them, so the next read tries again

    def set_all(self, value):
        for variable in self.shown.values():
            variable.set(value)
        self.refresh()

    def build_picker(self):
        """(Re)build the Characters menu. A new character starts ticked; the
        ones already there keep whatever you chose."""
        for name in self.app.order:
            if name not in self.shown:
                self.shown[name] = tk.BooleanVar(value=True)
        self.commands.clear(self.picker)
        for name in self.app.order:
            self.commands.menu(self.picker, "show:" + self.char_key(name), kind="checkbutton",
                          label="%s (%d)" % (name, self.app.by_name[name]["level"]),
                                   variable=self.shown[name], command=self.refresh)
        self.picker.add_separator()
        self.commands.menu(self.picker, "all", label="Show all", command=lambda: self.set_all(True))
        self.commands.menu(self.picker, "none", label="Show none", command=lambda: self.set_all(False))

    def switch_to(self, new_sv):
        """Close and reopen on another folder, unless closing was called off
        (dungeon notes that couldn't be saved)."""
        if not new_sv:
            return
        if isinstance(new_sv, accounts.Combined):
            if self.app.combined and new_sv.anchor in dict(self.app.folders).values():
                return
        elif not self.app.combined and os.path.normcase(new_sv) == os.path.normcase(self.app.sv_dir):
            return
        if not self.on_close(next_sv=new_sv) and self.account_var is not None:
            self.account_var.set(self.active_account)

    def choose_folder(self):
        start = os.path.normpath(os.path.join(self.app.sv_dir, *[os.pardir] * 5))
        self.switch_to(altgui.choose_sv(self.app.root, start))

    def bring_settings(self):
        """Settings, notes, caches and pictures from another copy (an older
        unzipped download, say), then open again with them."""
        import carryover
        from tkinter import filedialog, messagebox
        source = filedialog.askdirectory(parent=self.app.root, title="The folder of your other copy "
                                         "(where its Forever Alt Status.exe is)")
        if not source:
            return
        names = carryover.found(source)
        if not names:
            messagebox.showinfo("Bring settings", "That folder has none of this program's "
                                "settings or notes.", parent=self.app.root)
            return
        if not messagebox.askyesno(
                "Bring settings",
                "Copy these into this copy's folder, replacing what's here?\n\n%s\n\n%s then "
                "opens again with them." % ("\n".join(names), theme.APP_NAME), parent=self.app.root):
            return
        if not self.save_before_exit():
            return
        try:
            carryover.carry_over(source, altgui.HERE)
        except (OSError, ValueError, RecursionError) as err:
            self.say("Couldn’t bring settings. Check the source and retry.", [str(err)])
            return
        self.app.settings.clear()
        self.app.settings.update(altgui.load_settings())
        # The old copy passed the exit guard before import. Do not flush
        # its settings or notes a second time over the imported files.
        choice = accounts.restored(self.app.settings, self.app.settings.get("sv_path") or self.app.sv_dir)
        self.finish_exit(choice)

    def local_names(self):
        """Accounts, characters and realms on this computer, to keep out of anything shared."""
        folders = list(self.available)
        if self.app.sv_dir and not any(p == self.app.sv_dir for _, p in folders):
            folders.append((os.path.basename(os.path.dirname(self.app.sv_dir)), self.app.sv_dir))
        return questnotes.aliases(folders, self.app.by_name)

    def notes_sheet(self, sharing=True):
        from questnotesui import Share, Review, embed
        title = "Share my notes" if sharing else "Import notes"
        text = self.app.detail_window(("quest-notes", sharing), title, lambda: self.notes_sheet(sharing))
        if text is None:
            return
        self.app.rich_text(text, [(title + "\n", "head")])
        if sharing:
            try:
                names = self.local_names()
            except (OSError, ValueError, TypeError, AttributeError):
                self.app.rich_text(text, [(title + "\n", "head"),
                                 ("Cannot check local names. Check access to SavedVariables.", "dim")])
                return
            options = []
            plan = self.app.rank_planner()
            zx = self.app.quest_zone_xp()
            personal = self.app.quest_book.personal["notes"]
            for qid in sorted(set(map(int, personal)) | self.app.quest_spots.keys()):
                info = quest_record(qid, plan, zx)
                label = f"#{qid} · {info['name']}"
                if str(qid) in personal:
                    options.append(("Personal · " + label, qid, None))
                for spot in self.app.quest_book.suggestions(qid, self.app.quest_spots.get(qid), zx, info["targets"]):
                    options.append((spot["kind"].title() + " · " + label, qid, spot))
            sheet = Share(text, self.app.quest_book, names, options)
        else:
            sheet = Review(text, self.app.quest_book)
        self.app.keep_widget(sheet)
        embed(text, sheet)

    def set_text_size(self, size):
        size = min(theme.SIZES, key=lambda s: abs(s - size))
        self.size_var.set(size)
        if size == theme.SIZE:
            return
        old = theme.SIZE
        theme.set_size(self.app.root, size)
        self.fit_tabs()
        for reflow in (self.app.wrap_roles, self.app.wrap_sources, self.app.wrap_zones):
            self.app.callbacks.after_idle(reflow)
        for table in self.all_tables:
            table.rescale(size / float(old))
        self.app.settings["text_size"] = size
        self.persist_settings()
        self.refresh()                        # the canvases redraw at the new size
        self.say("Text size %d." % size)

    def step_text_size(self, step):
        sizes = theme.SIZES
        i = sizes.index(theme.SIZE) if theme.SIZE in sizes else 1
        self.set_text_size(sizes[max(0, min(len(sizes) - 1, i + step))])
        return "break"

    def describe_load(self, prefix):
        newest = newest_logout(self.app.characters)
        self.loaded_label.configure(text="Data read %s" % dt.datetime.now().strftime("%H:%M:%S"))
        text = prefix
        if newest:
            text += " Newest logout %s." % dt.datetime.fromtimestamp(newest).strftime(
                "%a %d %b %H:%M")
        warnings = self.app.loaded.get("market_warnings", ())
        if warnings:
            text += " Auctionator data incomplete. Some prices may be missing."
        self.say(text, [*warnings, "Everything here comes from the game's saved files,",
                   "so the game doesn't need to be running.",
                   *("Reading %s" % path for _, path in self.app.folders)])

    def apply(self, fresh):
        old_profs = self.app.prof_names
        try:
            prepared = self.app.prepare(fresh)
            prepared["trainer_data"] = whatstraining.load(self.app.game_addons)
        except Exception as error:
            errlog.note()
            self.load_failed(error)
            return
        try:
            self.app.publish(prepared)
            self.repaint(old_profs)
        except Exception as error:
            errlog.note()
            self.say("New data loaded, but the window could not refresh. Press F5 to retry.",
                     [str(error)])

    def load_failed(self, error):
        self.mark_new_data(True)
        self.say("Refresh failed; still showing the previous data.",
                 [str(error), "A file the game was still saving? Try again."])

    def repaint(self, old_profs):
        self.app.migrate_saved()
        self.app.refresh_professions(old_profs)
        self.build_picker()
        self.refresh(published=True)
        if self.app.nav["open"] and self.app.nav["stack"]:
            key, _, reopen = self.app.nav["stack"][-1]
            if key[0] == "quest" and not self.app.editing_form():
                self.app.nav["stack"].pop()
                reopen()
            elif key[0] == "quest_trip":
                self.app.drawer_back()
            elif key[0] in ("levelling", "outdoor"):
                self.app.nav["stack"].pop()
                reopen()
            elif key[0] in ("world", "setup"):
                reopen()
            elif key[0] in ("sets", "char", "next", "fast", "prep", "training", "trainer", "recipe_source", "rank", "reputation"):
                # A logout may change both standings and learned ranks.
                person = key[2] if key[0] == "reputation" else key[1]
                if person and person not in self.app.by_name:
                    self.app.close_drawer()
                else:
                    self.app.nav["stack"].pop()
                    reopen()
        self.describe_load("Refreshed.")
        self.app.fetch_missing_names()

    def sv_stamp(self):
        return accounts.stamp(self.app.folders)

    def mark_new_data(self, new):
        self.watch["new"] = new
        self.refresh_button.configure(text="New data: Refresh (F5)" if new else "Refresh (F5)",
                                 style="Accent.TButton" if new else "TButton")

    def watch_files(self):
        """When the saved files change and then sit still for a few seconds
        (the game has finished writing), refresh, or light up the button."""
        stamp = self.sv_stamp()
        if stamp != self.watch["loaded"] and not self.busy["loading"]:
            if stamp == self.watch["seen"]:
                if self.autorefresh_var.get():
                    self.reload()
                elif not self.watch["new"]:
                    self.mark_new_data(True)
                    self.say("The game saved new data: press Refresh to see it.")
            self.watch["seen"] = stamp
        self.app.callbacks.after(4000, self.watch_files, name="watch")

    def toggle_autorefresh(self):
        self.app.settings["auto_refresh"] = bool(self.autorefresh_var.get())
        self.persist_settings()

    def reload(self, _event=None):
        """Parse on a worker thread (Syndicator's file can be large), then
        swap the data in on Tk's thread. A file caught half-written by the
        game raises here, and the window simply keeps the previous data."""
        if self.busy["loading"]:
            return
        self.busy["loading"] = True
        self.refresh_button.state(["disabled"])
        self.say("Reading the saved files...")

        stamp = self.sv_stamp()
        folders = list(self.app.folders)

        def work():
            try:
                fresh = accounts.load(folders, load_all, publish_roster=False)
            except (Exception, SystemExit) as err:  # incl. a missing file
                errlog.note()
                self.app.callbacks.post(lambda e=err: done(None, e))
                return
            self.app.callbacks.post(lambda: done(fresh, None))

        def done(fresh, error):
            self.busy["loading"] = False
            self.refresh_button.state(["!disabled"])
            self.watch["loaded"] = stamp          # a broken file isn't retried until it changes
            self.app.refresh_notice()
            self.app.check_required()
            if error is not None:
                self.load_failed(error)
            else:
                self.mark_new_data(False)
                self.apply(fresh)

        threading.Thread(target=work, daemon=True).start()

    def capture_window(self):
        saved = dict(self.app.settings.get("window") or {})
        try:
            zoomed = self.app.root.state() == "zoomed"
        except tk.TclError:
            zoomed = False
        saved["zoomed"] = zoomed
        if not zoomed and self.app.root.state() == "normal":
            # The size without the details panel's extra width, if it is open.
            # The window manager's own numbers, so it opens exactly here again.
            width, height, x, y = self.app.wm_geometry()
            if self.app.nav["open"] and self.app.nav.get("grown"):
                width, x = width - self.app.nav["grown"], self.app.nav["moved_from"]
            saved["geometry"] = "%dx%d+%d+%d" % (width, height, x, y)
        try:
            saved["tab"] = self.notebook.tab(self.notebook.select(), "text")
        except tk.TclError:
            pass
        saved["sashes"] = self.sash_positions()
        self.app.settings["window"] = saved
        if self.focus["key"]:
            self.app.settings["current_character"] = self.focus["key"]

    def save_before_exit(self, next_sv=None):
        """Never commit a new account until every edit is durable."""
        notes_saved = self.app.flush_notes()
        other_saved = self.retry_writes(closing=True)
        if not notes_saved or not other_saved:
            return False
        self.capture_window()
        proposed = dict(self.app.settings)
        if next_sv is not None:
            if not self.app.combined and not isinstance(next_sv, accounts.Combined):
                # Preserve selection on a settings restart of the same account.
                if os.path.normcase(next_sv) != os.path.normcase(self.app.sv_dir):
                    proposed.pop("current_character", None)
            accounts.remember(proposed, next_sv)
        try:
            saved = altgui.save_settings(proposed)
        except OSError:
            errlog.note()
            saved = False
        # Retry saves the still-open window's latest edits. It cannot silently
        # resume a cancelled switch, restart, settings import or installation.
        return self.track_save("settings", self.app.settings, self.write_settings, saved)

    def on_close(self, next_sv=None, *, discard=False, before_destroy=None):
        """One exit gate for close, switch, restart and the verified installer."""
        if not discard and not self.save_before_exit(next_sv):
            self.discard_button.pack(side="right")
            return False
        return self.finish_exit(next_sv, before_destroy)

    def finish_exit(self, next_sv, before_destroy=None):
        if next_sv is not None:
            self.reopen["sv"] = accounts.remember(self.app.settings, next_sv)
        if before_destroy:
            before_destroy()
        # Another account reopens Tk in this process. Its event loop must
        # not try to run scheduled callbacks from the destroyed window.
        self.dispose()
        self.app.root.destroy()
        return True
