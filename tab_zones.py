"""Zones controls and actions for one Forever Alt Status window."""
import companion
import errlog
import fastguide
from snapshot import worker_view
import outdoor
import theme
import threading
import tkinter as tk
import whatstraining
import widgets
import zoneart
from forever_altstatus.maps.request import ArtworkCache
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from tkinter import ttk
import altgui

try:
    import gearplan
except ImportError:
    gearplan = None

try:
    import wowhead
except ImportError:
    wowhead = None
from maprules import MapRules
import zonestory
from zonemaps import ZoneMaps


class ZonesTab(ZoneMaps, MapRules):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        nav.on_click(self.zone_quests, lambda iid: self.quest_rows.get(iid) and self.app.open_quest(self.quest_rows[iid]))
        self.zone_quests.context_menu(self.quest_menu)
        self.zone_tab.context_menu()
        self.wowhead_link = nav.wowhead_link
        nav.visit(self.zone_frame, self.visit)

    def reveal_zone(self, name, who):
        """Select a zone a link named, now or once the quest data is read."""
        self.zone_target = who, name
        if self.zone_rows:
            self.pick_target(who)

    def pick_target(self, who):
        """The row a link asked for. True when it is there to select."""
        import outdoor
        if not self.zone_target or self.zone_target[0] != who:
            return False
        name = self.zone_target[1]
        mid = outdoor.zone_id(name)
        for iid, (zone, _) in self.zone_rows.items():
            if zone["zone"] == name or (mid and outdoor.zone_id(zone["zone"]) == mid):
                self.zone_tab.tree.selection_set(iid)
                self.zone_tab.tree.focus(iid)
                self.zone_tab.tree.see(iid)
                self.show_zone_quests()
                return True
        self.zone_target = None
        self.app.say("%s has no quests left in %s up to level %d." % (
            who, name, self.app.by_name[who]["level"] + self.zone_above()))
        return False

    def visit(self, who):
        if who and who != self.zone_picked():
            self.app.select_in(self.zone_chooser, who)
        if self.zone_picked() != self.app.focus["zones"]:
            self.show_zones()

    def quest_menu(self, iid):
        qid = self.quest_rows.get(iid)
        if not qid:
            return []
        return [("Quest details", lambda: self.app.open_quest(qid)),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_QUEST_PAGE, qid))]

    def build(self):
        self._build_filters()
        self._build_quests()
        self._build_maps()
        self._build_events()
        self._build_publish()

    def _build_filters(self):
        self.zone_target = None                       # (character, zone) a link asked for
        self.zone_state = {"obj": None, "cache": {}, "tried": set(), "pace": None}

        # ---- Zones: where the quest XP is ---------------------------------------
        # Like the Zone Finder addon: each zone ranked by the XP of the quests a
        # character can still do there, up to a few levels above them (follow-ups
        # in a chain count too), plus the quest rewards that beat their gear.
        self.zone_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.zone_frame, text="Zones")
        self.zone_chooser = tk.Listbox(self.zone_frame, width=18, exportselection=False,
                                  activestyle="none")
        self.zone_chooser.pack(side="left", fill="y", padx=(0, 10), pady=4)
        zone_box = ttk.Frame(self.zone_frame)
        zone_box.pack(side="left", fill="both", expand=True)
        zone_bar = ttk.Frame(zone_box)
        zone_bar.pack(side="top", fill="x", pady=(4, 2))
        zone_map = widgets.map_button(zone_bar, "Zone map", lambda: self.open_selected_zone())
        zone_map.pack(side="left", padx=(0, 6))
        self.app.bind_tip(zone_map, ["The map of the zone selected in the list below."])
        world_map = widgets.map_button(zone_bar, "World map", lambda: self.open_world(who=self.zone_picked()))
        world_map.pack(side="left", padx=(0, 14))
        self.app.bind_tip(world_map, ["The continents, with each zone's quest levels.", "Click a zone to open its map."])
        ttk.Label(zone_bar, text="Quests up to").pack(side="left")
        self.above_var = tk.IntVar(value=3)
        self.above_pick = ttk.Spinbox(zone_bar, from_=0, to=8, width=3, textvariable=self.above_var)
        self.above_pick.pack(side="left", padx=6)
        ttk.Label(zone_bar, text="levels above the character").pack(side="left", padx=(0, 14))
        self.zone_button = ttk.Button(zone_bar, text="Check upgrades")
        self.zone_button.pack(side="left", padx=(0, 6))
        quest_log_button = ttk.Button(zone_bar, text="Quest log", command=lambda: (
            self.app.nav["stack"].clear(), self.app.open_character(self.zone_picked(), show_log=True) if self.zone_picked() else None))
        quest_log_button.pack(side="left", padx=(0, 6))
        next_button = ttk.Button(zone_bar, text="What next?", style="Accent.TButton", command=lambda: (
            self.app.nav["stack"].clear(), self.app.open_next(self.zone_picked()) if self.zone_picked() else None))
        next_button.pack(side="left", padx=(0, 6))
        self.app.bind_tip(next_button, ["What next?", "A plan for the next couple of hours, for any character.",
                                        "It goes by the quest log, what they can take now, travel and XP per hour."])
        self.route_button = ttk.Button(zone_bar, text="Levelling route",
                                       command=lambda: self.app.open_levelling(self.zone_picked()))
        self.route_button.pack(side="left", padx=(0, 6))
        ttk.Button(zone_bar, text="Saved journeys", command=lambda: self.open_journeys()).pack(side="left")
        self.wrap_zones = widgets.wrap_controls(zone_bar, 1, 1, 3, 1, 1, 1, 1, 1)
        self.zone_note = ttk.Label(zone_box, anchor="w", padding=(2, 4), justify="left")
        self.zone_note.pack(side="top", fill="x")
        self.zone_note.bind("<Configure>", lambda e: self.zone_note.configure(
            wraplength=max(200, e.width - 12)))
        hearth_line = ttk.Frame(zone_box)
        hearth_line.pack(side="top", fill="x")
        self.hearth_map = widgets.map_button(hearth_line, "Inn map")
        self.app.bind_tip(self.hearth_map, ["Where this inn is, on its zone's map."])
        self.hearth_note = ttk.Label(hearth_line, anchor="w", padding=(2, 3), justify="left")
        self.hearth_note.pack(side="left", fill="x", expand=True)
        self.hearth_note.bind("<Configure>", lambda e: self.hearth_note.configure(wraplength=max(160, e.width - 12)))
        self.hearth_cache = {}

        self.zone_split = ttk.PanedWindow(zone_box, orient="vertical")
        self.app.remember_split("zones", self.zone_split)
        self.zone_split.pack(side="top", fill="both", expand=True)

    def _build_quests(self):
        self.zone_tab = self.app.Table("Zones", ("Zone", "Quest levels", "Quests", "Quest XP",
                                   "Levels' worth", "Hours", "XP/hr", "Upgrades",
                                   "Upgrade gain"),
                         (150, 90, 60, 80, 100, 60, 70, 80, 100),
                         {"Quests", "Quest XP", "Levels' worth", "Hours", "XP/hr",
                          "Upgrades", "Upgrade gain"},
                         parent=self.zone_split)
        self.zone_tab.full_names(self.app.tooltip)
        pane = ttk.Frame(self.zone_split)
        why = ttk.Frame(pane)
        why.pack(side="top", fill="x")
        self.story_button = ttk.Button(why, text="Story and camps", command=self.open_story)
        self.story_button.pack(side="right", padx=4, pady=2)
        self.zone_why = ttk.Label(why, anchor="w", padding=(2, 3), justify="left")
        self.zone_why.pack(side="left", fill="x", expand=True)
        self.zone_why.bind("<Configure>", lambda e: self.zone_why.configure(wraplength=max(160, e.width - 12)))
        self.zone_quests = self.app.Table("Quests", ("Quest", "Level", "XP", "Time", "XP/hr", "Upgrade"),
                            (240, 50, 70, 70, 70, 260), {"Level", "XP", "Time", "XP/hr"},
                            parent=pane, stretch=("Quest", "Upgrade"))
        self.zone_quests.full_names(self.app.tooltip)
        self.zone_split.add(self.zone_tab.frame, weight=3)
        self.zone_quests.frame.pack(side="top", fill="both", expand=True)
        self.zone_split.add(pane, weight=2)
        self.zone_tab.footer.pack_forget()
        self.zone_quests.footer.pack_forget()
        self.app.add_help(self.zone_frame, "What next?",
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
        self.app.add_help(self.zone_frame, "Zones",
                 "Quest XP is what the quests a character hasn't done (from Questie, or the bundled VoidQuest data without it) are worth "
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
        self.app.add_help(self.zone_frame, "Quests",
                 "Click a zone to list its quests, and click a quest for its details "
                 "(who gives it, objectives, rewards). If it is part of a chain, the details "
                 "list every quest in it with where the character is up to (done, in the "
                 "quest log, can take now, needs a level) and say what to do next: who to "
                 "hand in to, or where to pick the chain up. Quests that need an earlier one in the "
                 "chain are listed when that one is also within reach. Time is the usual "
                 "time it took your characters (the middle of their times); \"~\" means "
                 "nobody has done it yet, so it's your average for the zone.")
        self.zone_rows = {}                       # zone table row -> (zone, upgrades there)
        self.quest_rows = {}                      # quest list row -> questID

        self.map_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ForeverMap")
        self.artwork = ArtworkCache(zoneart.KEEP)     # backgrounds only, never a character's layers
        self.app.snapshot.register_cache(self.artwork)
        self.walk_changes = {}      # (character, destination) -> (walk ends, Trip), until the program closes
        self.load_rules()
        self.app.callbacks.on_close(self.shutdown_maps)
        self.game_addons = companion.addons_dir(self.app.sv_dir)

    def shutdown_maps(self):
        self.map_worker.shutdown(wait=False, cancel_futures=True)
        self.artwork.clear()

    def _build_maps(self):
        self.app.trainer_data = whatstraining.load(self.game_addons)

        self.map_follow = outdoor.MapFollower(self.app.callbacks, self.app.nav, self.open_outdoor)

        self.zone_chooser.bind("<<ListboxSelect>>", self.on_zone_pick)
        self.zone_tab.tree.bind("<<TreeviewSelect>>", self.show_zone_quests)

    def _build_events(self):
        self.zone_quests.tree.bind("<Double-1>", self.zone_quest_open)
        self.zone_quests.tree.bind("<Return>", self.zone_quest_open)
        self.above_pick.configure(command=lambda: self.show_zones())
        self.above_pick.bind("<Return>", lambda _e: self.show_zones())
        self.zone_button.configure(command=lambda: self.check_zone_upgrades())

        self.app.snapshot.on_reset(self.reset_zones)
        self.app.snapshot.register_cache(self.zone_state["cache"])
        self.app.snapshot.register_cache(self.zone_state["tried"])
        self.app.snapshot.register_cache(self.hearth_cache)

    def _build_publish(self):
        self.app.go_zones = lambda who: self.app.go_to(self.zone_frame, who)
        self.app.in_zones = lambda: self.notebook.select() == str(self.zone_frame)
        self.app.tab(self.notebook, self.zone_frame, "zones", self.fill_zones)

        # Interfaces used by the other pages.
        self.app.apply_map_prefer = self.apply_map_prefer
        self.app.floor_bar_controls = self.floor_bar_controls
        self.app.game_addons = self.game_addons
        self.app.journey_position = self.journey_position
        self.app.journey_start = self.journey_start
        self.app.known_fp = self.known_fp
        self.app.walking = self.walking
        self.app.hazards = lambda: (*self.book.hazards, *self.shown("paths"))
        self.app.map_controls = self.map_controls
        self.app.map_follow = self.map_follow
        self.app.map_style = self.map_style
        self.app.map_artwork = self.artwork
        self.app.map_task = self.map_task
        self.app.open_outdoor = self.open_outdoor
        self.app.open_world = self.open_world
        self.app.outdoor_name = self.outdoor_name
        self.app.outdoor_zone_id = self.outdoor_zone_id
        self.app.request_map = self.request_map
        self.app.set_map_prefer = self.set_map_prefer
        self.app.set_map_style = self.set_map_style
        self.app.show_zones = self.show_zones
        self.app.wrap_zones = self.wrap_zones
        self.app.zone_above = self.zone_above
        self.app.release_zone_upgrade = lambda: self.zone_button.state(["!disabled"])
        self.app.zone_error = lambda message: self.zone_note.configure(text=message)
        self.app.zone_pace = self.zone_pace
        self.app.zone_picked = self.zone_picked
        self.app.quest_zone_xp = self.quest_zone_xp
        self.app.loaded_zone_reader = lambda: self.zone_state.get("obj")
        self.app.zone_upgrades = self.zone_upgrades
        self.app.zone_xp = self.zone_xp

    def zone_pace(self):
        """How long quests took your characters (Questie's journeys), worked
        out once per load; None until the quest data is read."""
        if self.zone_state["pace"] is None and self.zone_state["obj"] is not None:
            try:
                self.zone_state["pace"] = self.zone_state["obj"].pace(self.app.journeys)
            except Exception:
                errlog.note()
                self.zone_state["pace"] = {"zones": {}, "quests": {}, "secs": 0, "count": 0}
        return self.zone_state["pace"]

    def quest_time(self, qid, zone, xp):
        """-> (minutes, shown text, XP/hr text) for one quest."""
        mins, how = gearplan.quest_minutes(self.zone_pace(), qid, zone)
        if mins is None:
            return None, "", ""
        text = ("%d min" % round(mins) if mins >= 1 else "<1 min")
        if how != "timed":
            text = "~" + text
        return mins, text, format(int(xp * 60 / mins), ",") if xp else ""

    def zone_xp(self, who, above=3, compute=True):
        """{zone name: zone} of quest XP still on offer for `who`, or None
        when the quest data isn't loaded yet (compute=False) or missing."""
        row = self.app.by_name.get(who)
        if not row or not gearplan:
            return None
        if self.zone_state["obj"] is None:
            if not compute or self.app.planner["obj"] is None:
                return None
            try:
                self.zone_state["obj"] = gearplan.ZoneXP(self.app.sv_dir, db=self.app.planner["obj"].db,
                                                    zones=self.app.planner["obj"].zones, notes=self.app.quest_book)
            except Exception:
                errlog.note()
                return None
        plan = self.app.planner["obj"]
        done = plan.completed.get(who, set()) if plan else set()
        key = (who, row["level"], row.get("xp") or 0, above, len(done))
        if key not in self.zone_state["cache"]:
            if not compute:
                return None
            found = self.zone_state["obj"].for_character(
                row["class"], row["race"], row["level"], row.get("xp") or 0, done,
                above=above)
            skip = plan.instance_zones if plan else set()
            self.zone_state["cache"][key] = {z["zone"]: z for z in found
                                        if gearplan._place_key(z["zone"]) not in skip}
        return self.zone_state["cache"][key]

    def show_hearth(self, who, row):
        import hearth
        zx = self.zone_state["obj"]
        plan = self.app.planner["obj"]

        def display(result):
            self.hearth_map.pack_forget()
            if isinstance(result, str):
                self.hearth_note.configure(text=result)
                return
            text, zone, pin = result
            self.hearth_note.configure(text=text)
            self.hearth_map.configure(command=partial(self.open_outdoor, zone, who=who, stop=pin))
            self.hearth_map.pack(side="right", before=self.hearth_note, padx=4)

        if who in self.hearth_cache:
            display(self.hearth_cache[who])
            return
        loading = "Comparing inns near the most remaining quest XP…"
        self.hearth_cache[who] = loading
        display(loading)
        done = plan.completed.get(who, set())
        log = self.app.quest_logs.get(who, set())
        finished = {i for i, state in (self.app.quest_progress.get(who) or {}).items() if state == 1}
        context = log, self.app.prof_rows.get(who), self.app.reps.get(who), row.get("known_spells"), self.app.factions
        journey = self.app.quest_journey(zx, row, who)

        def publish(result):
            if self.zone_state["obj"] is zx:
                self.hearth_cache[who] = result
                if self.app.focus["zones"] == who:
                    display(result)

        def work():
            result = "Recommended hearth unavailable · no mapped quest XP within two levels."
            try:
                hub = hearth.richest(worker_view(zx).route_view(*context), row, done, log, finished)
                if hub:
                    result = hearth.recommend(hub, journey, worker_view(plan)) or "No reachable friendly inn found."
            except Exception:
                errlog.note()
                result = "Unable to compare inns."
            self.app.callbacks.post(publish, result)

        threading.Thread(target=work, daemon=True).start()

    def zone_picked(self):
        picked = self.zone_chooser.curselection()
        return self.zone_chooser.get(picked[0]) if picked else None

    def zone_above(self):
        try:
            return max(0, min(8, int(self.above_var.get())))
        except (tk.TclError, ValueError):
            return 3

    def zone_upgrades(self, who):
        """Upgrades from outdoor quests for `who`, per zone: ({zone: {"slots":
        {slot: best gain}, "quests": {questID: [(item, gain)]}}}, note)."""
        row = self.app.by_name.get(who)
        results = self.app.planner["results"]
        key = (who, self.app.role_for(who, row["class"]), self.app.levels_ahead())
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

    def mark_route(self, who, row):
        """Annotate display values only. Keep sort keys, map IDs and XP unchanged."""
        import fastguide
        if row["level"] >= 60:
            return ""
        choice, _, _ = fastguide.selection(self.app, who)
        if not choice.steps:
            return ""
        guide = fastguide.Guide(self.app, who, choice)
        _, visits = guide.resolve()
        names = guide.next_zones(visits)
        for iid, (zone, _) in self.zone_rows.items():
            name = zone["zone"]
            if name in names:
                rank = names.index(name) + 1
                self.zone_tab.tree.set(iid, "Zone", f"{rank} · {name}")
        return ("Levelling route · " + " → ".join(names) + ". ") if names else ""

    def show_route_button(self, who):
        """Off for a character with no route, with the reason in its tooltip."""
        reason = fastguide.why_not(self.app, who)
        self.route_button.state(["disabled" if reason else "!disabled"])
        lines = ["Levelling route", "A fixed path, quest by quest, for a race, class and role. From VoidQuest."]
        if reason:
            lines += ["", reason]
            if who in self.app.by_name:
                lines.append("Use What next? instead.")
        self.app.bind_tip(self.route_button, lines)

    def start_page(self, who):
        """Empty the page for `who` before their zones are worked out."""
        self.show_route_button(who)
        self.hearth_note.configure(text="")
        self.hearth_map.pack_forget()
        self.zone_tab.clear()
        self.zone_quests.clear()
        self.zone_rows.clear()

    def show_zones(self, who=None):
        who = who or self.zone_picked()
        self.app.focus["zones"] = who
        self.start_page(who)
        row = self.app.by_name.get(who)
        if not row or not gearplan:
            self.zone_note.configure(text="" if gearplan else
                                "Needs gearplan.py next to this script.")
            return
        if self.app.planner["obj"] is None or self.zone_state["obj"] is None:
            self.load_zone_data(who)
            return
        above = self.zone_above()
        try:
            xp = self.zone_xp(who, above) or {}
        except Exception as err:          # missing or unexpected Questie data
            errlog.note()
            self.zone_note.configure(text="Could not read the quest data: %s" % err)
            return
        self.show_hearth(who, row)
        ups, up_note = self.zone_upgrades(who)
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
            mins = [self.quest_time(q[0], name, 0)[0] for q in z["quests"]]
            hours = sum(mins) / 60.0 if mins and None not in mins else 0
            rate = z["xp"] / hours if hours and z["xp"] else 0
            iid = self.zone_tab.add(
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
            self.zone_rows[iid] = (z, u)
        self.zone_tab.descending["Quest XP"] = False
        self.zone_tab.sort("Quest XP")
        if row["level"] >= gearplan.MAX_LEVEL:
            note = "%s is level %d: quests give no XP at the level cap. " % (
                who, row["level"])
        else:
            note = ("%s, level %d (%.0f%% through it): quests up to level %d in %d zones, "
                    "%s XP in all. " % (who, row["level"], row["xp_pct"] or 0,
                                        row["level"] + above,
                                        sum(1 for z in xp.values() if z["xp"]),
                                        format(total, ",")))
        if ups is None and self.app.auto_var.get() and wowhead and who not in self.zone_state["tried"]:
            # Downloads are allowed: check upgrades straight away, once per
            # character, rather than wait for the button.
            self.zone_state["tried"].add(who)
            note += ("Checking which quest rewards beat %s's gear (the first time it "
                     "fetches item stats, a minute or two)..." % who)
            self.app.callbacks.after(10, self.app.snapshot.guard(
                lambda: self.start_auto_check(who)), name="zone-upgrades")
        elif ups is None:
            note += ("Press Check upgrades to add the quest rewards that beat %s's gear "
                     "(the first time it fetches item stats, a minute or two)." % who)
        else:
            note += up_note
        pace = self.zone_pace()
        if pace and pace["count"]:
            note += (" Hours and XP/hr come from %d quests your characters have done "
                     "(%.1f minutes each on average)." % (
                         pace["count"], pace["secs"] / pace["count"] / 60.0))
        self.zone_note.configure(text=self.mark_route(who, row) + note)
        first = self.zone_tab.tree.get_children("")
        if first and not self.pick_target(who):
            self.zone_tab.tree.selection_set(first[0])
            self.zone_tab.tree.focus(first[0])
            self.show_zone_quests()

    def selected_zone_row(self):
        picked = self.zone_tab.tree.selection()
        return self.zone_rows.get(picked[0]) if picked else None

    def open_selected_zone(self):
        row = self.selected_zone_row()
        if row:
            self.open_outdoor(zone=row[0]["zone"], follow="zone")

    def open_story(self):
        row = self.selected_zone_row()
        if row:
            self.app.nav["stack"].clear()
            zonestory.open_page(self.app, self.zone_picked(), row[0])

    def show_zone_quests(self, _event=None):
        self.zone_quests.clear()
        self.quest_rows.clear()
        row = self.selected_zone_row()
        if row and self.zone_target and self.zone_tab.tree.selection() and row[0]["zone"] != self.zone_target[1]:
            self.zone_target = None                   # another zone was chosen since
        self.map_follow.select("zone", row[0]["zone"] if row else None)
        self.zone_why.configure(text=zonestory.brief(self.app, self.zone_picked(), row[0]) if row else "")
        if not row:
            return
        z, u = row
        listed = set()
        for qid, name, level, xp in z["quests"]:
            gives = u["quests"].get(qid) or []
            text = ", ".join("%s (+%.1f)" % (self.app.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, rate = self.quest_time(qid, z["zone"], xp)
            self.quest_rows[self.zone_quests.add((name, level, format(xp, ","), took, rate, text),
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
            text = ", ".join("%s (+%.1f)" % (self.app.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, _rate = self.quest_time(qid, z["zone"], 0)
            self.quest_rows[self.zone_quests.add((s["name"], s["level"], "-", took, "", text),
                            {"Quest": s["name"].lower(), "Level": s["level"], "XP": 0,
                             "Time": mins or 0, "XP/hr": 0,
                             "Upgrade": -max(g for _i, g, _s in gives)})] = qid
        # Quests that give an upgrade first (best first), then by level.
        for iid in self.zone_quests.tree.get_children(""):
            k = self.zone_quests.keys[iid]
            k["Upgrade"] = (k["Upgrade"], k["Level"], k["Quest"])
        self.zone_quests.descending["Upgrade"] = True
        self.zone_quests.sort("Upgrade")

    def load_zone_data(self, who):
        """Read the Questie and AtlasLoot data on a worker thread, then show."""
        if self.zone_state.get("loading"):
            return
        self.zone_state["loading"] = True
        self.zone_note.configure(text="Reading the quest data...")
        plan, zx = self.app.planner["obj"], self.zone_state["obj"]
        folder, book = self.app.sv_dir, self.app.quest_book
        completed, lockouts = self.app.loaded.get("completed"), self.app.loaded.get("lockouts")

        def work():
            try:
                source = plan or gearplan.Planner(folder, completed=completed, lockouts=lockouts)
                db = worker_view(source).db if plan and not zx else source.db
                reader = zx or gearplan.ZoneXP(folder, db=db, zones=source.zones, notes=book)
                if zx is None:
                    reader.quests()
            except Exception as err:
                errlog.note()
                self.app.callbacks.post(complete, None, None, err)
                return
            self.app.callbacks.post(complete, source, reader, None)

        def done(source, reader, err):
            if self.app.planner["obj"] is None:
                self.app.planner["obj"] = source
            if self.zone_state["obj"] is None:
                self.zone_state["obj"] = reader
            self.zone_state["loading"] = False
            if err is not None:
                self.zone_note.configure(text="Could not read the quest data: %s" % err)
                return
            if self.zone_picked():
                self.show_zones(self.zone_picked())

        complete = self.app.snapshot.guard(done)
        threading.Thread(target=work, daemon=True).start()

    def fill_zones(self):
        current = self.app.current_character() or self.zone_picked()
        self.app.focus["zones"] = None
        self.zone_chooser.delete(0, "end")
        names = self.app.visible()
        for name in names:
            self.zone_chooser.insert("end", name)
            self.zone_chooser.itemconfig("end",
                                    foreground=theme.class_colour(self.app.by_name[name]["class"]))
        if names:
            at = names.index(current) if current in names else 0
            self.zone_chooser.selection_set(at)
            self.zone_chooser.see(at)
        if self.notebook.select() == str(self.zone_frame):
            self.show_zones()

    def start_auto_check(self, who):
        if self.zone_picked() == who and self.app.in_zones() and self.app.auto_var.get():
            self.check_zone_upgrades()
        else:
            self.zone_state["tried"].discard(who)
            if self.app.focus["zones"] == who:
                self.app.focus["zones"] = None

    def check_zone_upgrades(self):
        who = self.zone_picked()
        if not who:
            return
        if self.app.find_upgrades(who):
            self.zone_button.state(["disabled"])
            self.zone_note.configure(text="Checking quest rewards for %s..." % who)

    def on_zone_pick(self, _event=None):
        who = self.zone_picked()
        if who:
            self.app.choose_character(who)
            if who != self.app.focus["zones"]:
                self.show_zones(who)

    def zone_quest_open(self, _event=None):
        qid = self.quest_rows.get(self.zone_quests.tree.focus())
        if qid:
            self.app.open_quest(qid)

    def quest_zone_xp(self):
        """The ZoneXP reader (Questie's quest list), made on first use."""
        if self.zone_state.get("obj") is None and self.app.planner.get("obj") is not None:
            try:
                self.zone_state["obj"] = gearplan.ZoneXP(self.app.sv_dir, db=self.app.planner["obj"].db,
                                                    zones=self.app.planner["obj"].zones, notes=self.app.quest_book)
            except Exception:
                errlog.note()
                return None
        return self.zone_state.get("obj")

    def reset_zones(self):
        self.app.callbacks.cancel("zone-upgrades")
        self.zone_state.update(obj=None, pace=None, loading=False)
        self.zone_state.pop("atlas", None)
