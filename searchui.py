"""Searchui controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import errlog
    import re
    import search as finder
    import tkinter as tk
    from altgui import gearplan
    from functools import partial
    from tkinter import ttk

    # ---- Search: items, quests, recipes, spells, dungeons, characters --------
    search_box = ttk.Frame(app.toolbar)
    search_box.pack(side="right", padx=(0, 12))
    search_var = tk.StringVar()
    search_entry = ttk.Entry(search_box, textvariable=search_var, width=26)
    search_label = ttk.Label(search_box, text="Search", style="Dim.TLabel",
                             padding=(0, 0, 6, 0))
    search_label.pack(side="left")
    search_entry.pack(side="left", fill="x", expand=True)
    for control in (search_label, search_entry):
        app.bind_tip(control, ["Search items, quests and recipes (Ctrl+K)"])
    search_state = {"quests": None}

    def quest_names():
        """{questID: name} from Questie, read once."""
        if search_state["quests"] is None:
            out = {}
            db, _zones = app.questie_db()
            if db is not None:
                for key in db.meta:
                    m = re.match(r"Quest-(\d+)-S$", key)
                    if m:
                        try:
                            q = db.quest(int(m.group(1)))
                        except Exception:
                            q = None
                        if q and q.get("name"):
                            out[int(m.group(1))] = q["name"]
            search_state["quests"] = out
        return search_state["quests"]

    def item_entries():
        names = dict(app.item_names)
        for key, entry in (app.art["cache"] or {}).items():
            if isinstance(entry, dict) and entry.get("name"):
                names.setdefault(int(key), entry["name"])
        db = app.item_db()
        if db:
            for item_id, entry in db.items.items():
                if entry.get("name"):
                    names.setdefault(item_id, entry["name"])
        return names

    def open_search(query=None, _event=None):
        query = search_var.get() if query is None else query
        key = ("search", query.strip().lower())
        text = app.detail_window(key, "Search: %s" % query.strip() if query.strip()
                             else "Search", lambda: open_search(query))
        if text is None:
            return
        parts = []
        goals = app.goal_list()
        if goals:
            parts.append(("Goals\n", "sub"))
            for g in sorted(goals, key=lambda g: (g["who"], app.item_name(g["item"]))):
                has = app.goal_has(g["who"], g["item"])
                parts.append(("%s: " % g["who"], ""))
                parts.append((app.item_name(g["item"]), "", ("item", g["item"])))
                parts.append(("  %s, pinned %s\n" % (
                    {"worn": "wearing it", "held": "has it"}.get(has, "not yet"),
                    g.get("added", "?")), "gain" if has else "dim"))
            parts.append(("\n", ""))
        if not query.strip():
            parts.append(("Type a name or ID in the search box and press Enter: items, "
                          "quests, recipes (by name or spell ID), dungeons and characters. "
                          "Open an item to pin it as a goal for a character.\n", "dim"))
            app.rich_text(text, parts)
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

        section("Commands", app.commands.matches(query),
                lambda r: [(r[1], "", ("call", partial(app.commands.run, r[0])))])
        section("Characters", finder.rank(query, [(n, n) for n in app.by_name], 10),
                lambda r: [(r[1], "", ("char", r[0])),
                           ("  level %d %s" % (app.by_name[r[0]]["level"],
                                               app.by_name[r[0]]["class"]), "dim")])
        section("Items", finder.rank(query, item_entries().items(), 20),
                lambda r: [(r[1], "", ("item", r[0])), ("  #%d" % r[0], "dim")])
        made_names = {}
        recipe_rows = []
        for spell, rec in (app.catalog or {}).items():
            name = rec.get("recipe_name") or (app.item_name(rec["item"]) if rec.get("item")
                                              else "")
            made_names[spell] = rec
            recipe_rows.append((spell, name))
        section("Recipes", finder.rank(query, recipe_rows, 15),
                lambda r: [(r[1], "", ("item", made_names[r[0]]["item"]))
                           if made_names[r[0]].get("item") else (r[1], ""),
                           ("  %s %s, %s (spell %d)" % (
                               made_names[r[0]].get("profession") or "",
                               made_names[r[0]].get("skill") or "?",
                               made_names[r[0]].get("source") or "?", r[0]), "dim")])
        quests = finder.rank(query, quest_names().items(), 20)
        section("Quests", quests,
                lambda r: [(r[1], "", ("quest", r[0])), ("  #%d" % r[0], "dim")])
        try:
            dungeons = [(e["name"], e["name"]) for e in app.dungeon_list()]
        except Exception:
            errlog.note()
            dungeons = []
        section("Dungeons", finder.rank(query, dungeons, 10),
                lambda r: [(r[1], "", ("call", lambda n=r[0]: app.open_dungeon_named(n)))])
        if not found_any:
            parts.append(("Nothing found for '%s'.\n" % query.strip(), "dim"))
        app.rich_text(text, parts)

    def run_search(_event=None):
        if quests_needed() and app.planner.get("obj") is None and gearplan:
            app.say("Reading Questie for quest names...")
            app.root.update_idletasks()
        open_search()
        app.say("Searched for '%s'." % search_var.get().strip())
        return "break"

    def quests_needed():
        return search_state["quests"] is None

    search_entry.bind("<Return>", run_search)

    def focus_search(_event=None):
        search_entry.focus_set()
        search_entry.select_range(0, "end")
        return "break"
    app.commands.add("search", "Search", focus_search, shortcut="Ctrl+K",
                 keys=("<Control-k>", "<Control-K>"))
    return search_entry,
