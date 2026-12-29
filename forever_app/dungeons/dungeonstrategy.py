"""Boss cards and run notes for the picked dungeon, and sharing them."""
from forever_app.dungeons import dungeonshare, instanceref, journal
from forever_app.program import errlog
import os
from forever_app.program import ownfiles
import re
from forever_app.dungeons import strategies
from forever_app.window import theme, widgets
from forever_app.dungeons.floorrender import boss_keys
import tkinter as tk
from tkinter import ttk
from forever_app.dungeons.strategyui import BossCard, RunNotes, StrategyBar, StrategyPage

ROUTE_FILES = [("Map route", "*.route.json"), ("JSON", "*.json")]


class DungeonStrategy:
    """The Strategy page."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.opened = None          # the instance on the page, and the choice it was opened with

    def build(self):
        """Learn and brief, beside a read-only view of the same floor and route as Map."""
        self._build_floor()
        self._build_list()
        self._build_cards()

    def _build_floor(self):
        self.strategy_page = StrategyPage(self.tab.dj_pages)
        self.tab.dj_pages.add(self.strategy_page, text="Strategy")
        self.strategy_split = ttk.PanedWindow(self.strategy_page.content, orient="vertical")
        upper = ttk.Frame(self.strategy_split)
        self.strategy_split.add(upper, weight=1)
        self.floor_bar = ttk.Frame(upper)
        self.floor_bar.pack(fill="x", pady=(0, 3))
        self.strategy_floor = ttk.Combobox(self.floor_bar, width=21, state="readonly")
        self.strategy_floor.pack(side="left")
        ttk.Button(self.floor_bar, text="Edit on the Map page",
                   command=lambda: self.tab.dj_pages.select(self.tab.routes.dj_map_page)).pack(side="right")
        self.strategy_source = ttk.Label(self.floor_bar, foreground=theme.DIM)
        self.strategy_source.pack(side="left", fill="x", expand=True, padx=8)
        strategy_columns = ttk.PanedWindow(upper, orient="horizontal")
        strategy_columns.pack(fill="both", expand=True)
        strategy_chart = ttk.Frame(strategy_columns)
        self.strategy_map = tk.Canvas(strategy_chart, bg=theme.PANEL, highlightthickness=0,
                                 width=theme.dense(240), height=theme.dense(140))
        strategy_columns.add(strategy_chart, weight=3)
        self.strategy_map.pack(fill="both", expand=True)
        boss_keys(self.strategy_map, self.app.tooltip)
        bar = self.app.zones_tab.floor_bar_controls(strategy_chart, self.strategy_map)
        self.app.zones_tab.map_controls(bar, "instance", lambda: self.tab.routes.draw_map(), beside=True)
        widgets.give_way(self.strategy_map)
        self.columns = strategy_columns

    def _build_list(self):
        list_box = ttk.Frame(self.columns)
        self.columns.add(list_box, weight=2)
        self.app.layout.remember_split("strategy list", self.columns)
        self.boss_list = ttk.Treeview(list_box, columns=("number", "boss", "summary"), show="headings",
                                 selectmode="browse", height=5)
        self.boss_list.heading("number", text="#")
        self.boss_list.heading("boss", text="Boss", anchor="w")
        self.boss_list.column("number", width=theme.dense(36), minwidth=theme.dense(28), stretch=False, anchor="center")
        self.boss_list.column("boss", width=theme.dense(165), minwidth=theme.dense(90))
        self.boss_list.heading("summary", text="One line", anchor="w")
        self.boss_list.column("summary", width=theme.dense(154), minwidth=theme.dense(65))
        list_scroll = ttk.Scrollbar(list_box, orient="vertical", command=self.boss_list.yview)
        self.boss_list.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="right", fill="y")
        self.boss_list.pack(fill="both", expand=True)
        self.boss_list.tag_configure("noted", foreground=theme.GOLD)
        self.boss_list.bind("<<TreeviewSelect>>", self.strategy_picked)

    def _build_cards(self):
        card_box = ttk.Frame(self.strategy_split)
        self.strategy_split.add(card_box, weight=1)
        self.app.layout.remember_split("strategy", self.strategy_split)

        self.boss_card = BossCard(card_box, self.card_changed, self.remember_role, self.app.panel.rich_text,
                             lambda: sorted(self.app.who.visible(), key=str.casefold), self.briefing_order)
        self.boss_card.pack(fill="both", expand=True)

        self.run_notes = RunNotes(self.strategy_page.content, self.strategy_split, self.briefing_order, self.read_boss,
                             self.boss_card.save, lambda: self.tab.book.save_notes_soon())
        self.run_notes.pack(fill="both", padx=6, pady=(0, 3))
        self.strategy_page.track(self.run_notes)

    def connect(self):
        """Share the floor picker of the Map page, once that is there."""
        self.strategy_floor.configure(textvariable=self.tab.routes.dj_floor)
        self.strategy_floor.bind("<<ComboboxSelected>>", lambda _: self.tab.routes.draw_map())

        def draw(_event):
            self.app.callbacks.after_idle(self.tab.routes.draw_map, name="strategy floor")

        self.strategy_map.bind("<Map>", draw)
        self.strategy_map.bind("<Configure>", draw)
        # Notes that change while this page is hidden can map its floor already. Then opening it brings no <Map>, and the
        # list and floor would still be those of the dungeon that was here before.
        self.tab.dj_pages.bind("<<NotebookTabChanged>>", draw, add="+")
        self.strategy_bar = StrategyBar(self.strategy_page.content, self.apply_strategy)

    def card_changed(self, owner):
        self.tab.book.save_notes_soon()
        e = self.tab.index.picked_entry()
        if e and e["name"] == owner[0]:
            # Keep typing independent of route length. Only the active row changes.
            for i, (name, values, _) in enumerate(self.tab.dungeon_state.get("strategy_rows", ())):
                if name == owner[2]:
                    note = self.boss_card.data.get("bosses", {}).get(name)
                    summary = strategies.summary(note)
                    cells = (*values[:2], summary)
                    tags = ("noted",) if note else ()
                    self.boss_list.item(str(i), values=cells, tags=tags)
                    self.tab.dungeon_state["strategy_rows"][i] = name, cells, tags
                    break

    def remember_role(self, role):
        self.app.settings["strategy_role"] = role
        self.app.saving.persist_settings()

    def briefing_order(self):
        e = self.tab.index.picked_entry()
        if not e:
            return []
        routes = self.tab.routes.display_routes(e)
        return strategies.boss_order(self.tab.book.the_journal(), e["name"], self.encounters(e), routes,
                                      self.tab.routes.default_source.get() == "Estimated")

    def read_boss(self, name):
        # The current boss might already be open in Brief. switch() saved its draft.
        self.boss_card.clear()
        self.boss_card.view.set("Learn")
        self.pick_boss_from_map(name, strategy=True)
        self.boss_list.focus_set()

    def load_notes_for(self, e):
        name = e["name"]
        entry = self.tab.book.note_entry(name)
        chosen = self.app.settings.get("first_strategy")
        if self.opened != (name, chosen):
            # Only on arrival: an empty set picked here must stay while its first notes are written.
            strategies.carry(name, entry, chosen)
            self.opened = name, chosen
        key = strategies.prepare(name, entry)
        self.strategy_bar.display(name, entry)
        if self.tab.book.blocked:
            self.strategy_bar.warn(self.tab.book.blocked + " Reopen after repair.")
        if not self.strategy_bar.winfo_manager():
            self.strategy_bar.pack(before=self.run_notes, fill="x", padx=8, pady=(4, 0))
        self.run_notes.load((name, key), strategies.active(name, entry),
                       key == strategies.DEFAULT or bool(self.tab.book.blocked),
                       self.strategy_bar.attribution)

    def encounter_names(self, e):
        name = e["name"]
        listed = [b["name"] for b in self.tab.loot.bosses_of(e)]
        entry = self.tab.book.note_entry(name)
        for data in entry.get("strategies", {}).values():
            listed.extend(data.get("bosses", {}))
        listed.extend((instanceref.default_strategy(name) or {}).get("bosses", {}))
        return strategies.boss_order(self.tab.book.the_journal(), name, listed, {})

    def encounters(self, e):
        rows = {b["name"]: b for b in self.tab.loot.bosses_of(e)}
        for name in self.encounter_names(e):
            rows.setdefault(name, dict(name=name, level=None, rare=False, trash=False,
                                       description="", loot=[]))
        return rows

    def refresh_strategy_list(self, e):
        name = e["name"]
        bosses = self.encounters(e)
        data = strategies.active(name, self.tab.book.note_entry(name))
        routes = self.tab.routes.display_routes(e)
        order = strategies.boss_order(self.tab.book.the_journal(), name, bosses, routes,
                                      self.tab.routes.default_source.get() == "Estimated")
        values = []
        for i, boss in enumerate(order, 1):
            note = data.get("bosses", {}).get(boss)
            summary = strategies.summary(note)
            values.append((boss, (i, boss, summary), ("noted",) if note else ()))
        if values != self.tab.dungeon_state.get("strategy_rows"):
            self.tab.dungeon_state["strategy_rows"] = values
            self.boss_list.delete(*self.boss_list.get_children())
            for i, (_, cells, tags) in enumerate(values):
                self.boss_list.insert("", "end", iid=str(i), values=cells, tags=tags)
        for i, (boss, _, _) in enumerate(values):
            if boss == self.tab.dungeon_state["boss"] and self.boss_list.selection() != (str(i),):
                self.boss_list.selection_set(str(i))
                self.boss_list.focus(str(i))
                self.boss_list.see(str(i))
        return {boss: (i, bosses[boss]) for i, boss in enumerate(order, 1)}

    def strategy_picked(self, _event):
        selected = self.boss_list.selection()
        if selected:
            name = self.tab.dungeon_state["strategy_rows"][int(selected[0])][0]
            if name != self.tab.dungeon_state["boss"]:
                self.pick_boss_from_map(name, strategy=True)

    def save_strategy(self):
        self.boss_card.save()

    def pick_boss_from_map(self, name, strategy=False):
        e = self.tab.index.picked_entry()
        if not e or not name or (not strategy and self.tab.routes.dj_edit.get()):
            return
        self.tab.dungeon_state["boss"] = name
        self.tab.loot.show_bosses(e)
        if strategy:
            j = self.tab.book.the_journal()
            if j:
                floors = [i for i in range(1, len(j.floors(e["name"])) + 1)
                          if any(p["name"] == name for p in strategies.map_bosses(j, e["name"], i))]
                if floors and self.tab.routes.current_floor() not in floors:
                    self.strategy_floor.current(floors[0] - 1)
            self.tab.routes.draw_map()
        else:
            self.tab.dj_pages.select(self.tab.loot.dj_boss_page)

    def apply_strategy(self, name, key, change):
        """Flush typed edits before staging a set change against the latest instance."""
        from copy import deepcopy
        e = self.tab.index.picked_entry()
        if not e or e["name"] != name or self.tab.book.note_entry(name)["active_strategy"] != key:
            raise ValueError("Selection changed. Choose the set again.")
        if not self.tab.book.flush_notes():
            raise journal.NotSaved("Could not save current edits. They are still open.")
        entry = deepcopy(self.tab.book.note_entry(name))
        result = change(entry)
        route_label = None
        if result is not None:
            entry, route_label = result
        updated = dict(self.tab.book.notes())
        updated[name] = entry
        try:
            self.tab.book.store_notes(updated)
        except OSError:
            errlog.note()
            raise
        self.boss_card.clear()
        self.tab.book.saved_notes = updated
        if entry["active_strategy"] != key:
            self.remember_choice(name, entry["active_strategy"])
        self.load_notes_for(e)
        self.tab.loot.show_bosses(e)
        self.tab.routes.draw_map()
        self.tab.loot.show_overview(e)
        if route_label:
            j = self.tab.book.the_journal()
            self.tab.routes.map_state["personal"] = (name, j.main_source(name) if j else None, route_label)
            self.tab.routes.dj_edit.set(False)
            self.tab.routes.draw_map()
            self.tab.dungeon_note.configure(text="Route added on the main map: " + route_label)

    def remember_choice(self, name, key):
        """The next dungeon or raid opens with this set too, where it has one."""
        self.app.settings["first_strategy"] = key
        self.app.saving.persist_settings()
        self.opened = name, key

    def export_strategy(self, notes_only=False):
        e = self.tab.index.picked_entry()
        if not e:
            self.tab.dungeon_note.configure(text="Select a dungeon or raid to export.")
            return
        self.save_strategy()
        self.run_notes.save()
        name = e["name"]
        own = self.tab.book.note_entry(name)
        self.tab.dj_pages.select(self.strategy_page)
        self.strategy_bar.cancel()
        try:
            floors = self.tab.routes.strategy_floors(e)
            include = not notes_only and self.tab.routes.main_personal(e)
            try:
                doc = dungeonshare.pack(name, own, floors, include_routes=include)
            except ValueError:
                if not include or not own.get("routes"):
                    raise
                dungeonshare.pack(name, own, floors, include_routes=False)
                self.strategy_bar.begin()
                row = self.strategy_bar.row()
                self.strategy_bar.buttons(row, "Export notes only", lambda: self.export_strategy(True))
                ttk.Label(row, text="The selected route cannot be exported.").pack(side="left")
                return
            title = name + " - " + doc["set"]
            filename = re.sub(r"[^\w -]", "", title) + ".strategy.json"

            compatible = tk.BooleanVar(value=False)

            def write_file(path):
                self.tab.routes.check_export_path(path)
                self.save_strategy()
                self.run_notes.save()
                current = self.tab.index.picked_entry()
                if (not current or current["name"] != name or own is not self.tab.book.note_entry(name)
                        or own["active_strategy"] != doc["set"]):
                    raise ValueError("Strategy changed. Start the export again.")
                current_doc = dungeonshare.pack(name, own, self.tab.routes.strategy_floors(current),
                                                include_routes=include and self.tab.routes.main_personal(current))
                dungeonshare.write(path, dungeonshare.without_authors(current_doc)
                                   if compatible.get() else current_doc)
                self.strategy_bar.cancel()
                self.tab.dungeon_note.configure(text="Exported " + title)

            self.strategy_bar.file_row(os.path.join(ownfiles.HERE, filename), write_file, export=True)
            ttk.Checkbutton(self.strategy_bar.row(), variable=compatible,
                            text="For older versions (omit boss authors)").pack(anchor="w")
        except (OSError, ValueError) as err:
            self.strategy_bar.warn(str(err))

    def import_strategy(self):
        e = self.tab.index.picked_entry()
        if not e:
            self.tab.dungeon_note.configure(text="Select a destination dungeon or raid first.")
            return
        self.tab.dj_pages.select(self.strategy_page)

        def preview(path):
            doc, into = dungeonshare.read(path), e
            if doc["dungeon"] != e["name"]:                 # the file says which one it is for
                self.tab.app.links.open_dungeon(doc["dungeon"])
                into = self.tab.index.picked_entry()
                if not into or into["name"] != doc["dungeon"]:
                    raise ValueError("Select " + doc["dungeon"] + " to import this strategy.")
                self.tab.dj_pages.select(self.strategy_page)
            self.strategy_bar.preview(doc, self.tab.routes.strategy_floors(into))

        self.strategy_bar.file_row("", preview)
