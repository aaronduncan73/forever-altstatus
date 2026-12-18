"""Professions controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altdata
    import identity
    import profplan
    import skillup
    import theme
    import tkinter as tk
    from altdata import DIFFICULTY, DIFFICULTY_FG, coin, money, next_rank
    from altgui import HERE
    from collections import defaultdict
    from functools import partial
    from tkinter import ttk

    # ---- Professions ------------------------------------------------------
    # The rank grid on top; click a profession cell and that character's
    # recipes for it are listed underneath.
    prof_frame = ttk.Frame(notebook)
    notebook.add(prof_frame, text="Professions")
    prof_split = ttk.PanedWindow(prof_frame, orient="vertical")
    app.remember_split("professions", prof_split)
    prof_split.pack(fill="both", expand=True)

    prof_tab = app.Table("Professions", ("Character",) + tuple(app.prof_names),
                     (150,) + (105,) * len(app.prof_names), set(app.prof_names),
                     parent=prof_split)
    prof_split.add(prof_tab.frame, weight=1)

    recipe_box = ttk.Frame(prof_split)
    prof_split.add(recipe_box, weight=2)
    recipe_heading = ttk.Label(recipe_box, anchor="w", padding=(4, 8, 4, 2),
                               font=theme.font(1, True))
    recipe_heading.pack(side="top", fill="x")
    recipe_tab = app.Table("Recipes", ("Recipe", "Category", "Skill-up", "Can make",
                                   "Gathered / crafted (have)", "Vendor (have, each)",
                                   "Vendor cost"),
                       (210, 140, 70, 70, 330, 300, 85), {"Can make", "Vendor cost"},
                       parent=recipe_box)
    recipe_tab.frame.pack(side="top", fill="both", expand=True)
    for value, colour in DIFFICULTY_FG.items():
        recipe_tab.tree.tag_configure("d%d" % value, foreground=colour)
    recipe_tab.footer.pack_forget()
    # The reagents are in the details panel now (click a recipe), so the list
    # keeps to the columns worth scanning and sorting.
    recipe_tab.tree.configure(displaycolumns=("Recipe", "Category", "Skill-up", "Can make",
                                              "Vendor cost"))
    app.add_help(prof_frame, "Ranks",
             "▲ means you can train now. Journeyman, Expert and Artisan can be learned "
             "at 50, 125 and 200 (levels 10, 20 and 35). You need them to go past "
             "75, 150 and 225 respectively. Secondary skills may need a book or quest.")
    app.add_help(prof_frame, "Recipes",
             "Click a profession, then a recipe for reagents. Can make counts bags and "
             "bank. — means reagents are unknown, 0 means materials are short. "
             "+ ? means some vendor prices are missing. Orange always gives a skill "
             "point, yellow usually, green sometimes and grey never.")
    app.add_help(prof_frame, "Levelling plan",
             "Choose a character and profession, then Show plan. It also counts that "
             "character's mailbox. Follow the Forever guide to your cap or change the "
             "target. The account estimate lists what others can send, excluding "
             "soulbound items and materials kept for someone else. Mark future "
             "professions proposed or confirmed. Learning one supersedes the plan.")

    picked_prof = {"who": None, "prof": None}

    recipe_rows = {}                     # recipe list row -> (recipe, who, profession)

    # -- Levelling plan: a profession's route for one character, with what
    # the rest of the account can send them (profplan.py).
    plan_bar = ttk.Frame(recipe_box)
    plan_bar.pack(side="top", fill="x", before=recipe_heading)
    ttk.Label(plan_bar, text="Levelling plan for", padding=(4, 6)).pack(side="left")
    plan_who = tk.StringVar()
    plan_who_box = ttk.Combobox(plan_bar, textvariable=plan_who, state="readonly", width=16)
    plan_who_box.pack(side="left", padx=4)
    ttk.Label(plan_bar, text="in", padding=(4, 6)).pack(side="left")
    plan_prof = tk.StringVar()
    plan_prof_box = ttk.Combobox(
        plan_bar, textvariable=plan_prof, state="readonly", width=16,
        values=[profplan.R.ROUTES[k]["name"] for k in sorted(profplan.R.ROUTES)])
    plan_prof_box.pack(side="left", padx=4)
    show_plan = ttk.Button(plan_bar, text="Show plan", command=lambda: open_plan())
    show_plan.pack(side="left", padx=8)
    plan_notice = ttk.Label(plan_bar, anchor="w", justify="left")
    plan_notice.pack(side="left", fill="x", expand=True)
    plan_notice.bind("<Configure>", lambda e: plan_notice.configure(wraplength=max(100, e.width - 8)))

    def select_route(prof):
        selected, notice = profplan.plan_sync(prof, plan_prof.get())
        plan_prof.set(selected)
        plan_notice.configure(text=notice)
        show_plan.state(["disabled"] if notice or not plan_who.get() else ["!disabled"])

    plan_prof_box.bind("<<ComboboxSelected>>", lambda e: select_route(plan_prof.get()))

    def raw_plans():
        if "profession plan" in app.pending_writes:
            return app.pending_writes["profession plan"][0]
        return profplan.load_plans(HERE)

    def write_plans(data):
        return app.persist("profession plan", data, lambda raw: profplan.save_plans(HERE, raw))

    def load_plan_data():
        """profession-plan.json, with its characters (saved by GUID) turned
        into the names shown; the rest is kept to be saved back untouched."""
        raw = raw_plans()
        plans, plans_rest = app.by_label(raw.get("plans"))
        reserves, reserves_rest = app.by_label(raw.get("reserves"))
        return {"plans": plans, "reserves": reserves,
                "_rest": {"plans": plans_rest, "reserves": reserves_rest}}

    def migrate_saved():
        """Move roles, goals and plans saved under a name (older files) or a
        provisional full-name key to the character's GUID key while the name
        still belongs to one character, so they aren't stranded when a second
        character with that name turns up. Files are only written if
        something moved."""
        raw = app.load_raw_roles()
        if raw:
            top = {k: v for k, v in raw.items() if not k.startswith("_")}
            top, moved = identity.migrate(app.by_name, top)
            second, moved2 = identity.migrate(app.by_name, raw.get("_second") or {})
            prefs, moved3 = identity.migrate(app.by_name, raw.get("_prefs") or {})
            if moved or moved2 or moved3:
                out = {k: v for k, v in raw.items() if k.startswith("_")}
                out.update(top)
                if second:
                    out["_second"] = second
                if prefs:
                    out["_prefs"] = prefs
                app.write_roles(out)
        previous = app.settings.get("goals", [])
        goals, conflicts = identity.migrate_goals(app.by_name, previous)
        if goals != previous:
            app.settings["goals"] = goals
            if conflicts:
                app.settings.setdefault("goal_conflicts", []).extend(conflicts)
            app.persist_settings()
        plans = raw_plans()
        new_plans, m1 = identity.migrate(app.by_name, plans.get("plans"))
        new_res, m2 = identity.migrate(app.by_name, plans.get("reserves"))
        if m1 or m2:
            write_plans({"plans": new_plans, "reserves": new_res})

    migrate_saved()
    plan_data = {"data": load_plan_data()}

    def follow_profession(who):
        # Keep the chosen profession, including an unlearned levelling plan.
        if who != picked_prof["who"]:
            picked_prof["who"] = who
            show_recipes()
        if who != plan_who.get():
            plan_who.set(who)
        app.select_row(prof_tab, who)

    def on_plan_pick(_event):
        who = plan_who.get()
        if who in app.visible():
            app.choose_character(who)
            follow_profession(who)

    plan_who_box.bind("<<ComboboxSelected>>", on_plan_pick)

    def plan_sync():
        """Follow the character and profession picked in the grid."""
        names = list(app.visible())
        plan_who_box.configure(values=names)
        who, prof = picked_prof["who"], picked_prof["prof"]
        if who in names:
            plan_who.set(who)
        elif plan_who.get() not in names:
            plan_who.set(names[0] if names else "")
        select_route(prof)

    def save_plan_data():
        data = plan_data["data"]
        rest = data.get("_rest") or {}
        return write_plans({
            "plans": app.by_key(data["plans"], rest.get("plans") or {}),
            "reserves": app.by_key(data["reserves"], rest.get("reserves") or {})})

    def plan_target(who, prof):
        """Where the plan stops: what was set, else the current cap, else 75."""
        entry = (plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        if entry.get("target"):
            return entry["target"]
        rank, top = app.prof_rows.get(who, {}).get(prof, (0, 0))
        return top if top and top > rank else (300 if rank else 75)

    def plan_route(who, prof, target=None):
        key = profplan.route_key(prof)
        if not key:
            return None
        cls = (app.by_name.get(who) or {}).get("class")
        return profplan.Route(key, to=target or plan_target(who, prof), cls=cls)

    def plan_holdings():
        return profplan.Holdings(app.items)

    def item_link(route, key, count=None, *, label=None):
        """(text, style, link) for an item named in a route."""
        item_id = plan_holdings_ids.get(key) or plan_recipe_ids.get(key)
        label = (label or route.show(key)) + ("" if count is None else " x%d" % count)
        return (label, "", ("item", item_id)) if item_id else (label, "")

    plan_holdings_ids = {}
    plan_recipe_ids = {}

    def vendor_each(route, key, data):
        each = skillup.vendor(data, key, plan_holdings_ids, app.vendor_prices)
        return each if each is not None else profplan.R.VENDOR_PRICES.get(route.show(key))

    def change_plan(who, prof, status=None, target=None):
        profplan.set_status(plan_data["data"], who, prof,
                            status or ((plan_data["data"]["plans"].get(who) or {})
                                       .get(prof) or {}).get("status") or "proposed",
                            target=target)
        save_plan_data()
        open_plan(who, prof, again=True)

    def change_reserve(who, key, count, prof):
        kept = plan_data["data"]["reserves"].setdefault(who, {})
        if count:
            kept[key] = count
        else:
            kept.pop(key, None)
        save_plan_data()
        open_plan(who, prof, again=True)

    def drop_hint(data, item):
        def npc_name(npc):
            db, _ = app.questie_db()
            return db.npc(npc).get(1) if db else None
        return skillup.drop_source(data.get("sources", {}).get(str(item), {}), npc_name)

    def plan_steps(parts, result, top, level, data):
        """One block per remaining craft. Only scheduled batches spend stock."""
        route, start, who = result["route"], result["start"], result["who"]
        gates = profplan.training(start, route.target, top, level)
        known = [r.get("name") for r in (app.recipes.get(who, {}).get(route.name) or {}).get("recipes", ())]
        estimate = skillup.estimate(result, gates, data, plan_holdings_ids, app.vendor_prices, app.market, known)

        def price(value):
            return "no price" if value is None else altdata.coin(value) if value else "0c"

        if estimate["points"]:
            incomplete = estimate["partial"]
            heading = "Known subtotal" if incomplete else "Estimated total"
            average = "per skill-up unavailable" if incomplete else price(estimate["average"]) + " per skill-up"
            parts.append((f"{heading}  {price(estimate['total'])}  ·  {average}\n", "sub"))
            ranks = price(estimate["training"])
            if None in estimate["ranks"].values():
                ranks += " + unknown"
            parts.append((f"Rank training {ranks}  ·  Possible lessons {price(estimate['lessons'])}\n", ""))
            origin = "installed" if data.get("installed") else "bundled" if data else "unavailable"
            parts.append((f"SkillUp Forever ({origin}). Includes held materials and listed extras. "
                          "Base fees assume unrecorded lessons are needed. Books, tools and "
                          "unlisted fees excluded.\n", "dim"))

        def cost_lines(costs, missing, sources):
            breakdown = [f"{kind} {price(value)}" for kind, value in costs.items()]
            if missing:
                breakdown.append("no price for " + ", ".join(missing))
            parts.append(("Batch  " + (" · ".join(breakdown) or "inputs counted earlier") + "\n", "dim"))
            for craft, lesson in sources:
                if "fee" in lesson:
                    parts.append((f"Learn {craft}", "link", ("call", partial(
                        app.open_trainer, who, route.name, craft))))
                    parts.append((f"  ·  {price(lesson['fee'])}\n", "dim"))
                item = lesson.get("item")
                if item:
                    label = app.item_name(item)
                    if label == f"item {item}":
                        label = f"Recipe for {craft} (#{item})"
                    hint = drop_hint(data, item)
                    prompt = "Or use " if "fee" in lesson else "Learn from "
                    parts.append((prompt + label, "link", ("call", partial(
                        app.open_recipe_source, who, craft, item))))
                    parts.append(((" · " + hint if hint else "") + "\n", "dim"))

        def ingredients(counts, factor=1):
            for i, (key, n) in enumerate(counts.items()):
                if i:
                    parts.append((", ", "dim"))
                parts.append(("%d " % (n * factor), ""))
                parts.append(item_link(route, key))

        def train(gate):
            rank, cap, need, ready = gate
            parts.append(("Train %s before %d (level %d)%s · %s\n" % (
                rank, cap, need, "" if ready else ", %s is %s" % (who, level),
                price(estimate["ranks"][cap])),
                "sub" if ready else "bad"))
            app.trainer_line(parts, who, route.name, rank)

        def supplies(row):
            actual = row["actual"]
            batch = actual["batch"] if actual else None
            state = row["state"]
            if state == "short":
                parts.append(("Short  ·  %d of %d crafts possible" % (
                    actual["crafts"], row["count"]), "bad"))
            elif state == "later":
                parts.append(("Later  ·  earlier materials needed" if row["short"] else
                              "Later  ·  no further shortage forecast", "dim"))
            elif state == "mail":
                parts.append(("Ready after mail" + (" and purchase" if batch.buy else ""), ""))
            elif state == "buy":
                parts.append(("Ready after buying", ""))
            else:
                parts.append(("Ready", "gain"))
            if row["short"]:
                parts.append(("\nMissing  ", "bad" if actual else "dim"))
                ingredients(row["short"])
            parts.append(("\n", ""))
            totals = row["totals"]
            parts.append(("Ingredients  ·  full step\n", "sub"))
            if not actual:
                parts.append(("Forecast only · stock not allocated\n", "dim"))
            elif actual["crafts"] < row["count"]:
                parts.append((f"Sources below cover {actual['crafts']} crafts now.\n", "dim"))

            def allocation(key, total):
                parts.append(item_link(route, key))
                parts.append((f"  {total}", "sub"))
                use = row["allocations"].get(key)
                if use:
                    sources = [f"{n} in " + ("mailbox" if loc == "mail" else loc)
                               for loc, n in use["used"].items()]
                    here = sum(use["before"].values())
                    if here > sum(use["used"].values()):
                        sources.append(f"{here} held before this step")
                    if use["crafted"]:
                        sources.append(f"{use['crafted']} from crafting")
                    for transfer in use["send"]:
                        loc = transfer["where"] if transfer["where"] != "mail" else "mailbox"
                        sources.append(f"send {transfer['count']} from {transfer['from']}'s {loc}"
                                       + ("*" if transfer["unknown"] else ""))
                    if sources:
                        parts.append(("  ·  " + ", ".join(sources), ""))
                if key in row["short"]:
                    parts.append((f"  ·  short {row['short'][key]}", "bad"))
                parts.append(("\n", ""))
                if not use or not use["buy"]:
                    return
                n = use["buy"]
                note = profplan.R.NOT_VENDOR.get(route.show(key))
                if note:
                    parts.append((f"Get {n} · {note}\n", "dim"))
                    return
                each = vendor_each(route, key, data)
                cost = price(n * each if each is not None else None)
                parts.append((f"Buy {n} {route.show(key)}  ·  {cost}\n", "gain"))
                places = app.vendor_places(who, plan_holdings_ids.get(key))
                if places:
                    app.service_line(parts, who, app.access_for(who).visit(places[0]))
                else:
                    parts.append(("No suitable vendor located.\n", "dim"))

            for key, total in totals.items():
                allocation(key, total)
            planned = row["forecast"].needed
            indirect = {k: n for k, n in planned.items() if k not in totals}
            for key in row["allocations"]:
                if key not in totals:
                    indirect.setdefault(key, batch.needed[key])
            if indirect:
                parts.append(("For preparation\n", "dim"))
                for key, total in indirect.items():
                    allocation(key, total)

        if start >= route.target:
            parts.append(("Target reached. Choose a higher target to continue.\n"
                          if start < route.end else "Route complete.\n", "gain"))
        for row, costs in zip(result["steps"], estimate["rows"]):
            e, count = row["entry"], row["count"]
            extra = e["kind"] == "extra"
            parts.append(("\n", ""))
            if not extra:
                while gates and gates[0][1] <= max(start, e["from"]):
                    train(gates.pop(0))
            if row["current"]:
                parts.append(("CURRENT  ", "gain"))
            if extra:
                parts.append(("Optional at %d  " % e["skill"], "dim"))
            else:
                parts.append(("%d–%d  " % (max(start, e["from"]), e["to"]), "sub"))
            if e["kind"] == "manual":
                parts.append((e["craft"] + "  ·  manual\n", "sub"))
            else:
                # A forecast includes any missing ingredients. These preparation
                # quantities are for the whole remaining step, even if blocked.
                batch = (row["actual"]["batch"] if row["actual"] and not row["short"]
                         else row["forecast"])
                if batch.made:
                    parts.append(("Prepare for the full step\n", "dim"))
                    for key, qty in batch.made.items():
                        rec = route.make[key]
                        if rec["split"]:
                            parts.append(("Split ", ""))
                            ingredients(rec["reagents"], qty // rec["yields"])
                            parts.append((" into ", "dim"))
                            parts.append(item_link(route, key, qty))
                            parts.append(("\n", ""))
                            continue
                        parts.append(("Make ", ""))
                        parts.append(item_link(route, key, qty))
                        parts.append(("  (", "dim"))
                        ingredients(rec["reagents"], qty // rec["yields"])
                        parts.append((")\n", "dim"))
                parts.append(item_link(route, e["craft"].lower(), label=e["craft"]))
                parts.append((" × %d" % count, "sub"))
                if e["yields"] > 1:
                    parts.append(("  ·  makes %d" % (count * e["yields"]), "dim"))
                parts.append(("\n", ""))
                cost_lines(*costs)
            # Some guide ranges cross a cap, e.g. Alchemy 70–90.
            if not extra:
                while gates and gates[0][1] < e["to"]:
                    train(gates.pop(0))
            if e["kind"] != "manual":
                supplies(row)
                if e.get("source"):
                    parts.append((e["source"] + "\n", "dim"))

    def open_plan(who=None, prof=None, again=False):
        who = who or plan_who.get()
        prof = prof or plan_prof.get()
        if not who or not prof:
            return
        route = plan_route(who, prof)
        if route is None:
            app.say("There's no levelling route for %s yet." % prof)
            return
        key = ("plan", who, prof)
        if again and app.nav["stack"] and app.nav["stack"][-1][0] == key:
            app.nav["stack"].pop()
        text = app.detail_window(key, "%s plan: %s" % (prof, who),
                             lambda: open_plan(who, prof))
        if text is None:
            return
        holdings = plan_holdings()
        plan_holdings_ids.clear()
        plan_holdings_ids.update(holdings.ids)
        plan_prices = skillup.load(app.game_addons)
        for key, (item, _price) in plan_prices.get("vendors", {}).items():
            plan_holdings_ids.setdefault(key, item)
        for item_id, name in app.item_names.items():
            plan_holdings_ids.setdefault(str(name).lower(), item_id)
        # Output IDs can be known from a recipe even if no one holds the
        # item. Keep link lookups independent of the existing price lookup.
        plan_recipe_ids.clear()
        for book in app.recipes.values():
            for recipe in (book.get(prof) or {}).get("recipes", ()):
                if recipe.get("item") and recipe.get("name"):
                    plan_recipe_ids.setdefault(recipe["name"].lower(), recipe["item"])
        reserves = plan_data["data"]["reserves"]
        rank, top = app.prof_rows.get(who, {}).get(prof, (0, 0))
        level = (app.by_name.get(who) or {}).get("level")
        start = max(rank, 1)
        route.vendors(plan_holdings_ids, app.vendor_ids, lambda item: app.item_sources(item).get("vendors"))
        result = profplan.plan(route, who, holdings, start, reserves)
        parts = [("%s - %s\n" % (who, prof), "sub")]

        places, origin = app.nearby(who)
        if prof in places:
            parts.append(("Nearest " + prof + " trainer from " + origin + "\n", "sub"))
            if not app.trainer_line(parts, who, prof):
                app.service_line(parts, who, places[prof])
            parts.append(("Check rank requirements below before travelling.\n\n", "dim"))
        else:
            parts.append(("Nearest services\n", "link", ("call", lambda: app.open_services(who))))

        # Plan status next to what the game shows.
        entry = (plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        status = entry.get("status")
        if rank:
            parts.append(("Learned: %d/%d" % (rank, top), "gain"))
            if status == "proposed":
                parts.append(("  (your plan still says proposed: ", "dim"))
                parts.append(("mark it confirmed", "", (
                    "call", lambda: change_plan(who, prof, "confirmed"))))
                parts.append((")", "dim"))
            elif status:
                parts.append(("  (plan: %s)" % status, "dim"))
            parts.append(("\n", ""))
        else:
            parts.append(("Not learned. Plan: %s   " % (status or "none"), ""))
            for choice, label in (("proposed", "propose"), ("confirmed", "confirm"),
                                  ("superseded", "drop")):
                if choice != status:
                    parts.append((label, "", ("call", lambda c=choice: change_plan(
                        who, prof, c))))
                    parts.append(("   ", ""))
            parts.append(("\n", ""))
        if entry.get("history"):
            parts.append(("History: %s\n" % ", ".join(
                "%s %s" % (status_word, when) for when, status_word in entry["history"]),
                "dim"))

        target_text = ("Plan from %d to %d" % (start, route.target) if start < route.target
                       else "Target %d reached" % route.target)
        parts.append((target_text + "   ", ""))
        for cap in sorted({c for c in (top, 75, 150, 225, 300)
                           if c and c > start and c != route.target}):
            parts.append(("to %d" % cap, "", ("call", lambda c=cap: change_plan(
                who, prof, target=c))))
            parts.append(("  ", ""))
        parts.append(("\n", ""))

        def jump(heading):
            index = text.search("\n" + heading + "\n", "1.0", stopindex="end")
            if index:
                text.yview(index + " +1line")

        parts += [("\nSteps\n", "head"),
                  ("Jump to materials", "", ("call", lambda: jump("How far the materials go"))),
                  ("  ·  Estimated crafts in route order\n", "dim")]
        if result["steps"] and not result["steps"][0]["current"] and start < route.target:
            parts.append(("Jump to current step", "", ("call", lambda: text.yview(
                text.search("CURRENT  ", "1.0", stopindex="end") or "1.0"))))
            parts.append(("\n", ""))
        plan_steps(parts, result, top, level, plan_prices)

        def reach(label, sim):
            stop = sim["stopped"]
            why = ("all the way" if not stop else "runs out in %s (%d-%d)"
                   % (stop["craft"], stop["from"], stop["to"]))
            parts.append(("%s: ~%d, %s\n" % (label, sim["skill"], why),
                          "gain" if not stop else ""))
        parts.append(("\nHow far the materials go\n", "head"))
        parts.append(("Back to steps\n", "", ("call", lambda: jump("Steps"))))
        reach("With %s's own" % who, result["own"])
        if result["reserved"]:
            reach("With what's kept for %s too" % who, result["reserved"])
        reach("With what everyone can send", result["account"])
        if app.combined:
            parts.append(("Between accounts, send tradeable items by mail. Account bank tools "
                          "only work within one account.\n", "dim"))
        for line in result["account"]["assumed"]:
            parts.append(("(assumes %s first)\n" % line, "dim"))
        if result["held_back"]:
            kept = "; ".join("%s for %s" % (", ".join(
                "%s %d" % (route.show(k), n) for k, n in c.items()), target)
                for target, c in sorted(result["held_back"].items()))
            parts.append(("Kept for others: %s. Without that: ~%d\n"
                          % (kept, result["free_reach"]), "dim"))
        def transfer_label(name):
            account = app.by_name.get(name, {}).get("account")
            if app.combined and account and not name.endswith(f" ({account})"):
                return f"{name} ({account})"
            return name

        parts.append(("\nTo send %s\n" % transfer_label(who), "sub"))
        if not result["transfers"]:
            parts.append(("Nothing: %s\n" % (
                "their own stock is enough" if result["own"]["skill"] >= route.target
                else "no transfers for the reachable steps"), "dim"))
        groups = defaultdict(list)
        for t in result["transfers"]:
            groups[(t["from"], t["where"])].append(t)
        for (sender, where), rows in sorted(
                groups.items(), key=lambda g: (g[0][0] != who, g[0][1] == "mail", g[0])):
            if sender == who:
                head = "Waiting in %s's mailbox (collect it first): " % who
            elif where == "mail":
                head = "%s, still in their mailbox: " % transfer_label(sender)
            else:
                head = "From %s's %s: " % (transfer_label(sender), where)
            parts.append((head, ""))
            for n, t in enumerate(rows):
                if n:
                    parts.append((", ", ""))
                parts.append(item_link(route, t["key"], t["count"]))
                if t["unknown"]:
                    parts.append(("*", "dim"))
            parts.append(("\n", ""))
        if any(t["unknown"] for t in result["transfers"]):
            parts.append(("* from Altoholic's copy, which doesn't record whether an item "
                          "is soulbound\n", "dim"))

        if result["vendor"]:
            parts.append(("\nFrom a vendor\n", "sub"))
            total, unknown = 0, False
            for k in route.order(list(result["vendor"])):
                n = result["vendor"][k]
                each = vendor_each(route, k, plan_prices)
                parts.append(item_link(route, k, n))
                if each is None:
                    unknown = True
                    parts.append(("  ?\n", "dim"))
                else:
                    total += each * n
                    parts.append(("  %s\n" % money(each * n), "dim"))
            parts.append(("Total %s%s\n" % (money(total), " + ?" if unknown else ""), ""))

        short = +result["rest"].short
        parts.append(("\nStill missing for the rest of the route\n", "sub"))
        if not short:
            parts.append(("Nothing: the account has it all\n", "gain"))
        mine = reserves.get(who) or {}
        for k in route.order(list(short)):
            parts.append(item_link(route, k, short[k]))
            parts.append(("   ", ""))
        if short:
            parts.append(("\n", ""))

        parts.append(("\nKept for %s\n" % who, "sub"))
        parts.append(("Kept materials stay out of everyone else's plans.\n", "dim"))
        for k, n in sorted(mine.items()):
            parts.append(("%s %d  " % (route.show(k), n), ""))
            parts.append(("release", "", ("call", lambda k=k: change_reserve(who, k, 0, prof))))
            parts.append(("\n", ""))
        drawn = result["account"]["ledger"].drawn
        offer = [(k, drawn[k]) for k in route.order(drawn)
                 if k not in mine and k not in route.bought]
        if offer:
            parts.append(("Keep what this plan uses: ", "dim"))
            for n, (k, count) in enumerate(offer):
                if n:
                    parts.append(("  ", ""))
                parts.append(("%s %d" % (route.show(k), count), "", (
                    "call", lambda k=k, c=count: change_reserve(who, k, c, prof))))
            parts.append(("\n", ""))
        effects = profplan.reserve_effect(
            lambda w, p: plan_route(w, p), holdings, reserves,
            {w: r for w, r in app.prof_rows.items() if w != who}) if reserves else []
        for other, other_prof, with_r, without in effects:
            parts.append(("%s's %s: ~%d with these kept, ~%d without\n" % (
                other, other_prof, with_r, without), "dim"))

        if route.notes:
            parts.append(("\nNotes\n", "sub"))
            parts += [("%s\n" % note, "dim") for note in route.notes]
        if route.source:
            parts += [("\n", ""), ("Route from wow-professions.com", "",
                                   ("url", route.source)), ("\n", "")]
        app.rich_text(text, parts)
        # The normal two-column hanging indent wastes space on long recipes.
        text.tag_remove("hang", "1.0", "end")
        text.tag_configure("plan_wrap", lmargin2="10p")
        text.tag_add("plan_wrap", "1.0", "end")

    def show_recipes():
        recipe_tab.clear()
        recipe_rows.clear()
        who, prof = picked_prof["who"], picked_prof["prof"]
        if not who or who not in app.visible():
            # Nobody picked yet: the first character shown with recipes saved.
            who = next((w for w in app.visible() if app.recipes.get(w)), None)
            prof = next((p for p in app.prof_names if p in app.recipes.get(who, {})), None) \
                if who else None
            picked_prof.update(who=who, prof=prof)
        if not who or not prof:
            recipe_heading.configure(
                text="Click a character's profession above to list their recipes here.")
            return
        rank = app.prof_rows.get(who, {}).get(prof)
        entry = app.recipes.get(who, {}).get(prof)
        if not rank:
            recipe_heading.configure(text="%s doesn't know %s." % (who, prof))
            return
        if entry is None:
            recipe_heading.configure(
                text="%s - %s %d/%d. No recipes recorded yet: open the %s window on %s "
                     "once in game with the Forever Alt Status addon on."
                     % (who, prof, rank[0], rank[1], prof, who))
            return

        unnamed = 0
        unpriced = set()
        for r in entry["recipes"]:
            gathered, bought = [], []
            cost, cost_known = 0, True
            for item_id, qty, have in r["reagents"]:
                name = app.item_names.get(item_id)
                if not name:
                    unnamed += 1
                    name = "item %d" % item_id
                if item_id in app.vendor_ids:
                    each = app.vendor_prices.get(item_id)
                    if each is None:
                        cost_known = False
                        unpriced.add(item_id)
                        bought.append("%s x%d (%d)" % (name, qty, have))
                    else:
                        cost += each * qty
                        bought.append("%s x%d (%d, %s)" % (name, qty, have, coin(each)))
                else:
                    gathered.append("%s x%d (%d)" % (name, qty, have))
            if not bought:
                cost_text, cost_sort = "", -1
            else:
                cost_text = altdata.recipe_vendor_cost(cost, cost_known)
                cost_sort = cost if cost_known else cost + 0.5
            capacity, capacity_sort = altdata.recipe_capacity(r["can_make"])
            colour = r["colour"]
            made = " (makes %d)" % r["made"] if r["made"] and r["made"] > 1 else ""
            gathered_text = ", ".join(gathered) or \
                ("-" if bought else "(reagents not recorded)")
            bought_text = ", ".join(bought) or "-"
            recipe_rows[recipe_tab.add(
                (r["name"] + made, r["category"] or "-",
                 DIFFICULTY.get(colour, "?"),
                 capacity,
                 gathered_text, bought_text, cost_text),
                {"Recipe": r["name"].lower(),
                 "Category": (r["category_order"], r["category"].lower(), r["name"].lower()),
                 "Skill-up": (9 if colour is None else colour, r["name"].lower()),
                 "Can make": capacity_sort,
                 "Gathered / crafted (have)": gathered_text.lower(),
                 "Vendor (have, each)": bought_text.lower(),
                 "Vendor cost": cost_sort},
                tags=("d%d" % colour,) if colour is not None else ())] = (r, who, prof)

        bits = ["%s - %s %d/%d" % (who, prof, entry["skill"], entry["max"]),
                "%d recipes" % len(entry["recipes"])]
        if entry["read_at"] is not None and entry["read_at"] != entry["skill"]:
            bits.append("colours as of skill %d - open the window in game to update"
                        % entry["read_at"])
        if unpriced:
            bits.append("%d vendor reagent%s without a price: visit a vendor that sells "
                        "%s with the Forever Alt Status addon on" % (
                            len(unpriced), "" if len(unpriced) == 1 else "s",
                            "it" if len(unpriced) == 1 else "them"))
        if unnamed:
            bits.append("%d unnamed reagent%s: %s" % (
                unnamed, "" if unnamed == 1 else "s",
                "looking them up on Wowhead..." if app.fetching["busy"]
                else "Data > Fetch from Wowhead names them"))
        recipe_heading.configure(text="   ·   ".join(bits))
        # Default order is the game's: category, then name.
        if recipe_tab.last_sort:
            recipe_tab.resort()
        else:
            recipe_tab.sort("Category")

    def on_prof_click(event):
        tree = prof_tab.tree
        if tree.identify_region(event.x, event.y) != "cell":
            return
        iid = tree.identify_row(event.y)
        index = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
        if not iid or index < 0:
            return
        who = tree.item(iid, "values")[0]
        if index == 0:
            # The name itself: their first profession with recipes recorded.
            known = app.recipes.get(who, {})
            prof = next((p for p in app.prof_names if p in known), None) \
                or next(iter(app.prof_rows.get(who, {})), None)
        else:
            prof = prof_tab.columns[index]
        app.choose_character(who)
        picked_prof.update(who=who, prof=prof)
        show_recipes()
        plan_sync()

    prof_tab.tree.bind("<ButtonRelease-1>", on_prof_click)

    def fill_professions():
        prof_tab.clear()
        for who in app.visible():
            entry = app.prof_rows.get(who, {})
            values, sort_values = [who], {"Character": who.lower()}
            for profession in app.prof_names:
                rank, maximum = entry.get(profession, (0, 0))
                if profession not in entry:
                    text = ""                     # blank, so the ranks stand out
                elif maximum:
                    text = "%d/%d" % (rank, maximum)
                    step = next_rank(profession, rank, maximum,
                                     (app.by_name.get(who) or {}).get("level") or 0)
                    if step and step[0] == "ready":
                        text += "  \u25b2"       # the next rank can be learned
                else:
                    text = str(rank)
                values.append(text)
                sort_values[profession] = rank if profession in entry else -1
            prof_tab.add(tuple(values), sort_values)
        if app.prof_from_skillet:
            prof_tab.footer.configure(
                text="From Skillet (may include unlearned professions): %s."
                     % ", ".join(app.prof_from_skillet))
            prof_tab.footer.pack(side="bottom", fill="x", before=prof_tab.body)
        else:
            prof_tab.footer.pack_forget()
        prof_tab.resort()
        who = app.current_character()
        if who:
            picked_prof["who"] = who
            app.select_row(prof_tab, who)
        show_recipes()
        plan_sync()

    app.tab(notebook, prof_frame, "professions", fill_professions)

    # Interfaces used by the other pages.
    app.drop_hint = drop_hint
    app.follow_profession = follow_profession
    app.load_plan_data = load_plan_data
    app.migrate_saved = migrate_saved
    app.open_plan = open_plan
    app.picked_prof = picked_prof
    app.plan_data = plan_data
    app.plan_sync = plan_sync
    app.prof_frame = prof_frame
    app.prof_tab = prof_tab
    app.recipe_rows = recipe_rows
    app.recipe_tab = recipe_tab
    app.show_recipes = show_recipes
    return change_plan, open_plan, plan_data, plan_target
