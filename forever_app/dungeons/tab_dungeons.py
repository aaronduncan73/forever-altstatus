"""The Dungeons and Raids tabs: one set of pages, and what other tabs may ask of them."""
from forever_app.dungeons import instanceref
from forever_app.window import theme, widgets
import tkinter as tk
from functools import partial
from tkinter import ttk
from forever_app.dungeons.dungeonadvice import DungeonAdvice
from forever_app.dungeons.dungeonloot import DungeonLoot
from forever_app.dungeons.dungeonquests import DungeonQuests
from forever_app.dungeons.dungeonroutes import DungeonRoutes
from forever_app.dungeons.dungeonindex import DungeonIndex
from forever_app.help import dungeonhelp
from forever_app.dungeons.dungeonnotes import DungeonNotes
from forever_app.dungeons.dungeonstrategy import DungeonStrategy


class DungeonTab:
    """Put the parts together. Each owns its page and what it knows; `dungeon_state` is what is picked."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.dungeon_state: dict = {"picked": None, "boss": None, "quest": None}
        self.dj_clicks = []                       # (table, show) wired up with on_click below
        self.book = DungeonNotes(self)
        self.index = DungeonIndex(self)
        self.advice = DungeonAdvice(self)
        self.loot = DungeonLoot(self)
        self.quests = DungeonQuests(self)
        self.strategy = DungeonStrategy(self)
        self.routes = DungeonRoutes(self)

    def build(self):
        """Lay the pages out in the order they are shown."""
        self._build_frame()
        self.index.build(self.dungeon_split)
        right = ttk.Frame(self.dungeon_split)
        self.dungeon_split.add(right, weight=3)
        self.app.layout.remember_split("dungeons", self.dungeon_split,
                                       lambda size: self.dungeon_split.sashpos(0, max(theme.dense(300), min(theme.dense(430), size // 3))),
                                       least=290)
        self.index.build_heading(right)
        self.dj_pages = ttk.Notebook(right, style="Pages.TNotebook")
        self.app.layout.keep_labels(self.dj_pages)
        self.dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))
        self.loot.build_overview()
        self.strategy.build()
        self.loot.build()
        self.quests.build()
        self.routes.build()
        dungeonhelp.add(self.app.help, self.dungeon_frame, self.raid_frame)
        self.strategy.connect()
        self.app.snapshot.on_reset(self.reset_dungeons, view=True)
        self._build_register()

    def _build_frame(self):
        # ---- Dungeons: a journal of every dungeon --------------------------------
        # Pick a dungeon on the left; the pages on the right show it: Overview
        # (levels, entrance, who can go), Strategy, Loot, Quests and Map.
        # The bosses, loot,
        # quests and maps come from the Dungeon Journal addon when it is
        # installed, read from it each time; without it, from AtlasLoot, the quest data and Atlas.
        self.dungeon_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.dungeon_frame, text="Dungeons")
        self.raid_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.raid_frame, text="Raids")
        self.instance_body = ttk.Frame(self.notebook)
        self.instance_body.pack(in_=self.dungeon_frame, fill="both", expand=True)
        self.instance_body.lift()
        dungeon_bar = ttk.Frame(self.instance_body)
        dungeon_bar.pack(side="top", fill="x", pady=(4, 2))
        self.export_button = ttk.Button(dungeon_bar, text="Export notes + route…", command=lambda: self.strategy.export_strategy())
        self.export_button.pack(side="right")
        ttk.Button(dungeon_bar, text="Import notes + route…", command=lambda: self.strategy.import_strategy()).pack(side="right", padx=6)
        entrance = widgets.map_button(dungeon_bar, "Entrance map", self.open_entrance)
        entrance.pack(side="left")
        self.dungeon_note = ttk.Label(dungeon_bar, anchor="w", padding=(6, 0))
        self.dungeon_note.pack(side="left", fill="x", expand=True)
        self.dungeon_split = ttk.PanedWindow(self.instance_body, orient="horizontal")
        self.dungeon_split.pack(side="top", fill="both", expand=True)

    def _build_register(self):
        for raid in instanceref.RAIDS.values():
            self.app.commands.add("raid:" + raid[0], raid[0], lambda name=raid[0]: self.app.links.open_dungeon(name, True),
                         aliases=("raid", "raids"))

        self.app.tab(self.notebook, self.dungeon_frame, self.refill_dungeons, ahead=False)
        self.app.tab(self.notebook, self.raid_frame, self.refill_dungeons, ahead=False, aliases=("lockout", "lockouts"))
        self.app.commands.add("preparation", "Preparation", self.open_instance_page, aliases=("prepare",))
        self.app.commands.add("large-map", "Large map", partial(self.open_instance_page, large=True),
                              aliases=("enlarge", "enlarge map", "floor map"))

    def bind_navigation(self, nav):
        for frame in (self.dungeon_frame, self.raid_frame):
            nav.visit(frame, lambda _who: self.index.dungeon_tab_shown())
            self.app.who.compares(frame, self.index.choose_person)
        for table, show in self.dj_clicks:
            local = table in (self.loot.dj_boss_tab, self.quests.dj_quest_tab)
            nav.on_click(table, show, new_trail=not local)
            if local:
                for key in ("Up", "Down", "Prior", "Next"):
                    table.tree.bind("<KeyRelease-%s>" % key,
                                    lambda ev, t=table, cb=show: cb(t.tree.focus())
                                    if not self.app.panel.nav["open"] and t.tree.focus() else None, add="+")
        for table in (self.index.dungeon_tab, self.loot.dj_boss_tab):
            table.context_menu()
        self.index.search_box.leads_to(self.index.dungeon_tab.keyboard)
        self.loot.dj_loot_tab.context_menu(lambda row: nav.item_menu(self.loot.dj_loot_rows[row]))
        self.loot.dj_up.context_menu(lambda row: nav.item_menu(self.loot.dj_up_rows[row][0]))
        self.quests.dj_quest_tab.context_menu(lambda row: nav.quest_menu(self.quests.dj_quest_rows[row]["id"]))

    def reveal_boss(self, entry, boss):
        if self.index.picked_entry():
            names = [b["name"] for b in self.loot.bosses_of(self.index.picked_entry())]
            self.dungeon_state["boss"] = boss if boss in names else next(
                (n for n in names if boss in n or n in boss), None)
            if self.dungeon_state["boss"]:
                self.loot.show_bosses(self.index.picked_entry())
                self.dj_pages.select(self.loot.dj_boss_page)
                if self.loot.dj_boss_tab.tree.selection():
                    self.loot.dj_boss_tab.see(self.loot.dj_boss_tab.tree.selection()[0])
            else:
                self.dj_pages.select(self.loot.dj_over_box)
                self.app.say(f"{boss} is not listed separately in {entry['name']}.")

    def dj_text(self, parent, height=10):
        box = ttk.Frame(parent)
        text = tk.Text(box, height=height, wrap="word", relief="flat", padx=10, pady=8,
                       font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                       bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        self.app.panel.style_text(text)
        return box, text

    def reset_dungeons(self):
        self.loot.loot_search.clear()
        self.routes.floor_visits.end()
        self.routes.floor_photos.clear()
        self.dungeon_state["epoch"] = self.dungeon_state.get("epoch", 0) + 1
        self.dungeon_state.pop("named", None)

    def refill_dungeons(self):
        self.book.flush_notes()                       # your notes aren't game data: kept
        self.index.dungeon_tab_shown(again=True)

    def open_instance_page(self, *, large=False):
        """Return to the active instance, retaining raid mode and the chosen floor."""
        current = self.notebook.select()
        if current not in (str(self.dungeon_frame), str(self.raid_frame)):
            self.notebook.select(self.raid_frame if self.dungeon_state.get("raids") else self.dungeon_frame)
        self.index.dungeon_tab_shown()
        entry = self.index.picked_entry()
        if not entry:
            self.app.say("Choose a dungeon or raid first.")
            return
        self.dj_pages.select(self.routes.dj_map_page if large else self.quests.prep_box)
        if large:
            self.app.callbacks.after_idle(self.enlarge_floor, entry["name"])

    def open_entrance(self):
        self.app.zones_tab.open_outdoor(instance=(self.index.picked_entry() or {}).get("name"), follow="instance")

    def enlarge_floor(self, name):
        # The shared canvas may still contain the previous instance until mapped.
        if self.dungeon_state.get("picked") != name or self.dj_pages.select() != str(self.routes.dj_map_page):
            return
        if not self.routes.dj_map.winfo_ismapped():
            return
        self.routes.draw_map()
        button = self.routes.dj_map.coords_label.button
        if button.instate(["disabled"]):
            self.app.say("Large map needs a loaded floor. Choose a floor on the Map page.")
        else:
            button.invoke()

    def page_of(self, name):
        return {"overview": self.loot.dj_over_box, "upgrades": self.loot.dj_up.frame, "loot": self.loot.dj_boss_page,
                "quests": self.quests.dj_quest_page}[name]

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
        self.loot.show_bosses(self.index.picked_entry())
        self.quests.show_quests(self.index.picked_entry())
        self.dj_pages.select(was["page"])

    def reveal_quest(self, quest):
        self.dungeon_state["quest"] = quest
        self.quests.show_quests(self.index.picked_entry())
        self.dj_pages.select(self.quests.dj_quest_page)
        picked = self.quests.dj_quest_tab.tree.selection()
        if picked:
            self.quests.dj_quest_tab.see(picked[0])

    def open_dungeon_named(self, name, raid=False, *, page="overview"):
        self.notebook.select(self.raid_frame if raid else self.dungeon_frame)
        if raid != self.dungeon_state.get("raids", False):
            self.index.dungeon_tab_shown()
        self.dungeon_state["linked"] = name           # listed even if a filter hides it
        # show_dungeon notices the change and starts the floor and route afresh.
        self.index.fill_dungeons(requested=name)
        self.dj_pages.select(self.page_of(page))
