"""The Zones tab: where to quest, and the plans made from there."""
from forever_app.program import background, errlog
from forever_app.quests import fastguide
from forever_app.saved.snapshot import worker_view
from forever_app.maps import outdoor
import tkinter as tk
from forever_app.maps import zoneart
from forever_app.professions import whatstraining
from forever_app.window import theme, widgets
from forever_altstatus.maps.request import ArtworkCache
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from tkinter import ttk

from forever_app.equipment import gearplan
from forever_app.maps.maprules import MapRules
from forever_app.saved.questheadway import Progress
from forever_app.quests.referencedata import NO_QUESTS
from forever_app.quests import questshare, zonestory
from forever_app.quests.killwords import figures
from forever_app.quests.questwork import QuestWork
from forever_app.quests.zonemaps import ZoneMaps
from forever_app.saved import whereabouts
from forever_altstatus.equipment import places
from forever_altstatus.quests import experience, zoneworth
from forever_altstatus.quests.routes import HOME, SETTLED
from forever_altstatus.wording import plural

GUESS = 5               # minutes for a quest while nothing is known about its time
ABOVE = 3               # how many levels above the character a quest may be, until you choose


def reach(above):
    return "%s above" % plural(above, "level") if above else "their own level"


class ZonesTab(ZoneMaps, MapRules):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.person = None

    def bind_navigation(self, nav):
        nav.on_click(self.zone_quests, lambda iid: self.quest_rows.get(iid) and self.app.panel.open_quest(self.quest_rows[iid]))
        self.zone_quests.context_menu(lambda iid: nav.quest_menu(self.quest_rows[iid]) if iid in self.quest_rows else [])
        self.zone_tab.context_menu(lambda _iid: [("Zone map", self.open_selected_zone), ("Story and camps", self.open_story)])
        nav.on_enter(self.zone_tab, lambda _iid: self.open_selected_zone())
        self.zone_tab.tree.bind("<Double-1>", lambda e: self.zone_tab.tree.identify_row(e.y) and self.open_selected_zone(), add="+")
        nav.visit(self.zone_frame, self.visit)

    def reveal_zone(self, name, who):
        """Select a zone a link named."""
        self.zone_target = who, name
        if self.zone_rows:
            self.pick_target(who)

    def pick_target(self, who):
        """The row a link asked for. True when it is there to select."""
        from forever_app.maps import outdoor
        if not self.zone_target or self.zone_target[0] != who:
            return False
        name = self.zone_target[1]
        mid = outdoor.zone_id(name)
        for iid, (zone, _) in self.zone_rows.items():
            if zone["zone"] == name or (mid and outdoor.zone_id(zone["zone"]) == mid):
                self.zone_tab.tree.selection_set(iid)
                self.zone_tab.tree.focus(iid)
                self.zone_tab.see(iid)
                self.show_zone_quests()
                return True
        self.zone_target = None
        self.app.say("%s has no quests left in %s up to level %d." % (
            who, name, self.app.by_name[who]["level"] + self.zone_above()))
        return False

    def visit(self, who):
        if who:
            self.person = who
        if self.zone_picked() != self.app.who.focus["zones"]:
            self.show_zones()

    def build(self):
        self._build_filters()
        self._build_quests()
        self._build_maps()
        self._build_events()
        self._build_publish()

    def _build_filters(self):
        self.zone_target = None                       # (character, zone) a link asked for
        self.zone_state = {"cache": {}, "tried": set(), "pace": None}
        self.work = QuestWork(self)

        # ---- Zones: where the quest XP is ---------------------------------------
        # Like the Zone Finder addon: each zone ranked by the XP of the quests a
        # character can still do there, up to a few levels above them (follow-ups
        # in a chain count too), plus the quest rewards that beat their gear.
        self.zone_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.zone_frame, text="Zones")
        zone_box = ttk.Frame(self.zone_frame)
        zone_box.pack(side="left", fill="both", expand=True)
        zone_bar = ttk.Frame(zone_box)
        zone_bar.pack(side="top", fill="x", pady=(4, 2))
        zone_map = widgets.map_button(zone_bar, "Zone map", lambda: self.open_selected_zone())
        zone_map.pack(side="left", padx=(0, 6))
        world_map = widgets.map_button(zone_bar, "World map", lambda: self.open_world(who=self.zone_picked()))
        world_map.pack(side="left", padx=(0, 14))
        next_button = ttk.Button(zone_bar, text="What next?", style="Accent.TButton", command=lambda: (
            self.app.panel.nav["stack"].clear(), self.app.routes.open_next(self.zone_picked()) if self.zone_picked() else None))
        next_button.pack(side="left", padx=(0, 6))
        self.above_var = tk.IntVar(value=ABOVE)
        self.app.layout.remember_choice("zones_above", self.above_var, range(9))
        self.easy_var = tk.BooleanVar(value=bool(self.app.settings.get("zones_easy")))
        self.easy_hidden = 0
        self.checking = False                         # looking for upgrades now
        self.more_button = widgets.MoreButton(zone_bar, self.fill_more)
        self.above_menu = tk.Menu(self.more_button.choices, tearoff=False)
        self.more_button.pack(side="left")
        self.zone_note = ttk.Label(zone_box, anchor="w", padding=(2, 4), justify="left")
        self.zone_note.pack(side="top", fill="x")
        self.zone_note.bind("<Configure>", lambda e: self.zone_note.configure(
            wraplength=max(200, e.width - theme.dense(12))))
        hearth_line = ttk.Frame(zone_box)
        hearth_line.pack(side="top", fill="x")
        self.hearth_map = widgets.map_button(hearth_line, "Inn map")
        self.hearth_note = ttk.Label(hearth_line, anchor="w", padding=(2, 3), justify="left")
        self.hearth_note.pack(side="left", fill="x", expand=True)
        self.hearth_note.bind("<Configure>", lambda e: self.hearth_note.configure(wraplength=max(160, e.width - theme.dense(12))))
        self.hearth_cache = {}

        self.zone_split = ttk.PanedWindow(zone_box, orient="vertical")
        self.app.layout.remember_split("zones", self.zone_split)
        self.zone_split.pack(side="top", fill="both", expand=True)

    def _build_quests(self):
        self.zone_tab = self.app.layout.Table("Zones", ("Zone", "Quest levels", "Quests", "Quest XP", "Kill XP",
                                   "Levels' worth", "Hours", "XP/hr", "Upgrades",
                                   "Upgrade gain"),
                         (150, 90, 60, 80, 70, 100, 60, 70, 80, 100),
                         {"Quests", "Quest XP", "Kill XP", "Levels' worth", "Hours", "XP/hr",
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
        self.zone_why.bind("<Configure>", lambda e: self.zone_why.configure(wraplength=max(160, e.width - theme.dense(12))))
        self.zone_quests = self.app.layout.Table("Quests", ("Quest", "Level", "XP", "Kill XP", "Time", "XP/hr", "Upgrade"),
                            (240, 50, 70, 70, 70, 70, 260), {"Level", "XP", "Kill XP", "Time", "XP/hr"},
                            parent=pane, stretch=("Quest", "Upgrade"))
        self.zone_quests.full_names(self.app.tooltip)
        self.zone_split.add(self.zone_tab.frame, weight=3)
        self.zone_quests.frame.pack(side="top", fill="both", expand=True)
        self.zone_split.add(pane, weight=2)
        self.zone_tab.footer.pack_forget()
        self.zone_quests.footer.pack_forget()
        self.app.help.add(self.zone_frame, "What next?",
                 "What next? plans the next couple of hours of questing as a route of "
                 "stops. A stop is a group of quests close together in one zone: the ones "
                 "already in the quest log, and ones the character can take now. Stops are "
                 "picked for the most XP per hour, from the quests and from the kills they ask for: "
                 "the time of each quest (see Hours), "
                 "travel from where the last stop ended (or where the character last "
                 "handed in a quest), and a minute at each stop to look around. A creature that two "
                 "quests of a stop ask for is counted once. Rested XP is on top. Quests "
                 "that lead on to more get extra credit, and so do quest rewards that beat "
                 "the character's gear (once they have been checked). Quests whose mobs are more than 2 levels "
                 "above the character are marked harder and counted at half again the time. Those more "
                 "than 3 above (or the levels you chose under More, if more) are listed under the route instead. "
                 "Quests that need an elite are listed under Worth a group, until the character is 4 levels above it. "
                 "When a stop opens up the next step of a longer chain, it says whether to carry on, pick it up for later or leave it. "
                 "Follow this chain puts its steps first. "
                 "Click a quest for its details.")
        self.app.help.add(self.zone_frame, "Zones",
                 "Quest XP is what the quests a character hasn't done (from Questie, or the bundled VoidQuest data without it) are worth "
                 "at their level now, the way Zone Finder works it out: full XP for quests at "
                 "or above their level, less for lower ones. Dungeon quests, repeatable and "
                 "profession quests, and the other faction's quests are left out. Upgrades "
                 "are quest rewards there that beat what they wear, found by themselves when item "
                 "details are at hand, or with More > Check upgrades.\n\n"
                 "Kill XP is what the creatures those quests ask for give on the way. Hours is how long the "
                 "quests should take. Each is counted from what it asks for: 36 seconds a kill, half a minute "
                 "for a thing to find, and the walk. That is evened out with how long it really took your characters "
                 "(Questie notes when each quest is taken and handed in; breaks of 20 minutes or more don't count): the "
                 "more of them did a quest, the more their times weigh. Times that other players sent you (Data > Quest times) "
                 "count as well, after your own. XP/hr is the XP of quests and "
                 "kills divided by that time, so it compares zones by pace rather than size.")
        self.app.help.add(self.zone_frame, "Quests",
                 "Click a zone to list its quests, and click a quest for its details "
                 "(who gives it, objectives, rewards). If it is part of a chain, the details "
                 "list every quest in it with where the character is up to (done, in the "
                 "quest log, can take now, needs a level) and say what to do next: who to "
                 "hand in to, or where to pick the chain up. Quests that need an earlier one in the "
                 "chain are listed when that one is also within reach. A + after the level means the "
                 "quest needs an elite. Kill XP is what the creatures it asks for give, and Time how long it should take. "
                 "\"~\" means that none of your characters has done it yet, so it comes from what it asks for, and from other "
                 "players' times if you have any. The quest's own page says which.")
        self.zone_rows = {}                       # zone table row -> (zone, upgrades there)
        self.quest_rows = {}                      # quest list row -> questID

        self.map_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ForeverMap")
        self.artwork = ArtworkCache(zoneart.KEEP)     # backgrounds only, never a character's layers
        self.app.snapshot.register_cache(self.artwork)
        self.walk_changes = {}      # (character, destination) -> (walk ends, Trip), until the program closes
        self.load_rules()
        self.app.callbacks.on_close(self.shutdown_maps)
        self.game_addons = self.app.game_addons

    def shutdown_maps(self):
        self.map_worker.shutdown(wait=False, cancel_futures=True)
        self.artwork.clear()

    def _build_maps(self):
        self.app.trainer_data = whatstraining.load(self.game_addons)

        self.map_follow = outdoor.MapFollower(self.app.callbacks, self.app.panel.nav, self.open_outdoor)

        self.zone_tab.tree.bind("<<TreeviewSelect>>", self.show_zone_quests)

    def _build_events(self):
        for above in range(9):
            self.above_menu.add_radiobutton(label=reach(above).capitalize(), variable=self.above_var, value=above, command=self.show_zones)

        self.app.snapshot.on_reset(self.reset_zones)
        self.app.snapshot.on_reset(self.unpick, view=True)
        self.app.snapshot.register_cache(self.zone_state["cache"])
        self.app.snapshot.register_cache(self.zone_state["tried"])
        self.app.snapshot.register_cache(self.hearth_cache)

    def _build_publish(self):
        self.app.tab(self.notebook, self.zone_frame, self.fill_zones, ahead=False)


    def go_zones(self, who):
        self.app.navigation.go_to(self.zone_frame, who)

    def in_zones(self):
        return self.notebook.select() == str(self.zone_frame)

    def hazards(self):
        return (*self.book.hazards, *self.shown("paths"))

    def release_zone_upgrade(self):
        self.checking = False

    def zone_error(self, message):
        self.zone_note.configure(text=message)

    def zone_pace(self):
        """How long quests took your characters (Questie's journeys) and other players, worked out once per load; None without
        quest data."""
        if self.zone_state["pace"] is None and self.app.reference.zones is not None:
            try:
                pace = self.app.reference.zones.pace(self.app.journeys, self.app.loaded.get("ledgers"))
            except Exception:
                errlog.note()
                pace = {"zones": {}, "quests": {}, "secs": 0, "count": 0}
            self.zone_state["pace"] = {**pace, "others": questshare.others()}
        return self.zone_state["pace"]

    def quest_time(self, who, qid, zone, xp):
        """-> (its row in the table, its sort keys) for what one quest takes and gives besides its own XP."""
        found = self.work.of(who, qid, zone)
        mins, kills = found["minutes"], found["kills"] if xp else 0
        rate = (xp + kills) * 60 / mins if mins and xp else 0
        took = "" if mins is None else ("%d min" % round(mins) if mins >= 1 else "<1 min")
        return ((figures(kills) if kills else "", took if found["how"] == "timed" or not took else "~" + took,
                 figures(rate) if rate else ""), {"Kill XP": kills, "Time": mins or 0, "XP/hr": rate})

    def zone_xp(self, who, above=3):
        """{zone name: zone} of quest XP still on offer for `who`, or None without quest data."""
        row, plan, zones = self.app.by_name.get(who), self.app.reference.plan, self.app.reference.zones
        if not row or plan is None or zones is None:
            return None
        done = plan.completed.get(who, set())
        key = (who, row["level"], row.get("xp") or 0, above, len(done))
        if key not in self.zone_state["cache"]:
            found = zones.for_character(
                row["class"], row["race"], row["level"], row.get("xp") or 0, done,
                above=above)
            self.zone_state["cache"][key] = {z["zone"]: z for z in found
                                        if gearplan._place_key(z["zone"]) not in plan.instance_zones}
        return self.zone_state["cache"][key]

    def zone_worth(self, who, zones):
        """{zone name: a number to rank it by}: its quest XP, less for a long way there, and places where another people
        starts last. A new character is better off where they are."""
        row, zx, routes = self.app.by_name[who], self.app.reference.zones, self.app.routes
        start = whereabouts.middle(routes.where_is(who))
        journey = routes.quest_journey(zx, row, who, roads=False) if start else None
        numbers, home, worth = self.app.gear_tab.planner.zone_ids(self.app.reference.plan), self.home(who, row), {}
        for name, zone in zones.items():
            work = self.work.together(who, zone)[0]
            work = GUESS * len(zone["quests"]) if work is None else work
            way = zx.travel_minutes(start, {"zone_id": numbers[name], "x": 50, "y": 50}, journey) if name in numbers else None
            worth[name] = zoneworth.worth(zone["xp"], work, way, name != home and zoneworth.foreign(name, row["race"]))
            worth[name] *= HOME if name == home else 1
        return worth

    def show_hearth(self, who, row):
        from forever_app.quests import hearth
        zx, plan = self.app.reference.zones, self.app.reference.plan
        if zx is None or plan is None:
            return

        def display(result):
            self.hearth_map.pack_forget()
            if isinstance(result, str):
                self.hearth_note.configure(text=result)
                return
            self.hearth_note.configure(text=result.text)
            self.hearth_map.configure(command=partial(self.open_outdoor, result.zone, who=who, stop=result.pin))
            self.hearth_map.pack(side="right", before=self.hearth_note, padx=4)

        if who in self.hearth_cache:
            display(self.hearth_cache[who])
            return
        loading = "Comparing inns near the most remaining quest XP…"
        self.hearth_cache[who] = loading
        display(loading)
        done = plan.completed.get(who, set())
        log = self.app.quest_logs.get(who, set())
        finished = Progress(self.app, who).ready()
        context = log, self.app.prof_rows.get(who), self.app.reps.get(who), row.get("known_spells"), self.app.factions
        journey, home = self.app.routes.quest_journey(zx, row, who, roads=False), self.home(who, row)

        def keep(result):
            self.hearth_cache[who] = result
            if self.app.who.focus["zones"] == who:
                display(result)
        publish = self.app.snapshot.guard(keep)

        def work():
            hub = hearth.richest(worker_view(zx).route_view(*context), row, done, log, finished, home)
            if not hub:
                return "No inn to suggest: no open quest within two levels has a known place."
            return hearth.recommend(hub, journey, worker_view(plan)) or "No inn to suggest: none of theirs is within reach of the most quest XP."

        background.start(self.app.callbacks, work, publish, lambda _err: publish("The inns couldn't be compared."))

    def zone_picked(self):
        """Who the tab is showing. The picker at the top may have moved on while another tab is open."""
        return self.person

    def zone_above(self):
        return self.above_var.get()

    def zone_upgrades(self, who):
        """Upgrades from outdoor quests for `who`, per zone: ({zone: {"slots":
        {slot: best gain}, "quests": {questID: [(item, gain)]}}}, note)."""
        row = self.app.by_name.get(who)
        results = self.app.gear_tab.planner.results
        key = (who, self.app.gear_tab.role_for(who, row["class"]), self.app.gear_tab.levels_ahead())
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
                z = out.setdefault(s["zone"], {"hits": [], "quests": defaultdict(list)})
                z["hits"].append((r, s))
                z["quests"][s.get("id")].append((r["item"], r["gain"], s))
        for z in out.values():
            z["slots"] = places.together(z.pop("hits"))
        return out, "Upgrades: quest rewards up to level %d for the %s role, checked %s." % (
            row["level"] + key[2], key[1], stamp)

    def mark_route(self, who, row):
        """Annotate display values only. Keep sort keys, map IDs and XP unchanged."""
        from forever_app.quests import fastguide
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

    def fill_more(self, menu):
        """What the row has no room for. A route or a check that can't be had now is grey, with the reason."""
        who = self.zone_picked()

        def quest_log():
            self.app.panel.nav["stack"].clear()
            self.app.characters_tab.open_character(who, show_log=True)

        menu.add_command(label="Quest log", command=quest_log, state="normal" if who else "disabled")
        menu.add_command(label="Saved journeys", command=self.open_journeys)
        reason = fastguide.why_not(self.app, who)
        menu.add_command(label="Levelling route" + (" (%s)" % reason.rstrip(".").replace("No levelling route", "none") if reason else ""),
                         command=lambda: self.app.routes.open_levelling(who), state="disabled" if reason else "normal")
        menu.add_command(label="Checking upgrades..." if self.checking else "Check upgrades",
                         command=self.check_zone_upgrades, state="disabled" if self.checking or not who else "normal")
        menu.add_command(label="Flight points to pick up", command=lambda: self.app.characters_tab.flights.open(who),
                         state="normal" if who else "disabled")
        menu.add_separator()
        menu.add_cascade(label="Show quests up to", menu=self.above_menu)
        menu.add_checkbutton(label="Show easy zones", variable=self.easy_var, command=self.show_easy)

    def start_page(self, who):
        """Empty the page for `who` before their zones are worked out."""
        above, easy = self.above_var.get(), self.easy_var.get()
        self.more_button.mark(["quests up to " + reach(above)] * (above != ABOVE) + ["easy zones"] * easy)
        self.hearth_note.configure(text="")
        self.hearth_map.pack_forget()
        self.zone_tab.clear(who)
        self.zone_quests.clear(who)
        self.zone_rows.clear()

    def home(self, who, row):
        """The zone a new character is in, which comes first: the others are a long way for somebody without a mount."""
        at = self.app.routes.where_is(who) if row["level"] < SETTLED else None
        return self.app.reference.zones.zone_name(at[0]) if at else None

    def _add_zone(self, who, name, xp, ups, worth, home=None):
        """One zone's row, from the quests in it, the kills for them and the upgrades they give."""
        z = xp.get(name) or {"zone": name, "xp": 0, "quests": [], "levels": 0}
        u = ups.get(name) or {"slots": {}, "quests": {}}
        if z["quests"]:
            lo, hi = z["lo"], z["hi"]
            levels = "%d-%d" % (lo, hi) if lo != hi else "%d" % lo
        else:
            lo, levels = 0, "-"
        gain = sum(u["slots"].values())
        mins, kills = self.work.together(who, z)
        hours, kills = (mins or 0) / 60, kills if z["xp"] else 0
        rate = (z["xp"] + kills) / hours if hours and z["xp"] else 0
        levels_worth = self.work.levels(who, z["xp"] + kills)
        where = " · where they are" if name == home else " · another race's start" if zoneworth.foreign(name, self.app.by_name[who]["race"]) else ""
        iid = self.zone_tab.add(
            (name + where, levels, len(z["quests"]) or "-",
             format(z["xp"], ",") if z["xp"] else "-", figures(kills) if kills else "",
             "%.1f" % levels_worth if z["xp"] else "-",
             "%.1f" % hours if hours else "",
             figures(rate) if rate else "",
             len(u["slots"]) or "", "%.1f" % gain if gain else ""),
            {"Zone": name.lower(), "Quest levels": lo, "Quests": len(z["quests"]),
             "Quest XP": worth.get(name, 0), "Kill XP": kills, "Levels' worth": levels_worth,
             "Hours": hours, "XP/hr": rate,
             "Upgrades": len(u["slots"]), "Upgrade gain": gain})
        self.zone_rows[iid] = (z, u)

    def renew(self, who):
        """What is known about `who` changed. Draw it now, or when the tab is opened."""
        if who in (self.zone_picked(), self.app.who.focus["zones"]):
            self.app.fills.again(self.zone_frame)

    def show_zones(self, who=None):
        who = who or self.zone_picked()
        self.person = self.app.who.focus["zones"] = who
        self.start_page(who)
        row = self.app.by_name.get(who)
        if not row:
            self.zone_note.configure(text="")
            return
        if self.app.reference.zones is None:
            self.zone_note.configure(text=NO_QUESTS)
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
        names = self.zones_shown(who, row["level"], xp, ups or {})
        home, worth = self.home(who, row), self.zone_worth(who, xp)
        for name in names:
            self._add_zone(who, name, xp, ups or {}, worth, home)
        self.settle_columns()
        note = self.quests_note(who, row, xp) + (up_note if ups is not None else self.no_upgrades_note(who))
        pace = self.zone_pace()
        if pace and pace["count"]:
            note += (" Hours come from what each quest asks for and from %s your characters have done. XP/hr counts the kills too."
                     % plural(pace["count"], "quest"))
        self.zone_note.configure(text=self.mark_route(who, row) + note.rstrip() + " " + self.easy_words())
        rows = self.zone_tab.tree.get_children("")
        if rows and not self.pick_target(who):
            if not self.zone_tab.tree.selection():    # the zone they had picked is gone, or none was
                self.zone_tab.tree.selection_set(rows[0])
                self.zone_tab.tree.focus(rows[0])
            self.show_zone_quests()

    def quests_note(self, who, row, xp):
        """What the table holds for them, and what isn't known about it."""
        if row["level"] >= experience.MAX_LEVEL:
            return "%s is level %d: quests give no XP at the level cap. " % (who, row["level"])
        note = "%s, level %d (%.0f%% through it): quests up to level %d in %s, %s XP in all. " % (
            who, row["level"], row["xp_pct"] or 0, row["level"] + self.zone_above(),
            plural(sum(1 for z in xp.values() if z["xp"]), "zone"), format(sum(z["xp"] for z in xp.values()), ","))
        if not self.app.reference.knows_done(who):
            note += "Which quests they have finished isn't recorded, so some may be done already. "
        return note

    def no_upgrades_note(self, who):
        """Why the Upgrades columns are empty. Where item details can be had they are checked straight away, once for each
        character, rather than wait for the button."""
        if not self.app.gear_tab.worn(who):
            return "What they wear isn't recorded, so quest rewards can't be compared with it."
        if who in self.zone_state["tried"] or not self.app.gear_tab.checks_itself():
            return ("Choose More > Check upgrades to add the quest rewards that beat %s's gear "
                    "(the first time it fetches item stats, a minute or two)." % who)
        self.zone_state["tried"].add(who)
        self.app.callbacks.after(10, self.app.snapshot.guard(lambda: self.start_auto_check(who)), name="zone-upgrades")
        return "Checking which quest rewards beat %s's gear%s..." % (
            who, " (the first time it fetches item stats, a minute or two)" if self.app.internet.auto_var.get() else "")

    def zones_shown(self, who, level, xp, ups):
        """Every zone, but for those whose quests are all far below the character. One with an upgrade stays, and so does
        the one a link asked for."""
        target = self.zone_target[1] if self.zone_target and self.zone_target[0] == who else None
        easy = set() if self.easy_var.get() else {
            name for name, z in xp.items() if z["quests"] and experience.far_below(z["hi"], level) and name not in ups and name != target}
        names = (set(xp) | set(ups)) - easy
        self.easy_hidden = len(easy) if names else 0
        return names or easy

    def easy_words(self):
        count = self.easy_hidden
        return "" if not count else "%s far below them %s hidden (More > Show easy zones). " % (
            plural(count, "zone"), "is" if count == 1 else "are")

    def show_easy(self):
        self.app.settings["zones_easy"] = self.easy_var.get()
        self.app.saving.persist_settings()
        self.show_zones()

    def settle_columns(self):
        """The most XP first. The quest list leaves out what no zone has, so its columns stay put from zone to zone."""
        self.zone_tab.hide_empty("Kill XP", "Hours", "XP/hr", "Upgrades", "Upgrade gain")
        self.zone_tab.sort_unless_chosen("Quest XP", True)
        self.zone_quests.hide_columns(*(there for there, needs in (
            ("Kill XP", "Kill XP"), ("Time", "Hours"), ("XP/hr", "Hours"), ("Upgrade", "Upgrades")) if needs in self.zone_tab.hidden))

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
            self.app.panel.nav["stack"].clear()
            zonestory.open_page(self.app, self.zone_picked(), row[0])

    def show_zone_quests(self, _event=None):
        self.zone_quests.clear(self.zone_picked())
        self.quest_rows.clear()
        row = self.selected_zone_row()
        if row and self.zone_target and self.zone_tab.tree.selection() and row[0]["zone"] != self.zone_target[1]:
            self.zone_target = None                   # another zone was chosen since
        self.map_follow.select("zone", row[0]["zone"] if row else None)
        self.zone_why.configure(text=zonestory.brief(self.app, self.zone_picked(), row[0]) if row else "")
        if not row:
            return
        z, u = row
        listed, progress = set(), Progress(self.app, self.zone_picked())
        for qid, name, level, xp in z["quests"]:
            gives = u["quests"].get(qid) or []
            text = ", ".join("%s (+%.1f)" % (self.app.panel.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            takes, keys = self.quest_time(self.zone_picked(), qid, z["zone"], xp)
            shown = "%d+" % level if progress.elites(qid) else level
            self.quest_rows[self.zone_quests.add((name, shown, format(xp, ","), *takes, text),
                            {"Quest": name.lower(), "Level": level, "XP": xp, **keys,
                             "Upgrade": -max([g for _i, g, _s in gives] or [0])})] = qid
            listed.add(qid)
        # Rewards from quests beyond the XP window (or with no XP data).
        extra = defaultdict(list)
        for qid, gives in u["quests"].items():
            if qid not in listed:
                extra[qid] += gives
        for qid, gives in extra.items():
            s = gives[0][2]
            text = ", ".join("%s (+%.1f)" % (self.app.panel.item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            takes, keys = self.quest_time(self.zone_picked(), qid, z["zone"], 0)
            self.quest_rows[self.zone_quests.add((s["name"], s["level"], "-", *takes, text),
                            {"Quest": s["name"].lower(), "Level": s["level"], "XP": 0, **keys,
                             "Upgrade": -max(g for _i, g, _s in gives)})] = qid
        # Quests that give an upgrade first (best first), then by level.
        for iid in self.zone_quests.tree.get_children(""):
            k = self.zone_quests.keys[iid]
            k["Upgrade"] = (k["Upgrade"], k["Level"], k["Quest"])
        self.zone_quests.sort_unless_chosen("Upgrade", False)

    def fill_zones(self):
        self.person = self.app.who.picked()
        self.show_zones()

    def start_auto_check(self, who):
        if self.zone_picked() == who and self.in_zones() and self.app.gear_tab.checks_itself():
            self.check_zone_upgrades(download=self.app.internet.auto_var.get())
        else:
            self.zone_state["tried"].discard(who)
            if self.app.who.focus["zones"] == who:
                self.app.who.focus["zones"] = None

    def check_zone_upgrades(self, *, download=True):
        who = self.zone_picked()
        if not who:
            return
        if self.app.gear_tab.find_upgrades(who, download=download):
            self.checking = True
            self.zone_note.configure(text="Checking quest rewards for %s..." % who)

    def unpick(self):
        """They may not be shown any more. The tab picks again when it is drawn."""
        self.person = None

    def reset_zones(self):
        self.app.callbacks.cancel("zone-upgrades")
        self.zone_state["pace"] = None
        self.zone_state.pop("atlas", None)
