"""Search results and keyboard navigation."""
import errlog
import instanceref
import outdoor
import questiedb
import re
import search as finder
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
        self.quests = None          # {quest: name}, once Questie has been read
        self.folk = None            # {NPC: Person}, the same
        self.words = None           # every word in every name, for spelling mistakes

    def build(self):
        self._build_controls()
        self._build_actions()

    def _build_controls(self):
        search_box = ttk.Frame(self.app.toolbar)
        search_box.pack(side="right", padx=(0, 12))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_box, textvariable=self.search_var, width=26)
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
        self.shown = ""             # what the page was last asked for

        self.app.commands.add("search", "Search", self.focus_search, shortcut="Ctrl+K",
                     keys=("<Control-k>", "<Control-K>"))

        self.app.commands.add("recent", "Pages you looked at last", lambda: self.open_search(""), aliases=("history", "recent", "visited"))

    # ---- What there is to find -------------------------------------------------------
    def quest_names(self):
        """{questID: name} from Questie, read once."""
        if self.quests is None:
            self.quests = {}
            db, _zones = self.app.market_tab.questie_db()
            if db is None:
                return self.quests
            for key in db.meta:
                m = re.match(r"Quest-(\d+)-S$", key)
                if m:
                    try:
                        q = db.quest(int(m.group(1)))
                    except questiedb.DAMAGED:
                        errlog.note()
                        continue
                    if q and q.get("name"):
                        self.quests[int(m.group(1))] = q["name"]
        return self.quests

    def people(self):
        """{NPC: Person} for everyone Questie knows a place for, read once."""
        if self.folk is None:
            db, zones = self.app.market_tab.questie_db()
            self.folk = finder.people(db, zones) if db is not None else {}
        return self.folk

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
            names = [*self.item_entries().values(), *self.quest_names().values(), *(p.name for p in self.people().values()),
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
        visit, ready = self.app.panel.nav["visit"], self.quests is not None or self.app.zones_tab.data_read()
        self.app.panel.rich_text(text, self.results(query, ready))
        if not ready:
            self.app.zones_tab.when_read(lambda: visit.active() and self.app.panel.rich_text(text, self.results(query, True)))

    def results(self, query, ready):
        """The page. `ready` is whether quests and people can be had without waiting for Questie to be read."""
        found = self.find(query, ready)
        if not ready:
            found.append(("Reading the quest data for quests and people...\n", "dim"))
        elif not found:
            meant, found = next(((words, rows) for words in finder.respell(query, self.known_words())
                                 if (rows := self.find(words, ready))), ("", []))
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

    def find(self, query, ready):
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
        section("Items", finder.rank(query, self.item_entries().items(), 20), numbered("item"))
        section("Recipes", finder.rank(query, self.recipe_entries(), 15), self._recipe)
        if ready:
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
        self.app.callbacks.cancel("search")
        self.open_search()
        self.app.say("Searched for '%s'." % self.search_var.get().strip())
        return "break"

    def focus_search(self, _event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"
