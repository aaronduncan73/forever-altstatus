"""Dungeons controls and actions for one Forever Alt Status window."""
import dungeonshare
import instanceref
import journal
import maplayers
import strategies
import theme
import widgets
from forever_altstatus.maps.request import ArtworkCache
from forever_ui.jobs import Slot
from forever_ui.visits import Visits
import tkinter as tk
from functools import partial
from strategyui import BossCard, RunNotes, StrategyBar, StrategyPage
from tkinter import filedialog, messagebox, ttk
import altgui
from dungeonloot import DungeonLoot
from dungeonquests import DungeonQuests
from dungeonroutes import DungeonRoutes
from dungeonindex import DungeonIndex


class DungeonTab(DungeonLoot, DungeonQuests, DungeonRoutes, DungeonIndex):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        for table, show in self.dj_clicks:
            local = table in (self.dj_boss_tab, self.dj_quest_tab)
            nav.on_click(table, show, new_trail=not local)
            if local:
                for key in ("Up", "Down", "Prior", "Next"):
                    table.tree.bind("<KeyRelease-%s>" % key,
                                    lambda ev, t=table, cb=show: cb(t.tree.focus())
                                    if not self.app.nav["open"] and t.tree.focus() else None, add="+")
            table.tree.bind("<Return>", lambda ev, t=table, cb=show: cb(t.tree.focus())
                            if t.tree.focus() else None, add="+")

    def build(self):
        self._build_index()
        self._build_pages()
        self._build_boss_cards()
        self._build_loot_and_quests()
        self._build_floor_picker()
        self._build_map_tools()
        self._build_map_help()
        self._build_state()
        self._build_events()
        self._build_register()
        self._build_publish()

    def _build_index(self):
        # ---- Dungeons: a journal of every dungeon --------------------------------
        # Pick a dungeon on the left; the pages on the right show it: Overview
        # (levels, entrance, who can go), Strategy, Loot, Quests and Map.
        # The bosses, loot,
        # quests and maps come from the Dungeon Journal addon when it is
        # installed, read from it each time; without it, from AtlasLoot and Questie.
        self.EVERYONE = "Everyone shown"
        self.dungeon_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.dungeon_frame, text="Dungeons")
        self.raid_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.raid_frame, text="Raids")
        self.instance_body = ttk.Frame(self.notebook)
        self.instance_body.pack(in_=self.dungeon_frame, fill="both", expand=True)
        self.instance_body.lift()
        dungeon_bar = ttk.Frame(self.instance_body)
        dungeon_bar.pack(side="top", fill="x", pady=(4, 2))
        self.dungeon_only = tk.BooleanVar(value=True)

        self.export_button = ttk.Button(dungeon_bar, text="Export notes + route…", command=lambda: self.export_strategy())
        self.export_button.pack(side="right")
        ttk.Button(dungeon_bar, text="Import notes + route…", command=lambda: self.import_strategy()).pack(side="right", padx=6)
        entrance = widgets.map_button(dungeon_bar, "Entrance map", self.open_entrance)
        entrance.pack(side="left")
        self.app.bind_tip(entrance, ["Where the entrance is, with directions for the selected character."])
        self.dungeon_note = ttk.Label(dungeon_bar, anchor="w", padding=(6, 0))
        self.dungeon_note.pack(side="left", fill="x", expand=True)
        self.dungeon_split = ttk.PanedWindow(self.instance_body, orient="horizontal")
        self.dungeon_split.pack(side="top", fill="both", expand=True)
        dj_index = ttk.Frame(self.dungeon_split)
        self.dungeon_split.add(dj_index, weight=1)
        ttk.Label(dj_index, text="Character", font=theme.font(1, True)).pack(anchor="w")
        dj_roster_box = ttk.Frame(dj_index)
        dj_roster_box.pack(fill="x")
        self.dj_roster = tk.Listbox(dj_roster_box, height=5, exportselection=False,
                               bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                               font=theme.font(0), activestyle="dotbox")
        dj_roster_scroll = ttk.Scrollbar(dj_roster_box, command=self.dj_roster.yview)
        self.dj_roster.configure(yscrollcommand=dj_roster_scroll.set)
        dj_roster_scroll.pack(side="right", fill="y")
        self.dj_roster.pack(fill="x", expand=True)
        self.dj_who = tk.StringVar()
        self.dj_names = []
        self.index_label = ttk.Label(dj_index, text="Find a dungeon")
        self.index_label.pack(anchor="w", pady=(5, 0))
        self.dj_search = tk.StringVar()
        ttk.Entry(dj_index, textvariable=self.dj_search).pack(fill="x")
        self.level_filter = ttk.Checkbutton(dj_index, text="In range or can enter",
                        variable=self.dungeon_only, command=self.filter_dungeons)
        self.level_filter.pack(anchor="w")
        self.dungeon_tab = self.app.Table("Dungeons", ("Dungeon", "Levels", "Fit"), (170, 55, 82),
                            set(), parent=dj_index, stretch=("Dungeon",))
        self.dungeon_tab.full_names(self.app.tooltip)
        self.dungeon_tab.minimums(Fit="99 can enter")
        self.dungeon_tab.frame.pack(fill="both", expand=True)

    def _build_upgrades(self):
        self.dj_up = self.app.Table("Upgrades", ("Item", "Source", "Character", "Gain", "When"),
                      (170, 145, 95, 55, 100), {"Gain"}, parent=self.dj_pages,
                      stretch=("Item", "Source"))
        self.dj_up.full_names(self.app.tooltip)
        self.dj_pages.add(self.dj_up.frame, text="Upgrades")
        self.dj_up.minimums(Gain="+123.4")
        self.dj_up.footer.pack_forget()
        self.dj_up_rows = {}

    def _build_pages(self):
        dj_right = ttk.Frame(self.dungeon_split)
        self.dungeon_split.add(dj_right, weight=3)
        self.app.remember_split("dungeons", self.dungeon_split,
                       lambda size: self.dungeon_split.sashpos(0, max(300, min(430, size // 3))))
        dj_head = tk.Frame(dj_right, bg=theme.BG)
        dj_head.pack(side="top", fill="x", padx=(8, 0))
        self.dj_title = tk.Label(dj_head, bg=theme.BG, fg=theme.GOLD, anchor="w",
                            font=theme.font(4, True), text="Pick a dungeon")
        self.dj_title.pack(side="top", fill="x")
        self.dj_sub = tk.Label(dj_head, bg=theme.BG, fg=theme.DIM, anchor="w", justify="left",
                          font=theme.font(0))
        self.dj_sub.pack(side="top", fill="x")
        self.dj_band = tk.Canvas(dj_head, height=self.app.px(38), bg=theme.BG, highlightthickness=0)
        self.dj_band.pack(fill="x", padx=(0, 8))
        self.dj_pages = ttk.Notebook(dj_right)
        self.dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))

        # Overview
        self.dj_over_box, self.dj_over = self.dj_text(self.dj_pages)
        self.dj_pages.add(self.dj_over_box, text="Overview")

        self._build_upgrades()

        # Strategy owns a read-only view of the same floor and route as Map.
        self.strategy_page = StrategyPage(self.dj_pages)
        self.dj_pages.add(self.strategy_page, text="Strategy")
        self.strategy_split = ttk.PanedWindow(self.strategy_page.content, orient="vertical")
        upper = ttk.Frame(self.strategy_split)
        self.strategy_split.add(upper, weight=1)
        self.floor_bar = ttk.Frame(upper)
        self.floor_bar.pack(fill="x", pady=(0, 3))
        self.strategy_floor = ttk.Combobox(self.floor_bar, width=21, state="readonly")
        self.strategy_floor.pack(side="left")
        ttk.Button(self.floor_bar, text="Edit on the Map page",
                   command=lambda: self.dj_pages.select(self.dj_map_page)).pack(side="right")
        self.strategy_source = ttk.Label(self.floor_bar, foreground=theme.DIM)
        self.strategy_source.pack(side="left", fill="x", expand=True, padx=8)
        strategy_columns = ttk.PanedWindow(upper, orient="horizontal")
        strategy_columns.pack(fill="both", expand=True)
        strategy_chart = ttk.Frame(strategy_columns)
        self.strategy_map = tk.Canvas(strategy_chart, bg=theme.PANEL, highlightthickness=0,
                                 width=240, height=140)
        strategy_columns.add(strategy_chart, weight=3)
        self.strategy_map.pack(fill="both", expand=True)
        self.app.floor_bar_controls(strategy_chart, self.strategy_map)
        self.app.map_controls(strategy_chart, "instance", lambda: self.draw_map())
        list_box = ttk.Frame(strategy_columns)
        strategy_columns.add(list_box, weight=2)
        self.boss_list = ttk.Treeview(list_box, columns=("number", "boss", "summary"), show="headings",
                                 selectmode="browse", height=5)
        self.boss_list.heading("number", text="#")
        self.boss_list.heading("boss", text="Boss", anchor="w")
        self.boss_list.column("number", width=36, minwidth=28, stretch=False, anchor="center")
        self.boss_list.column("boss", width=165, minwidth=90)
        self.boss_list.heading("summary", text="One line", anchor="w")
        self.boss_list.column("summary", width=154, minwidth=65)
        list_scroll = ttk.Scrollbar(list_box, orient="vertical", command=self.boss_list.yview)
        self.boss_list.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="right", fill="y")
        self.boss_list.pack(fill="both", expand=True)

    def _build_boss_cards(self):
        self.boss_list.tag_configure("noted", foreground=theme.GOLD)
        card_box = ttk.Frame(self.strategy_split)
        self.strategy_split.add(card_box, weight=1)

        self.boss_card = BossCard(card_box, self.card_changed, self.remember_role, self.app.rich_text,
                             lambda: sorted(self.app.visible(), key=str.casefold), self.briefing_order)
        self.boss_card.pack(fill="both", expand=True)

        self.run_notes = RunNotes(self.strategy_page.content, self.strategy_split, self.briefing_order, self.read_boss,
                             self.boss_card.save, lambda: self.save_notes_soon())
        self.run_notes.pack(fill="both", padx=6, pady=(0, 3))
        self.strategy_page.track(self.run_notes)

        # Loot keeps the journal order, portrait, scoring and item links.
        self.dj_boss_page = ttk.Frame(self.dj_pages)
        self.dj_pages.add(self.dj_boss_page, text="Loot")
        dj_boss_split = ttk.PanedWindow(self.dj_boss_page, orient="horizontal")
        dj_boss_split.pack(fill="both", expand=True)
        self.dj_boss_tab = self.app.Table("Bosses", ("#", "Boss", "Level"), (30, 190, 50), {"#", "Level"},
                            parent=dj_boss_split, stretch=("Boss",))
        self.dj_boss_tab.full_names(self.app.tooltip)
        self.dj_boss_tab.footer.pack_forget()
        dj_boss_split.add(self.dj_boss_tab.frame, weight=1)
        self.dj_loot_box = ttk.Frame(dj_boss_split)
        dj_boss_split.add(self.dj_loot_box, weight=3)
        self.app.remember_split("dungeon bosses", dj_boss_split,
                       lambda size: dj_boss_split.sashpos(0, max(220, min(300, size // 3))))
        self.dj_portrait = tk.Label(self.dj_loot_box, bg=theme.PANEL, fg=theme.TEXT,
                               anchor="w", justify="left", compound="left", padx=6, pady=3,
                               font=theme.font(1, True))
        self.dj_portrait.pack(fill="x")

    def _build_loot_and_quests(self):
        dj_loot_bar = ttk.Frame(self.dj_loot_box)
        dj_loot_bar.pack(side="top", fill="x", pady=(2, 2))
        self.dj_useful_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(dj_loot_bar, text="Upgrades only",
                        variable=self.dj_useful_only, command=lambda: self.show_boss()).pack(side="left")
        self.dj_loot_note = ttk.Label(dj_loot_bar, anchor="w", padding=(10, 0))
        self.dj_loot_note.pack(side="left", fill="x", expand=True)
        self.dj_loot_tab = self.app.Table("Loot", ("Item", "Slot", "Upgrade for"), (200, 130, 220),
                            set(), parent=self.dj_loot_box, stretch=("Item", "Upgrade for"))
        self.dj_loot_tab.footer.pack_forget()
        self.dj_loot_tab.frame.pack(fill="both", expand=True)

        # Quests
        self.prep_box, self.prep_text = self.dj_text(self.dj_pages)
        self.dj_pages.add(self.prep_box, text="Preparation")
        self.prep_box.bind("<Map>", lambda _: self.show_preparation(self.picked_entry()))
        self.dj_quest_page = ttk.Frame(self.dj_pages)
        self.dj_pages.add(self.dj_quest_page, text="Quests")
        dj_quest_split = ttk.PanedWindow(self.dj_quest_page, orient="vertical")
        dj_quest_split.pack(fill="both", expand=True)
        self.dj_quest_tab = self.app.Table("Dungeon quests", ("Quest", "Level", "Side", "Status"),
                             (230, 55, 70, 220), {"Level"}, parent=dj_quest_split,
                             stretch=("Quest", "Status"))
        self.dj_quest_tab.full_names(self.app.tooltip)
        self.dj_quest_tab.footer.pack_forget()
        dj_quest_split.add(self.dj_quest_tab.frame, weight=2)
        dj_quest_box, self.dj_quest_text = self.dj_text(dj_quest_split)
        dj_quest_split.add(dj_quest_box, weight=3)
        self.app.remember_split("dungeon quests", dj_quest_split)

    def _build_floor_picker(self):
        # Map
        self.dj_map_page = ttk.Frame(self.dj_pages)
        self.dj_pages.add(self.dj_map_page, text="Map")
        self.dj_map_bar = ttk.Frame(self.dj_map_page)
        self.dj_map_bar.pack(side="top", fill="x", pady=(2, 2))
        self.dj_floor = tk.StringVar()
        self.dj_floor_pick = ttk.Combobox(self.dj_map_bar, textvariable=self.dj_floor, state="readonly",
                                     width=18)
        self.dj_floor_pick.pack(side="left")
        self.default_source = tk.StringVar(value="Journal or estimated")
        self.default_source_pick = ttk.Combobox(self.dj_map_bar, state="readonly", width=19, textvariable=self.default_source,
                                   values=("Journal or estimated", "Estimated"))
        self.default_source_pick.pack(side="left", padx=4)
        self.default_source_pick.bind("<<ComboboxSelected>>", lambda _: self.draw_map())
        self.route_step = ttk.Combobox(self.dj_map_page, state="readonly")
        self.route_step.pack(fill="x")
        self.variant_bar = ttk.Frame(self.dj_map_page)
        self.variant_bar.pack(fill="x")
        ttk.Label(self.variant_bar, text="Route").pack(side="left")
        self.variant_pick = ttk.Combobox(self.variant_bar, state="readonly", width=26)
        self.variant_pick.pack(side="left")
        self.app.bind_tip(self.variant_pick, ["Estimated routes use a reviewed order where available.",
                                "Otherwise they follow list order and may double back."])

    def _build_map_tools(self):
        self.new_route = ttk.Button(self.variant_bar, text="New route", width=0, command=lambda: self.choose_variant(True))
        self.new_route.pack(side="left", padx=6)
        self.variant_pick.bind("<<ComboboxSelected>>", lambda _: self.choose_variant())
        ttk.Button(self.variant_bar, text="Import route…", width=0, command=lambda: self.exchange_route(False)).pack(side="left")
        self.route_export = ttk.Button(self.variant_bar, text="Export route…", width=0, command=lambda: self.exchange_route(True))
        self.route_export.pack(side="left", padx=6)
        self.map_source_pick = ttk.Combobox(self.variant_bar, state="readonly", width=18)
        self.map_source_pick.pack(side="right")
        ttk.Label(self.variant_bar, text="Map").pack(side="right", padx=(12, 4))

        self.map_source_pick.bind("<<ComboboxSelected>>", self.choose_map_source)
        map_info = ttk.Frame(self.dj_map_page)
        map_info.pack(fill="x")
        self.map_status = ttk.Label(map_info, foreground=theme.DIM, font=theme.font(-1))
        self.map_status.pack(side="left")
        self.route_text = ttk.Label(self.dj_map_page, wraplength=650)
        self.route_text.pack(fill="x")
        self.dj_edit = tk.BooleanVar(value=False)
        self.copy_walk = ttk.Button(map_info, text="Copy to my routes", command=self.copy_recommended)
        self.route_smooth = tk.BooleanVar(value=False)
        self.smooth_button = ttk.Checkbutton(map_info, text="Smooth", variable=self.route_smooth,
                                              command=self.toggle_smooth)

        self.edit_button = ttk.Checkbutton(self.dj_map_bar, text="Draw my own route", variable=self.dj_edit, command=self.toggle_drawing)
        self.edit_button.pack(side="left", padx=(12, 0))
        self.dj_reset = ttk.Button(self.dj_map_bar, text="Clear this floor", width=0,
                              command=lambda: self.reset_route())
        self.dj_reset.pack(side="left", padx=(8, 0))
        self.picture_button = ttk.Button(self.dj_map_bar, text="Use a picture…", width=0, command=lambda: self.choose_picture())
        self.unpicture_button = ttk.Button(self.dj_map_bar, text="Remove picture", width=0,
                                      command=lambda: self.choose_picture(remove=True))
        self.dj_map_note = ttk.Label(map_info, anchor="w", padding=(10, 0))
        self.dj_map_note.pack(side="left", fill="x", expand=True)

    def _build_map_help(self):
        self.dj_map = tk.Canvas(self.dj_map_page, bg=theme.PANEL, highlightthickness=0)
        self.dj_map.pack(side="top", fill="both", expand=True)
        self.app.floor_bar_controls(self.dj_map_page, self.dj_map)
        self.app.map_controls(self.dj_map_page, "instance", lambda: self.draw_map())
        self.dj_legend = tk.Label(self.dj_map_page, bg=theme.BG, fg=theme.TEXT, anchor="w",
                             justify="left", font=theme.font(0))
        self.dj_legend.pack(side="top", fill="x", padx=4, pady=(2, 2))
        self.dj_legend.bind("<Configure>", lambda ev: self.dj_legend.configure(wraplength=max(100, ev.width - 8)))

        self.strategy_floor.configure(textvariable=self.dj_floor)
        self.strategy_floor.bind("<<ComboboxSelected>>", lambda _: self.draw_map())

        self.app.add_help(self.dungeon_frame, "Dungeons",
                 "Every dungeon, lowest first, with its recommended levels and how it fits: "
                 "green when the character is within them, yellow (\"can enter\") when they can "
                 "go in but are below them, grey when above them, red when too low to enter. "
                 "Pick one to see it on "
                 "the pages on the right. With the Dungeon Journal addon installed, its "
                 "bosses, loot, quests and maps are used (read from your AddOns folder each "
                 "time, nothing is copied); without it, AtlasLoot's drops and the quest data's "
                 "quests. Select a character from the roster. Overview previews three upgrades "
                 "and Upgrades lists all scored drops and rewards.")
        self.app.add_help(self.dungeon_frame, "Upgrades",
                 "Every drop and quest reward in the dungeon that would be an upgrade, for the "
                 "selected character or everyone shown, scored as Find upgrades does. Sort by "
                 "any column; click a row for the item's details.")
        self.app.add_help(self.dungeon_frame, "Loot",
                 "Each boss in the order the journal lists them, with its loot. Upgrade for "
                 "names the characters a drop would be an upgrade for, scored as Find "
                 "upgrades does (each one's role and stat weights), with the gain in points; "
                 "\"later: Ada at 19\" is one they can only wear from that level (beyond "
                 "the levels-ahead setting on the Equipment tab). "
                 "The first time a dungeon is opened its drops are checked (item stats come "
                 "from the Wowhead cache, fetched if automatic downloads are on). Click a drop "
                 "for its details. Switch to Strategy to plan for the same boss.")
        self.app.add_help(self.dungeon_frame, "Quests",
                 "The dungeon's quests, with where each is picked up and handed in. Status is "
                 "for the selected character or group. Choose a quest to see the journal lead-in, "
                 "Quest requirements, rewards and progress.")
        self.app.add_help(self.dungeon_frame, "Map",
                 "The Dungeon Journal's map of each floor: the entrance in green, bosses "
                 "numbered in red (rare spawns in grey), the ways between floors in yellow. "
                 "Default follows the journal's steps where available and estimates a path elsewhere. "
                 "Choose New route to draw named stops. Right-click undoes a stop while editing. "
                 "Select Default at any time to return to the suggested path. Import route and "
                 "Export route exchange a single named route across all its floors.")
        for tab in (self.dungeon_frame, self.raid_frame):
            self.app.add_help(tab, "Strategy",
                     "Run notes shows The way through and Trash. Jump to Trash appears on long plans. "
                     "Choose a boss link for Learn, or Map & bosses for the route and cards. "
                     "Add run notes starts an empty plan. Edit notes changes an existing one. "
                     "Gold names have notes. Change the route on Map. Choose a role to see its tasks. "
                     "Edit card shows all fields. A card source takes priority over the set source. "
                     "Lead shows the four roles and assignments. Slots travel with the set. "
                     "Names stay local for five nights but are included when you copy a Brief. "
                     "Strategy switches the general, trash and boss notes together. Use New set "
                     "for an empty set, or copy a read-only Default. Editable notes save as you "
                     "type. Export shares the active set and any selected personal main-map route. "
                     "Import offers to add a new set or replace one. Routes remain separate.")

        self.app.add_help(self.raid_frame, "Raids",
                 "Forever's raids from the Dungeon Journal (Barrow Deeps, Hyjal Summit, "
                 "Onyxia's Lair), shown with the same pages as the Dungeons tab. Readiness "
                 "lists each character's level and, for Onyxia, whether the Drakefire Amulet "
                 "was seen worn, in the bags or in the bank. A short guide with its source is "
                 "shown where one has been reviewed. Raid loot appears only where AtlasLoot "
                 "has Forever raid loot.")
        self.app.add_help(self.raid_frame, "Loot",
                 "Choose a boss for its drops and upgrade scores. Strategy keeps the same selection.")

    def _build_state(self):
        self.dungeon_rows = {}                    # table row -> dungeon entry
        self.dungeon_state = {"dirty": True, "picked": None, "boss": None, "quest": None,
                         "journal": None, "journal_tried": False, "notes": None}
        self.loot_gains = {}                      # itemID -> {who: gain}, from the journal pages
        self.dj_fits = {}                         # dungeon name -> {who: {itemID: gain}}
        self.dj_later = {}                        # ... -> {who: {itemID: (gain, level)}}: wearable later
        self.dj_scored = {}                       # ... -> {who: {itemID: {slotID: scored row}}}
        self.dj_boss_rows, self.dj_loot_rows, self.dj_quest_rows = {}, {}, {}
        self.dj_clicks = []                       # (table, show) wired up with on_click below

        self.dungeon_tab.tree.tag_configure("fit-in", foreground=theme.GOOD)

    def _build_events(self):
        self.dungeon_tab.tree.tag_configure("fit-enter", foreground=theme.GOLD)
        self.dungeon_tab.tree.tag_configure("fit-above", foreground=theme.DIM)
        self.dungeon_tab.tree.tag_configure("fit-low", foreground=theme.BAD)

        self.notebook.bind("<<NotebookTabChanged>>", self.dungeon_tab_shown, add="+")


        self.dj_roster.bind("<<ListboxSelect>>", self.on_dj_who)
        self.dj_search.trace_add("write", self.filter_dungeons)

        self.CAN_ENTER = "#6a5a24"          # the band from the entry level up to the recommended

        self.dj_band.bind("<Configure>", self.draw_level_band)

        # Mouse, keyboard and programmatic selection share one path. Unlike a
        # detail link, picking an instance must not clear the drawer history.
        self.dungeon_tab.tree.bind("<<TreeviewSelect>>", self.dungeon_picked)

        self.boss_list.bind("<<TreeviewSelect>>", self.strategy_picked)

        self.dj_boss_tab.tree.tag_configure("gain", foreground=theme.GOOD)
        self.dj_boss_tab.tree.tag_configure("dim", foreground=theme.DIM)

        self.dj_loot_tab.tree.tag_configure("gain", foreground=theme.GOOD)

        self.dj_clicks.append((self.dj_boss_tab, self.boss_picked))

        self.dj_clicks.append((self.dj_loot_tab, self.loot_picked))

        self.dj_up.footer.pack(fill="x")
        self.dj_clicks.append((self.dj_up, lambda row: row in self.dj_up_rows and self.open_dj_upgrade(*self.dj_up_rows[row])))

        self.dj_quest_tab.tree.tag_configure("gain", foreground=theme.GOOD)
        self.dj_quest_tab.tree.tag_configure("dim", foreground=theme.DIM)

        self.dj_clicks.append((self.dj_quest_tab, self.dj_quest_picked))

        # ---- Map --------------------------------------------------------------------
        self.map_state = {"box": None, "markers": []}

        self.route_step.bind("<<ComboboxSelected>>", self.select_route_step)
        self.floor_visits = Visits()
        self.trace = Slot()
        self.floor_photos = ArtworkCache(4)
        self.loot_search = Slot()
        self.app.callbacks.on_close(self.loot_search.clear)
        for release in (self.floor_visits.end, self.trace.clear, self.floor_photos.clear):
            self.app.callbacks.on_close(release)

        self.strategy_map.bind("<Map>", lambda _: self.app.callbacks.after_idle(self.draw_map))
        self.strategy_map.bind("<Configure>", lambda _: self.app.callbacks.after_idle(self.draw_map))
        self.dj_map.bind("<Map>", lambda _: self.app.callbacks.after_idle(self.draw_map))
        self.dj_map.bind("<Button-1>", self.map_click, add="+")
        self.dj_map.bind("<Button-3>", self.map_undo)
        self.dj_map.bind("<Configure>", lambda e: (self.map_state.get("after") and
                                              self.app.callbacks.after_cancel(self.map_state["after"]),
                                              self.map_state.__setitem__(
                                                  "after", self.app.callbacks.after(150, self.draw_map))))
        self.dj_floor_pick.bind("<<ComboboxSelected>>", self.draw_map)

        self.strategy_bar = StrategyBar(self.strategy_page.content, self.apply_strategy)

        self.app.snapshot.on_reset(self.reset_dungeons, view=True)

    def _build_register(self):
        for cache in (self.dj_fits, self.dj_later, self.dj_scored, self.loot_gains):
            self.app.snapshot.register_cache(cache, view=True)

        for raid in instanceref.RAIDS.values():
            self.app.commands.add("raid:" + raid[0], raid[0], lambda name=raid[0]: self.app.links.open_dungeon(name, True),
                         aliases=("raid", "raids"))

        self.app.tab(self.notebook, self.dungeon_frame, "dungeons", self.refill_dungeons)
        self.app.tab(self.notebook, self.raid_frame, "raids", None, aliases=("lockout", "lockouts"))
        self.app.commands.add("preparation", "Preparation", self.open_instance_page, aliases=("prepare",))
        self.app.commands.add("large-map", "Large map", partial(self.open_instance_page, large=True),
                              aliases=("enlarge", "enlarge map", "floor map"))

    def _build_publish(self):
        # Interfaces used by the other pages.
        self.app.EVERYONE = self.EVERYONE
        self.app.can_enter = self.can_enter
        self.app.dungeon_list = self.dungeon_list
        self.app.reset_floor_source = self.reset_floor_source
        self.app.stop_route_edit = lambda: self.dj_edit.set(False)
        self.app.instance_owner = self.dj_who.get
        self.app.loaded_journal = lambda: self.dungeon_state.get("journal")
        self.app.faction_of = self.faction_of
        self.app.flush_notes = self.flush_notes
        self.app.note_entry = self.note_entry
        self.app.notes = self.notes
        self.app.open_dungeon_named = self.open_dungeon_named
        self.app.open_prep = self.open_prep
        self.app.rename_loot_rows = self.rename_loot_rows
        self.app.save_notes_soon = self.save_notes_soon
        self.app.sync_dungeon_scores = self.sync_dungeon_scores
        self.app.the_journal = self.the_journal
        self.app.upgrades_finished = self.dungeon_hook

    def reveal_boss(self, entry, boss):
        if self.picked_entry():
            names = [b["name"] for b in self.bosses_of(self.picked_entry())]
            self.dungeon_state["boss"] = boss if boss in names else next(
                (n for n in names if boss in n or n in boss), None)
            if self.dungeon_state["boss"]:
                self.show_bosses(self.picked_entry())
                self.dj_pages.select(self.dj_boss_page)
                if self.dj_boss_tab.tree.selection():
                    self.dj_boss_tab.tree.see(self.dj_boss_tab.tree.selection()[0])
            else:
                self.dj_pages.select(self.dj_over_box)
                self.app.say(f"{boss} is not listed separately in {entry['name']}.")

    def reset_floor_source(self):
        j = self.dungeon_state.get("journal")
        if j:
            self.app.apply_map_prefer(j)
            e = self.picked_entry()
            if e:
                self.map_state["personal"] = None
                self.dj_edit.set(False)
                self.dj_floor.set("")
                self.show_map(e)

    def dj_text(self, parent, height=10):
        box = ttk.Frame(parent)
        text = tk.Text(box, height=height, wrap="word", relief="flat", padx=10, pady=8,
                       font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                       bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        self.app.style_text(text)
        return box, text

    def card_changed(self, owner):
        self.save_notes_soon()
        e = self.picked_entry()
        if e and e["name"] == owner[0]:
            # Keep typing independent of route length. Only the active row changes.
            for i, (name, values, _) in enumerate(self.dungeon_state.get("strategy_rows", ())):
                if name == owner[2]:
                    note = self.boss_card.data.get("bosses", {}).get(name)
                    summary = strategies.summary(note)
                    cells = (*values[:2], summary)
                    tags = ("noted",) if note else ()
                    self.boss_list.item(str(i), values=cells, tags=tags)
                    self.dungeon_state["strategy_rows"][i] = name, cells, tags
                    break

    def remember_role(self, role):
        self.app.settings["strategy_role"] = role
        self.app.persist_settings()

    def briefing_order(self):
        e = self.picked_entry()
        if not e:
            return []
        routes = self.display_routes(e)
        return strategies.boss_order(self.the_journal(), e["name"], self.encounters(e), routes,
                                      self.default_source.get() == "Estimated")

    def read_boss(self, name):
        # The current boss might already be open in Brief. switch() saved its draft.
        self.boss_card.clear()
        self.boss_card.view.set("Learn")
        self.pick_boss_from_map(name, strategy=True)
        self.boss_list.focus_set()

    def choose_variant(self, new=False):
        from tkinter import simpledialog
        entry = self.picked_entry()
        if not entry:
            return
        source = self.map_source(entry["name"])
        j = self.the_journal()
        pending = (j and entry["name"] in j.game_requests and entry["name"] not in j.game_floors)
        own = self.route_entry(entry["name"])
        names = sorted(dungeonshare.variants(own), key=str.casefold)
        if new:
            name = simpledialog.askstring("New route", "Route name", parent=self.app.root)
            if name is None:
                return
            name = name.strip()
            if not name or name.casefold() == "default" or len(name) > 100 or any(
                    name.casefold() == old.casefold() for old in names):
                messagebox.showerror("New route", "Choose a unique name of 1 to 100 characters. "
                                     "Default is reserved.", parent=self.app.root)
                return
        else:
            choice = self.variant_pick.get()
            if choice == "Recommended":
                self.dj_edit.set(False)
                self.map_state["personal"] = (entry["name"], source, None)
                self.draw_map()
                return
            name = choice.removeprefix("Personal: ") if choice.startswith("Personal: ") else None
            if name is not None and name not in names:
                return
        self.dj_edit.set(False)
        if name is not None:
            # A first Game load can complete while the route dialog is open.
            # Keep the edit on the picture on which it was started.
            if source and pending and j.wants_game(entry["name"]):
                self.note_entry(entry["name"])["map_source"] = source
                self.show_map(entry)
            dungeonshare.select_route_variant(own, name)
            # An empty, explicitly created My route also needs a saved identity.
            own["active_route"] = name
            self.save_notes_soon()
        self.map_state["personal"] = (entry["name"], self.map_source(entry["name"]), name) if name else None
        self.draw_map()

    def choose_map_source(self, _event=None):
        """Show another map of this instance (kept per instance in its notes)."""
        e = self.picked_entry()
        j = self.the_journal()
        if not e or not j:
            return
        have = j.sources(e["name"])
        index = self.map_source_pick.current()
        # Selecting even the visible fallback explicitly pins it during loading.
        if not 0 <= index < len(have):
            return
        before = j.source(e["name"])
        self.note_entry(e["name"])["map_source"] = have[index][0]
        self.save_notes_soon()
        if before == have[index][0]:
            self.draw_map()
            return
        self.map_state["personal"] = None
        self.dj_edit.set(False)
        self.dj_floor.set("")
        self.show_map(e)

    def toggle_smooth(self):
        entry = self.picked_entry()
        if entry and self.selected_personal(entry):
            dungeonshare.set_smooth(self.route_entry(entry["name"]), self.route_smooth.get())
            self.save_notes_soon()
            self.draw_map()

    def toggle_drawing(self):
        if self.dj_edit.get() and "route" not in maplayers.layers(self.app.settings, "instance"):
            maplayers.set_layer(self.app.settings, "instance", "route", True)
            self.app.persist_settings()
        entry = self.picked_entry()
        if entry and self.dj_edit.get() and self.map_source(entry["name"]) == "own":
            own = self.route_entry(entry["name"])
            if not dungeonshare.variants(own):
                own["active_route"] = "My route"
                self.map_state["personal"] = (entry["name"], "own", "My route")
                self.save_notes_soon()
        self.draw_map()

    def choose_picture(self, remove=False):
        """Your own map picture for an instance the Dungeon Journal has no
        (or no good) map of: copied into dungeon-maps beside this program."""
        e = self.picked_entry()
        j = self.the_journal()
        if not e or not j:
            return
        name = e["name"]
        if remove:
            if not messagebox.askyesno("Remove my picture",
                                       "Stop using your picture for %s? Routes you drew on it "
                                       "stay saved." % name, parent=self.app.root):
                return
            source = None
        else:
            source = filedialog.askopenfilename(
                parent=self.app.root, title="Map picture for %s" % name,
                filetypes=[("Pictures", " ".join("*" + x for x in journal.PICTURE_TYPES)),
                           ("All files", "*.*")])
            if not source:
                return
        try:
            journal.set_own_picture(altgui.HERE, name, source)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Map picture", str(exc), parent=self.app.root)
            return
        j.forget_pictures(name)
        if source:
            self.note_entry(name)["map_source"] = "own"
        elif self.note_entry(name).get("map_source") == "own":
            self.note_entry(name).pop("map_source")
        self.save_notes_soon()
        self.map_state["personal"] = None
        self.dj_floor.set("")
        self.show_map(e)

    def load_notes_for(self, e):
        name = e["name"]
        entry = self.note_entry(name)
        key = strategies.prepare(name, entry, self.app.settings.get("first_strategy") == "Default")
        self.strategy_bar.display(name, entry)
        if self.dungeon_state.get("notes_blocked"):
            self.strategy_bar.warn(self.dungeon_state["notes_blocked"] + " Reopen after repair.")
        if not self.strategy_bar.winfo_manager():
            self.strategy_bar.pack(before=self.run_notes, fill="x", padx=8, pady=(4, 0))
        self.run_notes.load((name, key), strategies.active(name, entry),
                       key == strategies.DEFAULT or bool(self.dungeon_state.get("notes_blocked")),
                       self.strategy_bar.attribution)

    def reset_dungeons(self):
        self.loot_search.clear()
        self.floor_visits.end()
        self.floor_photos.clear()
        self.app.planner.pop("dungeon_quests", None)
        self.dungeon_state["epoch"] = self.dungeon_state.get("epoch", 0) + 1
        self.dungeon_state["journal_tried"] = False
        self.dungeon_state.pop("named", None)
        self.dungeon_state["journal"] = None

    def refill_dungeons(self):
        self.flush_notes()                       # your notes aren't game data: kept
        self.fill_dungeons()

    def open_instance_page(self, *, large=False):
        """Return to the active instance, retaining raid mode and the chosen floor."""
        current = self.notebook.select()
        if current not in (str(self.dungeon_frame), str(self.raid_frame)):
            self.notebook.select(self.raid_frame if self.dungeon_state.get("raids") else self.dungeon_frame)
        self.dungeon_tab_shown()
        entry = self.picked_entry()
        if not entry:
            self.app.say("Choose a dungeon or raid first.")
            return
        self.dj_pages.select(self.dj_map_page if large else self.prep_box)
        if large:
            self.app.callbacks.after_idle(self.enlarge_floor, entry["name"])

    def open_entrance(self):
        self.app.open_outdoor(instance=(self.picked_entry() or {}).get("name"), follow="instance")

    def enlarge_floor(self, name):
        # The shared canvas may still contain the previous instance until mapped.
        if self.dungeon_state.get("picked") != name or self.dj_pages.select() != str(self.dj_map_page):
            return
        if not self.dj_map.winfo_ismapped():
            return
        self.draw_map()
        button = self.dj_map.coords_label.button
        if button.instate(["disabled"]):
            self.app.say("Large map needs a loaded floor. Choose a floor on the Map page.")
        else:
            button.invoke()

    def filter_dungeons(self, *_):
        """The search box or level filter changed: a dungeon a link opened no longer stays in the list."""
        self.dungeon_state["linked"] = None
        self.fill_dungeons(True)

    def choose_person(self, who):
        self.dungeon_state["person_key"] = self.app.char_key(who)

    def page_of(self, name):
        return {"overview": self.dj_over_box, "upgrades": self.dj_up.frame, "loot": self.dj_boss_page,
                "quests": self.dj_quest_page}[name]

    def showing(self):
        """What a link leaves behind on these tabs, for Back. None from another tab or with nothing picked."""
        frames = str(self.dungeon_frame), str(self.raid_frame)
        state = self.dungeon_state
        if self.notebook.select() not in frames or not state["picked"]:
            return None
        return dict(name=state["picked"], raid=self.notebook.select() == frames[1], page=self.dj_pages.select(),
                    boss=state["boss"], quest=state["quest"], person_key=state.get("person_key"))

    def show_again(self, was):
        self.dungeon_state["person_key"] = was["person_key"]
        self.open_dungeon_named(was["name"], was["raid"])
        self.dungeon_state.update(boss=was["boss"], quest=was["quest"])
        self.show_bosses(self.picked_entry())
        self.show_quests(self.picked_entry())
        self.dj_pages.select(was["page"])

    def reveal_quest(self, quest):
        self.dungeon_state["quest"] = quest
        self.show_quests(self.picked_entry())
        self.dj_pages.select(self.dj_quest_page)
        picked = self.dj_quest_tab.tree.selection()
        if picked:
            self.dj_quest_tab.tree.see(picked[0])

    def open_dungeon_named(self, name, raid=False, *, page="overview"):
        self.notebook.select(self.raid_frame if raid else self.dungeon_frame)
        if raid != self.dungeon_state.get("raids", False):
            self.dungeon_tab_shown()
        self.dungeon_state["linked"] = name           # listed even if a filter hides it
        # Let show_dungeon detect the change and reset the floor and route.
        self.dungeon_state["dirty"] = True
        self.fill_dungeons(True, requested=name)
        self.dj_pages.select(self.page_of(page))
