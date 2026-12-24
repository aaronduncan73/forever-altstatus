"""What next? and the levelling route in the details panel."""
import whereabouts
import instanceref
import legacy
from altdata import money
from forever_altstatus.facts import SKILL_NAMES
from forever_altstatus.professions.training import next_rank
from collections import Counter, defaultdict

import gearplan
from questheadway import Progress
from routeui import Levelling, invitation, title, stops, left_out, alternatives, coming_up, inside
from whatnext import Evening
from functools import partial
from questjourney import Walks
from stopjourneys import QuestJourneys
import errlog
from errands import Errands
import fastguide
import questiedb
from services import place_words
from forever_altstatus.professions import training
from forever_altstatus.quests import experience
from forever_altstatus.quests.parts import part_name
from forever_altstatus.quests.sitting import chosen as sitting_minutes


class RoutePanel:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.errands = Errands(app)
        self.quest_names = None, Counter()          # quest data -> how many quests have each name

    def build(self):
        self._build_links()
        self.errands.build()
        self._build_publish()

    def _build_links(self):
        self.render_stops = stops

        self.route_first, self.route_expanded = {}, defaultdict(set)

    def _build_publish(self):
        self.app.commands.add("next", "What next?", lambda: self.open_next(self.app.panel.detail_who()),
                     aliases=("route", "levelling"), enabled=lambda: bool(self.app.panel.detail_who()))

        self.app.commands.add("levelling-route", "Levelling route",
                              lambda: self.open_levelling(self.app.panel.detail_who()),
                              aliases=("fast level",), enabled=lambda: not fastguide.why_not(self.app, self.app.panel.detail_who()))

    def traveller(self, who, row):
        """Snapshot carried items only. Neither bank nor mail can pay a cast."""
        return dict(row, bags={i["id"]: i["count"] for i in self.app.items
                               if i["character"] == who and i["where"] == "bags"},
                    engineering=self.app.prof_rows.get(who, {}).get("Engineering", (0, 0))[0],
                    flier=self.flier(who, row))

    def legacy_of(self, who):
        """The saved Legacy record of this character's account."""
        if not self.app.combined:
            return self.app.legacy_state
        account = (self.app.by_name.get(who) or {}).get("account")
        return (self.app.loaded.get("legacies") or {}).get(account)

    def flier(self, who, row):
        """Whether this character bought Frequent Flier. None when their Legacy points weren't recorded."""
        legacies = self.app.loaded.get("legacies") or {}
        state = legacies.get(row.get("account")) if self.app.combined else self.app.legacy_state
        return legacy.bought((state or {}).get("allocations"), who, legacy.FREQUENT_FLIER)

    def quest_journey(self, zx, row, who):
        """Plan inter-zone journeys using this character's known flight points."""
        from pathlib import Path
        import travel
        try:
            om = travel.OpenMap(Path(self.app.game_addons) if self.app.game_addons else None)
        except Exception:
            errlog.note()
            return None
        if not om:
            return None
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        try:
            nets = {c: Walks(net) for c, net in self.app.zones_tab.walking(self.app.game_addons, row).items()}
        except Exception:
            errlog.note()
            nets = None
        return QuestJourneys(om, zx.zone_name, side, level, self.app.zones_tab.known_fp(om, who), self.traveller(who, row), nets)

    def last_place(self, who, zx):
        """(zoneID, x, y, name) where `who` last took or handed in a quest,
        from Questie's journey, or None."""
        for e in reversed(self.app.journeys.get(who) or []):
            if e.get("Event") == "Quest" and e.get("Quest"):
                places = zx.quest_places(e["Quest"])
                return places["end"] if e.get("SubType") == "Complete" else places["start"]
        return None

    def recorded_origin(self, who):
        pos = self.app.positions.get(who)
        if not pos:
            return None
        plan = self.rank_planner()
        if not plan:
            return None
        names = self.app.gear_tab.planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        return whereabouts.saved_origin(pos, self.app.journeys.get(who) or (), names,
                                    self.app.zones_tab.quest_zone_xp() if pos.get("instance") else None)

    def origin_label(self, who, fallback):
        saved = self.recorded_origin(who)
        return f"where {who} logged out ({saved[1]})" if saved else fallback

    def where_is(self, who):
        """Prefer a fresh map fix, then the previous zone and quest estimates."""
        plan = self.rank_planner()
        if plan is None:
            return None
        row = self.app.by_name.get(who) or {}
        names = self.app.gear_tab.planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        saved = self.recorded_origin(who)
        if saved:
            return saved[0]
        zone = names.get(row.get("zone"))
        spot = None
        zx = self.app.zones_tab.quest_zone_xp()
        if zx is not None:
            try:
                spot = self.last_place(who, zx)
            except Exception:
                errlog.note()
        return whereabouts.estimated_origin(self.app.positions.get(who), self.app.journeys.get(who) or (), zone, spot)

    def rank_planner(self):
        """Questie's data for where to train, loaded on first use."""
        if self.app.gear_tab.planner.get("obj") is None:
            try:
                self.app.gear_tab.planner["obj"] = self.new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return self.app.gear_tab.planner.get("obj")

    def weapon_hint(self, who, skill):
        """Where `who` learns weapon skill line `skill`: text naming the
        nearest weapon masters, or ""."""
        plan = self.rank_planner()
        row = self.app.by_name.get(who) or {}
        if plan is None or not row:
            return ""
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("weapon", who, skill)
        cache = self.app.gear_tab.planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = training.weapon_trainers(plan.db, skill, faction,
                                                      self.where_is(who))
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
        cost = money(training.WEAPON_SKILL_COST.get(skill, 1000))
        need = training.WEAPON_SKILL_LEVEL.get(skill)
        return "Learn %s from %s%s (%s%s)" % (
            SKILL_NAMES.get(skill, "it"), place(places[0]),
            "".join(" or " + place(p) for p in places[1:]), cost,
            ", from level %d" % need if need else "")

    def rank_hint(self, who, profession, maximum, *, details=False):
        """How `who` learns the next rank of `profession`: (short text for
        the alerts strip, parts for the details panel), or None."""
        step = training.NEXT_RANK.get(maximum)
        plan = self.rank_planner()
        row = self.app.by_name.get(who) or {}
        nearest = self.app.panel.rank_trainer(who, profession, step[0]) if step and row else None
        if nearest:
            parts = [("Quickest trainer\n", "sub")] if details else [("\t\tTrainer: %s\n" % place_words(nearest), "dim")]
            if details:
                self.app.panel.service_line(parts, who, nearest)
            return "nearest trainer: " + place_words(nearest), parts
        if not step or plan is None:
            return None
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("rank", who, profession, maximum)
        cache = self.app.gear_tab.planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = training.rank_help(plan.db, profession, step[0], faction,
                                                self.where_is(who))
            except Exception:
                errlog.note()
                cache[key] = None
        found = cache[key]
        if not found:
            return None

        def place(p):
            spot = (" %.1f, %.1f" % (p["x"], p["y"])) if None not in (p["x"], p["y"]) else ""
            far = " (on the other continent)" if p["near"] == "far" and \
                training.continent(p["zone"]) else ""
            return "%s%s, %s%s%s" % (p["name"], " (%s)" % p["title"] if p["title"] else "", plan.zones.get(p["zone"])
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
                if self.app.zones_tab.outdoor_zone_id(zone):
                    stop = None
                    if p["x"] is not None and p["y"] is not None:
                        stop = (p["x"], p["y"], None, p["name"], "Profession trainer  ·  " + questiedb.source(plan.db))
                    parts.append(("  Map", "link", ("call", partial(
                        self.app.zones_tab.open_outdoor, zone=zone, who=who, stop=stop))))
            parts.append(("\n", ""))
            return short_text, parts
        if found["kind"] == "book":
            item = found["item"]
            book = self.app.panel.item_name(item)
            bits = []
            if places:
                bits.append("from " + " or ".join(place(p) for p in places))
            record = self.app.market.get(item)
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

    def open_rank(self, who, profession):
        """Re-read the rank on click or Back. A refresh may have changed it."""
        if who not in self.app.by_name:
            self.app.panel.close_drawer()
            return
        self.app.who.choose_character(who)
        rank, maximum = self.app.prof_rows.get(who, {}).get(profession, (0, 0))
        step = next_rank(profession, rank, maximum, self.app.by_name[who].get("level") or 0)
        if step:
            rank_name = training.NEXT_RANK[maximum][0]
            if self.app.panel.profession_trainers(who, profession, rank_name):
                self.app.panel.open_trainer(who, profession, rank=rank_name)
                return
        hint = self.rank_hint(who, profession, maximum, details=True) if step else None
        if not hint:
            self.app.panel.close_drawer()
            self.app.professions_tab.picked_prof.update(who=who, prof=profession if profession in self.app.prof_names else None)
            self.app.professions_tab.go_professions(who)
            self.app.professions_tab.show_recipes()
            self.app.professions_tab.plan_sync()
            return
        text = self.app.panel.detail_window(("rank", who, profession), profession,
                             partial(self.open_rank, who, profession), who=who)
        if text is None:
            return
        rank_name = training.NEXT_RANK[maximum][0]
        status = "Ready to learn" if step[0] == "ready" else step[1].split(": ", 1)[-1]
        parts = [(f"{who}  \u00b7  {profession} {rank}/{maximum}\n", "dim"),
                 (f"Next rank  \u00b7  {rank_name}\n", "head"),
                 (status + "\n\n", "gain" if step[0] == "ready" else "")]
        self.app.panel.rich_text(text, parts + hint[1])
        text.tag_remove("hang", "1.0", "end")

    def choose_start(self, who, first):
        if who in self.app.by_name:
            self.route_first[self.app.who.char_key(who)] = first
            self.app.panel.nav["stack"].pop()
            self.open_next(who)

    def open_levelling(self, who, full=False):
        Levelling(self.app, who, full).open()

    def open_next(self, who):
        """A route of quest stops for `who`, for as long as they have."""
        row = self.app.by_name.get(who)
        plan = self.quest_planner()  # F5 invalidates the old planner, even outside Zones.
        zx = self.app.zones_tab.quest_zone_xp()
        text = self.app.panel.detail_window(("next", who), "What next for %s" % who,
                             lambda: self.open_next(who), who=who, follow=self.open_next)
        if text is None:
            return
        if not row or zx is None or plan is None:
            message = "What next? needs the quest data: open the Zones tab first."
            self.app.panel.rich_text(text, (invitation(self.app, who) if row else []) + [(message, "dim")])
            self.app.say(message)
            return
        rewards = {}
        ups, _note = self.app.zones_tab.zone_upgrades(who)
        for z in (ups or {}).values():
            for qid, gives in z["quests"].items():
                rewards[qid] = max([g for _i, g, _s in gives] + [rewards.get(qid, 0)])
        done = plan.completed.get(who, set())
        try:
            evening = Evening(self, who, row)
            where, journeys_for_route, route = self._plan_next(zx, who, row, done, rewards, evening.sitting)
        except Exception as err:
            errlog.note()
            self.app.panel.rich_text(text, [("What next for %s\n" % who, "head"),
                             ("Could not plan a route: %s\n" % err, "bad")])
            return
        parts = invitation(self.app, who)

        nearby_instances = partial(self._nearby_instances, who, row, plan, parts)

        if row["level"] >= experience.MAX_LEVEL:
            parts.append(("%s is level %d: quests give no XP now.\n" % (who, row["level"]),
                          "dim"))
            nearby_instances()
            self.app.panel.rich_text(text, parts)
            return
        stops = route["stops"]
        progress = Progress(self.app, who)
        self._route_warnings(where, zx, who, parts, row, progress.uncertain, evening.sitting)

        def dungeon_note():
            left_out(parts, route, who, max(self.app.zones_tab.zone_above(), 3), progress)
            inside(parts, route.get("dungeon"), self.app.quest_progress.get(who), partial(self.app.links.instance, who=who))

        evening.head(parts)
        if not stops:
            if not evening.over():
                parts.append(("\nNo quests to plan: nothing in the log and nothing to take "
                              "up to level %d.\n" % (row["level"] + self.app.zones_tab.zone_above()), ""))
            coming_up(parts, route.get("blocked"), partial(self.quest_label, zx, row))
            dungeon_note()
            nearby_instances()
            self.app.panel.rich_text(text, parts)
            return
        minutes = sum(h["minutes"] + h["travel"] for h in stops)
        xp = sum(h["xp"] for h in stops)
        parts += [("About %s, %s XP (%.1f levels).\n" % (
            "%.1f hours" % (minutes / 60.0) if minutes >= 90 else "%d minutes" % minutes,
            format(xp, ","), experience.levels_worth(row["level"], row.get("xp") or 0, xp)),
            "dim"), *self.app.dungeons_tab.advice.headline(who)]

        owner = self.app.who.char_key(who)
        if route.get("chosen"):
            parts.append(("\nRoute starts at %s (your choice) · " % title(stops[0]), "sub"))
            parts.append(("Back to the suggested route\n", "link", ("call", partial(self.choose_start, who, None))))
        else:
            self.route_first.pop(owner, None)
        self.render_stops(parts, route, journeys_for_route, progress, partial(self.app.zones_tab.open_outdoor, who=who),
                          evening.links)
        coming_up(parts, route.get("blocked"), partial(self.quest_label, zx, row))
        dungeon_note()
        nearby_instances((minutes, xp, sum(1 for h in stops for q in h["quests"] if q["upgrade"])))
        alternatives(parts, text, route["others"], self.route_expanded[owner],
                             partial(self.choose_start, who), progress)
        record = self.app.taxi.get(who)
        flights = ("using the %d flight points %s has learned" % (len(record[0]), who)
                   if record else "assuming every flight point is known until %s opens a "
                   "flight master's map with the companion addon" % who)
        parts.append(("\nTimes are your characters' own (\"Hours\" on the Zones tab). "
                      "Travel within a zone is a rough guess (about 6 minutes across it); "
                      "between zones the directions use approximate positions, %s. "
                      "Without a route, travel time is an estimate.\n" % flights,
                      "dim"))
        self.app.panel.rich_text(text, parts)

    def new_quest_planner(self):
        return gearplan.Planner(self.app.sv_dir, completed=self.app.loaded.get("completed"), lockouts=self.app.loaded.get("lockouts"))

    def quest_planner(self):
        """Questie's data (gearplan.Planner), read on first use."""
        if self.app.gear_tab.planner.get("obj") is None:
            try:
                self.app.gear_tab.planner["obj"] = self.new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return self.app.gear_tab.planner.get("obj")

    def nearby(self, who):
        """One shared result for character details, training and profession plans."""
        import services
        import travel
        row = self.app.by_name.get(who)
        if not row:
            return {}, ""
        cache = self.app.gear_tab.planner.setdefault("nearby", {})
        if who not in cache:
            om = travel.OpenMap(self.app.game_addons)
            pos = self.app.zones_tab.journey_position(who)
            start, label = self.app.zones_tab.journey_start(om, row, pos)
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            found = services.nearest(om, start, side, self.traveller(who, row), self.app.zones_tab.known_fp(om, who),
                                     self.app.gear_tab.planner.get("obj"))
            origin = (self.origin_label(who, "last quest position") if pos else "approximate position in " + label) if start else ""
            cache[who] = found, origin
        return cache[who]

    def access_for(self, who):
        import services
        import travel
        cache = self.app.gear_tab.planner.setdefault("nearby", {})
        key = ("access", who)
        if key not in cache:
            row = self.app.by_name[who]
            om = travel.OpenMap(self.app.game_addons)
            start, _ = self.app.zones_tab.journey_start(om, row, self.app.zones_tab.journey_position(who))
            if not start:
                pos = self.app.positions.get(who) or {}
                start = travel.to_world(pos.get("map"), pos.get("x"), pos.get("y"))
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            cache[key] = services.Access(om, start, side, self.traveller(who, row), self.app.zones_tab.known_fp(om, who))
        return cache[key]

    def quest_label(self, zx, row, quest, name):
        """Its name, and which part it is when others in its chain have the same."""
        if self.quest_names[0] is not zx:
            self.quest_names = zx, Counter(q["name"] for q in zx.records.values())
        if self.quest_names[1][name] < 2:
            return name
        return part_name(name, quest, zx.chain(quest, row["class"], row["race"]), zx.records)

    def _plan_next(self, zx, who, row, done, rewards, sitting):
        zx.quests()
        where = sitting.at or self.where_is(who)
        done = done | set(sitting.done)
        journeys_for_route = self.quest_journey(zx, row, who)
        route = zx.plan_route(row["class"], row["race"], row["level"], done,
                              set(self.app.quest_logs.get(who, ())).difference(sitting.done), self.app.zones_tab.zone_pace(), where,
                              rewards, above=self.app.zones_tab.zone_above(),
                              time=sitting.time(sitting_minutes(self.app.settings.get("route_minutes"))),
                              finished=Progress(self.app, who).finished(
                                  self.app.quest_logs.get(who, ())),
                              journey=journeys_for_route, skills=self.app.prof_rows.get(who),
                              reputations=self.app.reps.get(who), spells=row.get("known_spells"),
                              factions=self.app.factions, first=self.route_first.get(self.app.who.char_key(who)),
                              lockouts=self.app.loaded.get("lockouts", {}).get(who))
        for hub in route["stops"] + route["others"]:
            for quest in hub["quests"]:
                quest["label"] = self.quest_label(zx, row, quest["id"], quest["name"])
            hub["unlocks"] = [(quest, self.quest_label(zx, row, quest, name)) for quest, name in hub["unlocks"]]
        return where, journeys_for_route, route

    def _route_warnings(self, where, zx, who, parts, row, uncertain, sitting):
        if where:
            origin = zx.zone_name(where[0])
            if sitting.at:
                origin += " %.0f,%.0f, the last stop you ticked" % where[1:3]
            elif self.recorded_origin(who):
                origin = self.origin_label(who, origin) + " %.1f,%.1f" % where[1:3]
            elif None not in where[1:3]:
                origin += " %.0f,%.0f (last quest location)" % (where[1], where[2])
            else:
                origin += " (exact position unknown)"
            parts.append(("Level %d. Starting from %s.\n" % (row["level"], origin), "dim"))
        else:
            parts.append(("Level %d.\n" % row["level"], "dim"))

        if uncertain:
            parts.append(("Last quest log read was incomplete. Check hand-ins in game.\n", "dim"))

    def _nearby_instances(self, who, row, plan, parts, route=None):
        parts += self.app.dungeons_tab.advice.beside_route(who, route)
        # Never include a dungeon the character cannot enter by faction.
        entries = [e for e in self.app.dungeons_tab.index.dungeon_list() if self.app.dungeons_tab.index.can_enter(e, who) and
                   e["levels"][1] - 3 <= row["level"] <= e["levels"][2] + 3]
        if row["level"] >= 57:
            entries.extend(instanceref.raid_entries(self.app.dungeons_tab.book.the_journal(), plan.dungeons))
        if entries:
            parts.append(("\nInstance preparation\n", "sub"))
            for e in entries:
                parts.append(("Prepare for " + e["name"] + "\n", "link",
                              ("call", partial(self.app.dungeons_tab.quests.open_prep, who, e))))
