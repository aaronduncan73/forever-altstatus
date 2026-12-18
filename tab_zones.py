"""Zones controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import companion
    import errlog
    import gamemaps
    import gathering
    import instanceref
    import journal
    import maplayers
    import mapview
    import outdoor
    import theme
    import threading
    import tkinter as tk
    import travel
    import voidquest
    import whatstraining
    import widgets
    from altgui import HERE, gearplan, wowhead
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor
    from functools import partial
    from tkinter import ttk

    zone_state = {"obj": None, "cache": {}, "tried": set(), "pace": None}

    def zone_pace():
        """How long quests took your characters (Questie's journeys), worked
        out once per load; None until the quest data is read."""
        if zone_state["pace"] is None and zone_state["obj"] is not None:
            try:
                zone_state["pace"] = zone_state["obj"].pace(app.journeys)
            except Exception:
                errlog.note()
                zone_state["pace"] = {"zones": {}, "quests": {}, "secs": 0, "count": 0}
        return zone_state["pace"]

    def quest_time(qid, zone, xp):
        """-> (minutes, shown text, XP/hr text) for one quest."""
        mins, how = gearplan.quest_minutes(zone_pace(), qid, zone)
        if mins is None:
            return None, "", ""
        text = ("%d min" % round(mins) if mins >= 1 else "<1 min")
        if how != "timed":
            text = "~" + text
        return mins, text, format(int(xp * 60 / mins), ",") if xp else ""

    def zone_xp(who, above=3, compute=True):
        """{zone name: zone} of quest XP still on offer for `who`, or None
        when the quest data isn't loaded yet (compute=False) or missing."""
        row = app.by_name.get(who)
        if not row or not gearplan:
            return None
        if zone_state["obj"] is None:
            if not compute or app.planner["obj"] is None:
                return None
            try:
                zone_state["obj"] = gearplan.ZoneXP(app.sv_dir, db=app.planner["obj"].db,
                                                    zones=app.planner["obj"].zones, notes=app.quest_book)
            except Exception:
                errlog.note()
                return None
        plan = app.planner["obj"]
        done = plan.completed.get(who, set()) if plan else set()
        key = (who, row["level"], row.get("xp") or 0, above, len(done))
        if key not in zone_state["cache"]:
            if not compute:
                return None
            found = zone_state["obj"].for_character(
                row["class"], row["race"], row["level"], row.get("xp") or 0, done,
                above=above)
            skip = plan.instance_zones if plan else set()
            zone_state["cache"][key] = {z["zone"]: z for z in found
                                        if gearplan._place_key(z["zone"]) not in skip}
        return zone_state["cache"][key]

    # ---- Zones: where the quest XP is ---------------------------------------
    # Like the Zone Finder addon: each zone ranked by the XP of the quests a
    # character can still do there, up to a few levels above them (follow-ups
    # in a chain count too), plus the quest rewards that beat their gear.
    zone_frame = ttk.Frame(notebook)
    notebook.add(zone_frame, text="Zones")
    zone_chooser = tk.Listbox(zone_frame, width=18, exportselection=False,
                              activestyle="none")
    zone_chooser.pack(side="left", fill="y", padx=(0, 10), pady=4)
    zone_box = ttk.Frame(zone_frame)
    zone_box.pack(side="left", fill="both", expand=True)
    zone_bar = ttk.Frame(zone_box)
    zone_bar.pack(side="top", fill="x", pady=(4, 2))
    ttk.Label(zone_bar, text="Quests up to").pack(side="left")
    above_var = tk.IntVar(value=3)
    above_pick = ttk.Spinbox(zone_bar, from_=0, to=8, width=3, textvariable=above_var)
    above_pick.pack(side="left", padx=6)
    ttk.Label(zone_bar, text="levels above the character").pack(side="left")
    zone_button = ttk.Button(zone_bar, text="Check upgrades")
    zone_button.pack(side="left", padx=(14, 0))
    quest_log_button = ttk.Button(zone_bar, text="Quest log", command=lambda: (
        app.nav["stack"].clear(), app.open_character(zone_picked(), show_log=True) if zone_picked() else None))
    quest_log_button.pack(side="left", padx=(6, 0))
    next_button = ttk.Button(zone_bar, text="What next?", command=lambda: (
        app.nav["stack"].clear(), app.open_next(zone_picked()) if zone_picked() else None))
    next_button.pack(side="left", padx=(6, 0))
    ttk.Button(zone_bar, text="Outdoor map", command=lambda: open_selected_zone()).pack(side="left")
    ttk.Button(zone_bar, text="World map", command=lambda: open_world(who=zone_picked())).pack(side="left")
    wrap_zones = widgets.wrap_controls(zone_bar, 3, 1, 1, 1, 1, 1)
    zone_note = ttk.Label(zone_box, anchor="w", padding=(2, 4), justify="left")
    zone_note.pack(side="top", fill="x")
    zone_note.bind("<Configure>", lambda e: zone_note.configure(
        wraplength=max(200, e.width - 12)))
    hearth_line = ttk.Frame(zone_box)
    hearth_line.pack(side="top", fill="x")
    hearth_map = ttk.Button(hearth_line, text="Map")
    hearth_note = ttk.Label(hearth_line, anchor="w", padding=(2, 3), justify="left")
    hearth_note.pack(side="left", fill="x", expand=True)
    hearth_note.bind("<Configure>", lambda e: hearth_note.configure(wraplength=max(160, e.width - 12)))
    hearth_cache = {}

    def show_hearth(who, row):
        import hearth
        zx = zone_state["obj"]
        plan = app.planner["obj"]

        def display(result):
            hearth_map.pack_forget()
            if isinstance(result, str):
                hearth_note.configure(text=result)
                return
            text, zone, pin = result
            hearth_note.configure(text=text)
            hearth_map.configure(command=partial(open_outdoor, zone, who=who, stop=pin))
            hearth_map.pack(side="right", before=hearth_note, padx=4)

        if who in hearth_cache:
            display(hearth_cache[who])
            return
        loading = "Comparing inns near the most remaining quest XP…"
        hearth_cache[who] = loading
        display(loading)
        done = plan.completed.get(who, set())
        log = app.quest_logs.get(who, set())
        finished = {i for i, state in (app.quest_progress.get(who) or {}).items() if state == 1}
        context = log, app.prof_rows.get(who), app.reps.get(who), row.get("known_spells"), app.factions
        journey = app.quest_journey(zx, row, who)

        def publish(result):
            if zone_state["obj"] is zx:
                hearth_cache[who] = result
                if app.focus["zones"] == who:
                    display(result)

        def work():
            result = "Recommended hearth unavailable · no mapped quest XP within two levels."
            try:
                hub = hearth.richest(zx.route_view(*context), row, done, log, finished)
                if hub:
                    result = hearth.recommend(hub, journey, plan) or "No reachable friendly inn found."
            except Exception:
                errlog.note()
                result = "Unable to compare inns."
            app.callbacks.after(0, publish, result)

        threading.Thread(target=work, daemon=True).start()

    zone_split = ttk.PanedWindow(zone_box, orient="vertical")
    app.remember_split("zones", zone_split)
    zone_split.pack(side="top", fill="both", expand=True)
    zone_tab = app.Table("Zones", ("Zone", "Quest levels", "Quests", "Quest XP",
                               "Levels' worth", "Hours", "XP/hr", "Upgrades",
                               "Upgrade gain"),
                     (150, 90, 60, 80, 100, 60, 70, 80, 100),
                     {"Quests", "Quest XP", "Levels' worth", "Hours", "XP/hr",
                      "Upgrades", "Upgrade gain"},
                     parent=zone_split)
    zone_quests = app.Table("Quests", ("Quest", "Level", "XP", "Time", "XP/hr", "Upgrade"),
                        (240, 50, 70, 70, 70, 260), {"Level", "XP", "Time", "XP/hr"},
                        parent=zone_split, stretch=("Quest", "Upgrade"))
    zone_split.add(zone_tab.frame, weight=3)
    zone_split.add(zone_quests.frame, weight=2)
    zone_tab.footer.pack_forget()
    zone_quests.footer.pack_forget()
    app.add_help(zone_frame, "What next?",
             "What next? plans the next couple of hours of questing as a route of "
             "stops. A stop is a group of quests close together in one zone: the ones "
             "already in the quest log, and ones the character can take now. Stops are "
             "picked for the most XP per hour: your own quest times (see Hours), "
             "travel from where the last stop ended (or where the character last "
             "handed in a quest), and a few minutes at each stop for hand-ins. Quests "
             "that lead on to more get extra credit, and so do quest rewards that beat "
             "the character's gear (after Check upgrades). Quests more than 2 levels "
             "above the character are marked harder and counted at half again the time. "
             "Click a quest for its details.")
    app.add_help(zone_frame, "Zones",
             "Quest XP is what the quests a character hasn't done (per Questie) are worth "
             "at their level now, the way Zone Finder works it out: full XP for quests at "
             "or above their level, less for lower ones. Dungeon quests, repeatable and "
             "profession quests, and the other faction's quests are left out. Upgrades "
             "are quest rewards there that beat what they wear, from Check upgrades (or "
             "Find upgrades on the Equipment tab).\n\n"
             "Hours is how long the zone's quests should take, from how long quests "
             "really took your characters (Questie notes when each quest is taken and "
             "handed in; breaks of 20 minutes or more don't count). XP/hr is the quest "
             "XP divided by that time, so it compares zones by pace rather than size. "
             "Quests none of your characters have done are counted at your average for "
             "that zone, or your average for any quest if you haven't quested there.")
    app.add_help(zone_frame, "Quests",
             "Click a zone to list its quests, and click a quest for its details "
             "(who gives it, objectives, rewards). If it is part of a chain, the details "
             "list every quest in it with where the character is up to (done, in the "
             "quest log, can take now, needs a level) and say what to do next: who to "
             "hand in to, or where to pick the chain up. Quests that need an earlier one in the "
             "chain are listed when that one is also within reach. Time is the usual "
             "time it took your characters (the middle of their times); \"~\" means "
             "nobody has done it yet, so it's your average for the zone.")
    zone_rows = {}                       # zone table row -> (zone, upgrades there)
    quest_rows = {}                      # quest list row -> questID

    def zone_picked():
        picked = zone_chooser.curselection()
        return zone_chooser.get(picked[0]) if picked else None

    def zone_above():
        try:
            return max(0, min(8, int(above_var.get())))
        except (tk.TclError, ValueError):
            return 3

    def zone_upgrades(who):
        """Upgrades from outdoor quests for `who`, per zone: ({zone: {"slots":
        {slot: best gain}, "quests": {questID: [(item, gain)]}}}, note)."""
        row = app.by_name.get(who)
        results = app.planner["results"]
        key = (who, app.role_for(who, row["class"]), app.levels_ahead())
        if key not in results:
            key = next((k for k in results if k[0] == who), None)
        if key is None:
            return None, ""
        rows, _places, stamp = results[key]
        out = {}
        for r in rows:
            if not r.get("best", True):
                continue
            for s in r["sources"]:
                if s["kind"] != "quest" or s.get("dungeon") or not s.get("zone"):
                    continue
                z = out.setdefault(s["zone"], {"slots": {}, "quests": defaultdict(list)})
                z["slots"][r["slot_id"]] = max(z["slots"].get(r["slot_id"], 0), r["gain"])
                z["quests"][s.get("id")].append((r["item"], r["gain"], s))
        return out, "Upgrades: quest rewards up to level %d for the %s role, checked %s." % (
            row["level"] + key[2], key[1], stamp)

    def show_zones(who=None):
        who = who or zone_picked()
        app.focus["zones"] = who
        hearth_note.configure(text="")
        hearth_map.pack_forget()
        zone_tab.clear()
        zone_quests.clear()
        zone_rows.clear()
        row = app.by_name.get(who)
        if not row or not gearplan:
            zone_note.configure(text="" if gearplan else
                                "Needs gearplan.py next to this script.")
            return
        if app.planner["obj"] is None or zone_state["obj"] is None:
            load_zone_data(who)
            return
        above = zone_above()
        try:
            xp = zone_xp(who, above) or {}
        except Exception as err:          # missing or unexpected Questie data
            errlog.note()
            zone_note.configure(text="Could not read Questie's quest data: %s" % err)
            return
        show_hearth(who, row)
        ups, up_note = zone_upgrades(who)
        names = set(xp) | set(ups or {})
        total = 0
        for name in names:
            z = xp.get(name) or {"zone": name, "xp": 0, "quests": [], "levels": 0}
            u = (ups or {}).get(name) or {"slots": {}, "quests": {}}
            if z["quests"]:
                lo, hi = z["lo"], z["hi"]
                levels = "%d-%d" % (lo, hi) if lo != hi else "%d" % lo
            else:
                lo, levels = 0, "-"
            gain = sum(u["slots"].values())
            total += z["xp"]
            mins = [quest_time(q[0], name, 0)[0] for q in z["quests"]]
            hours = sum(mins) / 60.0 if mins and None not in mins else 0
            rate = z["xp"] / hours if hours and z["xp"] else 0
            iid = zone_tab.add(
                (name, levels, len(z["quests"]) or "-",
                 format(z["xp"], ",") if z["xp"] else "-",
                 "%.1f" % z["levels"] if z["xp"] else "-",
                 "%.1f" % hours if hours else "",
                 format(int(rate), ",") if rate else "",
                 len(u["slots"]) or "", "%.1f" % gain if gain else ""),
                {"Zone": name.lower(), "Quest levels": lo, "Quests": len(z["quests"]),
                 "Quest XP": z["xp"], "Levels' worth": z["levels"],
                 "Hours": hours, "XP/hr": rate,
                 "Upgrades": len(u["slots"]), "Upgrade gain": gain})
            zone_rows[iid] = (z, u)
        zone_tab.descending["Quest XP"] = False
        zone_tab.sort("Quest XP")
        if row["level"] >= gearplan.MAX_LEVEL:
            note = "%s is level %d: quests give no XP at the level cap. " % (
                who, row["level"])
        else:
            note = ("%s, level %d (%.0f%% through it): quests up to level %d in %d zones, "
                    "%s XP in all. " % (who, row["level"], row["xp_pct"] or 0,
                                        row["level"] + above,
                                        sum(1 for z in xp.values() if z["xp"]),
                                        format(total, ",")))
        if ups is None and app.auto_var.get() and wowhead and who not in zone_state["tried"]:
            # Downloads are allowed: check upgrades straight away, once per
            # character, rather than wait for the button.
            zone_state["tried"].add(who)
            note += ("Checking which quest rewards beat %s's gear (the first time it "
                     "fetches item stats, a minute or two)..." % who)
            app.callbacks.after(10, lambda: check_zone_upgrades(auto=True))
        elif ups is None:
            note += ("Press Check upgrades to add the quest rewards that beat %s's gear "
                     "(the first time it fetches item stats, a minute or two)." % who)
        else:
            note += up_note
        pace = zone_pace()
        if pace and pace["count"]:
            note += (" Hours and XP/hr come from %d quests your characters have done "
                     "(%.1f minutes each on average)." % (
                         pace["count"], pace["secs"] / pace["count"] / 60.0))
        zone_note.configure(text=note)
        first = zone_tab.tree.get_children("")
        if first:
            zone_tab.tree.selection_set(first[0])
            zone_tab.tree.focus(first[0])
            show_zone_quests()

    # One worker owns the CASC index. Poll on Tk so a late response never
    # touches a destroyed window or a drawer that has moved to another place.

    map_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ForeverMap")
    game_addons = companion.addons_dir(app.sv_dir)
    app.trainer_data = whatstraining.load(game_addons)

    def map_task(work, finished):
        """Serialise cache maintenance with picture reads and writes."""
        def run():
            try:
                return work()
            except Exception:
                errlog.note()
                return None

        future = map_worker.submit(run)

        def check():
            if future.done():
                finished(future.result())
            else:
                app.callbacks.after(25, check)
        app.callbacks.after(25, check)

    def request_map(work, finished):
        map_task(lambda: work(gamemaps.local(game_addons, HERE)), finished)

    def up_to(continent, who):
        stack = app.nav["stack"]
        if len(stack) > 1 and stack[-2][0][:2] == ("world", continent):
            app.drawer_back()
        else:
            open_world(continent, who)

    def chart_characters(enabled):
        if "characters" not in enabled:
            return ()
        from pathlib import Path
        addons = Path(game_addons) if game_addons else None
        om = travel.OpenMap(addons)
        pins = []
        for name in app.visible():
            row = app.by_name[name]

            def estimate():
                place = app.where_is(name)
                if place:
                    zone, x, y = place[:3]
                    mid = outdoor.zone_id(app.planner["obj"].zones.get(zone))
                    if mid and x is not None and y is not None:
                        return travel.to_world(mid, x / 100, y / 100)
                return om.find(row["zone"]) or om.find(row.get("parent_zone") or row.get("bind"))

            def entrance(instance):
                doors = outdoor.entrances(app.the_journal(), addons, instance)
                if doors:
                    mid, (x, y, _), _source = doors[0]
                    return travel.to_world(mid, x, y)
                origin = app.recorded_origin(name)
                if origin:
                    zone, x, y = origin[0]
                    mid = outdoor.zone_id(app.planner["obj"].zones.get(zone))
                    return travel.to_world(mid, x / 100, y / 100)
                return next((spot for title, spot, *_ in om.instances
                             if journal.same_place(title, instance)), None)

            pin = maplayers.character(name, row, app.positions.get(name), entrance, estimate)
            if pin:
                pins.append(pin)
        return tuple(pins)

    def map_bar(parent, action):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=2)
        button = ttk.Button(bar, text="Large map", width=0, command=action)
        button.pack(side="left")
        label = ttk.Label(bar, text="", foreground=theme.GOLD, width=14, anchor="e")
        label.pack(side="right")
        label.button = button
        return label

    def floor_bar_controls(parent, canvas):
        def enlarge():
            image = canvas.floor_image
            if image is None or not canvas.floor_box:
                return
            app.hide_tip()
            scene = mapview.floor_scene(canvas, canvas.floor_box)
            mapview.LargeMap(app.root, canvas.floor_title, lambda done: done((image, (0, 0, 1, 1))),
                             scene, "Floor %")

        canvas.floor_box = canvas.floor_image = None
        canvas.coords_label = map_bar(parent, enlarge)
        canvas.coords_label.button.state(["disabled"])
        mapview.track(canvas, canvas.coords_label,
                      lambda x, y: mapview.coordinates(x, y, canvas.floor_box))

    def map_controls(parent, kind, redraw, resources=None):
        button = ttk.Menubutton(parent, text="Layers")
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        options = button.options = {}

        def toggle(key):
            value = options[key].get()
            maplayers.set_layer(app.settings, kind, key, value)
            if kind == "instance" and key == "route" and not value:
                app.dj_edit.set(False)
            app.persist_settings()
            redraw()

        def sync():
            enabled = maplayers.layers(app.settings, kind)
            for key, var in options.items():
                var.set(key in enabled)

        def filter_menu():
            sub = tk.Menu(menu, tearoff=False)
            button.filters = {}

            def apply(auto=False):
                selected = None if auto else [k for k, var in button.filters.items() if var.get()]
                gathering.choose(app.settings, kind, selected)
                maplayers.set_layer(app.settings, kind, "gathering", True)
                app.persist_settings()
                redraw()

            for k in gathering.available(app.loaded.get("gathering", {})):
                var = button.filters[k] = tk.BooleanVar(master=button, value=k in resources)
                sub.add_checkbutton(label=gathering.FILTERS[k], variable=var, command=apply)
            sub.add_separator()
            sub.add_command(label="Use character professions", command=lambda: apply(True))
            menu.add_cascade(label="    Gathering types", menu=sub)

        menu.configure(postcommand=sync)
        for key in maplayers.KINDS[kind]:
            options[key] = tk.BooleanVar(master=button)
            menu.add_checkbutton(label=maplayers.LABELS[key], variable=options[key],
                                 command=lambda k=key: toggle(k))
            if key == "gathering" and resources is not None:
                filter_menu()
        sync()
        button.pack(anchor="w", pady=2)

    def open_world(continent=None, who=None):
        import worldmap
        players = [app.EVERYONE] + app.visible()
        who = who if who in players else app.EVERYONE
        title = worldmap.NAMES.get(continent, "World map")
        stack = app.nav["stack"]
        if stack and stack[-1][0][:2] == ("world", continent):
            stack.pop()  # changing player or rechecking the level cap replaces this page
        text = app.detail_window(("world", continent, who), title, lambda: open_world(continent, who))
        if text is None:
            return
        owner = stack[-1]
        style = map_style()
        above = zone_above()
        row = dict(app.by_name.get(who) or {})
        saved_nodes = app.loaded.get("gathering", {})
        kinds = gathering.selection(app.settings, "world", app.prof_rows.get(who), gathering.available(saved_nodes))
        enabled = maplayers.layers(app.settings, "world", kinds)
        pins = chart_characters(enabled)
        cache = zone_state.setdefault("atlas", {})  # replaced on account refresh
        heading = [(title, "head")]
        if continent is not None:
            heading.append(("   ↑ World map", "link", ("call", lambda: up_to(None, who))))
        heading.append(("\n", None))
        app.rich_text(text, heading + [("Drawing map…", "dim")])
        text.update_idletasks()
        width = min(600, max(260, text.winfo_width() - 35))

        def active():
            return app.nav["open"] and stack and stack[-1] is owner

        def work():
            if "reader" not in cache:
                cache["reader"] = worldmap.Atlas(app.sv_dir, game_addons, completed=app.loaded.get("completed"))
            atlas = cache["reader"]
            zones = atlas.zones(who, row, above)
            if "gathering" in enabled:
                from dataclasses import replace
                zones = {mid: replace(z, skills=gathering.ranges(mid, saved_nodes, short=True, kinds=kinds))
                         for mid, z in zones.items()}
            art = None
            if style == "game" and game_addons:
                try:
                    art = gamemaps.local(game_addons, HERE).continent
                except Exception:
                    errlog.note()
            recorded = atlas.plan and who in atlas.plan.completed
            return worldmap.render(atlas, continent, zones, width, style, art, pins, enabled), zones, recorded

        def choose(target):
            if not active() or not target:
                return
            kind, value = target
            if kind == "character":
                app.choose_character(value.name, follow=False)
                app.select_row(app.chars_tab, value.name)
                open_world(continent, value.name)
            elif kind == "continent":
                open_world(value, who)
            elif kind == "zone":
                open_outdoor(zone=outdoor.ZONES[value][0], who=who)
            elif len(value) == 1:
                app.open_dungeon_named(*value[0])
            else:
                # Shared entrances (including wings) have individual links below.
                start = door_lines[tuple(value)]
                text.tag_remove("door_choice", "1.0", "end")
                text.tag_add("door_choice", start, f"{start} + {len(value)} lines")
                text.yview(start)

        def change(_event):
            if active():
                chosen = player.get()
                if mode.get().lower() != style:
                    set_map_style(mode.get().lower())
                if continent is not None and len(stack) > 1 and stack[-2][0][:2] == ("world", None):
                    stack[-2] = (("world", None, chosen), "World map", lambda: open_world(None, chosen))
                open_world(continent, chosen)

        door_lines = {}

        def show(result):
            if not active():
                return
            if not result:
                app.rich_text(text, heading + [("Could not draw this map. Try Clean in Settings.", "dim")])
                return
            from PIL import ImageTk
            nonlocal player, mode
            page, zones, recorded = result
            personal = row and any(z.count is not None for z in zones.values())
            parts = heading + [("\n", None)]  # character and style
            if page.style != style:
                note = "partly available" if page.style == "mixed" else "unavailable"
                parts.append((f"{style.title()} {note} · using Clean where needed\n", "dim"))
            if personal:
                for status, colour in worldmap.COLOURS.items():
                    if status != "All":
                        text.tag_configure(status, foreground=colour)
                        parts.append((status + "   ", status))
                parts.append(("\n", None))
            elif row:
                parts.append(("Quest data unavailable · estimated ranges only\n", "dim"))
            if personal and not recorded:
                parts.append(("No completion history · counts assume none done\n", "dim"))
            parts.append(("Estimated levels · recommended quest range\n", "sub"))
            if "gathering" in enabled:
                parts.append(("VoidGather · H Herbalism · M Mining · required skills\n", "dim"))
            image_line = 1 + sum(p[0].count("\n") for p in parts)
            parts.append(("\n", None))
            if continent is None:
                island = zones[2521]
                app.atlas_links[image_line + 1] = lambda: choose(("zone", island.mid))
                parts.extend([(island.details(), "atlas"), ("\n", None)])
                parts.append(("Choose a continent or open the island directly.\n", None))
                if personal:
                    parts.append(("\nIn range", "In range"))
                    parts.append((" covers your level. ", None))
                    parts.extend([("Can do", "Can do"), (" means you can earn quest XP outside "
                                  "the estimated range.\n", None), ("Too high", "Too high"),
                                  (" starts above your quest limit. ", None), ("No XP", "No XP"),
                                  (" means no eligible XP within that limit.\n", None)])
            else:
                parts.extend([("◆ Dungeon   ", "dungeon_door"), ("◆ Raid   ", "raid_door"),
                              ("Numbered doors offer a choice.\n", "dim")])
                text.tag_configure("dungeon_door", foreground="#cf99ff")
                text.tag_configure("raid_door", foreground="#ffbd4a")
                parts.append(("Full estimates appear below. City and Sparse have no recommendation.\n", "dim"))
                if personal:
                    parts.append((f"Remaining quests up to level {row['level'] + above} "
                                  f"({who} + {above}). Grey means no XP in this window.\n", "dim"))
                line = 1 + sum(p[0].count("\n") for p in parts)
                for z in sorted(zones.values(), key=lambda z: z.name):
                    if outdoor.ZONES[z.mid][1][0] == continent:
                        app.atlas_links[line] = lambda mid=z.mid: choose(("zone", mid))
                        parts.extend([(z.details(), "atlas"),
                                      ("  " + z.status if personal else "", z.status), ("\n", None)])
                        line += 1
                        for area, parent in outdoor.PARENT_MAPS.items():
                            if z.mid == parent:
                                app.atlas_links[line] = lambda name=area: open_outdoor(zone=name, who=who)
                                parts.append((f"   ↳ {area} · parent map\n", "atlas"))
                                line += 1
                if page.markers:
                    parts.append(("\nEntrances\n", "sub"))
                    line += 2
                for _, _, doors in page.markers:
                    door_lines[tuple(doors)] = f"{line}.0"
                    for name, raid in doors:
                        app.atlas_links[line] = lambda n=name, r=raid: app.open_dungeon_named(n, r)
                        parts.extend([("◆ ", "raid_door" if raid else "dungeon_door"),
                                      (name + "\n", "atlas")])
                        line += 1
                    parts.append(("\n", None))
                    line += 1

            app.rich_text(text, parts)
            text.configure(state="normal")
            text.tag_remove("hang", "1.0", "end")
            bar = ttk.Frame(text)
            player = ttk.Combobox(bar, width=18, values=players, state="readonly")
            player.set(who)
            player.pack(side="left", padx=(0, 6))
            mode = ttk.Combobox(bar, width=9, values=("Clean", "Terrain", "Game"), state="readonly")
            mode.set(style.title())
            mode.pack(side="left")
            if row:
                ttk.Label(bar, text=f"  Level {row['level']}").pack(side="left")
            for picker in (player, mode):
                picker.bind("<<ComboboxSelected>>", change)
            text.window_create("2.0", window=bar, pady=3)
            panel = tk.Frame(text, bg=text.cget("bg"))
            app.atlas_widgets.extend((bar, panel))
            photo = ImageTk.PhotoImage(page.image, master=text)
            picture = tk.Label(panel, image=photo, bd=0, highlightthickness=0)
            picture.photo = photo
            hint = "Choose a continent" if continent is None else "Choose a zone or ◆ entrance"
            info = tk.Label(panel, text=hint, anchor="w", bg=text.cget("bg"), fg=text.cget("fg"))
            info.place(x=0, y=0, relwidth=1)
            picture.pack(pady=(info.winfo_reqheight(), 0))

            def hover(event):
                target = page.hit(event.x, event.y)
                message = hint
                if target:
                    kind, value = target
                    if kind == "character":
                        message = value.hint()
                    elif kind == "continent":
                        message = worldmap.NAMES[value]
                    elif kind == "zone":
                        message = zones[value].details()
                    else:
                        message = " / ".join(n for n, raid in value)
                picture.configure(cursor="hand2" if target else "arrow")
                info.configure(text=message)

            picture.bind("<Motion>", hover)
            picture.bind("<Leave>", lambda e: info.configure(text=hint))
            picture.bind("<Button-1>", lambda e: choose(page.hit(e.x, e.y)))
            picture.bind("<MouseWheel>", lambda e: text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
            map_controls(panel, "world", lambda: open_world(continent, who), kinds)
            text.window_create(f"{image_line}.0", window=panel)
            text.configure(state="disabled")
            text.yview_moveto(0)

        player = mode = None
        map_task(work, show)

    def open_outdoor(zone=None, instance=None, who=None, pick=None, *, follow=None, stop=None):
        from pathlib import Path
        import travel
        addons = Path(game_addons) if game_addons else None
        title = instance or zone
        if not title:
            return
        if instance:
            who = who or app.dj_who.get() or None
            if who not in app.by_name:
                who = None
        map_key = ("outdoor", zone, instance, who, pick)
        if stop:
            map_key += (stop[3] if len(stop) > 3 else "quest", *stop[:2])
        if follow:
            map_key += (follow,)
            previous = map_follow.top(follow)
            if previous and previous[0] != map_key:
                app.nav["stack"].pop()  # the whole list visit occupies one Back step
        suffix = " — entrance map" if instance else " — outdoor map"
        text = app.detail_window(map_key, title + suffix,
                             lambda: open_outdoor(zone, instance, who, pick, follow=follow, stop=stop))
        if text is None:
            return
        key = app.nav["stack"][-1]
        text.update_idletasks()
        width = min(720, max(240, text.winfo_width() - 35))
        preference = (app.notes().get(instance) or {}).get("entrance_source") if instance else None

        def active():
            return app.nav["open"] and app.nav["stack"] and app.nav["stack"][-1] is key

        def display(body, available, selected="outdoor"):
            """Insert the source choice once, below the title, on the Tk thread."""
            app.rich_text(text, body)
            if not available:
                return
            options = journal.ENTRANCE_SOURCES
            picker = ttk.Combobox(text, state="readonly", width=18,
                                  values=[label for _, label in options])
            picker.current(next(i for i, (value, _) in enumerate(options) if value == selected))

            def switch(_event):
                if not active():
                    return
                source = options[picker.current()][0]
                if source == selected and source == (preference or "outdoor"):
                    return
                journal.set_entrance_source(app.note_entry(instance), source)
                app.save_notes_soon()
                app.nav["stack"].pop()
                open_outdoor(zone, instance, who, pick, follow=follow)

            picker.bind("<<ComboboxSelected>>", switch)
            app.atlas_widgets.append(picker)
            text.configure(state="normal")
            text.insert("2.0", "Map source  \n")
            text.window_create("2.end", window=picker, pady=4)
            text.configure(state="disabled")

        def ready(result):
            if not active():
                return
            available, sheet = result or (False, None)
            if sheet:
                from PIL import ImageTk
                image, legend = sheet
                body = [(instance + "\n", "head"), (journal.ATLAS_CREDIT + "\n", "dim"),
                        ("\n", None), ("Entrance legend\n", "sub")]
                for label, name in legend:
                    body.extend([((str(label) if label else "·") + "   ", "sub"), (name + "\n", None)])
                display(body, True, "atlas")
                text.tag_remove("hang", "1.0", "end")
                text.outdoor_photo = ImageTk.PhotoImage(image, master=text)
                text.configure(state="normal")
                panel = ttk.Frame(text)
                app.atlas_widgets.append(panel)
                picture = tk.Label(panel, image=text.outdoor_photo, bd=0, highlightthickness=0)
                picture.pack()

                def load(done):
                    def original():
                        found = journal.atlas_maps(instance, entrance=True)[0]
                        return journal.open_floor(journal.atlas_floor(*found))
                    map_task(original, lambda img: done((img, (0, 0, 1, 1)) if img else None))

                coords = map_bar(panel, lambda: mapview.LargeMap(app.root, instance, load, unit="Diagram %"))
                mapview.track(picture, coords, lambda x, y: mapview.coordinates(
                    x, y, (0, 0, image.width, image.height)))
                text.window_create("4.0", window=panel)
                text.configure(state="disabled")
                text.yview_moveto(0)
                return
            # Snapshot account state before computing positions on the worker.
            row = app.traveller(who, app.by_name.get(who) or {})
            note_spot = stop and len(stop) > 4 and stop[4] == "Quest notes"
            route_to = who and (instance or note_spot)
            start = journey_position(who) if route_to else None
            j = app.the_journal() if instance else None
            # Whose flight points to show: the instance's character, else the
            # one picked in the Zones tab.
            fp_who = who if who in app.by_name else (app.current_character() or zone_picked())
            fp_row = dict(app.by_name.get(fp_who) or {})

            def prepare():
                om = travel.OpenMap(addons)
                found = outdoor.entrances(j, addons, instance) if instance else []
                index = pick
                origin = journey_start(om, row, start) if route_to else (None, "")
                known = known_fp(om, fp_who)
                if index is None and len(found) > 1 and who:
                    index = quickest_entrance(om, addons, row, origin[0], found, known)
                index = index if index is not None and 0 <= index < len(found) else 0
                mid, spot, source = found[index] if found else (outdoor.zone_id(zone), None, "")
                others = [(i, f) for i, f in enumerate(found) if i != index]
                goal = travel.to_world(mid, spot[0], spot[1]) if spot else None
                directions = []
                journey, side = None, 3
                if stop and mid:
                    x, y, journey = stop[:3]
                    spot = (x / 100, y / 100, stop[3] if len(stop) > 3 else "Quest stop")
                    goal = travel.to_world(mid, spot[0], spot[1])
                    side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
                    if note_spot and who and om and goal:
                        journey, side = outdoor_journey(om, addons, who, goal, spot[2],
                                                        directions, row, origin)
                    elif journey:
                        dest = spot[2] if len(stop) > 3 else zone
                        directions = [(line + "\n", "directions")
                                      for line in travel.describe(om, journey, dest)]
                elif goal and who and om:
                    try:
                        journey, side = outdoor_journey(om, addons, who, goal, instance,
                                                        directions, row, origin)
                    except Exception:
                        errlog.note()
                elif goal and not om:
                    directions.append(("Flight points and boats are missing (data/openmap).\n", None))
                elif goal:
                    directions.append(("\nChoose a character in the Character list for directions.\n",
                                       "dim"))
                if side == 3 and known is not None and fp_row:
                    side = 2 if fp_row.get("race") in gearplan.HORDE_RACES else 1
                return (om, mid, spot, source, others, goal, directions, journey, side, index,
                        known, fp_who)

            def prepared(data):
                if not active():
                    return
                if not data:
                    display([(title + "\n", "head"), ("Outdoor map unavailable.\n", "dim")], available)
                    return
                show_outdoor(text, zone, instance, who, follow, addons, width, active,
                             lambda body: display(body, available), preference == "atlas", data, stop)

            map_task(prepare, prepared)

        def lookup():
            found = journal.atlas_maps(instance, entrance=True)
            if journal.entrance_source({"entrance_source": preference}, found) == "atlas":
                return True, journal.entrance_sheet(found[0], width)
            return bool(found), None

        app.rich_text(text, [(title + "\n", "head"), ("Loading map…", "dim")])
        if instance:
            map_task(lookup, ready)
        else:
            ready(None)

    def show_outdoor(text, zone, instance, who, follow, addons, width, active,
                     display, unavailable, data, stop=None):
        import travel
        (om, map_id, spot, source, others, goal, directions, journey, side, pick,
         known, fp_who) = data
        zone_name = outdoor.ZONES.get(map_id, (zone or instance, None))[0]
        parent = zone if zone in outdoor.PARENT_MAPS else None
        parts = [(parent or zone_name, "head")]
        if map_id in outdoor.ZONES:
            continent = outdoor.ZONES[map_id][1][0]
            import worldmap
            if continent not in worldmap.NAMES:
                continent = None
            parts.append(("   ↑ " + worldmap.NAMES.get(continent, "World map"), "link",
                          ("call", lambda: up_to(continent, who or zone_picked()))))
        parts.append(("\n", None))
        if unavailable:
            parts.append(("Atlas entrance unavailable. Showing the outdoor view.\n", "dim"))
        if parent:
            parts.append((f"Showing {zone_name}. This quest area has no separate map.\n", "dim"))
        elif map_id not in outdoor.ZONES and (zone or spot):
            parts.append(("No outdoor map available for this location.\n", "dim"))
        if stop and spot:
            parts.append(("%s • %.1f, %.1f (approximate approach)\n" %
                          (spot[2], *stop[:2]), "dim"))
            if len(stop) > 3:
                credit = stop[4] if len(stop) > 4 else "Class trainer  ·  " + voidquest.CREDIT
                parts.append((credit + "\n", "dim"))
        elif spot:
            parts.append(("%s entrance • %.1f, %.1f (%s)\n" %
                          (instance, spot[0] * 100, spot[1] * 100, source), None))
        elif instance:
            parts.append(("No outdoor entrance coordinates found for this instance.\n", None))
        for i, (other_map, other_spot, other_source) in others:
            parts.append(("Also: %s %.1f, %.1f (%s)  " % (
                outdoor.ZONES.get(other_map, ("?",))[0], other_spot[0] * 100, other_spot[1] * 100,
                other_source), "dim"))
            parts.append(("show this one\n", "link", ("call", lambda i=i: (
                app.nav["stack"].pop() if app.nav["stack"] else None,
                open_outdoor(zone, instance, who, i, follow=follow)))))
        parts.extend(directions)
        if map_id in outdoor.ZONES:
            parts.append(("Open interactive world map\n", "link", ("url", outdoor.web_map(map_id, spot))))
        style = map_style()

        saved = app.loaded.get("gathering", {})
        skills = app.prof_rows.get(fp_who) if fp_who in app.by_name else None
        kinds = gathering.selection(app.settings, "outdoor", skills, gathering.available(saved))
        enabled = maplayers.layers(app.settings, "outdoor", kinds)
        pins = chart_characters(enabled)
        features = maplayers.notes(app.quest_book, map_id) if "notes" in enabled else ()
        if "gathering" in enabled:
            nodes = tuple(gathering.features(map_id, saved, skills, kinds))
            features += nodes
            span = gathering.ranges(map_id, saved, kinds=kinds)
            labels = ", ".join(label for key, label in gathering.FILTERS.items() if key in kinds)
            parts.append(((labels or "No types selected") + "\n", "dim"))
            parts.append((f"VoidGather · {len(nodes)} spots · {span or 'no known requirements'}\n", "sub"))
            if nodes:
                parts.append(((fp_who if fp_who in app.by_name else "No character") + "   ", None))
                for key, label in (("red", "too low"), ("orange", "orange"), ("yellow", "yellow"),
                                   ("green", "green"), ("grey", "grey"), ("unknown", "unknown")):
                    text.tag_configure("g_" + key, foreground=gathering.COLOURS[key])
                    parts.append(("● " + label + "  ", "g_" + key))
                parts.append(("\n", None))
        target = None
        if stop and len(stop) > 4 and stop[4] == "Quest notes":
            target = "notes"
        elif instance:
            target = "raids" if any(r[0] == instance for r in instanceref.RAIDS.values()) else "dungeons"

        def render(selected, maps=None, size=width):
            return travel.draw_map(addons, om, map_id, size, goal, spot[2] if stop and spot else instance or "",
                                   journey, side, style=selected, game_maps=maps, known=known,
                                   pins=pins, enabled=enabled, features=features, target_layer=target)

        def show(image, ready):
            if not active():
                return
            if image is None:
                display(parts + [("No map could be drawn for this zone.\n", "dim")])
                return
            from PIL import ImageTk
            text.outdoor_photo = ImageTk.PhotoImage(image, master=text)
            actual = image.info.get("map_style", "clean")
            caption = {"terrain": "Terrain from OpenMap", "game": "Game map from WoW Forever",
                       "clean": "Drawn from OpenMap's open map data"}[actual]
            if image.info.get("schematic"):
                caption = "Airship docks · zone coordinates (%) · no coastline data"
            if actual != style:
                caption += f" ({style.title()} unavailable, showing Clean)"
            legend = []
            if "flights" in enabled:
                legend += [("●", "fp_a"), ("●", "fp_h"), ("●", "fp_n"),
                           (" flight points (Alliance, Horde, both)  ", None)]
            for key, label in (("boats", "■ boats and zeppelins"), ("notes", "■ quest notes")):
                if key in enabled and (key != "notes" or any(f.quest for f in features)):
                    legend.append((label + "  ", "fp_a" if key == "notes" else None))
            if {"dungeons", "raids"} & enabled:
                legend.append(("◆ instances  ", None))
            if goal and (not target or target in enabled):
                legend.append(("★ " + (spot[2] if stop and spot else "entrance") + "  ", None))
            if journey and "route" in enabled:
                legend.append(("cyan walk  ", None))
            if image.info.get("unknown_fp"):
                legend.append((f"○ unlearned by {fp_who}", None))
            display(parts + [(caption + " • north up\n", None)] + legend + [("\n", None)])
            text.tag_configure("fp_a", foreground=travel.FACTION_COLOUR[1])
            text.tag_configure("fp_h", foreground=travel.FACTION_COLOUR[2])
            text.tag_configure("fp_n", foreground=travel.FACTION_COLOUR[3])
            text.configure(state="normal")
            text.insert("end", "Map style  ")
            styles = [("clean", "Clean (drawn)")]
            if terrain_ready(addons):
                styles.append(("terrain", "Terrain (painted)"))
            picker = ttk.Combobox(text, state="readonly", width=21)

            def update_styles(available):
                if not active() or not picker.winfo_exists():
                    return
                if available:
                    styles.append(("game", "Game (in-game map)"))
                picker.configure(values=[label for _, label in styles])
                picker.current(next((i for i, (value, _) in enumerate(styles) if value == actual), 0))

            def restyle(_event=None):
                chosen = styles[picker.current()][0]
                if active() and (chosen != style or chosen != actual):
                    set_map_style(chosen)
                    app.nav["stack"].pop()
                    open_outdoor(zone, instance, who, pick, follow=follow, stop=stop)

            update_styles(ready)
            picker.bind("<<ComboboxSelected>>", restyle)
            text.window_create("end", window=picker)
            text.insert("end", "\n")
            panel = ttk.Frame(text)
            app.atlas_widgets.extend((picker, panel))
            picture = tk.Label(panel, image=text.outdoor_photo, bd=0, highlightthickness=0)
            picture.pack()

            def redraw(person=who):
                if active():
                    app.hide_tip()
                    app.nav["stack"].pop()
                    open_outdoor(zone, instance, person, pick, follow=follow, stop=stop)

            def point(event, click=False):
                pin = maplayers.hit(image, event.x, event.y)
                nearby = maplayers.nearby(image, event.x, event.y)
                quest = next((item.quest for item in nearby if item.quest), None)
                picture.configure(cursor="hand2" if pin or quest else "arrow")
                if pin and click:
                    app.choose_character(pin.name, follow=False)
                    app.select_row(app.chars_tab, pin.name)
                    redraw(pin.name)
                elif pin:
                    app.show_tip(event, [pin.hint()])
                elif quest and click:
                    app.hide_tip()
                    app.open_quest(quest)
                elif nearby:
                    app.show_tip(event, list(dict.fromkeys(item.label for item in nearby)))
                else:
                    app.hide_tip()

            zone_bounds = outdoor.ZONES[map_id][1]

            def large():
                app.hide_tip()

                def load(done):
                    def build():
                        maps = gamemaps.local(addons, HERE) if actual == "game" else None
                        # Redraw the original layers at source scale, not a stretched drawer bitmap.
                        bounds = image.info["bounds"]
                        span = (bounds[4] - bounds[2]) / (zone_bounds[4] - zone_bounds[2])
                        wide = min(3600, max(1800, round(1024 * span)))
                        result = render(actual, maps, wide)
                        return (result, mapview.zone_box(result.info["bounds"], zone_bounds)) if result else None
                    map_task(build, done)
                mapview.LargeMap(app.root, zone_name, load)

            coords = map_bar(panel, large)
            normalised = mapview.zone_box(image.info["bounds"], zone_bounds)
            mapview.track(picture, coords, lambda x, y: mapview.coordinates(
                x, y, (0, 0, image.width, image.height), normalised), point)
            picture.bind("<Leave>", lambda e: app.hide_tip())
            picture.bind("<Button-1>", lambda e: point(e, True))
            picture.bind("<MouseWheel>", lambda e: text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
            map_controls(panel, "outdoor", redraw, kinds)
            text.window_create("end", window=panel)
            text.configure(state="disabled")
            if style != "game" and game_addons:
                request_map(lambda maps: maps.available(map_id), update_styles)

        def fallback():
            app.rich_text(text, parts + [("Drawing map…\n", "dim")])
            map_task(lambda: render("clean" if style == "game" else style),
                     lambda image: show(image, False))

        if map_id not in outdoor.ZONES:
            display(parts)
        elif style == "game" and game_addons:
            app.rich_text(text, parts + [("Loading game map…\n", "dim")])
            def map_loaded(image):
                if not active():
                    return
                if image is None:
                    fallback()
                else:
                    show(image, image.info.get("map_style") == "game")

            request_map(lambda maps: render("game", maps), map_loaded)
        else:
            fallback()

    def map_style():
        return gamemaps.outdoor_style(app.settings)

    def set_map_style(style):
        app.settings["map_style"] = style
        app.persist_settings()

    def apply_map_prefer(j):
        """Tell the journal which dungeon map source to show first."""
        j.prefer = gamemaps.PREFERENCES.get(gamemaps.preference(app.settings),
                                            gamemaps.PREFERENCES["journal"])

    def set_map_prefer(value):
        app.settings["map_prefer"] = value
        app.persist_settings()
        j = app.dungeon_state.get("journal")
        if j:
            apply_map_prefer(j)
            e = app.picked_entry()
            if e:
                app.map_state["personal"] = None
                app.map_state["key"] = None
                app.dj_edit.set(False)
                app.dj_floor.set("")
                app.show_map(e)

    def terrain_ready(addons):
        import outdoor
        return outdoor.terrain_available(addons)

    def known_fp(om, who):
        """The flight point IDs `who` has learned (companion addon), or None
        when none are recorded, which plans treat as all known."""
        record = app.taxi.get(who) if who else None
        return om.known_ids(record[0]) if record and om else None

    def quickest_entrance(om, addons, row, start, found, known=None):
        """The index of the entrance `who` reaches soonest (0 when unknown)."""
        import travel
        if not om:
            return 0
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        if start is None:
            return 0
        nets = travel.walknets(addons)
        best, best_time = 0, None
        for i, (map_id, spot, _source) in enumerate(found):
            try:
                goal = travel.to_world(map_id, spot[0], spot[1])
                plan = travel.plan(om, start, goal, side, row.get("level") or 1, nets, "",
                                   known=known, character=row)
            except Exception:
                errlog.note()
                plan = None
            if plan and (best_time is None or plan["seconds"] < best_time):
                best, best_time = i, plan["seconds"]
        return best

    def journey_position(who):
        import travel
        place = app.where_is(who)
        plan = app.rank_planner()
        if place and place[1] is not None and plan is not None:
            map_id = outdoor_zone_id(plan.zones.get(place[0], ""))
            return travel.to_world(map_id, place[1] / 100, place[2] / 100) if map_id else None
        return None

    def journey_start(om, row, start):
        start_label = (om.place_name(start) or outdoor_name(start)) if start else ""
        if start is None and row.get("zone"):
            start = om.find(row["zone"])
            start_label = row["zone"]
        return start, start_label

    def outdoor_journey(om, addons, who, goal, instance, parts, row, origin):
        """Add the way for `who` to reach goal to parts; returns (journey, side)."""
        import travel
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        nets = travel.walknets(addons)
        start, start_label = origin
        faction = "Horde" if side == 2 else "Alliance"
        parts.append(("\nGetting there: %s (%s, level %s)\n" % (who, faction, level), "head"))
        known = known_fp(om, who)
        journey = travel.plan(om, start, goal, side, level, nets, start_label or "where you are",
                              known=known, character=row)
        if journey is None:
            parts.append(("No route found from %s.\n" % (start_label or "where they logged out"), None))
            return None, side
        shown = journey
        if any(leg.get("cooldown") for leg in journey["legs"]):
            # No live cooldown information. Keep a usable alternative.
            alternative = travel.plan(om, start, goal, side, level, nets, start_label or "where you are",
                                      known=known, character=dict(row, used={8690, 556, 23442, 23453}))
        else:
            alternative = None
        for route in (journey, alternative):
            if route is None:
                continue
            if route is alternative:
                parts.append(("If that is on cooldown:\n", "sub"))
            for i, line in enumerate(travel.describe(om, route, instance), 1):
                parts.append(("%d. %s\n" % (i, line), None))
            parts.append(("Total %s.\n" % travel.minutes(route["seconds"]), None))
        source = "recorded abilities" if row.get("known_spells") is not None and om.travel else "level estimate"
        mount = "%.1f yd/s (%s)" % (journey["speed"], source)
        if known is None:
            flights = ("Assumes every %s flight point is known (open a flight master's map "
                       "once with the companion addon to record %s's)" % (faction, who))
        else:
            flights = "Uses the %d flight points %s has learned" % (len(known), who)
        parts.append(("Starts from %s. %s; ground speed "
                      "is %s. Times are approximate.\n" % (app.origin_label(who, f"where {who} last logged out or quested"),
                                                   flights, mount), "dim"))
        return shown, side

    def outdoor_zone_id(name):
        import outdoor
        return outdoor.zone_id(name or "")

    def outdoor_name(spot):
        import outdoor
        import travel
        zid = travel.zone_at(*spot)
        return outdoor.ZONES[zid][0] if zid else ""

    map_follow = outdoor.MapFollower(app.root, app.nav, open_outdoor)

    def selected_zone_row():
        picked = zone_tab.tree.selection()
        return zone_rows.get(picked[0]) if picked else None

    def open_selected_zone():
        row = selected_zone_row()
        if row:
            open_outdoor(zone=row[0]["zone"], follow="zone")

    def show_zone_quests(_event=None):
        zone_quests.clear()
        quest_rows.clear()
        row = selected_zone_row()
        map_follow.select("zone", row[0]["zone"] if row else None)
        if not row:
            return
        z, u = row
        listed = set()
        for qid, name, level, xp in z["quests"]:
            gives = u["quests"].get(qid) or []
            text = ", ".join("%s (+%.1f)" % (app.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, rate = quest_time(qid, z["zone"], xp)
            quest_rows[zone_quests.add((name, level, format(xp, ","), took, rate, text),
                            {"Quest": name.lower(), "Level": level, "XP": xp,
                             "Time": mins or 0,
                             "XP/hr": xp * 60.0 / mins if mins and xp else 0,
                             "Upgrade": -max([g for _i, g, _s in gives] or [0])})] = qid
            listed.add(qid)
        # Rewards from quests beyond the XP window (or with no XP data).
        extra = defaultdict(list)
        for qid, gives in u["quests"].items():
            if qid not in listed:
                extra[qid] += gives
        for qid, gives in extra.items():
            s = gives[0][2]
            text = ", ".join("%s (+%.1f)" % (app.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, _rate = quest_time(qid, z["zone"], 0)
            quest_rows[zone_quests.add((s["name"], s["level"], "-", took, "", text),
                            {"Quest": s["name"].lower(), "Level": s["level"], "XP": 0,
                             "Time": mins or 0, "XP/hr": 0,
                             "Upgrade": -max(g for _i, g, _s in gives)})] = qid
        # Quests that give an upgrade first (best first), then by level.
        for iid in zone_quests.tree.get_children(""):
            k = zone_quests.keys[iid]
            k["Upgrade"] = (k["Upgrade"], k["Level"], k["Quest"])
        zone_quests.descending["Upgrade"] = True
        zone_quests.sort("Upgrade")

    def load_zone_data(who):
        """Read the Questie and AtlasLoot data on a worker thread, then show."""
        if zone_state.get("loading"):
            return
        zone_state["loading"] = True
        zone_note.configure(text="Reading Questie's quest data...")
        plan, zx = app.planner["obj"], zone_state["obj"]

        def work():
            try:
                source = plan or app.new_quest_planner()
                reader = zx or gearplan.ZoneXP(app.sv_dir, db=source.db, zones=source.zones, notes=app.quest_book)
                if zx is None:
                    reader.quests()
            except Exception as err:
                errlog.note()
                app.callbacks.after(0, complete, None, None, err)
                return
            app.callbacks.after(0, complete, source, reader, None)

        def done(source, reader, err):
            if app.planner["obj"] is None:
                app.planner["obj"] = source
            if zone_state["obj"] is None:
                zone_state["obj"] = reader
            zone_state["loading"] = False
            if err is not None:
                zone_note.configure(text="Could not read Questie's quest data (is Questie "
                                         "installed?): %s" % err)
                return
            if zone_picked():
                show_zones(zone_picked())

        complete = app.snapshot.guard(done)
        threading.Thread(target=work, daemon=True).start()

    def fill_zones():
        current = app.current_character() or zone_picked()
        app.focus["zones"] = None
        zone_chooser.delete(0, "end")
        names = app.visible()
        for name in names:
            zone_chooser.insert("end", name)
            zone_chooser.itemconfig("end",
                                    foreground=theme.class_colour(app.by_name[name]["class"]))
        if names:
            at = names.index(current) if current in names else 0
            zone_chooser.selection_set(at)
            zone_chooser.see(at)
        if notebook.select() == str(zone_frame):
            show_zones()

    def check_zone_upgrades(auto=False):
        who = zone_picked()
        if not who:
            return
        if app.fetching["busy"] and auto:
            # An icon download is running: try again when it is done.
            app.callbacks.after(2000, lambda: zone_picked() == who and check_zone_upgrades(True))
            return
        if app.fetching["busy"]:
            zone_note.configure(text="A Wowhead fetch is already running - try again when "
                                     "it finishes.")
            return
        zone_button.state(["disabled"])
        zone_note.configure(text="Checking quest rewards for %s..." % who)
        app.find_upgrades(who)

    def on_zone_pick(_event=None):
        who = zone_picked()
        if who:
            app.choose_character(who)
            if who != app.focus["zones"]:
                show_zones(who)

    zone_chooser.bind("<<ListboxSelect>>", on_zone_pick)
    zone_tab.tree.bind("<<TreeviewSelect>>", show_zone_quests)

    def zone_quest_open(_event=None):
        qid = quest_rows.get(zone_quests.tree.focus())
        if qid:
            app.open_quest(qid)
    zone_quests.tree.bind("<Double-1>", zone_quest_open)
    zone_quests.tree.bind("<Return>", zone_quest_open)
    above_pick.configure(command=lambda: show_zones())
    above_pick.bind("<Return>", lambda _e: show_zones())
    zone_button.configure(command=lambda: check_zone_upgrades())

    def reset_zones():
        zone_state.update(obj=None, pace=None, loading=False)
        zone_state.pop("atlas", None)

    app.snapshot.on_reset(reset_zones)
    app.snapshot.register_cache(zone_state["cache"])
    app.snapshot.register_cache(zone_state["tried"])
    app.snapshot.register_cache(hearth_cache)

    app.tab(notebook, zone_frame, "zones", fill_zones)

    # Interfaces used by the other pages.
    app.apply_map_prefer = apply_map_prefer
    app.floor_bar_controls = floor_bar_controls
    app.game_addons = game_addons
    app.journey_position = journey_position
    app.journey_start = journey_start
    app.known_fp = known_fp
    app.map_controls = map_controls
    app.map_follow = map_follow
    app.map_style = map_style
    app.map_task = map_task
    app.map_worker = map_worker
    app.open_outdoor = open_outdoor
    app.open_world = open_world
    app.outdoor_name = outdoor_name
    app.outdoor_zone_id = outdoor_zone_id
    app.quest_rows = quest_rows
    app.request_map = request_map
    app.set_map_prefer = set_map_prefer
    app.set_map_style = set_map_style
    app.show_zones = show_zones
    app.wrap_zones = wrap_zones
    app.zone_above = zone_above
    app.zone_button = zone_button
    app.zone_chooser = zone_chooser
    app.zone_frame = zone_frame
    app.zone_note = zone_note
    app.zone_pace = zone_pace
    app.zone_picked = zone_picked
    app.zone_quests = zone_quests
    app.zone_state = zone_state
    app.zone_tab = zone_tab
    app.zone_upgrades = zone_upgrades
    app.zone_xp = zone_xp
