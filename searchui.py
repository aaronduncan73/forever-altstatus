"""Search results and keyboard navigation."""
import errlog
import instanceref
import questiedb
import re
import search as finder
import tkinter as tk
from functools import partial
from tkinter import ttk



class SearchBar:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def build(self):
        self._build_controls()
        self._build_actions()

    def _build_controls(self):
        # ---- Search: items, quests, recipes, spells, dungeons, characters --------
        search_box = ttk.Frame(self.app.toolbar)
        search_box.pack(side="right", padx=(0, 12))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_box, textvariable=self.search_var, width=26)
        search_label = ttk.Label(search_box, text="Search", style="Dim.TLabel",
                                 padding=(0, 0, 6, 0))
        search_label.pack(side="left")
        self.search_entry.pack(side="left", fill="x", expand=True)
        for control in (search_label, self.search_entry):
            self.app.tooltip.bind(control, ["Search help, commands, characters, items, quests, recipes, dungeons and raids (Ctrl+K). Press Enter with nothing typed for the pages you looked at last"])
        self.search_state = {"quests": None}

    def _build_actions(self):
        self.search_entry.bind("<Return>", self.run_search)

        self.app.commands.add("search", "Search", self.focus_search, shortcut="Ctrl+K",
                     keys=("<Control-k>", "<Control-K>"))

        self.app.commands.add("recent", "Pages you looked at last", lambda: self.open_search(""), aliases=("history", "recent", "visited"))

    def quest_names(self):
        """{questID: name} from Questie, read once."""
        if self.search_state["quests"] is None:
            out = {}
            db, _zones = self.app.market_tab.questie_db()
            if db is not None:
                for key in db.meta:
                    m = re.match(r"Quest-(\d+)-S$", key)
                    if m:
                        try:
                            q = db.quest(int(m.group(1)))
                        except questiedb.DAMAGED:
                            errlog.note()
                            q = None
                        if q and q.get("name"):
                            out[int(m.group(1))] = q["name"]
            self.search_state["quests"] = out
        return self.search_state["quests"]

    def item_entries(self):
        names = dict(self.app.item_names)
        for key, entry in (self.app.gear_tab.art["cache"] or {}).items():
            if isinstance(entry, dict) and entry.get("name"):
                names.setdefault(int(key), entry["name"])
        db = self.app.panel.item_db()
        if db:
            for item_id, entry in db.items.items():
                if entry.get("name"):
                    names.setdefault(item_id, entry["name"])
        return names

    def open_search(self, query=None, _event=None):
        query = self.search_var.get() if query is None else query
        key = ("search", query.strip().lower())
        text = self.app.panel.detail_window(key, "Search: %s" % query.strip() if query.strip()
                             else "Search", lambda: self.open_search(query))
        if text is None:
            return
        parts = []
        goals = self.app.panel.goal_list()
        if goals:
            parts.append(("Goals\n", "sub"))
            for g in sorted(goals, key=lambda g: (g["who"], self.app.panel.item_name(g["item"]))):
                has = self.app.panel.goal_has(g["who"], g["item"])
                parts.append(("%s: " % g["who"], ""))
                parts.append((self.app.panel.item_name(g["item"]), "", ("item", g["item"])))
                parts.append(("  %s, pinned %s\n" % (
                    {"worn": "wearing it", "held": "has it"}.get(has, "not yet"),
                    g.get("added", "?")), "gain" if has else "dim"))
            parts.append(("\n", ""))
        if not query.strip():
            parts += [("Type a name or ID in the search box and press Enter: items, "
                          "quests, recipes (by name or spell ID), dungeons, raids, characters, commands and help. "
                          "Open an item to pin it as a goal for a character.\n", "dim"), *self.app.panel.recent.parts()]
            self.app.panel.rich_text(text, parts)
            return
        found_any = False

        def section(title, rows, make):
            nonlocal found_any
            if not rows:
                return
            found_any = True
            parts.append(("%s\n" % title, "sub"))
            for row in rows:
                parts.extend(make(row))
                parts.append(("\n", ""))
            parts.append(("\n", ""))

        section("Commands", self.app.commands.matches(query),
                lambda r: [(r[1], "", ("call", partial(self.app.commands.run, r[0])))])
        tasks, buttons = self.app.help.matches(query)
        section("Help", tasks, lambda r: [(r[0], "", ("call", r[2])), ("\n" + r[1], "directions")])
        section("Characters", finder.rank(query, [(n, n) for n in self.app.by_name], 10),
                lambda r: [(r[1], "", ("char", r[0])),
                           ("  level %d %s" % (self.app.by_name[r[0]]["level"],
                                               self.app.by_name[r[0]]["class"]), "dim")])
        section("Items", finder.rank(query, self.item_entries().items(), 20),
                lambda r: [(r[1], "", ("item", r[0])), ("  #%d" % r[0], "dim")])
        made_names = {}
        recipe_rows = []
        for spell, rec in (self.app.catalog or {}).items():
            name = rec.get("recipe_name") or (self.app.panel.item_name(rec["item"]) if rec.get("item")
                                              else "")
            made_names[spell] = rec
            recipe_rows.append((spell, name))
        section("Recipes", finder.rank(query, recipe_rows, 15),
                lambda r: [self._recipe_link(r[1], r[0], made_names[r[0]].get("item")),
                           ("  %s %s, %s (spell %d)" % (
                               made_names[r[0]].get("profession") or "",
                               made_names[r[0]].get("skill") or "?",
                               made_names[r[0]].get("source") or "?", r[0]), "dim")])
        quests = finder.rank(query, self.quest_names().items(), 20)
        section("Quests", quests,
                lambda r: [(r[1], "", ("quest", r[0])), ("  #%d" % r[0], "dim")])
        try:
            dungeons = [(e["name"], e["name"]) for e in self.app.dungeons_tab.index.dungeon_list()]
        except Exception:
            errlog.note()
            dungeons = []
        raids = {name for name, *_ in instanceref.RAIDS.values()}
        dungeons.extend((name, name) for name in raids)
        section("Dungeons", finder.rank(query, dungeons, 10),
                lambda r: [(r[1], "", ("call", partial(self.app.links.open_dungeon, r[0], r[0] in raids)))])
        section("Buttons", buttons, lambda r: [(r[0], ""), ("\n" + r[1], "directions")])
        if not found_any:
            parts.append(("Nothing found for '%s'.\n" % query.strip(), "dim"))
        self.app.panel.rich_text(text, parts)

    def _recipe_link(self, name, spell, item_id):
        """The recipe of someone who knows it, else what it makes."""
        known = self.app.item_links.recipes(item_id, spell)
        if known:
            return name, "", ("call", partial(self.app.item_links.recipe, *known[0]))
        return (name, "", ("item", item_id)) if item_id else (name, "")

    def run_search(self, _event=None):
        if self.quests_needed() and self.app.gear_tab.planner.get("obj") is None:
            self.app.say("Reading Questie for quest names...")
            self.app.root.update_idletasks()
        self.open_search()
        self.app.say("Searched for '%s'." % self.search_var.get().strip())
        return "break"

    def quests_needed(self):
        return self.search_state["quests"] is None

    def focus_search(self, _event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"
