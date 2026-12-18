"""Shared rich text for What next, ranked starts and dungeon preparation."""
from functools import partial

import errlog


def title(h):
    return "%s %.0f,%.0f" % (h["zone"], h["x"], h["y"])


def travel(h):
    kinds = [leg["kind"] for leg in (h.get("journey") or {}).get("legs", [])]
    modes = list(dict.fromkeys("flight" if k == "fly" else k for k in kinds if k != "walk"))
    how = " by " + " and ".join(modes) if modes else " on foot" if kinds else " estimated"
    return ("%d min" % round(h["travel"]) if h["travel"] >= 1 else "<1 min") + how


def quests(parts, h, uncertain):
    for e in h["quests"]:
        parts.append(("\t", ""))
        parts.append((e["name"], "", ("quest", e["id"])))
        bits = ["%d" % e["level"]]
        if e.get("action") and not e.get("ready"):
            bits.append(e["action"].lower())
        if e.get("ready"):
            ready = "probably done, hand in" if uncertain else "done, hand in"
            bits.append(ready + (" to %s" % e["to"] if e["to"] else ""))
        elif e["status"] == "log":
            bits.append("in the log" + (", hand in to %s" % e["to"] if e["to"] else ""))
        elif e["from"]:
            bits.append("from %s" % e["from"])
        parts.append(("  (%s)" % ", ".join(bits), "dim"))
        parts.append(("  %s XP" % format(e["xp"], ","), ""))
        if e["upgrade"]:
            parts.append(("  +%.1f upgrade" % e["upgrade"], "gain"))
        if e["hard"]:
            parts.append(("  harder", "bad"))
        parts.append(("\n", ""))
    if h["unlocks"]:
        parts.append(("\tLeads on to: ", "dim"))
        for i, (qid, name) in enumerate(h["unlocks"][:6]):
            parts.append((", " if i else "", "dim"))
            parts.append((name, "", ("quest", qid)))
        parts.append(("\n", ""))


def stops(parts, route, journey, uncertain, show_map):
    hubs = route["stops"]
    parts.append(("\nYour route: %d stop%s in order\n" % (len(hubs), "" if len(hubs) == 1 else "s"), "head"))
    for n, h in enumerate(hubs, 1):
        parts.append(("\n%s · %s to %s\n" % ("Then" if n > 1 else "Start", travel(h), h["zone"]), "dim"))
        parts.append((f"{n}. {title(h)}", "sub"))
        directions = []
        if h.get("journey") and journey:
            try:
                directions = journey.directions(h)
            except Exception:
                errlog.note()
        if directions:
            stop = (h["x"], h["y"], h["journey"])
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        elif any(e.get("action") for e in h["quests"]):
            stop = (h["x"], h["y"], None, "Preparation", "Quest stop")
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        parts.append(("\n%d quest%s · %s XP · about %d min incl. travel\n" %
                      (len(h["quests"]), "" if len(h["quests"]) == 1 else "s",
                       format(h["xp"], ","), round(h["minutes"] + h["travel"])), "dim"))
        if directions:
            parts.append((" ".join(directions) + "\n", "directions"))
        quests(parts, h, uncertain)


def alternatives(parts, text, others, expanded, choose, uncertain):
    """Only the quest bodies are elided. Reuse ten tags across all characters."""
    if not others:
        return
    parts.append(("\nOther places to start (ranked)\n", "head"))
    parts.append(("Select a place to show or hide its quests.\n", "dim"))

    def toggle(tag, key):
        expanded.symmetric_difference_update({key})
        text.tag_configure(tag, elide=key not in expanded)

    for n, h in enumerate(others, 1):
        tag, key = "alt_body_%d" % n, h["key"]
        text.tag_configure(tag, elide=key not in expanded)
        parts.append((f"\n{n}. {title(h)}", "link", ("call", partial(toggle, tag, key))))
        total = round(h["minutes"] + h["travel"])
        parts.append((f"\n{h['xp']:,} XP · {total} min incl. {travel(h)} travel\n", "dim"))
        body = []
        quests(body, h, uncertain)
        for part in body:
            parts.append((*part[:2], part[2] if len(part) > 2 else None, tag))
        parts.append(("Start the route here\n", "link", ("call", partial(choose, key))))


def build(app, notebook):
    import altdata
    import instanceref
    from altdata import SKILL_NAMES, money, next_rank
    from altgui import gearplan
    from collections import defaultdict

    render_stops = stops

    def traveller(who, row):
        """Snapshot carried items only. Neither bank nor mail can pay a cast."""
        return dict(row, bags={i["id"]: i["count"] for i in app.items
                               if i["character"] == who and i["where"] == "bags"},
                    engineering=app.prof_rows.get(who, {}).get("Engineering", (0, 0))[0])

    def quest_journey(zx, row, who):
        """Plan inter-zone journeys using this character's known flight points."""
        from pathlib import Path
        import travel
        try:
            om = travel.OpenMap(Path(app.game_addons) if app.game_addons else None)
        except Exception:
            errlog.note()
            return None
        if not om:
            return None
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        return travel.QuestJourneys(om, zx.zone_name, side, level, app.known_fp(om, who), traveller(who, row))

    def last_place(who, zx):
        """(zoneID, x, y, name) where `who` last took or handed in a quest,
        from Questie's journey, or None."""
        for e in reversed(app.journeys.get(who) or []):
            if e.get("Event") == "Quest" and e.get("Quest"):
                places = zx.quest_places(e["Quest"])
                return places["end"] if e.get("SubType") == "Complete" else places["start"]
        return None

    def recorded_origin(who):
        pos = app.positions.get(who)
        if not pos:
            return None
        plan = rank_planner()
        if not plan:
            return None
        names = app.planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        return altdata.saved_origin(pos, app.journeys.get(who) or (), names,
                                    quest_zone_xp() if pos.get("instance") else None)

    def origin_label(who, fallback):
        saved = recorded_origin(who)
        return f"where {who} logged out ({saved[1]})" if saved else fallback

    def where_is(who):
        """Prefer a fresh map fix, then the previous zone and quest estimates."""
        plan = rank_planner()
        if plan is None:
            return None
        row = app.by_name.get(who) or {}
        names = app.planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        saved = recorded_origin(who)
        if saved:
            return saved[0]
        zone = names.get(row.get("zone"))
        spot = None
        zx = quest_zone_xp()
        if zx is not None:
            try:
                spot = last_place(who, zx)
            except Exception:
                errlog.note()
        return altdata.estimated_origin(app.positions.get(who), app.journeys.get(who) or (), zone, spot)

    def rank_planner():
        """Questie's data for where to train, loaded on first use."""
        if app.planner.get("obj") is None and gearplan:
            try:
                app.planner["obj"] = new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return app.planner.get("obj")

    def weapon_hint(who, skill):
        """Where `who` learns weapon skill line `skill`: text naming the
        nearest weapon masters, or ""."""
        plan = rank_planner()
        row = app.by_name.get(who) or {}
        if plan is None or not row:
            return ""
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("weapon", who, skill)
        cache = app.planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = gearplan.weapon_trainers(plan.db, skill, faction,
                                                      where_is(who))
            except Exception:
                errlog.note()
                cache[key] = []
        places = cache[key]
        if not places:
            return ""

        def place(p):
            spot = (" %.1f, %.1f" % (p["x"], p["y"])) if p["x"] is not None else ""
            return "%s, %s%s" % (p["name"], plan.zones.get(p["zone"])
                                 or "zone %d" % p["zone"], spot)
        cost = money(gearplan.WEAPON_SKILL_COST.get(skill, 1000))
        need = gearplan.WEAPON_SKILL_LEVEL.get(skill)
        return "Learn %s from %s%s (%s%s)" % (
            SKILL_NAMES.get(skill, "it"), place(places[0]),
            "".join(" or " + place(p) for p in places[1:]), cost,
            ", from level %d" % need if need else "")

    def rank_hint(who, profession, maximum, *, details=False):
        """How `who` learns the next rank of `profession`: (short text for
        the alerts strip, parts for the details panel), or None."""
        step = altdata.NEXT_RANK.get(maximum)
        plan = rank_planner()
        row = app.by_name.get(who) or {}
        if details and step:
            place = nearby(who)[0].get((profession, step[0]))
            if place:
                parts = [("Quickest trainer\n", "sub")]
                app.service_line(parts, who, place)
                return place["name"], parts
        if not step or plan is None:
            return None
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("rank", who, profession, maximum)
        cache = app.planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = gearplan.rank_help(plan.db, profession, step[0], faction,
                                                where_is(who))
            except Exception:
                errlog.note()
                cache[key] = None
        found = cache[key]
        if not found:
            return None

        def place(p):
            spot = (" %.1f, %.1f" % (p["x"], p["y"])) if None not in (p["x"], p["y"]) else ""
            far = " (on the other continent)" if p["near"] == "far" and \
                gearplan.continent(p["zone"]) else ""
            return "%s (%s), %s%s%s" % (p["name"], p["title"], plan.zones.get(p["zone"])
                                        or "zone %d" % p["zone"], spot, far)
        places = found["places"]
        parts = []
        if found["kind"] == "trainer":
            if not places:
                return None
            short_text = "nearest trainer: " + place(places[0])
            for i, p in enumerate(places):
                if not details:
                    parts.append((("; or " if i else "\t\tTrainer: ") + place(p), "dim"))
                    continue
                parts.append(("\n\nAnother trainer\n" if i else "Nearest trainer\n", "sub"))
                parts.append((place(p), ""))
                zone = plan.zones.get(p["zone"])
                if app.outdoor_zone_id(zone):
                    stop = None
                    if p["x"] is not None and p["y"] is not None:
                        stop = (p["x"], p["y"], None, p["name"], "Profession trainer  ·  Questie")
                    parts.append(("  Map", "link", ("call", partial(
                        app.open_outdoor, zone=zone, who=who, stop=stop))))
            parts.append(("\n", ""))
            return short_text, parts
        if found["kind"] == "book":
            item = found["item"]
            book = app.item_name(item)
            bits = []
            if places:
                bits.append("from " + " or ".join(place(p) for p in places))
            record = app.market.get(item)
            if record and record.get("m") is not None:
                when = record["days"][-1][0].strftime("%d %b") if record.get("days") else ""
                bits.append("on the auction house from %s (cheapest at the last scan%s)"
                            % (money(record["m"]), ", " + when if when else ""))
            if not bits:
                return None
            short_text = "buy %s %s" % (book, "; or ".join(bits))
            parts.append(("Buy the book\n", "sub") if details else ("\t\tBuy ", "dim"))
            parts.append((book, "", ("item", item)))
            if details:
                for bit in bits:
                    parts.append(("\n" + bit[0].upper() + bit[1:] + "\n", ""))
            else:
                parts.append((" %s\n" % "; or ".join(bits), "dim"))
            return short_text, parts
        quest = found["quest"]
        info = plan.db.quest_details(quest, plan.zones) or {}
        title = info.get("name") or "quest %d" % quest
        short_text = "quest \"%s\"%s" % (
            title, " from " + place(places[0]) if places else "")
        parts.append(("Start the quest\n", "sub") if details else ("\t\tQuest: ", "dim"))
        parts.append((title, "", ("quest", quest)))
        parts.append(((" from %s" % place(places[0]) if places else "") +
                      ", the start of a short chain\n", "dim"))
        return short_text, parts

    def open_rank(who, profession):
        """Re-read the rank on click or Back. A refresh may have changed it."""
        if who not in app.by_name:
            app.close_drawer()
            return
        app.choose_character(who)
        rank, maximum = app.prof_rows.get(who, {}).get(profession, (0, 0))
        step = next_rank(profession, rank, maximum, app.by_name[who].get("level") or 0)
        if step:
            rank_name = altdata.NEXT_RANK[maximum][0]
            if app.profession_trainers(who, profession, rank_name):
                app.open_trainer(who, profession, rank=rank_name)
                return
        hint = rank_hint(who, profession, maximum, details=True) if step else None
        if not hint:
            app.close_drawer()
            app.picked_prof.update(who=who, prof=profession if profession in app.prof_names else None)
            app.go_to(app.prof_frame, who)
            app.show_recipes()
            app.plan_sync()
            return
        text = app.detail_window(("rank", who, profession), profession,
                             partial(open_rank, who, profession))
        if text is None:
            return
        rank_name = altdata.NEXT_RANK[maximum][0]
        status = "Ready to learn" if step[0] == "ready" else step[1].split(": ", 1)[-1]
        parts = [(f"{who}  \u00b7  {profession} {rank}/{maximum}\n", "dim"),
                 (f"Next rank  \u00b7  {rank_name}\n", "head"),
                 (status + "\n\n", "gain" if step[0] == "ready" else "")]
        app.rich_text(text, parts + hint[1])
        text.tag_remove("hang", "1.0", "end")

    route_first, route_expanded = {}, defaultdict(set)

    def choose_start(who, first):
        if who in app.by_name:
            route_first[app.char_key(who)] = first
            app.nav["stack"].pop()
            open_next(who)

    def open_next(who):
        """A route of quest stops for `who`'s next couple of hours."""
        row = app.by_name.get(who)
        plan = quest_planner()  # F5 invalidates the old planner, even outside Zones.
        zx = quest_zone_xp()
        text = app.detail_window(("next", who), "What next for %s" % who,
                             lambda: open_next(who))
        if text is None:
            return
        if not row or zx is None or plan is None:
            message = "What next? needs Questie's quest data: open the Zones tab first."
            app.rich_text(text, [("What next for %s\n" % who, "head"), (message, "dim")])
            app.say(message)
            return
        rewards = {}
        ups, _note = app.zone_upgrades(who)
        for z in (ups or {}).values():
            for qid, gives in z["quests"].items():
                rewards[qid] = max([g for _i, g, _s in gives] + [rewards.get(qid, 0)])
        done = plan.completed.get(who, set())
        try:
            zx.quests()
            where = where_is(who)
            journeys_for_route = quest_journey(zx, row, who)
            route = zx.plan_route(row["class"], row["race"], row["level"], done,
                                  app.quest_logs.get(who, set()), app.zone_pace(), where,
                                  rewards, above=app.zone_above(),
                                  finished={q for q, v in (app.quest_progress.get(who) or {})
                                            .items() if v == 1},
                                  journey=journeys_for_route, skills=app.prof_rows.get(who),
                                  reputations=app.reps.get(who), spells=row.get("known_spells"),
                                  factions=app.factions, first=route_first.get(app.char_key(who)),
                                  lockouts=app.loaded.get("lockouts", {}).get(who))
        except Exception as err:
            errlog.note()
            app.rich_text(text, [("What next for %s\n" % who, "head"),
                             ("Could not plan a route: %s\n" % err, "bad")])
            return
        parts = [("What next for %s\n" % who, "head")]

        def nearby_instances():
            # Never include a dungeon the character cannot enter by faction.
            entries = [e for e in app.dungeon_list() if app.can_enter(e, who) and
                       e["levels"][1] - 3 <= row["level"] <= e["levels"][2] + 3]
            if row["level"] >= 57:
                entries.extend(instanceref.raid_entries(app.the_journal(), plan.dungeons))
            if entries:
                parts.append(("\nInstance preparation\n", "sub"))
                for e in entries:
                    parts.append(("Prepare for " + e["name"] + "\n", "link",
                                  ("call", partial(app.open_prep, who, e))))

        if row["level"] >= gearplan.MAX_LEVEL:
            parts.append(("%s is level %d: quests give no XP now.\n" % (who, row["level"]),
                          "dim"))
            nearby_instances()
            app.rich_text(text, parts)
            return
        stops = route["stops"]
        uncertain = who in app.loaded.get("quest_partial", {})
        if where:
            origin = zx.zone_name(where[0])
            if recorded_origin(who):
                origin = origin_label(who, origin) + " %.1f,%.1f" % where[1:3]
            elif None not in where[1:3]:
                origin += " %.0f,%.0f (last quest location)" % (where[1], where[2])
            else:
                origin += " (exact position unknown)"
            parts.append(("Level %d. Starting from %s.\n" % (row["level"], origin), "dim"))
        else:
            parts.append(("Level %d.\n" % row["level"], "dim"))

        if uncertain:
            parts.append(("Last quest log read was incomplete. Check hand-ins in game.\n", "dim"))

        if route.get("blocked"):
            parts.append(("\nComing up  ·  quest requirements\n", "sub"))
            for qid, name, reasons in route["blocked"]:
                parts.append((name, "", ("quest", qid)))
                parts.append(("\nUnlocks after ", "dim"))
                for index, (label, pre) in enumerate(reasons):
                    if index:
                        parts.append((", ", "dim"))
                    parts.append((label, "", ("quest", pre)) if pre else (label, ""))
                parts.append(("\n", ""))

        def dungeon_note():
            """Log quests done inside an instance: left out of the route."""
            if not route.get("dungeon"):
                return
            parts.append(("\nIn your log, done inside a dungeon or instance\n", "sub"))
            parts.append(("These are left out of the route above until they're done%s.\n"
                          % ("" if app.quest_progress.get(who) else " (the companion addon "
                             "notes when a quest's objectives are done)"), "dim"))
            for qid, name, place in route["dungeon"]:
                parts.append(("\t", ""))
                parts.append((name, "", ("quest", qid)))
                if place:
                    parts.append((": ", "dim"))
                    parts.append((place, "dim", ("call", lambda p=place:
                                                 app.open_dungeon_named(p))))
                parts.append(("\n", ""))

        if not stops:
            parts.append(("\nNo quests to plan: nothing in the log and nothing to take "
                          "up to level %d.\n" % (row["level"] + app.zone_above()), ""))
            dungeon_note()
            nearby_instances()
            app.rich_text(text, parts)
            return
        minutes = sum(h["minutes"] + h["travel"] for h in stops)
        xp = sum(h["xp"] for h in stops)
        parts.append(("About %s, %s XP (%.1f levels).\n" % (
            "%.1f hours" % (minutes / 60.0) if minutes >= 90 else "%d minutes" % minutes,
            format(xp, ","), gearplan.levels_worth(row["level"], row.get("xp") or 0, xp)),
            "dim"))

        owner = app.char_key(who)
        if route.get("chosen"):
            parts.append(("\nRoute starts at %s (your choice) · " % title(stops[0]), "sub"))
            parts.append(("Back to the suggested route\n", "link", ("call", partial(choose_start, who, None))))
        else:
            route_first.pop(owner, None)
        render_stops(parts, route, journeys_for_route, uncertain, partial(app.open_outdoor, who=who))
        dungeon_note()
        nearby_instances()
        alternatives(parts, text, route["others"], route_expanded[owner],
                             partial(choose_start, who), uncertain)
        record = app.taxi.get(who)
        flights = ("using the %d flight points %s has learned" % (len(record[0]), who)
                   if record else "assuming every flight point is known until %s opens a "
                   "flight master's map with the companion addon" % who)
        parts.append(("\nTimes are your characters' own (\"Hours\" on the Zones tab). "
                      "Travel within a zone is a rough guess (about 6 minutes across it); "
                      "between zones the directions use approximate positions, %s. "
                      "Without a route, travel time is an estimate.\n" % flights,
                      "dim"))
        app.rich_text(text, parts)

    def quest_zone_xp():
        """The ZoneXP reader (Questie's quest list), made on first use."""
        if app.zone_state.get("obj") is None and app.planner.get("obj") is not None:
            try:
                app.zone_state["obj"] = gearplan.ZoneXP(app.sv_dir, db=app.planner["obj"].db,
                                                    zones=app.planner["obj"].zones, notes=app.quest_book)
            except Exception:
                errlog.note()
                return None
        return app.zone_state.get("obj")

    def new_quest_planner():
        return gearplan.Planner(app.sv_dir, completed=app.loaded.get("completed"), lockouts=app.loaded.get("lockouts"))

    def quest_planner():
        """Questie's data (gearplan.Planner), read on first use."""
        if app.planner.get("obj") is None and gearplan:
            try:
                app.planner["obj"] = new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return app.planner.get("obj")

    def nearby(who):
        """One shared result for character details, training and profession plans."""
        import services
        import travel
        row = app.by_name.get(who)
        if not row or not gearplan:
            return {}, ""
        cache = app.planner.setdefault("nearby", {})
        if who not in cache:
            om = travel.OpenMap(app.game_addons)
            pos = app.journey_position(who)
            start, label = app.journey_start(om, row, pos)
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            found = services.nearest(om, start, side, traveller(who, row), app.known_fp(om, who),
                                     app.planner.get("obj"))
            origin = (origin_label(who, "last quest position") if pos else "approximate position in " + label) if start else ""
            cache[who] = found, origin
        return cache[who]

    def access_for(who):
        import services
        import travel
        cache = app.planner.setdefault("nearby", {})
        key = ("access", who)
        if key not in cache:
            row = app.by_name[who]
            om = travel.OpenMap(app.game_addons)
            start, _ = app.journey_start(om, row, app.journey_position(who))
            if not start:
                pos = app.positions.get(who) or {}
                start = travel.to_world(pos.get("map"), pos.get("x"), pos.get("y"))
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            cache[key] = services.Access(om, start, side, traveller(who, row), app.known_fp(om, who))
        return cache[key]

    app.commands.add("next", "What next?", lambda: open_next(app.detail_who()),
                 aliases=("route", "levelling"), enabled=lambda: bool(app.detail_who()))

    # Interfaces used by the other pages.
    app.access_for = access_for
    app.nearby = nearby
    app.new_quest_planner = new_quest_planner
    app.open_next = open_next
    app.open_rank = open_rank
    app.origin_label = origin_label
    app.quest_journey = quest_journey
    app.quest_planner = quest_planner
    app.quest_zone_xp = quest_zone_xp
    app.rank_hint = rank_hint
    app.rank_planner = rank_planner
    app.recorded_origin = recorded_origin
    app.traveller = traveller
    app.weapon_hint = weapon_hint
    app.where_is = where_is
    return open_next,
