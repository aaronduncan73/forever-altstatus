"""Search results and keyboard navigation."""
from forever_app.program import errlog
from forever_app.window.findbox import FindBox
from forever_app.dungeons import instanceref
from forever_app.maps import outdoor
from forever_app.quests import questiedb
import re
from forever_app.window import search as finder
from forever_altstatus.saved import endings
import tkinter as tk
from functools import partial
from tkinter import ttk


class SearchBar:
    """The search box, and the page of what it finds."""

    TYPING = 300        # ms without a key before the page follows what was typed
    LEAST = 2           # letters

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.known = {}             # "quests" and "people" -> (the quest data they come from, {ID: name or Person})
        self.words = None           # every word in every name, for spelling mistakes

    def build(self):
        self._build_controls()
        self._build_actions()

    def _build_controls(self):
        search_box = ttk.Frame(self.app.toolbar)
        search_box.pack(side="right", padx=(0, 12))
        self.search_var = tk.StringVar()
        self.search_entry = FindBox(search_box, self.search_var, 22)
        search_label = ttk.Label(search_box, text="Search", style="Dim.TLabel",
                                 padding=(0, 0, 6, 0))
        search_label.pack(side="left")
        self.search_entry.pack(side="left", fill="x", expand=True)
        for control in (search_label, self.search_entry):
            self.app.tooltip.bind(control, ["Search items, quests, recipes, people, zones, factions, dungeons, characters, commands and "
                                            "help (Ctrl+K). Press Enter with nothing typed for the pages you looked at last"])

    def _build_actions(self):
        self.search_entry.bind("<Return>", self.run_search)
        self.search_entry.bind("<KeyRelease>", self.typed)
        self.search_entry.bind("<Down>", lambda _e: self.app.panel.nav["open"] and self.app.panel.enter())
        # The page goes with its words: this Escape closes the panel too.
        self.search_entry.bind("<Escape>", lambda _e: self.search_var.set(""))
        self.shown = ""             # what the page was last asked for

        self.app.commands.add("search", "Search", self.focus_search, shortcut="Ctrl+K",
                     keys=("<Control-k>", "<Control-K>"))

        self.app.commands.add("recent", "Pages you looked at last", lambda: self.open_search(""), aliases=("history", "recent", "visited"))

    # ---- What there is to find -------------------------------------------------------
    def index(self, name, make):
        """What `make(db, zones)` finds, made once for as long as the quest data stays the same."""
        db, zones = self.app.reference.quest_db()
        if name not in self.known or self.known[name][0] is not db:
            self.known[name] = db, make(db, zones) if db else {}
        return self.known[name][1]

    def quest_names(self):
        """{questID: name}"""
        return self.index("quests", self._name_quests)

    @staticmethod
    def _name_quests(db, _zones):
        names = {}
        for key in db.meta:
            m = re.match(r"Quest-(\d+)-S$", key)
            if m:
                try:
                    q = db.quest(int(m.group(1)))
                except questiedb.DAMAGED:
                    errlog.note()
                    continue
                if q and q.get("name"):
                    names[int(m.group(1))] = q["name"]
        return names

    def people(self):
        """{NPC: Person} for everyone the quest data knows a place for."""
        return self.index("people", finder.people)

    def item_entries(self):
        """[(item, name)]. Gear that somebody has with an ending is in there under its full name too."""
        names = dict(self.app.item_names)
        for key, entry in (self.app.gear_tab.art["cache"] or {}).items():
            if isinstance(entry, dict) and entry.get("name"):
                names.setdefault(int(key), entry["name"])
        db = self.app.panel.item_db()
        if db:
            for item_id, entry in db.items.items():
                if entry.get("name"):
                    names.setdefault(item_id, entry["name"])
        full = {(row["id"], row["item"]) for row in self.app.items if row.get("id") and endings.words(row)}
        return [*names.items(), *sorted(full)]

    def recipe_entries(self):
        return [(spell, rec.get("recipe_name") or (self.app.panel.item_name(rec["item"]) if rec.get("item") else ""))
                for spell, rec in (self.app.catalog or {}).items()]

    def dungeon_entries(self):
        """[(name, name)] and which of them are raids."""
        try:
            dungeons = [e["name"] for e in self.app.dungeons_tab.index.dungeon_list()]
        except (OSError, LookupError, TypeError, ValueError, AttributeError):     # odd journal data
            errlog.note()
            dungeons = []
        raids = {name for name, *_ in instanceref.RAIDS.values()}
        return [(name, name) for name in (*dungeons, *raids)], raids

    def zone_entries(self):
        return [(name, name) for name, _bounds in outdoor.ZONES.values()]

    def known_words(self):
        """Every word in every name."""
        if self.words is None:
            names = [*(name for _item, name in self.item_entries()), *self.quest_names().values(), *(p.name for p in self.people().values()),
                     *self.app.factions.values(), *self.app.by_name]
            for entries in (self.recipe_entries(), self.dungeon_entries()[0], self.zone_entries()):
                names += [name for _key, name in entries]
            self.words = finder.vocabulary(names)
        return self.words

    # ---- The page ----------------------------------------------------------------------
    def open_search(self, query=None, _event=None):
        query = (self.search_var.get() if query is None else query).strip()
        self.shown = query
        stack = self.app.panel.nav["stack"]
        if self.app.panel.nav["open"] and stack and stack[-1].key[0] == "search":
            stack.pop()                           # the next words, not another page to come back to
        text = self.app.panel.detail_window(("search", query.lower()), "Search: %s" % query if query else "Search",
                                            lambda: self.open_search(query))
        if text is None:
            return
        if not query:
            self.app.panel.rich_text(text, [*self.goals(), (
                "Type a name or ID in the search box: items, quests, recipes (by name or spell ID), people, zones, "
                "factions, dungeons, raids, characters, commands and help. "
                "Open an item to pin it as a goal for a character.\n", "dim"), *self.app.panel.recent.parts()])
            return
        self.app.panel.rich_text(text, self.results(query))

    def results(self, query):
        """The page."""
        found = self.find(query)
        if not found:
            meant, found = next(((words, rows) for words in finder.respell(query, self.known_words())
                                 if (rows := self.find(words))), ("", []))
            found = [("Nothing is called '%s'. Did you mean " % query, "dim"),
                     (meant, "link", ("call", partial(self.search_for, meant))), ("?\n\n", "dim"), *found] if found else [
                     ("Nothing found for '%s'.\n" % query, "dim")]
        return self.goals() + found

    def goals(self):
        goals, panel = self.app.panel.goal_list(), self.app.panel
        parts = [("Goals\n", "sub")] if goals else []
        for g in sorted(goals, key=lambda g: (g["who"], panel.item_name(g["item"]))):
            has = panel.goal_has(g["who"], g["item"])
            parts += [("%s: " % g["who"], ""), (panel.item_name(g["item"]), "", ("item", g["item"])),
                      ("  %s, pinned %s\n" % ({"worn": "wearing it", "held": "has it"}.get(has, "not yet"), g.get("added", "?")),
                       "gain" if has else "dim")]
        return [*parts, ("\n", "")] if goals else []

    def find(self, query):
        """The sections with something in them."""
        app, parts = self.app, []

        def section(title, rows, make):
            if rows:
                parts.append(("%s\n" % title, "sub"))
                for row in rows:
                    parts.extend([*make(*row), ("\n", "")])
                parts.append(("\n", ""))

        def numbered(kind):
            return lambda key, name: [(name, "", (kind, key)), ("  #%d" % key, "dim")]
        section("Commands", app.commands.matches(query), lambda key, name, *_: [(name, "", ("call", partial(app.commands.run, key)))])
        tasks, buttons = app.help.matches(query)
        section("Help", tasks, lambda name, words, act, *_: [(name, "", ("call", act)), ("\n" + words, "directions")])
        section("Characters", finder.rank(query, [(n, n) for n in app.by_name], 10), lambda who, name: [
            (name, "", ("char", who)), ("  level %d %s" % (app.by_name[who]["level"], app.by_name[who]["class"]), "dim")])
        section("Zones", finder.rank(query, self.zone_entries(), 8), lambda zone, name: [
            (name, "", ("call", partial(app.zones_tab.open_outdoor, zone=zone))), ("  map", "dim")])
        section("Items", finder.rank(query, self.item_entries(), 20), numbered("item"))
        section("Recipes", finder.rank(query, self.recipe_entries(), 15), self._recipe)
        section("Quests", finder.rank(query, self.quest_names().items(), 20), numbered("quest"))
        folk = self.people()
        section("People and monsters", finder.rank_people(query, folk, 15), lambda npc: self._person(folk[npc]))
        dungeons, raids = self.dungeon_entries()
        section("Dungeons", finder.rank(query, dungeons, 10),
                lambda key, name: [(name, "", ("call", partial(app.links.open_dungeon, key, key in raids)))])
        who = app.panel.detail_who()
        section("Factions", finder.rank(query, app.factions.items(), 8), lambda faction, name: [
            (name, "", ("call", partial(app.reputation_tab.open_reputation, name, who, faction))) if who else (name, "")])
        section("Buttons", buttons, lambda name, words, *_: [(name, ""), ("\n" + words, "directions")])
        return parts

    def _recipe(self, spell, name):
        """The recipe of someone who knows it, else what it makes."""
        rec = self.app.catalog[spell]
        known = self.app.item_links.recipes(rec.get("item"), spell)
        link = ("call", partial(self.app.item_links.recipe, *known[0])) if known else rec.get("item") and ("item", rec["item"])
        return [(name, "", link) if link else (name, ""), ("  %s %s, %s (spell %d)" % (
            rec.get("profession") or "", rec.get("skill") or "?", rec.get("source") or "?", spell), "dim")]

    def _person(self, person):
        """The name leads to the map with their place marked, where there is a map of it."""
        about = person.title or ("%s side" % person.side if person.side else "")
        place = person.zone + ("  %.1f, %.1f" % person.spot if person.spot else "")
        link = ()
        if person.spot and self.app.zones_tab.outdoor_zone_id(person.zone):
            link = (("call", partial(self.app.zones_tab.open_outdoor, zone=person.zone, who=self.app.panel.detail_who(),
                                     stop=(*person.spot, None, person.name, about or "Search"))),)
        return [(person.name, "", *link), ("  " + "  ·  ".join(x for x in (about, place) if x), "dim")]

    # ---- The box -------------------------------------------------------------------------
    def typed(self, _event=None):
        """Follow what is typed, once the keys rest."""
        self.app.callbacks.after(self.TYPING, self.follow_typing, name="search")

    def follow_typing(self):
        query = self.search_var.get().strip()
        if query != self.shown and len(query) >= self.LEAST and not self.app.panel.editing_form():
            self.open_search(query)

    def search_for(self, query):
        self.search_var.set(query)
        self.open_search(query)

    def run_search(self, _event=None):
        """Enter: to what has exactly this name, or else into the list, as Down does."""
        self.app.callbacks.cancel("search")
        self.open_search()
        links = [part for part in self.find(self.shown) if len(part) == 3 and part[2]] if self.shown else []
        same = next((link for name, _look, link in links if name.casefold() == self.shown.casefold()), None)
        if same:
            self.app.panel.open_link(same)
        elif links:
            self.app.panel.enter()
        return "break"

    def focus_search(self, _event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"
