"""Dungeons controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import dungeonshare
    import errlog
    import gamemaps
    import instanceref
    import journal
    import maplayers
    import os
    import re
    import routeorder
    import strategies
    import theme
    import threading
    import tkinter as tk
    from altdata import SLOT_NAMES
    from altgui import HERE, Image, ImageTk, gearplan, wowhead
    from collections import defaultdict
    from functools import partial
    from strategyui import BossCard, RunNotes, StrategyBar, StrategyPage
    from tkinter import filedialog, messagebox, ttk

    # ---- Dungeons: a journal of every dungeon --------------------------------
    # Pick a dungeon on the left; the pages on the right show it: Overview
    # (levels, entrance, who can go), Strategy, Loot, Quests and Map.
    # The bosses, loot,
    # quests and maps come from the Dungeon Journal addon when it is
    # installed, read from it each time; without it, from AtlasLoot and Questie.
    EVERYONE = "Everyone shown"
    dungeon_frame = ttk.Frame(notebook)
    notebook.add(dungeon_frame, text="Dungeons")
    raid_frame = ttk.Frame(notebook)
    notebook.add(raid_frame, text="Raids")
    instance_body = ttk.Frame(notebook)
    instance_body.pack(in_=dungeon_frame, fill="both", expand=True)
    instance_body.lift()
    dungeon_bar = ttk.Frame(instance_body)
    dungeon_bar.pack(side="top", fill="x", pady=(4, 2))
    dungeon_only = tk.BooleanVar(value=True)

    ttk.Button(dungeon_bar, text="Export notes + route…", command=lambda: export_strategy()).pack(side="right")
    ttk.Button(dungeon_bar, text="Import notes + route…", command=lambda: import_strategy()).pack(side="right")
    ttk.Button(dungeon_bar, text="Entrance map", command=lambda: app.open_outdoor(
        instance=(picked_entry() or {}).get("name"), follow="instance")).pack(side="right")
    dungeon_note = ttk.Label(dungeon_bar, anchor="w", padding=(6, 0))
    dungeon_note.pack(side="left", fill="x", expand=True)
    dungeon_split = ttk.PanedWindow(instance_body, orient="horizontal")
    dungeon_split.pack(side="top", fill="both", expand=True)
    dj_index = ttk.Frame(dungeon_split)
    dungeon_split.add(dj_index, weight=1)
    ttk.Label(dj_index, text="Character", font=theme.font(1, True)).pack(anchor="w")
    dj_roster_box = ttk.Frame(dj_index)
    dj_roster_box.pack(fill="x")
    dj_roster = tk.Listbox(dj_roster_box, height=5, exportselection=False,
                           bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                           font=theme.font(0), activestyle="dotbox")
    dj_roster_scroll = ttk.Scrollbar(dj_roster_box, command=dj_roster.yview)
    dj_roster.configure(yscrollcommand=dj_roster_scroll.set)
    dj_roster_scroll.pack(side="right", fill="y")
    dj_roster.pack(fill="x", expand=True)
    dj_who = tk.StringVar()
    dj_names = []
    index_label = ttk.Label(dj_index, text="Find a dungeon")
    index_label.pack(anchor="w", pady=(5, 0))
    dj_search = tk.StringVar()
    ttk.Entry(dj_index, textvariable=dj_search).pack(fill="x")
    level_filter = ttk.Checkbutton(dj_index, text="In range or can enter",
                    variable=dungeon_only, command=lambda: fill_dungeons(True))
    level_filter.pack(anchor="w")
    dungeon_tab = app.Table("Dungeons", ("Dungeon", "Levels", "Fit"), (170, 55, 82),
                        set(), parent=dj_index, stretch=("Dungeon",))
    dungeon_tab.frame.pack(fill="both", expand=True)
    dj_right = ttk.Frame(dungeon_split)
    dungeon_split.add(dj_right, weight=3)
    app.remember_split("dungeons", dungeon_split,
                   lambda size: dungeon_split.sashpos(0, max(300, min(430, size // 3))))
    dj_head = tk.Frame(dj_right, bg=theme.BG)
    dj_head.pack(side="top", fill="x", padx=(8, 0))
    dj_title = tk.Label(dj_head, bg=theme.BG, fg=theme.GOLD, anchor="w",
                        font=theme.font(4, True), text="Pick a dungeon")
    dj_title.pack(side="top", fill="x")
    dj_sub = tk.Label(dj_head, bg=theme.BG, fg=theme.DIM, anchor="w", justify="left",
                      font=theme.font(0))
    dj_sub.pack(side="top", fill="x")
    dj_band = tk.Canvas(dj_head, height=app.px(38), bg=theme.BG, highlightthickness=0)
    dj_band.pack(fill="x", padx=(0, 8))
    dj_pages = ttk.Notebook(dj_right)
    dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))

    def dj_text(parent, height=10):
        box = ttk.Frame(parent)
        text = tk.Text(box, height=height, wrap="word", relief="flat", padx=10, pady=8,
                       font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                       bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        app.style_text(text)
        return box, text

    # Overview
    dj_over_box, dj_over = dj_text(dj_pages)
    dj_pages.add(dj_over_box, text="Overview")

    dj_up = app.Table("Upgrades", ("Item", "Source", "Character", "Gain", "When"),
                  (170, 145, 95, 55, 100), {"Gain"}, parent=dj_pages,
                  stretch=("Item", "Source"))
    dj_pages.add(dj_up.frame, text="Upgrades")
    dj_up.footer.pack_forget()
    dj_up_rows = {}

    # Strategy owns a read-only view of the same floor and route as Map.
    strategy_page = StrategyPage(dj_pages)
    dj_pages.add(strategy_page, text="Strategy")
    strategy_split = ttk.PanedWindow(strategy_page.content, orient="vertical")
    upper = ttk.Frame(strategy_split)
    strategy_split.add(upper, weight=1)
    floor_bar = ttk.Frame(upper)
    floor_bar.pack(fill="x", pady=(0, 3))
    strategy_floor = ttk.Combobox(floor_bar, width=21, state="readonly")
    strategy_floor.pack(side="left")
    ttk.Button(floor_bar, text="Edit on the Map page",
               command=lambda: dj_pages.select(dj_map_page)).pack(side="right")
    strategy_source = ttk.Label(floor_bar, foreground=theme.DIM)
    strategy_source.pack(side="left", fill="x", expand=True, padx=8)
    strategy_columns = ttk.PanedWindow(upper, orient="horizontal")
    strategy_columns.pack(fill="both", expand=True)
    strategy_chart = ttk.Frame(strategy_columns)
    strategy_map = tk.Canvas(strategy_chart, bg=theme.PANEL, highlightthickness=0,
                             width=240, height=140)
    strategy_columns.add(strategy_chart, weight=3)
    strategy_map.pack(fill="both", expand=True)
    app.floor_bar_controls(strategy_chart, strategy_map)
    app.map_controls(strategy_chart, "instance", lambda: draw_map())
    list_box = ttk.Frame(strategy_columns)
    strategy_columns.add(list_box, weight=2)
    boss_list = ttk.Treeview(list_box, columns=("number", "boss", "summary"), show="headings",
                             selectmode="browse", height=5)
    boss_list.heading("number", text="#")
    boss_list.heading("boss", text="Boss", anchor="w")
    boss_list.column("number", width=36, minwidth=28, stretch=False, anchor="center")
    boss_list.column("boss", width=165, minwidth=90)
    boss_list.heading("summary", text="One line", anchor="w")
    boss_list.column("summary", width=154, minwidth=65)
    list_scroll = ttk.Scrollbar(list_box, orient="vertical", command=boss_list.yview)
    boss_list.configure(yscrollcommand=list_scroll.set)
    list_scroll.pack(side="right", fill="y")
    boss_list.pack(fill="both", expand=True)
    boss_list.tag_configure("noted", foreground=theme.GOLD)
    card_box = ttk.Frame(strategy_split)
    strategy_split.add(card_box, weight=1)
    def card_changed(owner):
        save_notes_soon()
        e = picked_entry()
        if e and e["name"] == owner[0]:
            # Keep typing independent of route length. Only the active row changes.
            for i, (name, values, _) in enumerate(dungeon_state.get("strategy_rows", ())):
                if name == owner[2]:
                    note = boss_card.data.get("bosses", {}).get(name)
                    summary = strategies.summary(note)
                    cells = (*values[:2], summary)
                    tags = ("noted",) if note else ()
                    boss_list.item(str(i), values=cells, tags=tags)
                    dungeon_state["strategy_rows"][i] = name, cells, tags
                    break

    def remember_role(role):
        app.settings["strategy_role"] = role
        app.persist_settings()

    def briefing_order():
        e = picked_entry()
        if not e:
            return []
        routes = route_entry(e["name"]).get("routes", {}) if selected_personal(e) else None
        return strategies.boss_order(the_journal(), e["name"], encounters(e), routes,
                                      default_source.get() == "Estimated")

    boss_card = BossCard(card_box, card_changed, remember_role, app.rich_text,
                         lambda: sorted(app.visible(), key=str.casefold), briefing_order)
    boss_card.pack(fill="both", expand=True)

    def read_boss(name):
        # The current boss might already be open in Brief. switch() saved its draft.
        boss_card.clear()
        boss_card.view.set("Learn")
        pick_boss_from_map(name, strategy=True)
        boss_list.focus_set()

    run_notes = RunNotes(strategy_page.content, strategy_split, briefing_order, read_boss,
                         boss_card.save, lambda: save_notes_soon())
    run_notes.pack(fill="both", padx=6, pady=(0, 3))
    strategy_page.track(run_notes)

    # Loot keeps the journal order, portrait, scoring and item links.
    dj_boss_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_boss_page, text="Loot")
    dj_boss_split = ttk.PanedWindow(dj_boss_page, orient="horizontal")
    dj_boss_split.pack(fill="both", expand=True)
    dj_boss_tab = app.Table("Bosses", ("#", "Boss", "Level"), (30, 190, 50), {"#", "Level"},
                        parent=dj_boss_split, stretch=("Boss",))
    dj_boss_tab.footer.pack_forget()
    dj_boss_split.add(dj_boss_tab.frame, weight=1)
    dj_loot_box = ttk.Frame(dj_boss_split)
    dj_boss_split.add(dj_loot_box, weight=3)
    app.remember_split("dungeon bosses", dj_boss_split,
                   lambda size: dj_boss_split.sashpos(0, max(220, min(300, size // 3))))
    dj_portrait = tk.Label(dj_loot_box, bg=theme.PANEL, fg=theme.TEXT,
                           anchor="w", justify="left", compound="left", padx=6, pady=3,
                           font=theme.font(1, True))
    dj_portrait.pack(fill="x")
    dj_loot_bar = ttk.Frame(dj_loot_box)
    dj_loot_bar.pack(side="top", fill="x", pady=(2, 2))
    dj_useful_only = tk.BooleanVar(value=False)
    ttk.Checkbutton(dj_loot_bar, text="Upgrades only",
                    variable=dj_useful_only, command=lambda: show_boss()).pack(side="left")
    dj_loot_note = ttk.Label(dj_loot_bar, anchor="w", padding=(10, 0))
    dj_loot_note.pack(side="left", fill="x", expand=True)
    dj_loot_tab = app.Table("Loot", ("Item", "Slot", "Upgrade for"), (200, 130, 220),
                        set(), parent=dj_loot_box, stretch=("Item", "Upgrade for"))
    dj_loot_tab.footer.pack_forget()
    dj_loot_tab.frame.pack(fill="both", expand=True)

    # Quests
    prep_box, prep_text = dj_text(dj_pages)
    dj_pages.add(prep_box, text="Preparation")
    prep_box.bind("<Map>", lambda _: show_preparation(picked_entry()))
    dj_quest_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_quest_page, text="Quests")
    dj_quest_split = ttk.PanedWindow(dj_quest_page, orient="vertical")
    dj_quest_split.pack(fill="both", expand=True)
    dj_quest_tab = app.Table("Dungeon quests", ("Quest", "Level", "Side", "Status"),
                         (230, 55, 70, 220), {"Level"}, parent=dj_quest_split,
                         stretch=("Quest", "Status"))
    dj_quest_tab.footer.pack_forget()
    dj_quest_split.add(dj_quest_tab.frame, weight=2)
    dj_quest_box, dj_quest_text = dj_text(dj_quest_split)
    dj_quest_split.add(dj_quest_box, weight=3)
    app.remember_split("dungeon quests", dj_quest_split)

    # Map
    dj_map_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_map_page, text="Map")
    dj_map_bar = ttk.Frame(dj_map_page)
    dj_map_bar.pack(side="top", fill="x", pady=(2, 2))
    dj_floor = tk.StringVar()
    dj_floor_pick = ttk.Combobox(dj_map_bar, textvariable=dj_floor, state="readonly",
                                 width=26)
    dj_floor_pick.pack(side="left")
    default_source = tk.StringVar(value="Journal or estimated")
    default_source_pick = ttk.Combobox(dj_map_bar, state="readonly", width=19, textvariable=default_source,
                               values=("Journal or estimated", "Estimated"))
    default_source_pick.pack(side="left")
    default_source_pick.bind("<<ComboboxSelected>>", lambda _: draw_map())
    route_step = ttk.Combobox(dj_map_page, state="readonly")
    route_step.pack(fill="x")
    variant_bar = ttk.Frame(dj_map_page)
    variant_bar.pack(fill="x")
    ttk.Label(variant_bar, text="Route").pack(side="left")
    variant_pick = ttk.Combobox(variant_bar, state="readonly", width=35)
    variant_pick.pack(side="left")
    app.bind_tip(variant_pick, ["Estimated routes use a reviewed order where available.",
                            "Otherwise they follow list order and may double back."])
    def choose_variant(new=False):
        from tkinter import simpledialog
        entry = picked_entry()
        if not entry:
            return
        source = map_source(entry["name"])
        j = the_journal()
        pending = (j and entry["name"] in j.game_requests and entry["name"] not in j.game_floors)
        own = route_entry(entry["name"])
        names = sorted(dungeonshare.variants(own), key=str.casefold)
        if new:
            name = simpledialog.askstring("New route", "Route name", parent=app.root)
            if name is None:
                return
            name = name.strip()
            if not name or name.casefold() == "default" or len(name) > 100 or any(
                    name.casefold() == old.casefold() for old in names):
                messagebox.showerror("New route", "Choose a unique name of 1 to 100 characters. "
                                     "Default is reserved.", parent=app.root)
                return
        else:
            index = variant_pick.current()
            if not 0 <= index <= len(names):
                return
            name = names[index-1] if index else None
        dj_edit.set(False)
        if name is not None:
            # A first Game load can complete while the route dialog is open.
            # Keep the edit on the picture on which it was started.
            if source and pending and j.wants_game(entry["name"]):
                note_entry(entry["name"])["map_source"] = source
                show_map(entry)
            dungeonshare.select_route_variant(own, name)
            # An empty, explicitly created My route also needs a saved identity.
            own["active_route"] = name
            save_notes_soon()
        map_state["personal"] = (entry["name"], map_source(entry["name"]), name) if name else None
        draw_map()
    ttk.Button(variant_bar, text="New route", command=lambda: choose_variant(True)).pack(side="left")
    variant_pick.bind("<<ComboboxSelected>>", lambda _: choose_variant())
    ttk.Button(variant_bar, text="Import route…", command=lambda: exchange_route(False)).pack(side="left")
    route_export = ttk.Button(variant_bar, text="Export route…", command=lambda: exchange_route(True))
    route_export.pack(side="left")
    map_source_pick = ttk.Combobox(variant_bar, state="readonly", width=18)
    map_source_pick.pack(side="right")
    ttk.Label(variant_bar, text="Map").pack(side="right", padx=(12, 4))

    def choose_map_source(_event=None):
        """Show another map of this instance (kept per instance in its notes)."""
        e = picked_entry()
        j = the_journal()
        if not e or not j:
            return
        have = j.sources(e["name"])
        index = map_source_pick.current()
        # Selecting even the visible fallback explicitly pins it during loading.
        if not 0 <= index < len(have):
            return
        before = j.source(e["name"])
        note_entry(e["name"])["map_source"] = have[index][0]
        save_notes_soon()
        if before == have[index][0]:
            draw_map()
            return
        map_state["personal"] = None
        map_state["key"] = None
        dj_edit.set(False)
        dj_floor.set("")
        show_map(e)
    map_source_pick.bind("<<ComboboxSelected>>", choose_map_source)
    map_info = ttk.Frame(dj_map_page)
    map_info.pack(fill="x")
    map_status = ttk.Label(map_info, foreground=theme.DIM, font=theme.font(-1))
    map_status.pack(side="left")
    route_text = ttk.Label(dj_map_page, wraplength=650)
    route_text.pack(fill="x")
    dj_edit = tk.BooleanVar(value=False)
    def toggle_drawing():
        if dj_edit.get() and "route" not in maplayers.layers(app.settings, "instance"):
            maplayers.set_layer(app.settings, "instance", "route", True)
            app.persist_settings()
        entry = picked_entry()
        if entry and dj_edit.get() and map_source(entry["name"]) == "own":
            own = route_entry(entry["name"])
            if not dungeonshare.variants(own):
                own["active_route"] = "My route"
                map_state["personal"] = (entry["name"], "own", "My route")
                save_notes_soon()
        draw_map()

    edit_button = ttk.Checkbutton(dj_map_bar, text="Draw my own route", variable=dj_edit, command=toggle_drawing)
    edit_button.pack(side="left", padx=(12, 0))
    dj_reset = ttk.Button(dj_map_bar, text="Clear this floor",
                          command=lambda: reset_route())
    dj_reset.pack(side="left", padx=(8, 0))
    picture_button = ttk.Button(dj_map_bar, text="Use a picture…", command=lambda: choose_picture())
    unpicture_button = ttk.Button(dj_map_bar, text="Remove picture",
                                  command=lambda: choose_picture(remove=True))
    dj_map_note = ttk.Label(map_info, anchor="w", padding=(10, 0))
    dj_map_note.pack(side="left", fill="x", expand=True)

    def choose_picture(remove=False):
        """Your own map picture for an instance the Dungeon Journal has no
        (or no good) map of: copied into dungeon-maps beside this program."""
        e = picked_entry()
        j = the_journal()
        if not e or not j:
            return
        name = e["name"]
        if remove:
            if not messagebox.askyesno("Remove my picture",
                                       "Stop using your picture for %s? Routes you drew on it "
                                       "stay saved." % name, parent=app.root):
                return
            source = None
        else:
            source = filedialog.askopenfilename(
                parent=app.root, title="Map picture for %s" % name,
                filetypes=[("Pictures", " ".join("*" + x for x in journal.PICTURE_TYPES)),
                           ("All files", "*.*")])
            if not source:
                return
        try:
            journal.set_own_picture(HERE, name, source)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Map picture", str(exc), parent=app.root)
            return
        j.forget_pictures(name)
        if source:
            note_entry(name)["map_source"] = "own"
        elif note_entry(name).get("map_source") == "own":
            note_entry(name).pop("map_source")
        save_notes_soon()
        map_state["key"] = None
        map_state["personal"] = None
        dj_floor.set("")
        show_map(e)
    dj_map = tk.Canvas(dj_map_page, bg=theme.PANEL, highlightthickness=0)
    dj_map.pack(side="top", fill="both", expand=True)
    app.floor_bar_controls(dj_map_page, dj_map)
    app.map_controls(dj_map_page, "instance", lambda: draw_map())
    dj_legend = tk.Label(dj_map_page, bg=theme.BG, fg=theme.TEXT, anchor="w",
                         justify="left", font=theme.font(0))
    dj_legend.pack(side="top", fill="x", padx=4, pady=(2, 2))
    dj_legend.bind("<Configure>", lambda ev: dj_legend.configure(wraplength=max(100, ev.width - 8)))

    strategy_floor.configure(textvariable=dj_floor)
    strategy_floor.bind("<<ComboboxSelected>>", lambda _: draw_map())

    app.add_help(dungeon_frame, "Dungeons",
             "Every dungeon, lowest first, with its recommended levels and how it fits: "
             "green when the character is within them, yellow (\"can enter\") when they can "
             "go in but are below them, grey when above them, red when too low to enter. "
             "Pick one to see it on "
             "the pages on the right. With the Dungeon Journal addon installed, its "
             "bosses, loot, quests and maps are used (read from your AddOns folder each "
             "time, nothing is copied); without it, AtlasLoot's drops and Questie's "
             "quests. Select a character from the roster. Overview previews three upgrades "
             "and Upgrades lists all scored drops and rewards.")
    app.add_help(dungeon_frame, "Upgrades",
             "Every drop and quest reward in the dungeon that would be an upgrade, for the "
             "selected character or everyone shown, scored as Find upgrades does. Sort by "
             "any column; click a row for the item's details.")
    app.add_help(dungeon_frame, "Loot",
             "Each boss in the order the journal lists them, with its loot. Upgrade for "
             "names the characters a drop would be an upgrade for, scored as Find "
             "upgrades does (each one's role and stat weights), with the gain in points; "
             "\"later: Ada at 19\" is one they can only wear from that level (beyond "
             "the levels-ahead setting on the Equipment tab). "
             "The first time a dungeon is opened its drops are checked (item stats come "
             "from the Wowhead cache, fetched if automatic downloads are on). Click a drop "
             "for its details. Switch to Strategy to plan for the same boss.")
    app.add_help(dungeon_frame, "Quests",
             "The dungeon's quests, with where each is picked up and handed in. Status is "
             "for the selected character or group. Choose a quest to see the journal lead-in, "
             "Questie requirements, rewards and progress.")
    app.add_help(dungeon_frame, "Map",
             "The Dungeon Journal's map of each floor: the entrance in green, bosses "
             "numbered in red (rare spawns in grey), the ways between floors in yellow. "
             "Default follows the journal's steps where available and estimates a path elsewhere. "
             "Choose New route to draw named stops. Right-click undoes a stop while editing. "
             "Select Default at any time to return to the suggested path. Import route and "
             "Export route exchange a single named route across all its floors.")
    for tab in (dungeon_frame, raid_frame):
        app.add_help(tab, "Strategy",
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

    app.add_help(raid_frame, "Raids",
             "Forever's raids from the Dungeon Journal (Barrow Deeps, Hyjal Summit, "
             "Onyxia's Lair), shown with the same pages as the Dungeons tab. Readiness "
             "lists each character's level and, for Onyxia, whether the Drakefire Amulet "
             "was seen worn, in the bags or in the bank. A short guide with its source is "
             "shown where one has been reviewed. Raid loot appears only where AtlasLoot "
             "has Forever raid loot.")
    app.add_help(raid_frame, "Loot",
             "Choose a boss for its drops and upgrade scores. Strategy keeps the same selection.")

    dungeon_rows = {}                    # table row -> dungeon entry
    dungeon_state = {"dirty": True, "picked": None, "boss": None, "quest": None,
                     "journal": None, "journal_tried": False, "notes": None}
    upgrade_hooks = []                   # called with (who) after Find upgrades
    loot_gains = {}                      # itemID -> {who: gain}, from the journal pages
    dj_fits = {}                         # dungeon name -> {who: {itemID: gain}}
    dj_later = {}                        # ... -> {who: {itemID: (gain, level)}}: wearable later
    dj_scored = {}                       # ... -> {who: {itemID: {slotID: scored row}}}
    dj_boss_rows, dj_loot_rows, dj_quest_rows = {}, {}, {}
    dj_clicks = []                       # (table, show) wired up with on_click below

    def the_journal():
        """The Dungeon Journal addon's data, read on first use (None without it)."""
        if not dungeon_state["journal_tried"]:
            dungeon_state["journal_tried"] = True
            path = journal.find(app.sv_dir)
            if path:
                try:
                    dungeon_state["journal"] = journal.Journal(path)
                    dungeon_state["journal"].pictures = HERE
                    dungeon_state["journal"].chosen = _MapPicks()
                    app.apply_map_prefer(dungeon_state["journal"])
                except Exception:
                    errlog.note()
        return dungeon_state["journal"]

    def notes():
        if dungeon_state["notes"] is None:
            try:
                dungeon_state["notes"] = journal.load_notes(HERE, strict=True)
            except OSError as err:
                errlog.note()
                dungeon_state["notes"] = {}
                dungeon_state["notes_blocked"] = str(err)
        return dungeon_state["notes"]

    def store_notes(data):
        if dungeon_state.get("notes_blocked"):
            raise OSError(dungeon_state["notes_blocked"] + " Reopen after repair.")
        journal.save_notes(HERE, data)

    def note_entry(name):
        return notes().setdefault(name, {})

    def map_source(name):
        """Which map source the Map page shows for an instance (None without one)."""
        j = the_journal()
        return j.source(name) if j else None

    def route_entry(name):
        """Where an instance's drawn routes live for the map source in use: the
        notes themselves for its main map, else notes["maps"][source], so a
        route drawn on one map never shows on another."""
        j = the_journal()
        entry = note_entry(name)
        source = j.source(name) if j else None
        if not j or not source or source == j.main_source(name):
            return entry
        return entry.setdefault("maps", {}).setdefault(source, {})

    def with_route_entry(name, source, routes):
        """Replace routes on the picture whose signature the import checked."""
        updated = dict(notes())
        j = the_journal()
        if not j or not source or source == j.main_source(name):
            updated[name] = routes
        else:
            entry = dict(updated.get(name) or {})
            entry["maps"] = dict(entry.get("maps") or {})
            entry["maps"][source] = routes
            updated[name] = entry
        return updated

    class _MapPicks:
        """The map source picked by hand for each instance, kept in its notes."""
        def get(self, name, default=None):
            return (notes().get(name) or {}).get("map_source", default)

    def save_notes_soon():
        if dungeon_state.get("saving"):
            app.callbacks.after_cancel(dungeon_state["saving"])
        dungeon_state["saving"] = app.callbacks.after(800, save_notes_now)

    def save_notes_now():
        dungeon_state["saving"] = None
        try:
            store_notes(notes())
        except OSError as err:
            # The edits stay in memory and are tried again on the next change
            # or when the window closes.
            errlog.note()
            dungeon_state["unsaved"] = True
            app.track_save("dungeon notes", None, lambda _: flush_notes(), False)
            dungeon_note.configure(text="Could not save your notes (they're kept "
                                        "until it works): %s" % err)
            return False
        if dungeon_state.pop("unsaved", False):
            dungeon_note.configure(text="Your notes are saved.")
            app.track_save("dungeon notes", None, None, True)
        return True

    def flush_notes():
        """Save a note being typed straight away (closing, Refresh).
        -> False if it couldn't be saved (the edits are still in memory)."""
        if dungeon_state.get("carried"):
            return True
        try:
            save_strategy()
            run_notes.save()
        except tk.TclError:
            pass
        pending = dungeon_state.get("saving")
        if pending:
            try:
                app.callbacks.after_cancel(pending)
            except tk.TclError:
                pass
        if pending or dungeon_state.get("unsaved"):
            return save_notes_now()
        return True

    def dungeon_list():
        """[entry] for every dungeon: name, key, levels (enter, low, high),
        forever, al (AtlasLoot's dungeon or None), fdj (the journal's or None)."""
        plan = app.quest_planner()
        al = [d for d in plan.dungeons if not d["raid"]] if plan else []
        j = the_journal()
        out, used = [], set()
        for name in (j.order if j else ()):
            rec = j.dungeons[name]
            match = next((d for d in al if journal.same_place(d["name"], name) and
                          d["key"] not in used), None)
            if match:
                used.add(match["key"])
            low, high = rec["levels"] or (match["levels"][1:] if match else (1, 60))
            enter = min(match["levels"][0], low) if match else low
            out.append({"name": name, "key": match["key"] if match else
                        journal.place_key(name), "levels": (enter, low, high),
                        "forever": match["forever"] if match else False,
                        "al": match, "fdj": rec})
        for d in al:
            if d["key"] not in used:
                out.append({"name": d["name"], "key": d["key"], "levels": d["levels"],
                            "forever": d["forever"], "al": d, "fdj": None})
        return out

    def faction_of(who):
        return "H" if (app.by_name.get(who) or {}).get("race") in gearplan.HORDE_RACES else "A"

    def can_enter(e, who):
        blocked = gearplan.ALLIANCE_ONLY if faction_of(who) == "H" else gearplan.HORDE_ONLY
        return e["key"] not in blocked

    def standing_for(e, who):
        row = app.by_name.get(who) or {}
        if not row or not can_enter(e, who):
            return None
        return gearplan.in_range(e["levels"], row["level"])

    def dj_people():
        """The characters the pages are for: the one picked in For:, or
        everyone shown."""
        who = dj_who.get()
        return [who] if who in app.by_name and who in app.visible() else app.visible()

    def entrance_text(e):
        zx = app.quest_zone_xp()
        if zx is None:
            return ""
        try:
            doors = zx.entrance(e["al"]["name"] if e["al"] else e["name"], e["key"])
        except Exception:
            errlog.note()
            doors = []
        if not doors:
            return ""
        zone, x, y = doors[0]
        return "%s %.1f, %.1f" % (zx.zones.get(zone) or "zone %d" % zone, x, y)

    def fill_dungeons(force=False, requested=None):
        try:
            showing = notebook.select() in (str(dungeon_frame), str(raid_frame))
        except tk.TclError:
            showing = False
        if not showing and not force:
            dungeon_state["dirty"] = True
            return
        sync_dungeon_scores()
        dungeon_state["dirty"] = False
        people_shown = app.visible()
        names = [EVERYONE] + people_shown
        key = dungeon_state.get("person_key")
        who = app.current_character(key, EVERYONE) or app.owner_of(key)
        if key == EVERYONE or not people_shown:
            who = EVERYONE
        elif who not in people_shown:
            selected = app.picked_character()
            who = selected if selected in people_shown else people_shown[0]
        dj_who.set(who)
        if people_shown:
            dungeon_state["person_key"] = EVERYONE if who == EVERYONE else app.char_key(who)
        dj_names[:] = names
        dj_roster.delete(0, "end")
        for name in names:
            row = app.by_name.get(name)
            dj_roster.insert("end", "%s   %d" % (name, row["level"]) if row else name)
            if row:
                dj_roster.itemconfigure("end", foreground=theme.class_colour(row["class"]))
        idx = names.index(who)
        dj_roster.selection_set(idx)
        dj_roster.activate(idx)
        dj_roster.see(idx)
        dungeon_tab.clear()
        dungeon_rows.clear()
        raids = dungeon_state.get("raids", False)
        if raids:
            plan = app.quest_planner()
            entries = instanceref.raid_entries(the_journal(), plan.dungeons if plan else ())
        else:
            entries = dungeon_list()
        people = dj_people()
        shown_rows, pick_iid = 0, None
        for e in entries:
            if dj_search.get().strip().casefold() not in e["name"].casefold():
                continue
            here = [(w, standing_for(e, w)) for w in people]
            now = sorted((w for w, st in here if st == "in range"),
                         key=lambda w: -app.by_name[w]["level"])
            soon = [w for w, st in here if st == "can enter"]
            if not raids and dungeon_only.get() and not now and not soon:
                continue
            enter, low, high = e["levels"]
            levels = str(low) if low == high else "%d–%d" % (low, high)
            # Colour: green in the recommended levels, yellow able to enter
            # below them, grey above them, red too low (or barred).
            if now:
                colour = "fit-in"
            elif soon:
                colour = "fit-enter"
            elif any(st == "above" for _w, st in here):
                colour = "fit-above"
            else:
                colour = "fit-low"
            if len(people) == 1:
                fit = (here[0][1] or ("too low" if can_enter(e, people[0]) else "restricted"))
            else:
                fit = ("%d in range" % len(now) if now else
                       "%d can enter" % len(soon) if soon else "—")
            iid = dungeon_tab.add((e["name"], levels, fit),
                                  {"Dungeon": (low, e["name"].lower()),
                                   "Levels": (low, high), "Fit": (len(now), len(soon))},
                                  tags=(colour,))
            dungeon_rows[iid] = e
            if e["name"] == (requested or dungeon_state["picked"]):
                pick_iid = iid
            shown_rows += 1
        if not dungeon_tab.last_sort:
            dungeon_tab.sort("Levels", toggle=False)
        else:
            dungeon_tab.resort()
        j = the_journal()
        dungeon_note.configure(text="%d %s%s" % (
            shown_rows, "raids" if raids else "dungeons", "" if j else "   ·   install the Dungeon Journal addon for "
            "bosses, quests and maps"))
        if pick_iid:
            dungeon_tab.tree.selection_set(pick_iid)
            show_dungeon(dungeon_rows[pick_iid], keep=True)
        elif dungeon_rows:
            first = dungeon_tab.tree.get_children()[0]
            dungeon_tab.tree.selection_set(first)
            show_dungeon(dungeon_rows[first])
        else:
            save_strategy()
            run_notes.save()
            app.map_follow.select("instance", None)
            boss_card.clear()
            dungeon_state.update(picked=None, boss=None, quest=None)
            strategy_bar.cancel()
            strategy_bar.pack_forget()
            dj_pages.pack_forget()
            dj_title.configure(text="No matching dungeons" if entries else "Dungeon data unavailable")
            dj_sub.configure(text="Clear the search or widen the level filter." if entries else
                             "Install ForeverDungeonJournal or enable the AtlasLoot and Questie data.")
            dj_band.delete("all")

    dungeon_tab.tree.tag_configure("fit-in", foreground=theme.GOOD)
    dungeon_tab.tree.tag_configure("fit-enter", foreground=theme.GOLD)
    dungeon_tab.tree.tag_configure("fit-above", foreground=theme.DIM)
    dungeon_tab.tree.tag_configure("fit-low", foreground=theme.BAD)

    def dungeon_tab_shown(_event=None):
        try:
            selected = notebook.select()
            if selected not in (str(dungeon_frame), str(raid_frame)):
                return
            raids = selected == str(raid_frame)
            if raids != dungeon_state.get("raids", False):
                save_strategy()
                run_notes.save()
                dungeon_state["raids"] = raids
                dungeon_state["picked"] = None
                instance_body.pack_forget()
                instance_body.pack(in_=raid_frame if raids else dungeon_frame, fill="both", expand=True)
                instance_body.lift()
                level_filter.state(["disabled"] if raids else ["!disabled"])
                dj_pages.tab(dj_over_box, text="Readiness" if raids else "Overview")
                dj_pages.select(dj_over_box)
                dj_search.set("")
                index_label.configure(text="Find a raid" if raids else "Find a dungeon")
                dungeon_state["dirty"] = True
            who = app.current_character(dungeon_state.get("person_key"), EVERYONE)
            if sync_dungeon_scores() or dungeon_state["dirty"] or (who and who != dj_who.get()):
                fill_dungeons(True)
        except tk.TclError:
            pass
    notebook.bind("<<NotebookTabChanged>>", dungeon_tab_shown, add="+")

    def dungeon_hook(_who):
        dungeon_state["dirty"] = True
        dungeon_tab_shown()
    upgrade_hooks.append(dungeon_hook)

    def on_dj_who(_event=None):
        selection = dj_roster.curselection()
        if selection and selection[0] < len(dj_names):
            who = dj_names[selection[0]]
            key = EVERYONE if who == EVERYONE else app.char_key(who)
            if who != EVERYONE:
                app.choose_character(who)
            if key != dungeon_state.get("person_key"):
                dungeon_state["person_key"] = key
                fill_dungeons(True)
    dj_roster.bind("<<ListboxSelect>>", on_dj_who)
    dj_search.trace_add("write", lambda *_: fill_dungeons(True))

    def picked_entry():
        name = dungeon_state["picked"]
        return next((e for e in dungeon_rows.values() if e["name"] == name), None)

    def show_dungeon(e, keep=False):
        """Fill every page for dungeon entry `e`."""
        if not keep or dungeon_state["picked"] != e["name"]:
            dungeon_state["boss"] = dungeon_state["quest"] = None
        run_notes.save()
        if not dj_pages.winfo_manager():
            dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))
        changed = dungeon_state["picked"] != e["name"]
        dungeon_state["picked"] = e["name"]
        app.map_follow.select("instance", e["name"])
        enter, low, high = e["levels"]
        dj_title.configure(text=e["name"])
        sub = ("Level %d" % low) if low == high else "Recommended %d–%d" % (low, high)
        if enter < low:
            sub += ", can enter from %d" % enter
        if e["fdj"] and e["fdj"]["location"]:
            sub += "   ·   " + e["fdj"]["location"]
        if e.get("raid"):
            sub += "   ·   %d players" % e["size"]
        if e["forever"]:
            sub += "   ·   a Forever dungeon"
        who = dj_who.get()
        if who in app.by_name:
            sub += "   ·   %s, level %d" % (who, app.by_name[who]["level"])
        dj_sub.configure(text=sub)
        draw_level_band()
        load_notes_for(e)
        show_overview(e)
        show_bosses(e)
        show_quests(e)
        if dj_pages.select() == str(prep_box):
            show_preparation(e)
        if changed:
            map_state["personal"] = None
            dj_edit.set(False)
            dj_floor.set("")
        show_map(e)
        check_loot(e)

    CAN_ENTER = "#6a5a24"          # the band from the entry level up to the recommended

    def draw_level_band(_event=None):
        dj_band.delete("all")
        entry = picked_entry()
        if not entry:
            return
        enter, low, high = entry["levels"]
        who = dj_who.get()
        level = app.by_name.get(who, {}).get("level")
        end = max(60, high, level or 1)
        left, right = app.px(14), max(app.px(90), dj_band.winfo_width() - app.px(16))
        y = app.px(19)
        def x(n):
            return left + (right - left) * (n - 1) / (end - 1)
        dj_band.create_line(left, y, right, y, fill=theme.BORDER, width=app.px(3))
        entry_shown = bool(enter and enter < low)
        if entry_shown:
            # Can enter from here, but it's below the recommended range.
            dj_band.create_line(x(enter), y, x(low), y, fill=CAN_ENTER, width=app.px(7))
            dj_band.create_line(x(enter), y - app.px(5), x(enter), y + app.px(5),
                                fill=theme.WARN, width=app.px(2))
        dj_band.create_line(x(low), y, max(x(low) + 2, x(high)), y,
                            fill=theme.GOOD, width=app.px(7))
        if level:
            dj_band.create_line(x(level), y - app.px(7), x(level), y + app.px(6),
                                fill=theme.GOLD, width=app.px(2))
        # Labels, most important first; one that would overlap a label
        # already placed tries the other side of the line, else is left out.
        labels = []
        if level:
            labels.append((level, "%s %d" % (who, level), theme.GOLD, "above"))
        if entry_shown:
            labels.append((enter, "enter %d" % enter, theme.WARN, "below"))
        labels.append((low, "min %d" % low, theme.GOOD, "below"))
        if high != low:
            labels.append((high, "max %d" % high, theme.GOOD, "below"))
        labels += [(1, "1", theme.DIM, "below"), (end, str(end), theme.DIM, "below")]
        placed = []
        for n, text, colour, side in labels:
            for where in (side, "below" if side == "above" else "above"):
                ty, anchor = (y + app.px(6), "n") if where == "below" else (y - app.px(6), "s")
                item = dj_band.create_text(x(n), ty, anchor=anchor, text=text,
                                           fill=colour, font=theme.font(-1))
                x1, y1, x2, y2 = dj_band.bbox(item)
                if x1 < 0:
                    dj_band.move(item, -x1, 0)
                elif x2 > dj_band.winfo_width():
                    dj_band.move(item, dj_band.winfo_width() - x2, 0)
                x1, y1, x2, y2 = dj_band.bbox(item)
                if any(x1 < b[2] + app.px(4) and b[0] < x2 + app.px(4) and y1 < b[3] and b[1] < y2
                       for b in placed):
                    dj_band.delete(item)
                    continue
                placed.append((x1, y1, x2, y2))
                break
    dj_band.bind("<Configure>", draw_level_band)

    def dungeon_picked(_event):
        selected = dungeon_tab.tree.selection()
        entry = dungeon_rows.get(selected[0]) if selected else None
        if not entry:
            app.map_follow.select("instance", None)
        elif entry["name"] != dungeon_state["picked"]:
            show_dungeon(entry)

    # Mouse, keyboard and programmatic selection share one path. Unlike a
    # detail link, picking an instance must not clear the drawer history.
    dungeon_tab.tree.bind("<<TreeviewSelect>>", dungeon_picked)

    # ---- the bosses and what they drop ----------------------------------------
    def bosses_of(e):
        """[{name, level, rare, trash, description, loot: [{id, name, slot}]}]."""
        if e["fdj"]:
            return [b for b in e["fdj"]["bosses"] if not b["hidden"]]
        if e["al"]:
            return [{"name": b["name"], "level": None, "rare": False, "trash": False,
                     "description": "", "loot": [{"id": i, "name": "", "slot": ""}
                                                 for i in b["items"]]}
                    for b in e["al"]["bosses"]]
        return []

    def reward_ids(e):
        if not e["fdj"]:
            return []
        return [r["id"] for q in e["fdj"]["quests"] for r in q["reward_items"]]

    def dungeon_sources(e, who, completed):
        drops = defaultdict(list)
        for boss in bosses_of(e):
            for item in boss["loot"]:
                if boss["name"] not in drops[item["id"]]:
                    drops[item["id"]].append(boss["name"])
        side = "Horde" if faction_of(who) == "H" else "Alliance"
        for quest in (e["fdj"] or {}).get("quests", ()):
            if (quest.get("unavailable") or quest.get("hidden") or quest["id"] in completed
                    or quest["faction"] not in ("Both", side)
                    or quest["classes"] and app.by_name[who]["class"] not in quest["classes"]):
                continue
            for item in quest["reward_items"]:
                drops[item["id"]].append(quest["name"])
        return drops

    def sync_dungeon_scores():
        """Forget scores made with another look-ahead, role or roster:
        True when they were thrown away."""
        prefs = app.load_raw_roles().get("_prefs") or {}
        signature = (app.levels_ahead(), tuple((app.char_key(w), app.role_for(w, app.by_name[w]["class"]),
                                            prefs.get(app.char_key(w)))
                                           for w in app.visible()))
        if signature != dungeon_state.get("score_inputs"):
            dungeon_state["score_inputs"] = signature
            dungeon_state["epoch"] = dungeon_state.get("epoch", 0) + 1
            dj_fits.clear()
            dj_later.clear()
            dj_scored.clear()
            loot_gains.clear()
            return True
        return False

    def score_request(name):
        return dungeon_state.get("epoch", 0), name

    def checking(name):
        return score_request(name) in dungeon_state.get("pending", ())

    def check_loot(e):
        """Score every drop and quest reward of the dungeon for each shown
        character (as Find upgrades would), in the background."""
        name = e["name"]
        sync_dungeon_scores()
        if name in dj_fits or not gearplan or checking(name):
            show_fit_note(e)
            return
        people = [w for w in app.visible() if can_enter(e, w) and
                  app.by_name[w]["level"] >= e["levels"][1] - 6]
        if not people:
            dj_fits[name] = {}
            show_fit_note(e)
            return
        ids = sorted({it["id"] for b in bosses_of(e) for it in b["loot"]} |
                     set(reward_ids(e)))
        request = score_request(name)
        dungeon_state.setdefault("pending", set()).add(request)
        dj_loot_note.configure(text="Checking the drops for %s..." % ", ".join(people))
        download = bool(wowhead and app.auto_var.get() and not app.fetching["busy"])
        if download:
            app.fetching["busy"] = True

        soon = app.levels_ahead()
        saved_prefs = app.load_raw_roles().get("_prefs") or {}
        prefs = {w: saved_prefs.get(app.char_key(w)) for w in people}
        roles = {w: app.role_for(w, app.by_name[w]["class"]) for w in people}
        gear_of = {w: app.equipment.get(w, {}).get("slots", {}) for w in people}
        worn_ids = sorted({it["item_id"] for g in gear_of.values() for it in g.values()})

        def work():
            fits, later, rows_of = {}, {}, {}
            try:
                plan = app.quest_planner()
                if plan is None:
                    raise RuntimeError("Questie's data could not be read")
                # Each character's own reward pool: quests of the other
                # faction, another class or already done are left out.
                sources = {w: dungeon_sources(e, w, plan.completed.get(w, ()))
                           for w in people}
                if download:
                    wowhead.prime(ids + worn_ids, with_icons=False)
                cache = wowhead.load_cache() if wowhead else {}
                # What they wear too: a worn item without stats isn't scored
                # as an empty slot.
                tips = {i: (cache.get(str(i)) or {}).get("lines") for i in ids + worn_ids}
                itemdb = app.item_db()
                source = [{"kind": "dungeon", "name": name, "boss": ""}]
                for who in people:
                    row = app.by_name[who]
                    found = {i: source for i in sources[who]}
                    gear = gear_of[who]
                    worn = {sid: it["item_id"] for sid, it in gear.items()}
                    links = {sid: it.get("link") for sid, it in gear.items()}
                    # Upgrades within the usual look-ahead; and, apart, the
                    # ones they can only wear later (by the dungeon's top level).
                    far = max(soon, e["levels"][2] - row["level"])
                    rows, _places, _cur = plan.upgrades(
                        row["class"], row["level"], roles[who], worn,
                        tips, found, ahead=far, itemdb=itemdb, links=links, prefs=prefs[who])
                    best, late = {}, {}
                    kept = rows_of.setdefault(who, {})
                    for r in rows:
                        if r["item"] not in found:
                            continue
                        r["dungeon_origins"] = sources[who][r["item"]]
                        kept.setdefault(r["item"], {})[r["slot_id"]] = r
                        # Moving the worn weapon to the other hand can beat
                        # either plain swap: count the best way to wear it.
                        gain = r["gain"]
                        req = (r.get("info") or {}).get("req") or 0
                        if req > row["level"] + soon:
                            if gain > late.get(r["item"], (0, 0))[0]:
                                late[r["item"]] = (gain, req)
                        else:
                            best[r["item"]] = max(best.get(r["item"], 0), gain)
                    fits[who], later[who] = best, late
            except Exception as err:
                errlog.note()
                app.callbacks.after(0, lambda err=err: done(None, err))
                return
            app.callbacks.after(0, lambda: done((fits, later, rows_of), None))

        def done(fits, err):
            if download:
                app.fetching["busy"] = False
                app.callbacks.after(0, app.drain_fetch_queue)
            dungeon_state["pending"].discard(request)
            if request != score_request(name):
                return
            if err is not None:
                if picked_entry() and picked_entry()["name"] == name:
                    dj_loot_note.configure(text="Could not check the drops: %s" % err)
                return
            fits, later, rows_of = fits
            dj_fits[name] = fits
            dj_later[name] = later
            dj_scored[name] = rows_of
            for who, best in fits.items():
                for item_id, gain in best.items():
                    loot_gains.setdefault(item_id, {})[who] = gain
            if wowhead:
                app.art["cache"] = wowhead.load_cache()
            if dungeon_state["picked"] == name:
                current = picked_entry()
                if current:
                    show_overview(current)
                    show_bosses(current)
                    show_quests(current)
                    show_fit_note(current)

        threading.Thread(target=work, daemon=True).start()

    def show_fit_note(e):
        if checking(e["name"]):
            return
        fits = dj_fits.get(e["name"])
        if fits is None:
            dj_loot_note.configure(text="")
        elif not fits:
            dj_loot_note.configure(text="Nobody shown is near its level.")
        else:
            selected = [w for w in dj_people() if w in fits]
            dj_loot_note.configure(text=("Scored for " + selected[0] if len(selected) == 1
                                   else "Scored for %d characters" % len(selected)))

    def gains_for(e, item_id):
        """[(who, gain)] best first, for the people the pages are for."""
        fits = dj_fits.get(e["name"]) or {}
        people = set(dj_people())
        return sorted(((w, g[item_id]) for w, g in fits.items()
                       if w in people and item_id in g), key=lambda t: -t[1])

    def gains_text(gains):
        return ", ".join("%s +%.1f" % (w, g) for w, g in gains)

    def later_for(e, item_id):
        """[(who, gain, level)] for those who can only wear it later."""
        later = dj_later.get(e["name"]) or {}
        people = set(dj_people())
        return sorted(((w, g[item_id][0], g[item_id][1]) for w, g in later.items()
                       if w in people and item_id in g), key=lambda t: t[2])

    def later_text(rows):
        return ", ".join("%s at %d (+%.1f)" % (w, lvl, g) for w, g, lvl in rows)

    def encounter_names(e):
        name = e["name"]
        listed = [b["name"] for b in bosses_of(e)]
        entry = note_entry(name)
        for data in entry.get("strategies", {}).values():
            listed.extend(data.get("bosses", {}))
        listed.extend((instanceref.default_strategy(name) or {}).get("bosses", {}))
        return strategies.boss_order(the_journal(), name, listed, {})

    def encounters(e):
        rows = {b["name"]: b for b in bosses_of(e)}
        for name in encounter_names(e):
            rows.setdefault(name, dict(name=name, level=None, rare=False, trash=False,
                                       description="", loot=[]))
        return rows

    def refresh_strategy_list(e, personal=False):
        name = e["name"]
        bosses = encounters(e)
        data = strategies.active(name, note_entry(name))
        routes = route_entry(name).get("routes", {}) if personal else None
        order = strategies.boss_order(the_journal(), name, bosses, routes,
                                      default_source.get() == "Estimated")
        values = []
        for i, boss in enumerate(order, 1):
            note = data.get("bosses", {}).get(boss)
            summary = strategies.summary(note)
            values.append((boss, (i, boss, summary), ("noted",) if note else ()))
        if values != dungeon_state.get("strategy_rows"):
            dungeon_state["strategy_rows"] = values
            boss_list.delete(*boss_list.get_children())
            for i, (_, cells, tags) in enumerate(values):
                boss_list.insert("", "end", iid=str(i), values=cells, tags=tags)
        for i, (boss, _, _) in enumerate(values):
            if boss == dungeon_state["boss"] and boss_list.selection() != (str(i),):
                boss_list.selection_set(str(i))
                boss_list.focus(str(i))
                boss_list.see(str(i))
        return {boss: (i, bosses[boss]) for i, boss in enumerate(order, 1)}

    def strategy_picked(_event):
        selected = boss_list.selection()
        if selected:
            name = dungeon_state["strategy_rows"][int(selected[0])][0]
            if name != dungeon_state["boss"]:
                pick_boss_from_map(name, strategy=True)

    boss_list.bind("<<TreeviewSelect>>", strategy_picked)

    def show_bosses(e):
        dj_boss_tab.clear()
        dj_boss_rows.clear()
        bosses = list(encounters(e).values())
        keep = None
        for n, b in enumerate(bosses, 1):
            useful = any(gains_for(e, it["id"]) for it in b["loot"])
            label = b["name"] + (" (rare)" if b["rare"] else "")
            tags = ("gain",) if useful else ("dim",) if b["rare"] or b["trash"] else ()
            iid = dj_boss_tab.add(("" if b["trash"] else str(n), label,
                                   b.get("level") or ""),
                                  {"#": n, "Boss": label.lower(),
                                   "Level": int(re.sub(r"\D", "", str(b.get("level")))
                                                or 0) if b.get("level") else 0},
                                  tags=tags)
            dj_boss_rows[iid] = b
            if b["name"] == dungeon_state["boss"]:
                keep = iid
        if keep is None and dj_boss_rows:
            keep = next(iter(dj_boss_rows))
        if keep:
            dj_boss_tab.tree.selection_set(keep)
            dungeon_state["boss"] = dj_boss_rows[keep]["name"]
        show_boss()

    dj_boss_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    dj_boss_tab.tree.tag_configure("dim", foreground=theme.DIM)

    def picked_boss():
        e = picked_entry()
        if not e:
            return None, None
        b = encounters(e).get(dungeon_state["boss"])
        return e, b

    def show_portrait(boss):
        j = the_journal()
        path = j.portrait_path(boss) if j and boss and not boss["trash"] else None
        photo = None
        if path and Image and ImageTk:
            if getattr(dj_portrait, "path", None) == path:
                photo = dj_portrait.photo
            else:
                try:
                    with Image.open(path) as image:
                        face = image.convert("RGBA")
                        face.thumbnail((app.px(96), app.px(96)), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(face)
                except (OSError, ValueError):
                    pass
        dj_portrait.photo = photo
        dj_portrait.path = path if photo else None
        label = boss["name"] if boss else ""
        if boss and not boss["trash"] and photo is None:
            label += "  ·  Portrait unavailable"
        dj_portrait.configure(image=photo or "", text=label)

    def show_boss():
        save_strategy()
        dj_loot_tab.clear()
        dj_loot_rows.clear()
        e, b = picked_boss()
        show_portrait(b)
        if not b:
            boss_card.clear()
            return
        for it in b["loot"]:
            gains = gains_for(e, it["id"])
            later = later_for(e, it["id"])
            if dj_useful_only.get() and not gains and not later:
                continue
            name = it.get("name") or app.item_name(it["id"])
            text = gains_text(gains)
            if later:
                text += ("; " if text else "") + "later: " + later_text(later)
            iid = dj_loot_tab.add((name, it.get("slot") or "", text),
                                  {"Item": name.lower(), "Slot": (it.get("slot") or "").lower(),
                                   "Upgrade for": gains[0][1] if gains else 0},
                                  tags=("gain",) if gains else ())
            dj_loot_rows[iid] = it["id"]
        if dj_loot_tab.last_sort:
            dj_loot_tab.resort()
        name_unknown_loot(it["id"] for it in b["loot"])
        name, boss = e["name"], b["name"]
        entry = note_entry(name)
        data = strategies.active(name, entry)
        key = entry["active_strategy"]
        others = strategies.also_has(name, entry, boss)
        hint = "   ·   Also in " + ", ".join(others) if others else ""
        cls = app.by_name.get(dj_who.get(), {}).get("class")
        role = strategies.viewer_role(cls, app.role_for(dj_who.get(), cls)) if cls else None
        fallback = app.settings.get("strategy_role")
        boss_card.show((name, key, boss), entry, data,
                       key == strategies.DEFAULT or bool(dungeon_state.get("notes_blocked")),
                       role, fallback if fallback in strategies.ROLES else "",
                       b.get("description"), hint)

    dj_loot_tab.tree.tag_configure("gain", foreground=theme.GOOD)

    def save_strategy():
        boss_card.save()

    def boss_picked(iid):
        if iid in dj_boss_rows:
            dj_boss_tab.tree.selection_set(iid)
            dungeon_state["boss"] = dj_boss_rows[iid]["name"]
            show_boss()
    dj_clicks.append((dj_boss_tab, boss_picked))
    def open_dj_item(e, item_id, origin, who=None):
        """A dungeon item as the Upgrades page shows it: compared with what the
        character it suits best (or `who`) wears; plain details otherwise."""
        if e and who is None:
            gains = gains_for(e, item_id)
            later = later_for(e, item_id)
            who = gains[0][0] if gains else later[0][0] if later else None
        if e and who:
            open_dj_upgrade(item_id, who, e["name"], origin)
        else:
            app.open_item(item_id)

    def name_unknown_loot(ids):
        """Raid loot from AtlasLoot comes without names: look up the ones no
        offline source knows (once each, when automatic downloads are on)."""
        asked = dungeon_state.setdefault("named", set())
        missing = [i for i in dict.fromkeys(ids)
                   if i not in asked and app.item_name(i) == "item %d" % i]
        if missing and wowhead and app.auto_var.get():
            asked.update(missing)
            app.run_fetch(missing, False, True)

    def rename_loot_rows():
        """After a Wowhead lookup: put the new names on the loot list."""
        for iid, item_id in dj_loot_rows.items():
            try:
                if dj_loot_tab.tree.set(iid, "Item").startswith("item "):
                    dj_loot_tab.tree.set(iid, "Item", app.item_name(item_id))
            except tk.TclError:
                pass

    def loot_picked(iid):
        if iid in dj_loot_rows:
            e, b = picked_boss()
            open_dj_item(e, dj_loot_rows[iid], b["name"] if b else "")
    dj_clicks.append((dj_loot_tab, loot_picked))

    # ---- Overview ---------------------------------------------------------------
    def show_overview(e):
        enter, low, high = e["levels"]
        parts = []
        if e["fdj"] and e["fdj"]["description"]:
            parts.append((e["fdj"]["description"] + "\n\n", ""))
        door = entrance_text(e)
        if door or (e["fdj"] and e["fdj"]["location"]):
            parts.append(("Entrance: ", "sub"))
            parts.append(("%s\n" % "  ·  ".join(
                x for x in ((e["fdj"] or {}).get("location"), door) if x), ""))
        bosses = bosses_of(e)
        named = [b for b in bosses if not b["trash"] and not b["rare"]]
        parts.append(("%d bosses" % len(named), "dim"))
        rares = [b for b in bosses if b["rare"]]
        if rares:
            parts.append((", %d rare" % len(rares), "dim"))
        if e["fdj"]:
            parts.append((", %d quests" % len(
                [q for q in e["fdj"]["quests"] if not q["hidden"]]), "dim"))
        parts.append(("\n", ""))

        who_list = dj_people()
        if e.get("raid"):
            parts.append(("\nReadiness\n", "sub"))
            plan = app.planner.get("obj")
            for who in who_list:
                parts.append(("%s · level %s\n" % (who, app.by_name[who]["level"]), ""))
                if e["raid"] == "ONYXIA":
                    completed = plan.completed.get(who, ()) if plan else ()
                    status = instanceref.amulet_status(app.bags.get(who), app.equipment.get(who), completed)
                    parts.append(("Drakefire Amulet: " + status + "\n", "dim"))
            if not any(b["loot"] for b in bosses):
                parts.append(("Raid loot data unavailable.\n", "dim"))
        for title, guide, url in instanceref.ITINERARIES.get(e["name"], ()):
            parts.extend([("\n" + title + "\n", "sub"), (guide + "\n", ""),
                          ("Source · reviewed " + instanceref.REVIEWED + "\n", "", ("url", url))])
        here = {w: standing_for(e, w) for w in who_list}
        now = sorted((w for w in who_list if here[w] == "in range"),
                     key=lambda w: -app.by_name[w]["level"])
        parts.append(("\nWho can go\n", "sub"))
        if not now:
            parts.append(("Nobody shown is in range.\n", "dim"))
        groups = defaultdict(list)
        for w in now:
            row = app.by_name[w]
            role = app.role_for(w, row["class"])
            groups[gearplan.group_role(role)].append((w, row, role))
        for kind in ("Tank", "Healer", "Damage"):
            if groups.get(kind):
                parts.append(("%s: " % kind, "sub"))
                for n, (w, row, role) in enumerate(groups[kind]):
                    if n:
                        parts.append((", ", ""))
                    parts.append((w, "", ("char", w)))
                    parts.append((" (%d %s, %s)" % (row["level"], row["class"], role),
                                  "dim"))
                parts.append(("\n", ""))
        if len(now) > 1 and not groups.get("Tank"):
            parts.append(("No tank among them (set roles on the Equipment tab).\n", "dim"))
        if len(now) > 1 and not groups.get("Healer"):
            parts.append(("No healer among them.\n", "dim"))
        for label, kind in (("Can enter, below its levels", "can enter"),
                            ("Above its levels", "above")):
            names = [w for w in who_list if here[w] == kind]
            if names:
                parts.append(("%s: %s\n" % (label, ", ".join(
                    "%s (%d)" % (w, app.by_name[w]["level"]) for w in names)), "dim"))
        barred = [w for w in who_list if not can_enter(e, w)]
        if barred:
            parts.append(("Can't go in (inside the other side's city): %s\n" %
                          ", ".join(barred), "dim"))

        dj_up.clear()
        dj_up_rows.clear()
        fits = dj_fits.get(e["name"])
        later = dj_later.get(e["name"], {})
        origins = defaultdict(list)
        local_names = {}
        for boss in bosses:
            for drop in boss["loot"]:
                if drop.get("name"):
                    local_names[drop["id"]] = drop["name"]
                if boss["name"] not in origins[drop["id"]]:
                    origins[drop["id"]].append(boss["name"])
        for quest in (e["fdj"] or {}).get("quests", ()):
            for reward in quest["reward_items"]:
                if reward.get("name"):
                    local_names[reward["id"]] = reward["name"]
                origins[reward["id"]].append(quest["name"])
        def origin_for(who, iid):
            slots = dj_scored.get(e["name"], {}).get(who, {}).get(iid, {})
            row = next(iter(slots.values()), {})
            return ", ".join(row.get("dungeon_origins", origins[iid]))

        ranked = []
        for who in who_list:
            for iid, gain in (fits or {}).get(who, {}).items():
                ranked.append((0, -gain, iid, who, "Within gear horizon"))
            for iid, (gain, level) in later.get(who, {}).items():
                ranked.append((1, -gain, iid, who, "Level %d" % level))
        ranked.sort()
        for late, neg, iid, who, when in ranked:
            name = local_names.get(iid) or app.item_name(iid)
            origin = origin_for(who, iid)
            row = dj_up.add((name, origin, who, "%.1f" % -neg, when),
                            {"Item": name.lower(), "Source": origin, "Character": who,
                             "Gain": -neg, "When": (late, when)})
            dj_up_rows[row] = (iid, who, e["name"], origin)
        if dj_up.last_sort:
            dj_up.resort()
        parts.append(("\nUpgrades\n", "sub"))
        if fits is None:
            summary = "Checking gear…" if checking(e["name"]) else "Gear not scored yet."
        elif not any(w in fits for w in who_list):
            summary = "No gear scores for this selection."
        elif not ranked:
            summary = "No scored upgrade for this selection."
        else:
            summary = "%d upgrade%s for %s." % (len(ranked), "" if len(ranked) == 1 else "s",
                      who_list[0] if len(who_list) == 1 else "the characters shown")
        dj_up.footer.configure(text=summary)
        parts.append((summary + "\n", ""))
        if ranked:
            for late, neg, iid, who, when in (ranked[:3] if len(who_list) == 1 else []):
                parts.append((local_names.get(iid) or app.item_name(iid), "",
                              ("call", lambda iid=iid, who=who: open_dj_upgrade(
                                  iid, who, e["name"], origin_for(who, iid)))))
                parts.append(("  +%.1f  ·  %s%s\n" % (-neg, origin_for(who, iid),
                              "  ·  " + when if late else ""), "dim"))
            parts.append(("View all upgrades\n", "", ("call", lambda: dj_pages.select(dj_up.frame))))
        own = strategies.active(e["name"], note_entry(e["name"]))
        parts.append(("\nStrategy · " + note_entry(e["name"])["active_strategy"] + "\n",
                      "link", ("call", lambda: dj_pages.select(strategy_page))))
        if own.get("general"):
            parts.append((own["general"].strip() + "\n", "note"))
        app.rich_text(dj_over, parts)

    dj_up.footer.pack(fill="x")
    dj_clicks.append((dj_up, lambda row: row in dj_up_rows and open_dj_upgrade(*dj_up_rows[row])))

    def open_dj_upgrade(item_id, who, dungeon, origin):
        """A dungeon upgrade beside what it would replace: both items' details,
        then the stat-by-stat comparison (as the Equipment tab's Compare). A
        weapon that suits either hand is compared with both, and the ways of
        wearing it (moving the worn weapon across too) are added up."""
        by_slot = (dj_scored.get(dungeon) or {}).get(who, {}).get(item_id)
        if not by_slot:
            app.open_item(item_id)               # not scored for them: plain details
            return
        slots = sorted(by_slot, key=lambda sid: (sid not in (16, 17), sid))
        if not any(sid in (16, 17) for sid in slots):
            slots = sorted(by_slot, key=lambda sid: -by_slot[sid]["gain"])[:1]
        top = max((by_slot[sid] for sid in slots), key=lambda r: r["gain"])
        gear = (app.equipment.get(who) or {}).get("slots", {})
        cached = (app.art["cache"] or {}).get(str(item_id)) or {}
        columns = []
        for sid in slots:
            r = by_slot[sid]
            worn = gear.get(sid)
            columns.append(
                ("Worn: %s" % (worn["name"] if worn else "(empty)"), r.get("replaces_info"),
                 r.get("base", 0), None, "Worn now", sid,
                 worn["item_id"] if worn else None, worn["quality"] if worn else None))
            columns.append(
                (app.item_name(item_id), r.get("info"), r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"],
                 origin, sid, item_id, cached.get("quality")))
        where = " or ".join("%+.1f directly in the %s" % (by_slot[sid].get("direct_gain", by_slot[sid]["gain"]), SLOT_NAMES.get(sid, "?"))
                            for sid in slots)
        intro = [("%s for %s\n" % (app.item_name(item_id), who), "head"),
                 ("%s points, from %s\n" % (where, dungeon), "dim"),
                 ("Not your preference · gain adjusted\n" if top.get("not_preferred") else "", "dim"),
                 ("\nThe upgrade: %s\n" % app.item_name(item_id), "sub")]
        intro += [(line + "\n", "") for line in app.item_lines(item_id, who)[1:]
                  if line and not line.startswith(("Upgrade for", "From:", "  "))]
        for sid in slots:
            worn = gear.get(sid)
            intro.append((("\nWorn now (%s): " % SLOT_NAMES.get(sid, "?")) if len(slots) > 1
                          else "\nWorn now: ", "sub"))
            if worn:
                intro.append((worn["name"], "", ("call", lambda sid=sid: app.open_worn(who, sid))))
                intro.append(("\n", ""))
                intro += [(line + "\n", "") for line in app.item_lines(worn["item_id"], who)[1:]
                          if line and "<Random enchantment>" not in line
                          and not line.startswith(("Upgrade for", "From:", "  "))]
                if " of " in worn["name"]:
                    intro.append(("Its random bonus is counted in the comparison below.\n", "dim"))
                if worn.get("enchant"):
                    intro.append(("Enchanted: %s\n" % (worn.get("enchant_name") or
                                  "enchant %d" % worn["enchant"]), "dim"))
            else:
                intro.append(("Nothing in this slot.\n", "dim"))
        hands = top.get("hands")
        if hands:
            mh, oh = gear.get(16), gear.get(17)
            intro.append(("\nWays to wear it\n", "sub"))
            now = hands[0]["total"] - hands[0].get("raw_gain", hands[0]["gain"])
            kept = {h["key"]: h for h in hands}
            now_off = kept["main"]["off"] if "main" in kept else now - kept["off"]["main"]
            intro.append(("Both hands' points added up, against %.1f now (%s %.1f + %s %.1f).\n" % (
                now, mh["name"] if mh else "empty main hand", now - now_off,
                oh["name"] if oh else "empty off hand", now_off), "dim"))
            for n, h in enumerate(hands):
                intro.append(("%s%s: %.1f + %.1f = %.1f (%+.1f)\n" % (
                    "Best: " if n == 0 else "", h["text"], h["main"], h["off"],
                    h["total"], h["gain"]),
                    "gain" if n == 0 and h["gain"] > 0 else "" if h["gain"] > 0 else "dim"))
        intro.append(("\nComparison\n", "sub"))
        row = app.by_name.get(who) or {}
        app.compare_view(who, columns, ("dj-compare", who, dungeon, item_id),
                     lambda: open_dj_upgrade(item_id, who, dungeon, origin),
                     app.role_for(who, row.get("class") or "Warrior"), intro,
                     panel_max=4)

    # ---- Quests -----------------------------------------------------------------
    def show_preparation(e):
        people = dj_people()
        if not e or not people:
            app.rich_text(prep_text, [("Choose an instance and a character.", "dim")])
            return
        who = app.current_character()
        render_preparation(prep_text, e, who if who in people else people[0])

    def open_prep(who, e):
        text = app.detail_window(("prep", who, e["name"]), "Prepare for " + e["name"],
                             lambda: open_prep(who, e))
        if text is not None:
            render_preparation(text, e, who, build=True)

    def render_preparation(text, e, who, build=False):
        import preparation
        import routeui
        row = app.by_name.get(who)
        plan = app.quest_planner()
        zx = app.quest_zone_xp()
        parts = [(f"{e['name']} · {who}\n", "head")]
        if not build:
            parts.append(("Choose a different character in the list on the left.\n", "dim"))
        if not row or zx is None or plan is None or not can_enter(e, who):
            parts.append(("This faction cannot enter." if not can_enter(e, who) else
                          "Preparation needs a character and QuestieDB quest data.", "bad"))
            app.rich_text(text, parts)
            return
        done = plan.completed.get(who, set())
        log = app.quest_logs.get(who, set())
        finished = {i for i, status in (app.quest_progress.get(who) or {}).items() if status == 1}
        view = zx.route_view(log, app.prof_rows.get(who), app.reps.get(who), row.get("known_spells"), app.factions)
        prep = preparation.guide(view, e, row, done, log, finished, app.bags.get(who), app.equipment.get(who))
        if build:
            journey = app.quest_journey(view, row, who)
            tasks = preparation.tasks(view, prep, row["level"], log, app.zone_pace())
            route = view.plan_route(row["class"], row["race"], row["level"], done, log,
                                    where=app.where_is(who), journey=journey, tasks=tasks)
            if tasks:
                parts.append(("Open outdoor steps · XP is for completing the quest. "
                              "After logout or /reload, press F5 for the next steps.\n", "dim"))
                routeui.stops(parts, route, journey, who in app.loaded.get("quest_partial", {}),
                              partial(app.open_outdoor, who=who))
            else:
                parts.append(("No open outdoor steps with known locations. Check the chains below.\n", "dim"))
        else:
            parts.append(("Build a prep route\n", "link", ("call", partial(open_prep, who, e))))
        parts.append(("\nKeys and items to bring\n", "sub"))
        if not prep["items"]:
            parts.append(("No key or quest item recorded for this run.\n", "dim"))
        for item, label, status in prep["items"]:
            parts.append((label, "", ("item", item)) if item else (label, ""))
            parts.append(("  " + status + "\n", "dim"))
        if e.get("raid") == "BARROW":
            parts.append(("Optional door · Check the shard and reputation requirements in game. "
                          "The second quest lists 2 Arcanite Bars, a Greater Eternal Essence "
                          "and an Intricate Filigree.\n", "dim"))
        if not prep["paths"]:
            parts.append(("\nNo applicable quest chains recorded.\n", "dim"))
        journal_quests = {q["id"]: q for q in (e.get("fdj") or {}).get("quests", ())}
        for target, steps in prep["paths"]:
            parts.append(("\n" + steps[-1][1] + "\n", "sub"))
            for i, name, state, either in steps:
                prefix = ("One of · " if either else "") + ("✓ " if state == "done" else "")
                parts.append((f"{prefix}{name}  #{i}", "", ("quest", i)))
                parts.append(("  " + state + "\n", "gain" if state in ("done", "available now") else "dim"))
                if i not in prep["actions"]:
                    continue
                action, spot = prep["actions"][i]
                if spot:
                    zone, x, y = spot[:3]
                    person = spot[3] if len(spot) > 3 else ""
                    label = view.zone_name(zone)
                    pin = (x, y, None, person or name, "Preparation")
                    parts.append(("    " + action + " · " + (person + ", " if person else "") +
                                  f"{label} {x:.0f},{y:.0f}  ", ""))
                    parts.append(("Map\n", "link", ("call", partial(app.open_outdoor, label, who=who, stop=pin))))
                elif action == "Inside instance":
                    parts.append(("    Continue inside the instance.\n", "dim"))
                else:
                    # Item drops such as The Unsent Letter have no outdoor giver.
                    hint = journal_quests.get(i, {}).get({"Pick up": "pickup", "Objective": "objective",
                                                          "Hand in": "turnin"}.get(action))
                    if hint:
                        parts.append(("    " + hint + "\n", "dim"))
                        continue
                    detail = view.db.quest_details(i, view.zones) or {}
                    places = detail.get("starts" if action == "Pick up" else "ends") or []
                    label = ", ".join(filter(None, places[0][2:4])) if places and action != "Objective" else ""
                    parts.append((f"    {action} · {label or 'location unconfirmed'} · no map pin\n", "dim"))
        app.rich_text(text, parts)

    def quest_state(q, who):
        """(status text, sort key, style) for one character."""
        plan = app.planner.get("obj")
        row = app.by_name.get(who) or {}
        done = plan.completed.get(who, set()) if plan else set()
        if q["id"] in done:
            return "done", 5, "dim"
        if q["id"] in (app.quest_logs.get(who) or ()):
            return "in the log", 0, "gain"
        side = "H" if faction_of(who) == "H" else "A"
        if q["faction"] in ("Alliance", "Horde") and q["faction"][0] != side:
            return None
        if q["classes"] and row.get("class") not in q["classes"]:
            return None
        if row.get("level", 0) < (q["requires"] or 0):
            return "needs level %d" % q["requires"], 3, "dim"
        zx = app.quest_zone_xp()
        info = (zx.info(q["id"]) or {}) if zx else {}
        if q.get("unavailable"):
            return "unavailable", 4, "dim"
        if not plan or who not in plan.completed:
            return "history unknown", 2, "dim"
        j = the_journal()
        lead = j.lead_in(q["id"]) if j else []
        pre = (info.get("pre_all") or [])
        either = (info.get("pre_any") or [])
        missing = [qid for qid in pre if qid not in done]
        if missing or (either and not any(qid in done for qid in either)):
            ids = missing or either
            first = (zx.info(ids[0]) or {}).get("name") or "Quest #%s" % ids[0]
            prefix = "Needs " if missing else "Needs one of "
            return prefix + first + (" +%d" % (len(ids)-1) if len(ids)>1 else ""), 2, "dim"
        pending = [step for step in lead if step["id"] not in done and not step.get("breadcrumb")]
        if pending and not (pre or either):
            step = pending[0]
            return "See lead-in: " + (step.get("name") or "#%s" % step["id"]), 2, "dim"
        if not info:
            return "eligibility unverified", 2, "dim"
        return "can take it", 1, "gain"

    def quests_of(e):
        """[{id, name, level, requires, faction, ...}]: the journal's quests,
        or Questie's dungeon quests without it."""
        if e["fdj"]:
            return [q for q in e["fdj"]["quests"] if not q["hidden"]]
        zx = app.quest_zone_xp()
        if zx is None:
            return []
        out, seen = [], set()
        for w in dj_people():
            row = app.by_name[w]
            plan = app.planner.get("obj")
            try:
                found = zx.dungeon_quests(e["al"]["name"] if e["al"] else e["name"],
                                          row["class"], row["race"], row["level"],
                                          plan.completed.get(w, set()) if plan else set(),
                                          also=e["key"])
            except Exception:
                errlog.note()
                found = []
            for qid, _state in found:
                if qid in seen:
                    continue
                seen.add(qid)
                info = zx.info(qid) or {}
                out.append({"id": qid, "name": info.get("name") or "quest %d" % qid,
                            "level": info.get("level") or 0, "requires": info.get("req") or 0,
                            "faction": "Both", "classes": None, "pickup": "", "turnin": "",
                            "objective": "", "note": "", "warning": "", "rewards": "",
                            "reward_items": [], "inside": False, "hidden": False})
        return out

    def show_quests(e):
        dj_quest_tab.clear()
        dj_quest_rows.clear()
        people = dj_people()
        keep = None
        for q in quests_of(e):
            states = [(w, quest_state(q, w)) for w in people]
            states = [(w, s) for w, s in states if s]
            if not states:
                continue
            if len(people) == 1:
                status = states[0][1][0]
            else:
                by = defaultdict(list)
                for w, s in states:
                    by[s[0]].append(w)
                status = "; ".join("%s: %s" % (k, ", ".join(v))
                                   for k, v in sorted(by.items(),
                                                      key=lambda t: _state_rank(t[0])))
            best = min(s[1] for _w, s in states)
            style = "gain" if best <= 1 else "dim"
            side = {"Alliance": "Alliance", "Horde": "Horde"}.get(q["faction"], "Both")
            iid = dj_quest_tab.add((q["name"], q["level"] or "", side, status),
                                   {"Quest": q["name"].lower(), "Level": q["level"] or 0,
                                    "Side": side, "Status": (best, status)},
                                   tags=(style,))
            dj_quest_rows[iid] = q
            if q["id"] == dungeon_state["quest"]:
                keep = iid
        if not dj_quest_tab.last_sort:
            dj_quest_tab.sort("Level", toggle=False)
        else:
            dj_quest_tab.resort()
        if keep is None and dj_quest_rows:
            keep = dj_quest_tab.tree.get_children()[0]
        if keep:
            dj_quest_tab.tree.selection_set(keep)
            show_dj_quest(dj_quest_rows[keep])
        else:
            app.rich_text(dj_quest_text, [("No quests here for %s." % (
                people[0] if len(people) == 1 else "the characters shown"), "dim")])

    def _state_rank(text):
        order = ("in the log", "can take it", "Needs ", "See lead-in", "needs level",
                 "done")
        return next((n for n, k in enumerate(order) if text.startswith(k)), 9)

    dj_quest_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    dj_quest_tab.tree.tag_configure("dim", foreground=theme.DIM)

    def show_dj_quest(q):
        dungeon_state["quest"] = q["id"]
        e = picked_entry()
        parts = [(q["name"], "head", ("quest", q["id"])), ("\n", "")]
        bits = []
        if q["level"]:
            bits.append("Level %d" % q["level"])
        if q["requires"]:
            bits.append("can start at %d" % q["requires"])
        if q["faction"] in ("Alliance", "Horde"):
            bits.append(q["faction"] + " only")
        if q["classes"]:
            bits.append(", ".join(q["classes"]) + " only")
        if bits:
            parts.append((", ".join(bits) + "\n", "dim"))
        zx = app.quest_zone_xp()
        info = (zx.info(q["id"]) or {}) if zx else {}
        j = the_journal()
        lead = j.lead_in(q["id"]) if j else []
        if lead or info.get("pre_all") or info.get("pre_any"):
            heading = ("Requires all · Questie" if info.get("pre_all") else
                       "Requires one of · Questie" if info.get("pre_any") else
                       "Lead-in · ForeverDungeonJournal")
            def jump_to_requirements():
                start = dj_quest_text.search(heading, "1.0", stopindex="end")
                if start:
                    dj_quest_text.yview(start)
            parts.append(("View prerequisites and lead-in\n", "", ("call", jump_to_requirements)))
        if q["objective"]:
            parts.append(("\n" + q["objective"] + "\n", ""))
        if q["pickup"]:
            parts.append(("\nPick it up: ", "sub"))
            parts.append((q["pickup"] + "\n", ""))
        if q["turnin"]:
            parts.append(("Hand it in: ", "sub"))
            parts.append((q["turnin"] + "\n", ""))
        if q["note"]:
            parts.append(("\n" + q["note"] + "\n", "dim"))
        if q["warning"]:
            parts.append((q["warning"] + "\n", "bad"))
        if q["reward_items"]:
            parts.append(("\n%s\n" % ("Choose one reward:" if q["choice"] else "Rewards:"),
                          "sub"))
            for r in q["reward_items"]:
                parts.append(("   ", ""))
                origin = "Quest: %s" % q["name"]
                parts.append((r["name"] or app.item_name(r["id"]), "",
                              ("call", lambda i=r["id"], o=origin: open_dj_item(e, i, o))))
                gains = gains_for(e, r["id"]) if e else []
                if gains:
                    parts.append(("  upgrade for ", "gain"))
                    for n, (w, g) in enumerate(gains):
                        parts.append((", " if n else "", "gain"))
                        parts.append(("%s +%.1f" % (w, g), "",
                                      ("call", lambda i=r["id"], o=origin, w=w:
                                       open_dj_item(e, i, o, w))))
                parts.append(("\n", ""))
        elif q["rewards"]:
            parts.append(("\nRewards: %s\n" % q["rewards"].replace("\n", ", "), "dim"))
        people = dj_people()
        for w in people:
            s = quest_state(q, w)
            if s:
                parts.append(("%s: " % w, "sub"))
                parts.append(("%s\n" % s[0], s[2]))
        for field, title in (("pre_all", "Requires all"), ("pre_any", "Requires one of")):
            ids = info.get(field) or ()
            if ids:
                parts.append(("\n%s · Questie\n" % title, "sub"))
                for qid in ids:
                    name = (zx.info(qid) or {}).get("name") or "Quest"
                    parts.append(("%s (#%s)\n" % (name, qid), "", ("quest", qid)))
        if lead:
            parts.append(("\nLead-in · ForeverDungeonJournal\n", "sub"))
            plan = app.planner.get("obj")
            who = people[0] if len(people) == 1 else None
            for n, step in enumerate(lead, 1):
                qid = step["id"]
                parts.append(("%d. %s (#%d)" % (n, step.get("name") or "Quest", qid),
                              "", ("quest", qid)))
                states = []
                if step.get("breadcrumb"):
                    states.append("optional lead")
                if step.get("itemStep"):
                    states.append("item step")
                if who:
                    if qid in (app.quest_logs.get(who) or {}):
                        states.append("in the log")
                    elif plan and who in plan.completed:
                        states.append("done" if qid in plan.completed[who] else "not recorded complete")
                    else:
                        states.append("history unknown")
                parts.append(("  ·  " + ", ".join(states) + "\n" if states else "\n", "dim"))
                for key, label in (("pickup", "Pick up"), ("objective", "Objective"), ("turnin", "Turn in")):
                    if isinstance(step.get(key), str) and step[key]:
                        parts.append(("    %s: %s\n" % (label, step[key]), ""))
        # The quests that lead to it, from Questie, for the first character
        # who hasn't done it.
        who = next((w for w in people if (quest_state(q, w) or ("done",))[0] != "done"),
                   people[0] if people else None)
        plan = app.planner.get("obj")
        if who and plan and not lead:
            chain = app.quest_chain(q["id"], who, plan.completed.get(who, set()),
                                app.quest_logs.get(who, set()))
            if chain:
                parts += chain
        app.rich_text(dj_quest_text, parts)

    def dj_quest_picked(iid):
        if iid in dj_quest_rows:
            dj_quest_tab.tree.selection_set(iid)
            show_dj_quest(dj_quest_rows[iid])
    dj_clicks.append((dj_quest_tab, dj_quest_picked))

    # ---- Map --------------------------------------------------------------------
    map_state = {"photo": None, "box": None, "floor": 1, "markers": []}

    def request_game_floors(j, name):
        requests = j.game_requests
        if not app.game_addons or name not in gamemaps.FLOORS or name in requests:
            return
        requests.add(name)    # avoid duplicate requests during resize

        def loaded(floors):
            if j is not dungeon_state.get("journal") or requests is not j.game_requests:
                return
            if map_source_pick.instate(["pressed"]) or variant_pick.instate(["pressed"]):
                app.callbacks.after(80, lambda: loaded(floors))
                return
            before = j.source(name)
            j.replace_game_floors(name, floors or [])
            map_state["key"] = None
            e = picked_entry()
            if e and e["name"] == name:
                if j.source(name) != before:
                    map_state["personal"] = None
                    dj_edit.set(False)
                    dj_floor.set("")
                show_map(e)

        reference = j.source_floors(name, "journal")
        app.request_map(lambda maps: maps.floors(name, reference), loaded)

    def show_map(e):
        j = the_journal()
        have = j.sources(e["name"]) if j else []
        map_source_pick.configure(values=[label for _key, label in have])
        used = j.source(e["name"]) if j else None
        keys = [key for key, _label in have]
        if used in keys:
            map_source_pick.current(keys.index(used))
        else:
            map_source_pick.set("")
        map_source_pick.configure(state="readonly" if have else "disabled")
        floors = j.floors(e["name"]) if j else []
        labels = []
        for n, f in enumerate(floors, 1):
            labels.append("Floor %d%s" % (n, ": " + f["label"] if f["label"] else ""))
        dj_floor_pick.configure(values=labels)
        strategy_floor.configure(values=labels, state="readonly" if labels else "disabled")
        if labels and dj_floor.get() not in labels:
            dj_floor.set(labels[0])
        if not labels:
            dj_floor.set("")
        draw_map()

    def current_floor():
        values = list(dj_floor_pick.cget("values") or ())
        try:
            return values.index(dj_floor.get()) + 1
        except ValueError:
            return 1

    def own_route(name, floor):
        routes = route_entry(name).get("routes") or {}
        return routes.get(str(floor))

    def select_route_step(_event):
        steps = map_state.get("steps", ())
        index = route_step.current()
        if 0 <= index < len(steps):
            leg = steps[index]
            map_state["step"] = index
            if leg["floor"] > len(dj_floor_pick.cget("values")):
                return
            dj_floor_pick.current(leg["floor"] - 1)
            draw_map()

    route_step.bind("<<ComboboxSelected>>", select_route_step)
    trace_jobs = set()

    def estimate_route(j, name, floor):
        key = name, floor, j.source(name)
        if key in j._routes:
            return j._routes[key]
        # Snapshot both inputs on Tk. A late Game load or a source change
        # must not mix one picture's grid with another picture's stops.
        img = j.floor_image(name, floor)
        job = j, key, id(img)
        if job not in trace_jobs:
            suggested = j.stops(name, floor)
            recorded = routeorder.recorded(name, key[2], floor, suggested)
            if recorded:
                j._routes[key] = recorded
                return recorded
            points = [(x, y) for x, y, _ in suggested]
            if len(points) < 2:
                j._routes[key] = []
                return []
            trace_jobs.add(job)

            def worker():
                try:
                    legs = journal.trace(journal.build_grid(img), points)
                except Exception:
                    errlog.note()
                    legs = []
                app.callbacks.after(0, finished, legs)

            def finished(legs):
                trace_jobs.discard(job)
                if j._images.get(key) is not img:
                    return  # invalidated by a cache rebuild
                j._routes[key] = legs
                if (j is the_journal() and dungeon_state["picked"] == name and
                        current_floor() == floor and j.source(name) == key[2]):
                    draw_map()

            threading.Thread(target=worker, daemon=True).start()
        return []

    def draw_map(_event=None):
        planning = dj_pages.select() == str(strategy_page)
        canvas = strategy_map if planning else dj_map
        if (not planning and dj_pages.select() != str(dj_map_page)) or not canvas.winfo_ismapped():
            return
        canvas.delete("all")
        canvas.floor_box = canvas.floor_image = None
        canvas.coords_label.configure(text="")
        canvas.coords_label.button.state(["disabled"])
        variant_pick.set("")
        variant_pick.configure(values=())
        map_state["box"] = None
        route_text.configure(text="")
        route_step.configure(values=())
        route_step.set("")
        route_step.pack_forget()
        map_state["markers"] = []
        e = picked_entry()
        j = the_journal()
        if e and j:
            request_game_floors(j, e["name"])
        own_pic = bool(e and journal.own_picture(HERE, e["name"]))
        source = j.source(e["name"]) if e and j else None
        status = ""
        if e and j and source != "game" and j.wants_game(e["name"]):
            name = e["name"]
            loading = app.game_addons and name in gamemaps.FLOORS and name not in j.game_floors
            status = "Loading Game map…" if loading else "Game map unavailable."
            if source:
                status += " Showing %s." % dict(j.SOURCES)[source]
        map_status.configure(text=status)
        if source == "journal":
            default_source_pick.pack(side="left", after=dj_floor_pick)
        else:
            default_source_pick.pack_forget()
        if e and j:
            picture_button.configure(text="Change picture…" if own_pic else "Use a picture…")
            picture_button.pack(side="right")
        else:
            picture_button.pack_forget()
        if own_pic and source == "own":
            unpicture_button.pack(side="right", padx=(0, 4))
        else:
            unpicture_button.pack_forget()
        if planning and e:
            ordered = refresh_strategy_list(e, selected_personal(e))
            strategy_source.configure(text="No interior map")
        if not e or not j or (not e["fdj"] and not j.floors(e["name"])):
            for control in (edit_button, dj_reset, route_export):
                control.state(["disabled"])
            default_source_pick.configure(state="disabled")
            dj_edit.set(False)
            dj_legend.configure(text="")
            dj_map_note.configure(text="")
            canvas.create_text(20, 20, anchor="nw", fill=theme.DIM, font=theme.font(1),
                               text="Maps come from the Dungeon Journal addon."
                               if not j else "The Dungeon Journal has no map of this "
                               "dungeon.")
            return
        entry_notes = route_entry(e["name"])
        active = entry_notes.get("active_route", "My route")
        names = sorted(dungeonshare.variants(entry_notes), key=str.casefold)
        personal = map_state.get("personal") == (e["name"], map_source(e["name"]), active) and active in names
        floor = current_floor()
        steps = j.itinerary(e["name"]) if source == "journal" else []
        authored = [s for s in steps if s["floor"] == floor]
        forced = default_source.get() == "Estimated"
        default_label = routeorder.label(authored, forced)
        if planning:
            label = dict(j.SOURCES).get(source, "No interior map")
            route = active if personal else default_label
            credit = "  ·  " + journal.ATLAS_CREDIT if source == "atlas" else ""
            strategy_source.configure(text=f"{label}  ·  {route}{credit}", wraplength=max(150, floor_bar.winfo_width() - 340))
        empty_picture = source == "own" and not names
        variant_pick.configure(values=["Draw your route" if empty_picture else default_label]
                               + ["Personal: " + n for n in names],
                               state="disabled" if empty_picture else "readonly")
        variant_pick.current(names.index(active) + 1 if personal else 0)
        route_export.state(["!disabled"] if personal and any(entry_notes.get("routes", {}).values()) else ["disabled"])
        edit_button.state(["!disabled"] if personal or empty_picture else ["disabled"])
        default_source_pick.configure(state="disabled" if personal or source != "journal"
                                      else "readonly")
        if not personal:
            dj_edit.set(False)

        if not j.floors(e["name"]):
            edit_button.state(["disabled"])
            dj_edit.set(False)
            dj_map_note.configure(text="Interior floor map unavailable. Use Entrance map to see the outdoor approach.")
            dj_reset.state(["disabled"])
            dj_legend.configure(text="")
            canvas_text = ("The Dungeon Journal has no interior map of this %s. If you have a "
                           "picture of one (a map from a guide or wiki, saved to your computer), "
                           "choose Use a picture… to show it here and draw your own routes on it."
                           % ("raid" if e.get("raid") else "dungeon"))
            itinerary = instanceref.ITINERARIES.get(e["name"], ())
            if itinerary:
                canvas_text += "\n\n" + "\n\n".join(title + "\n" + guide for title, guide, _ in itinerary)
            canvas.create_text(12, 12, anchor="nw", fill=theme.TEXT, width=max(150, canvas.winfo_width()-24),
                               font=theme.font(1), text=canvas_text)
            return
        img = j.floor_image(e["name"], floor) if Image else None
        cw, ch = max(50, canvas.winfo_width()), max(50, canvas.winfo_height())
        if img is None:
            canvas.create_text(20, 20, anchor="nw", fill=theme.DIM, font=theme.font(1),
                               text="No picture of this floor%s." % (
                                   "" if Image else " (needs Pillow)"))
            box = (0, 0, cw, ch)
        else:
            scale = min(cw / img.width, ch / img.height)
            w, h = max(1, int(img.width * scale)), max(1, int(img.height * scale))
            key = (e["name"], source, floor, w, h)
            if map_state.get("key") != key:
                map_state["photo"] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
                map_state["key"] = key
            x0, y0 = (cw - w) // 2, (ch - h) // 2
            canvas.create_image(x0, y0, anchor="nw", image=map_state["photo"])
            box = (x0, y0, w, h)
        map_state["box"] = box if img else None
        if Image:
            # Some Journal floors supply positions without artwork. Preserve
            # that vector view without enabling route editing on a blank floor.
            canvas.floor_box = box
            canvas.floor_image = img or Image.new("RGB", box[2:], theme.PANEL)
            canvas.floor_title = f"{e['name']}  ·  Floor {floor}"
            canvas.coords_label.button.state(["!disabled"])
        x0, y0, w, h = box

        def at(x, y):
            return x0 + x * w, y0 + y * h

        m = j.markers(e["name"], floor)
        own = own_route(e["name"], floor)
        show_own = personal
        use_authored = not personal and not forced and authored
        stops = [tuple(p) for p in own] if own and show_own else None
        if use_authored and steps:
            labels = ["%d. Floor %d - %s" % (i, s["floor"], s.get("boss") or s.get("spot")
                      or ("To floor %s" % s["to"] if s.get("to") else "Waypoint"))
                      for i, s in enumerate(steps, 1)]
            route_step.pack(fill="x", before=variant_bar)
            route_step.configure(values=labels)
            index = map_state.get("step", 0)
            if not 0 <= index < len(steps) or steps[index]["floor"] != floor:
                index = next((i for i, s in enumerate(steps) if s["floor"] == floor), -1)
            if index >= 0:
                route_step.current(index)
                route_text.configure(text=steps[index]["instruction"])
        map_state["steps"] = steps
        if stops:
            # Your own route goes straight from stop to stop: you place as
            # many as the way needs.
            legs = [([a, b], True) for a, b in zip(stops, stops[1:])]
        elif show_own or source == "own" or (source == "game" and not m):
            legs = []
        elif use_authored:
            legs = [(s["points"], True) for s in authored if not s.get("teleport")]
        else:
            legs = estimate_route(j, e["name"], floor) if img else []
        r = app.px(3)
        enabled = maplayers.layers(app.settings, "instance")
        pins = strategies.map_bosses(j, e["name"], floor) if planning else m.get("bosses")
        legs, transitions, ent, pins = maplayers.floor_layers(enabled, m, legs, pins)
        for pts, ok in legs:
            flat = [c for p in pts for c in at(*p)]
            if len(flat) >= 4:
                canvas.create_line(*flat, fill="#000000", width=app.px(6), capstyle="round",
                                   joinstyle="round")
                canvas.create_line(*flat, fill="#38e1ff", width=app.px(3), capstyle="round",
                                   joinstyle="round", arrow="last",
                                   arrowshape=(app.px(10), app.px(12), app.px(5)),
                                   dash=() if ok else (app.px(6), app.px(4)))
        if "route" in enabled and stops and not planning and dj_edit.get():
            for n, (x, y) in enumerate(stops, 1):
                cx, cy = at(x, y)
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#38e1ff",
                                   outline="#000000")
        legend = []
        for t in transitions:
            if t["floor"] == floor:
                cx, cy = at(t["x"], t["y"])
                canvas.create_rectangle(cx - app.px(7), cy - app.px(7), cx + app.px(7), cy + app.px(7),
                                        fill="#e0b000", outline="#000000")
                canvas.create_text(cx, cy, text=str(t["to"]), fill="#000000",
                                   font=theme.font(-1, True))
        if ent and ent["floor"] == floor:
            cx, cy = at(ent["x"], ent["y"])
            canvas.create_oval(cx - app.px(8), cy - app.px(8), cx + app.px(8), cy + app.px(8),
                               fill="#2fbf3a", outline="#000000", width=2)
        if planning:
            bosses = ordered
        else:
            cards = encounters(e)
            order = cards if personal else strategies.boss_order(j, e["name"], cards, estimated=forced)
            bosses = {name: (i, cards[name]) for i, name in enumerate(order, 1)}
        for spot in pins:
            if spot["floor"] != floor:
                continue
            n, b = bosses.get(spot.get("name"), (None, None))
            cx, cy = at(spot["x"], spot["y"])
            rare = bool(b and b["rare"])
            useful = bool(b and any(gains_for(e, it["id"]) for it in b["loot"]))
            selected = planning and spot.get("name") == dungeon_state["boss"]
            size = app.px(12 if selected else 10)
            if planning:
                size = min(size, max(6, int(h / 28)) + (2 if selected else 0))
            tag = "boss%d" % len(map_state["markers"])
            canvas.create_oval(cx - size, cy - size, cx + size, cy + size,
                               fill="#7a7a7a" if rare else "#c4271f",
                               outline=theme.GOLD if selected else theme.GOOD if useful else "#000000",
                               width=3 if useful or selected else 2, tags=(tag,))
            canvas.create_text(cx, cy, text=str(n or "?"), fill="#ffffff",
                               font=theme.font(-1, True), tags=(tag,))
            map_state["markers"].append(spot.get("name"))
            canvas.tag_bind(tag, "<Button-1>",
                            lambda ev, name=spot.get("name"): pick_boss_from_map(name, planning))
            canvas.tag_bind(tag, "<Enter>", lambda ev, name=spot.get("name"), b=b: (
                canvas.configure(cursor="hand2"),
                app.show_tip(ev, [name or "?"] + ([b["level"] and "Level %s" % b["level"]]
                                              if b and b.get("level") else []) +
                         (["Upgrades here for " + ", ".join(sorted({
                             w for it in b["loot"] for w, _g in gains_for(e, it["id"])}))]
                          if b and any(gains_for(e, it["id"]) for it in b["loot"])
                          else []))))
            canvas.tag_bind(tag, "<Leave>", lambda ev: (canvas.configure(cursor=""),
                                                        app.hide_tip()))
            if "%s %s" % (n or "?", spot.get("name") or "?") not in legend:
                legend.append("%s %s" % (n or "?", spot.get("name") or "?"))
        floor_info = j.floors(e["name"])[floor - 1] if 1 <= floor <= len(j.floors(e["name"])) else {}
        if floor_info.get("atlas"):
            # The numbers are drawn on the Atlas picture itself: name them.
            legend = [f"{label} {name}".strip() for label, name in
                      journal.atlas_rows(floor_info.get("legend") or [])]
            dj_legend.configure(text=journal.ATLAS_CREDIT + "\n" + "   ".join(legend))
        else:
            dj_legend.configure(text="   ".join(sorted(legend, key=lambda t: (not t.split()[0].isdigit(), int(t.split()[0]) if t.split()[0].isdigit() else 0))))
        if "route" not in enabled:
            dj_map_note.configure(text="Route hidden · enable it in Layers.")
        elif use_authored:
            dj_map_note.configure(text="Journal route" if authored else "No authored path on this floor.")
        elif source == "own" and not personal:
            dj_map_note.configure(text="Draw your route. Tick Draw my own route." if empty_picture else
                                  "Select a personal route or choose New route.")
        elif source == "game" and not show_own and not m:
            dj_map_note.configure(text="No matching Journal floor for suggested stops. Choose New route to draw.")
        elif source == "game" and not show_own and len(j.stops(e["name"], floor)) < 2:
            dj_map_note.configure(text="Fewer than two suggested stops on this floor. Choose New route to draw.")
        elif show_own and not stops:
            dj_map_note.configure(text="Click the map to begin." if dj_edit.get() else "No drawn stops on this floor.")
        elif stops:
            dj_map_note.configure(text="Your route (%d stops)." % len(own) +
                                  ("  Click to add a stop, right-click to take the last "
                                   "off." if dj_edit.get() else ""))
        else:
            missing = sum(1 for _p, ok in legs if not ok)
            dj_map_note.configure(text=(
                "Tracing suggested route…" if img and not legs and (e["name"], floor, source) not in j._routes else
                "No suggested route on this floor." if not legs else
                "Estimated loop using recorded turns." if e["name"] == routeorder.SITE and
                routeorder.recorded(e["name"], source, floor, j.stops(e["name"], floor)) else
                "Suggested route, traced from the picture%s." % (
                    ". Dashed lines mark untraced legs" if missing else "")))
        dj_reset.state(["!disabled"] if personal and own else ["disabled"])

    def map_point(event):
        box = map_state.get("box")
        if not box:
            return None
        x0, y0, w, h = box
        x, y = (event.x - x0) / w, (event.y - y0) / h
        if 0 <= x <= 1 and 0 <= y <= 1:
            return (round(x, 4), round(y, 4))
        return None

    def map_click(event):
        if not dj_edit.get():
            return
        e = picked_entry()
        p = map_point(event)
        if not e or not p or not selected_personal(e):
            return
        routes = route_entry(e["name"]).setdefault("routes", {})
        routes.setdefault(str(current_floor()), []).append(list(p))
        save_notes_soon()
        draw_map()

    def map_undo(_event=None):
        e = picked_entry()
        if not e or not dj_edit.get() or not selected_personal(e):
            return
        routes = route_entry(e["name"]).get("routes") or {}
        stops = routes.get(str(current_floor()))
        if stops:
            stops.pop()
            save_notes_soon()
            draw_map()

    def main_personal(e):
        """Is a route of your own picked on the instance's main map (the one
        strategy files carry routes for)?"""
        j = the_journal()
        return bool(j) and map_state.get("personal") == (
            e["name"], j.main_source(e["name"]),
            note_entry(e["name"]).get("active_route", "My route"))

    def selected_personal(e):
        return map_state.get("personal") == (e["name"], map_source(e["name"]),
                                             route_entry(e["name"]).get("active_route", "My route"))

    def reset_route():
        e = picked_entry()
        if not e or not selected_personal(e) or not messagebox.askyesno(
                "Clear this floor", "Remove the drawn stops on this floor of the selected route?", parent=app.root):
            return
        routes = route_entry(e["name"]).get("routes") or {}
        routes.pop(str(current_floor()), None)
        save_notes_soon()
        draw_map()

    def pick_boss_from_map(name, strategy=False):
        e = picked_entry()
        if not e or not name or (not strategy and dj_edit.get()):
            return
        dungeon_state["boss"] = name
        show_bosses(e)
        if strategy:
            j = the_journal()
            if j:
                floors = [i for i in range(1, len(j.floors(e["name"])) + 1)
                          if any(p["name"] == name for p in strategies.map_bosses(j, e["name"], i))]
                if floors and current_floor() not in floors:
                    strategy_floor.current(floors[0] - 1)
            draw_map()
        else:
            dj_pages.select(dj_boss_page)

    strategy_map.bind("<Map>", lambda _: app.callbacks.after_idle(draw_map))
    strategy_map.bind("<Configure>", lambda _: app.callbacks.after_idle(draw_map))
    dj_map.bind("<Map>", lambda _: app.callbacks.after_idle(draw_map))
    dj_map.bind("<Button-1>", map_click, add="+")
    dj_map.bind("<Button-3>", map_undo)
    dj_map.bind("<Configure>", lambda e: (map_state.get("after") and
                                          app.callbacks.after_cancel(map_state["after"]),
                                          map_state.__setitem__(
                                              "after", app.callbacks.after(150, draw_map))))
    dj_floor_pick.bind("<<ComboboxSelected>>", draw_map)

    # ---- Notes ------------------------------------------------------------------
    def strategy_floors(entry):
        j = the_journal()
        return j.floors(entry["name"], j.main_source(entry["name"])) if j else []

    def check_export_path(path):
        from pathlib import Path
        if Path(path).resolve() == (Path(HERE) / journal.NOTES_FILE).resolve():
            raise ValueError("Choose an export file other than dungeon-notes.json.")

    def exchange_route(export):
        e = picked_entry()
        if not e:
            return
        name = e["name"]
        own = route_entry(name)
        j = the_journal()
        source = j.source(name) if j else None
        pending = j and name in j.game_requests and name not in j.game_floors
        floors = j.floors(name) if j else []
        filters = [("Map route", "*.route.json"), ("JSON", "*.json")]
        try:
            if export:
                if not selected_personal(e):
                    return
                doc = dungeonshare.pack_route(name, own, floors)
                path = filedialog.asksaveasfilename(parent=app.root, filetypes=filters, defaultextension=".route.json",
                    initialfile=re.sub(r"[^\w -]", "", name + " " + doc["name"]) + ".route.json")
                if path:
                    check_export_path(path)
                    dungeonshare.write(path, doc, dungeonshare.validate_route)
                return
            path = filedialog.askopenfilename(parent=app.root, title="Import a named map route", filetypes=filters)
            if not path:
                return
            if not flush_notes():
                messagebox.showerror("Import route", "Save your current edits before importing.", parent=app.root)
                return
            doc = dungeonshare.read(path, dungeonshare.validate_route)
            entry, label = dungeonshare.import_route(name, own, doc, floors)
            if not messagebox.askokcancel("Import map route", "%s: %s (%d floors). Your other routes and notes are kept."
                                          % (name, label, len(doc["routes"])), parent=app.root):
                return
            # The file picker can run Tk callbacks and finish a Game load.
            # Keep a confirmed import on the original, verified picture.
            updated = with_route_entry(name, source, entry)
            if source and pending and j.wants_game(name):
                updated[name]["map_source"] = source
            store_notes(updated)
            dungeon_state["notes"] = updated
            map_state["personal"] = (name, source, label)
            dj_edit.set(False)
            show_map(e)
        except (ValueError, OSError) as err:
            messagebox.showerror("Map route", str(err), parent=app.root)

    def apply_strategy(name, key, change):
        """Flush typed edits before staging a set change against the latest instance."""
        from copy import deepcopy
        e = picked_entry()
        if not e or e["name"] != name or note_entry(name)["active_strategy"] != key:
            raise ValueError("Selection changed. Choose the set again.")
        if not flush_notes():
            raise OSError("Could not save current edits. They are still open.")
        entry = deepcopy(note_entry(name))
        result = change(entry)
        route_label = None
        if result is not None:
            entry, route_label = result
        updated = dict(notes())
        updated[name] = entry
        try:
            store_notes(updated)
        except OSError:
            errlog.note()
            raise
        boss_card.clear()
        dungeon_state.update(notes=updated)
        load_notes_for(e)
        show_bosses(e)
        draw_map()
        show_overview(e)
        if route_label:
            j = the_journal()
            map_state["personal"] = (name, j.main_source(name) if j else None, route_label)
            dj_edit.set(False)
            draw_map()
            dungeon_note.configure(text="Route added on the main map: " + route_label)

    def export_strategy(notes_only=False):
        e = picked_entry()
        if not e:
            dungeon_note.configure(text="Select a dungeon or raid to export.")
            return
        save_strategy()
        run_notes.save()
        name = e["name"]
        own = note_entry(name)
        dj_pages.select(strategy_page)
        strategy_bar.cancel()
        try:
            floors = strategy_floors(e)
            include = not notes_only and main_personal(e)
            try:
                doc = dungeonshare.pack(name, own, floors, include_routes=include)
            except ValueError:
                if not include or not own.get("routes"):
                    raise
                dungeonshare.pack(name, own, floors, include_routes=False)
                strategy_bar.begin()
                row = strategy_bar.row()
                strategy_bar.buttons(row, "Export notes only", lambda: export_strategy(True))
                ttk.Label(row, text="The selected route cannot be exported.").pack(side="left")
                return
            title = name + " - " + doc["set"]
            filename = re.sub(r"[^\w -]", "", title) + ".strategy.json"

            def write_file(path):
                check_export_path(path)
                save_strategy()
                run_notes.save()
                current = picked_entry()
                if (not current or current["name"] != name or own is not note_entry(name)
                        or own["active_strategy"] != doc["set"]):
                    raise ValueError("Strategy changed. Start the export again.")
                current_doc = dungeonshare.pack(name, own, strategy_floors(current),
                                                include_routes=include and main_personal(current))
                dungeonshare.write(path, current_doc)
                strategy_bar.cancel()
                dungeon_note.configure(text="Exported " + title)

            strategy_bar.file_row(os.path.join(HERE, filename), write_file, export=True)
        except (OSError, ValueError) as err:
            strategy_bar.warn(str(err))

    def import_strategy():
        e = picked_entry()
        if not e:
            dungeon_note.configure(text="Select a destination dungeon or raid first.")
            return
        dj_pages.select(strategy_page)

        def preview(path):
            doc = dungeonshare.read(path)
            if doc["dungeon"] != e["name"]:
                raise ValueError("Select " + doc["dungeon"] + " to import this strategy.")
            strategy_bar.preview(doc, strategy_floors(e))

        strategy_bar.file_row("", preview)

    def load_notes_for(e):
        name = e["name"]
        entry = note_entry(name)
        key = strategies.prepare(name, entry, app.settings.get("first_strategy") == "Default")
        strategy_bar.display(name, entry)
        if dungeon_state.get("notes_blocked"):
            strategy_bar.warn(dungeon_state["notes_blocked"] + " Reopen after repair.")
        if not strategy_bar.winfo_manager():
            strategy_bar.pack(before=run_notes, fill="x", padx=8, pady=(4, 0))
        run_notes.load((name, key), strategies.active(name, entry),
                       key == strategies.DEFAULT or bool(dungeon_state.get("notes_blocked")),
                       strategy_bar.attribution)

    strategy_bar = StrategyBar(strategy_page.content, apply_strategy)

    def reset_dungeons():
        app.planner.pop("dungeon_quests", None)
        dungeon_state["epoch"] = dungeon_state.get("epoch", 0) + 1
        dungeon_state["journal_tried"] = False
        dungeon_state.pop("named", None)
        dungeon_state["journal"] = None

    app.snapshot.on_reset(reset_dungeons, view=True)
    for cache in (dj_fits, dj_later, dj_scored, loot_gains):
        app.snapshot.register_cache(cache, view=True)

    def refill_dungeons():
        flush_notes()                       # your notes aren't game data: kept
        fill_dungeons()

    def open_dungeon_named(name, raid=False):
        dungeon_only.set(False)
        if dj_search.get():
            dj_search.set("")
        notebook.select(raid_frame if raid else dungeon_frame)
        if raid != dungeon_state.get("raids", False):
            dungeon_tab_shown()
        # Let show_dungeon detect the change and reset the floor and route.
        dungeon_state["dirty"] = True
        fill_dungeons(True, requested=name)

    for raid in instanceref.RAIDS.values():
        app.commands.add("raid:" + raid[0], raid[0], partial(open_dungeon_named, raid[0], True),
                     aliases=("raid", "raids"))

    app.tab(notebook, dungeon_frame, "dungeons", refill_dungeons)
    app.tab(notebook, raid_frame, "raids", None)

    # Interfaces used by the other pages.
    app.EVERYONE = EVERYONE
    app.bosses_of = bosses_of
    app.can_enter = can_enter
    app.dj_boss_page = dj_boss_page
    app.dj_boss_tab = dj_boss_tab
    app.dj_clicks = dj_clicks
    app.dj_edit = dj_edit
    app.dj_floor = dj_floor
    app.dj_over_box = dj_over_box
    app.dj_pages = dj_pages
    app.dj_quest_tab = dj_quest_tab
    app.dj_who = dj_who
    app.dungeon_list = dungeon_list
    app.dungeon_state = dungeon_state
    app.faction_of = faction_of
    app.flush_notes = flush_notes
    app.map_state = map_state
    app.note_entry = note_entry
    app.notes = notes
    app.open_dungeon_named = open_dungeon_named
    app.open_prep = open_prep
    app.picked_entry = picked_entry
    app.rename_loot_rows = rename_loot_rows
    app.save_notes_soon = save_notes_soon
    app.show_bosses = show_bosses
    app.show_map = show_map
    app.sync_dungeon_scores = sync_dungeon_scores
    app.the_journal = the_journal
    app.upgrade_hooks = upgrade_hooks
