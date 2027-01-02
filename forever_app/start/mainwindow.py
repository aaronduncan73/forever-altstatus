"""Window layout, menus, refresh and shutdown. Imported after Tk is available."""
from forever_app.window.commands import Registry
from forever_app.help import buttontips
from forever_app.program import background, ownfiles, safefile
from forever_app.start import accountchoice
import tkinter as tk
from tkinter import ttk
import datetime as dt
import os
from forever_app.maps import flightlog
from forever_app.online import networkui
from forever_app.panel import panelpages
from forever_app.professions import whatstraining
from forever_app.program import errlog, folders
from forever_app.quests import questnotes
from forever_app.saved import accounts
from forever_app.start import example
from forever_app.window import refreshview, tabpark, theme, widgets
from forever_app.saved.altdata import load_all, newest_logout
from forever_app.panel.details import quest_record
from forever_app.window.characterchoice import CharacterChoice
from forever_app.help.askabout import AskAbout
from forever_app.help.helppanel import HelpPanel
from forever_app.window.tabfills import TabFills
from forever_app.window.tabchoice import TabChoice
from forever_app.help.tabnotes import TabNotes
from forever_app.market.shoppinglist import ShoppingList
from forever_app.program.saving import Saving
from forever_app.window.windowlayout import WindowLayout


class ToolBar(ttk.Frame):
    """The line at the top of the window. Its name is what buttontips knows its buttons by."""


class MainWindow:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app):
        self.app = app

    def build(self):
        self._build_toolbar()
        self._build_save_banner()
        self._build_layout()
        self._build_help()
        self._build_tabs()
        self._build_data_menu()
        self._build_view_menu()
        self._build_help_menu()
        self._build_settings()
        self._build_start()

    def dispose(self):
        """Release a window once. Saving and destroying the root belong to the caller."""
        self.app.callbacks.close()

    def _build_toolbar(self):
        networkui.Internet(self.app)

        self.commands = Registry(self.app.root)
        self.app.commands = self.commands
        self.menubar = widgets.MenuBar(self.app.root)          # dark, unlike Windows' own menu bar
        self.app.menubar = self.menubar
        self.menubar.pack(side="top", fill="x")
        self.app.who = self.who = CharacterChoice(self.app, self.refresh)

        self.toolbar = ToolBar(self.app.root, name="toolbar")
        self.app.toolbar = self.toolbar
        self.toolbar.pack(fill="x", padx=12, pady=(10, 0))
        ttk.Label(self.toolbar, text=theme.APP_NAME, style="Title.TLabel").pack(side="left")
        self.who.build_bar(self.toolbar)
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
        self.app.saving = self.saving = Saving(self.app, self.on_close)

    def _build_layout(self):
        self.app.layout = self.layout = WindowLayout(self.app, self.refresh)
        self.notebook = self.layout.notebook
        self.app.fills = TabFills(self.app, self.notebook)
        self.app.local_names = self.local_names

    def _build_help(self):
        tooltip = widgets.Tooltip(self.app.root)
        self.app.tooltip = tooltip
        tooltip.controls = bool(self.app.settings.get("button_tooltips", True))
        buttontips.bind(self.app.root, tooltip)
        tooltip.bind(self.who.button, ["Character", "The tabs that are about one character follow this. Alt+Page Up and Alt+Page Down step through them.",
                                       "The Characters menu chooses who is listed."])
        self.status.bind("<Enter>", lambda e: self.status_detail["lines"] and tooltip.show(
            e, [self.status.cget("text")] + list(self.status_detail["lines"])))
        self.status.bind("<Leave>", tooltip.hide)

        self.help = HelpPanel(self.app, self)
        self.ask = AskAbout(self.app, self)
        help_button = ttk.Button(self.toolbar, text="?  Help", width=0, command=self.help.toggle)
        help_button.pack(side="right", padx=(0, 10))
        self.share_button = ttk.Button(self.toolbar, text="Share…", width=0, command=self.share_all)
        self.share_button.pack(side="right", padx=(0, 6))
        self.loaded_label.pack_configure(after=self.share_button)       # where there is no room, this one is cut and no button
        self.commands.add("share-all", "Share recordings", self.share_all, aliases=("export", "discord", "send recordings", "import recordings"))

    def _build_tabs(self):
        from forever_app.equipment.heldgear import HeldGear
        from forever_app.window.navigation import Navigation
        from forever_app.characters.tab_characters import CharactersTab
        from forever_app.equipment.tab_equipment import EquipmentTab
        from forever_app.panel.detailspanel import DetailsPanel
        from forever_app.quests.routepanel import RoutePanel
        from forever_app.quests.tab_zones import ZonesTab
        from forever_app.dungeons.tab_dungeons import DungeonTab
        from forever_app.professions.tab_professions import ProfessionsTab
        from forever_app.characters.tab_reputation import ReputationTab
        from forever_app.items.tab_bags import BagsTab
        from forever_app.items.tab_items import ItemsTab
        from forever_app.market.tab_market import MarketTab
        from forever_app.legacy.tab_legacy import LegacyTab
        from forever_app.window.itemlinks import ItemLinks
        from forever_app.window.tablinks import TabLinks

        self.app.characters_tab = self.characters = CharactersTab(self.app, self.notebook)
        self.characters.build()
        self.app.gear_tab = self.equipment = EquipmentTab(self.app, self.notebook)
        self.equipment.build()
        self.app.held = HeldGear(self.app)
        self.app.panel = self.details = DetailsPanel(self.app, self.notebook)
        self.details.build()
        self.app.routes = self.routeui = RoutePanel(self.app, self.notebook)
        self.routeui.build()
        self.app.zones_tab = self.zones = ZonesTab(self.app, self.notebook)
        self.zones.build()
        self.app.dungeons_tab = self.dungeons = DungeonTab(self.app, self.notebook)
        self.dungeons.build()
        self.app.professions_tab = self.professions = ProfessionsTab(self.app, self.notebook)
        self.professions.build()
        self.app.reputation_tab = self.reputation = ReputationTab(self.app, self.notebook)
        self.reputation.build()
        self.app.bags_tab = self.bags = BagsTab(self.app, self.notebook)
        self.bags.build()
        self.items = ItemsTab(self.app, self.notebook)
        self.items.build()
        self.app.market_tab = self.market = MarketTab(self.app, self.notebook)
        self.market.build()
        self.app.legacy_tab = self.legacy = LegacyTab(self.app, self.notebook)
        self.legacy.build()

        self.app.links = TabLinks(self.app, self.notebook, self.details, self.dungeons, self.zones)
        self.app.item_links = ItemLinks(self.app, self)
        self.app.shopping = ShoppingList(self.app)
        self.app.navigation = nav = Navigation(self.app, self.notebook)
        for tab in (self.characters, self.equipment, self.zones, self.dungeons, self.professions,
                    self.reputation, self.bags, self.items, self.market, self.legacy):
            tab.bind_navigation(nav)
        self.help.follow()
        self.app.tab_notes = TabNotes(self.app, self.notebook)
        self.app.tab_choice = TabChoice(self.app, self.notebook)
        self.who.build_picker()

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
        self.commands.menu(self.data_menu, "quest-times", label="Quest times…", command=self.quest_times,
                           aliases=("quest timings", "share quest times", "discord"))
        self.commands.menu(self.data_menu, "install", aliases=("addon", "fas"),
                      label="Install companion addon", command=self.app.characters_tab.install_companion)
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

        from forever_app.characters.savepage import SavePage
        SavePage(self.app)
        self.commands.menu(self.data_menu, "share", label="Share my notes…", command=self.notes_sheet)
        self.commands.menu(self.data_menu, "import_notes", label="Import notes…", command=lambda: self.notes_sheet(False))
        self.data_menu.add_separator()

    def _build_view_menu(self):
        # ---- View menu: text size ----------------------------------------------
        self.view_menu = tk.Menu(self.menubar, tearoff=False)
        self.app.view_menu = self.view_menu
        self.menubar.add_cascade(label="View", menu=self.view_menu)

        self.commands.menu(self.view_menu, "larger", keys=("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"),
                      label="Larger text", accelerator="Ctrl++",
                              command=lambda: self.layout.step_text_size(1))
        self.commands.menu(self.view_menu, "smaller", keys=("<Control-minus>", "<Control-KP_Subtract>"),
                      label="Smaller text", accelerator="Ctrl+-",
                              command=lambda: self.layout.step_text_size(-1))
        self.commands.menu(self.view_menu, "normal", keys=("<Control-Key-0>",),
                      label="Normal text size", accelerator="Ctrl+0",
                              command=lambda: self.layout.set_text_size(9))
        self.view_menu.add_separator()
        for size in theme.SIZES:
            self.commands.menu(self.view_menu, "text:%d" % size, kind="radiobutton",
                          label="Text size %d" % size, variable=self.layout.size_var,
                                      value=size, command=lambda s=size: self.layout.set_text_size(s))

        self.app.characters_tab.column_menu(self.view_menu)
        tabs = tk.Menu(self.view_menu, tearoff=False, postcommand=lambda: self.app.tab_choice.fill(tabs))
        self.view_menu.add_cascade(label="Tabs", menu=tabs)

    def _build_help_menu(self):
        from forever_app.help import helpui
        self.help_menu, self.open_setup_check = helpui.build(self.app, self.notebook, self.help.toggle, self.ask.start)

        from forever_app.online import artworkui
        artworkui.build(self.app, self.notebook)

        # ---- Refresh: re-read every file without restarting -------------------
        self.busy = {"loading": False}

        self.watch = {"loaded": self.sv_stamp(), "seen": None, "new": False}
        self.autorefresh_var = tk.BooleanVar(value=bool(self.app.settings.get("auto_refresh", True)))
        self.app.autorefresh_var = self.autorefresh_var
        self.app.toggle_autorefresh = self.toggle_autorefresh
        self.app.reload, self.app.apply = self.reload, self.apply

        self.refresh_button.configure(command=self.reload)
        self.commands.menu(self.data_menu, "reload", index=0, keys=("<F5>",), aliases=("reload",),
                      label="Refresh from the saved files", accelerator="F5",
                                 command=self.reload)

    def _build_settings(self):
        self.commands.menu(self.data_menu, "autorefresh", kind="checkbutton", index=1,
                      label="Refresh when the game saves new data",
                                     variable=self.autorefresh_var, command=self.toggle_autorefresh)
        self.data_menu.insert_separator(2)

        from forever_app.window import settingsui
        settingsui.build(self.app, self.notebook)

        # ---- remember where the window was ------------------------------------
        saved_tab = (self.app.settings.get("window") or {}).get("tab")
        for tab_id in self.notebook.tabs():
            if self.notebook.tab(tab_id, "text") == (self.app.bags_tab.bag_label if saved_tab == "Bags" else saved_tab):
                self.notebook.select(tab_id)
        self.app.tab_choice.tidy()

        self.app.on_close = self.on_close

    def _build_start(self):
        self.app.root.protocol("WM_DELETE_WINDOW", self.on_close)

        from forever_app.window.searchui import SearchBar
        self.search = SearchBar(self.app, self.notebook)
        self.search.build()

        self.app.callbacks.after(1, self.app.fills.after, self.app.reference.look_ahead)     # once the first page is on the screen
        self.refresh()
        self.app.characters_tab.refresh_notice()
        self.app.whats_new.first_time()
        self.describe_load("Read the saved files.")
        self.app.callbacks.after(500, self.app.downloads.fetch_missing_names)
        self.app.callbacks.after(4000, self.watch_files, name="watch")
        tabpark.install(self.app.root)       # hidden tabs out of the way: quick window drags
        if folders.EXAMPLE:
            example.notice(self)
        if not self.app.settings.get("setup_shown"):
            self.app.callbacks.after(1200, self.app.welcome)

    def say(self, text, detail=None):
        """One short line at the bottom; anything longer shows on hover."""
        self.status.configure(text=text)
        self.status_detail["lines"] = detail

    flights_read = None

    def flight_times(self):
        from forever_app.maps import flightsui
        return flightsui.open_window(self.app)

    def quest_times(self):
        from forever_app.quests import questshareui, referencedata
        if self.app.reference.zones is None:
            return self.say(referencedata.NO_QUESTS)
        return questshareui.QuestTimes(self.app, self.again)

    def share_all(self):
        from forever_app.window import shareui
        return shareui.open_window(self.app, self.again)

    def again(self):
        """Work everything out once more from the data that is here, because something else it counts with has changed."""
        self.app.snapshot.publish(self.app.snapshot.data)
        self.refresh(published=True)
        panelpages.refresh(self.app.panel)

    def refresh(self, *, published=False):

        self.who.show_picked()
        if not published:
            self.app.snapshot.view_changed()
        self.app.fills.again()
        self.app.navigation.mark_empty_tabs()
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
        self.app.characters_tab.progress.keep()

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
        if folders.EXAMPLE:
            return example.leave(self)
        start = os.path.normpath(os.path.join(self.app.sv_dir, *[os.pardir] * 5))
        self.switch_to(accountchoice.choose_sv(self.app.root, start))

    def bring_settings(self):
        """Settings, notes, caches and pictures from another copy (an older
        unzipped download, say), then open again with them."""
        from forever_app.start import carryover
        from tkinter import filedialog, messagebox
        if folders.EXAMPLE:
            return example.leave(self)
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
            carryover.carry_over(source, ownfiles.HERE)
        except (OSError, ValueError, RecursionError) as err:
            self.say("Couldn’t bring settings. Check the source and retry.", [str(err)])
            return
        self.app.settings.clear()
        self.app.settings.update(ownfiles.load_settings())
        if not accountchoice.sv_usable(self.app.settings.get("sv_path")):    # the game is elsewhere on this computer
            self.app.settings["sv_path"] = self.app.sv_dir
            ownfiles.save_settings(self.app.settings)
        # The old copy passed the exit guard before import. Do not flush
        # its settings or notes a second time over the imported files.
        choice = accounts.restored(self.app.settings, self.app.settings.get("sv_path") or self.app.sv_dir)
        self.finish_exit(choice)

    def local_names(self):
        """Accounts, characters and realms on this computer, to keep out of anything shared."""
        places = list(self.available)
        if self.app.sv_dir and not any(p == self.app.sv_dir for _, p in places):
            places.append((os.path.basename(os.path.dirname(self.app.sv_dir)), self.app.sv_dir))
        return questnotes.aliases(places, self.app.by_name)

    def notes_sheet(self, sharing=True):
        from forever_app.quests.questnotesui import Share, Review, embed
        title = "Share my notes" if sharing else "Import notes"
        text = self.app.panel.detail_window(("quest-notes", sharing), title, lambda: self.notes_sheet(sharing),
                                               after=panelpages.keep)
        if text is None:
            return
        self.app.panel.rich_text(text, [(title + "\n", "head")])
        if sharing:
            try:
                names = self.local_names()
            except (OSError, ValueError, TypeError, AttributeError):
                self.app.panel.rich_text(text, [(title + "\n", "head"),
                                 ("Cannot check local names. Check access to SavedVariables.", "dim")])
                return
            options = []
            plan = self.app.reference.plan
            zx = self.app.reference.zones
            personal = self.app.panel.quest_book.personal["notes"]
            for qid in sorted(set(map(int, personal)) | self.app.quest_spots.keys()):
                info = quest_record(qid, plan, zx)
                label = f"#{qid} · {info['name']}"
                if str(qid) in personal:
                    options.append(("Personal · " + label, qid, None))
                for spot in self.app.panel.quest_book.suggestions(qid, self.app.quest_spots.get(qid), zx, info["targets"]):
                    options.append((spot["kind"].title() + " · " + label, qid, spot))
            sheet = Share(text, self.app.panel.quest_book, names, options)
        else:
            sheet = Review(text, self.app.panel.quest_book)
        self.app.panel.keep_widget(sheet)
        embed(text, sheet)

    def describe_load(self, prefix, news=()):
        newest = newest_logout(self.app.characters)
        self.loaded_label.configure(text="Data read %s" % dt.datetime.now().strftime("%H:%M:%S"))
        text = prefix
        if self.app.loaded.get("companion_warning"):
            text = self.app.loaded["companion_warning"] + " " + text
        if newest:
            text += " Newest logout %s." % dt.datetime.fromtimestamp(newest).strftime(
                "%a %d %b %H:%M")
        warnings = self.app.loaded.get("market_warnings", ())
        if warnings:
            text += " Auctionator data incomplete. Some prices may be missing."
        damaged = self.app.loaded.get("load_warnings", ())
        refreshview.damaged_files(self.app.update_bar, damaged)
        refreshview.own_files(self.app.update_bar, safefile.unreadable)
        refreshview.quest_data(self.app)
        self.say(text, [*news, *damaged, *warnings, "Everything here comes from the game's saved files,",
                   "so the game doesn't need to be running.",
                   *("Reading %s" % path for _, path in self.app.folders)])

    def apply(self, fresh, reading=None):
        """Show what was loaded. `reading`: what other addons know, where that was read again too."""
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
            if reading:
                self.app.reference.use(reading)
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
        self.app.professions_tab.migrate_saved()
        self.app.professions_tab.refresh_columns(old_profs)
        self.who.build_picker()
        self.refresh(published=True)
        panelpages.refresh(self.app.panel)
        news = self.app.characters_tab.progress.news()
        more = " and %d more" % (len(news) - 3) if len(news) > 3 else ""
        self.describe_load("Refreshed. " + ("  ·  ".join(news[:3]) + more + "." if news else "No change in levels, gold or skills."), news)
        self.app.downloads.fetch_missing_names()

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
                    self.read_again()
                elif not self.watch["new"]:
                    self.mark_new_data(True)
                    self.say("The game saved new data: press Refresh to see it.")
            self.watch["seen"] = stamp
        self.app.callbacks.after(4000, self.watch_files, name="watch")

    def toggle_autorefresh(self):
        self.app.settings["auto_refresh"] = bool(self.autorefresh_var.get())
        self.saving.persist_settings()

    def reload(self, _event=None):
        """F5, the button and the menu: read everything again, whether or not it has changed."""
        self.read_again(everything=True)

    def read_again(self, *, everything=False):
        """Parse on a worker thread (Syndicator's file can be large), then
        swap the data in on Tk's thread. A file caught half-written by the
        game raises here, and the window simply keeps the previous data.
        What other addons know is only read again when they have changed, or for `everything`."""
        if self.busy["loading"]:
            return
        self.busy["loading"] = True
        self.refresh_button.state(["disabled"])
        self.say("Reading the saved files...")

        stamp = self.sv_stamp()
        folders, removed = list(self.app.folders), dict(self.app.settings.get("removed") or {})

        def work():
            fresh = accounts.without(accounts.load(folders, load_all, publish_roster=False), removed)
            return fresh, self.app.reference.read_again(fresh, everything)

        def done(found, error=None):
            self.busy["loading"] = False
            self.refresh_button.state(["!disabled"])
            self.watch["loaded"] = stamp          # a broken file isn't retried until it changes
            self.app.characters_tab.refresh_notice()
            if error is not None:
                self.load_failed(error)
            else:
                self.mark_new_data(False)
                self.apply(*found)

        background.start(self.app.callbacks, work, done, lambda error: done(None, error))      # a missing file, too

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
            width, height, x, y = self.app.panel.wm_geometry()
            if self.app.panel.nav["open"] and self.app.panel.nav.get("grown"):
                width, x = width - self.app.panel.nav["grown"], self.app.panel.nav["moved_from"]
            saved["geometry"] = "%dx%d+%d+%d" % tuple(map(theme.ordinary, (width, height, x, y)))
        try:
            saved["tab"] = self.notebook.tab(self.notebook.select(), "text")
        except tk.TclError:
            pass
        saved["panel_width"] = theme.ordinary(self.app.panel.width)
        self.layout.save_into(saved)
        self.app.settings["window"] = saved
        if self.who.focus["key"]:
            self.app.settings["current_character"] = self.who.focus["key"]

    def save_before_exit(self, next_sv=None):
        """Never commit a new account until every edit is durable."""
        notes_saved = self.app.dungeons_tab.book.flush_notes()
        other_saved = self.saving.retry_writes(closing=True)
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
            saved = ownfiles.save_settings(proposed)
        except OSError:
            errlog.note()
            saved = False
        # Retry saves the still-open window's latest edits. It cannot silently
        # resume a cancelled switch, restart, settings import or installation.
        return self.saving.track_save("settings", self.app.settings, self.saving.write_settings, saved)

    def on_close(self, next_sv=None, *, discard=False, before_destroy=None):
        """One exit gate for close, switch, restart and the verified installer."""
        if not discard and not self.save_before_exit(next_sv):
            self.saving.discard_button.pack(side="right")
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
