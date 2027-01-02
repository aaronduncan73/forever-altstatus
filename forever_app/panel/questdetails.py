"""Quest details for the DetailsPanel controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
from forever_app.panel import panelpages
from collections import defaultdict
from forever_app.online import weblinks

from forever_app.panel import questcard, questchecklist
from forever_app.program import errlog
from forever_app.saved.questlog import QuestLog
from forever_app.quests.killwords import fights, takes
from forever_app.quests.routeui import elite_words
from forever_app.quests import droplines, queststops
from forever_app.saved.questheadway import Progress
from forever_app.quests import zonestory
from forever_altstatus.quests.itinerary import Wishes
from forever_app.quests.questjourney import Choice
from forever_app.panel.details import chain_rewards, quest_record
from forever_altstatus.quests import danger, experience

if TYPE_CHECKING:
    from collections.abc import Callable
    from forever_app.start.appcore import App
    from typing import Any


class QuestDetails:
    """DetailsPanel operations on the same window-owned state."""

    # What the details panel has, and this uses.
    app: App
    nav: dict
    quest_book: Any
    trip_wishes: dict
    atlas_widgets: Any
    detail_who: Callable
    item_name: Callable
    upgrade_row: Callable
    detail_window: Callable
    rich_text: Callable

    def open_quest(self, quest_id, choice=None, who=None):
        """Prepare the panel before committing its key to the Back stack."""
        who = who or self.detail_who()
        if not choice or choice.who != who:
            choice = Choice(who, self.trip_wishes.get((self.app.who.char_key(who), quest_id), Wishes()))
        key = ("quest", quest_id, who)
        if self.nav["open"] and self.nav["stack"] and self.nav["stack"][-1][0] == key:
            return
        plan = self.app.reference.plan
        q = quest_record(quest_id, plan, self.app.reference.zones)
        row = self.app.by_name.get(who) or {}
        done = plan.completed.get(who, set()) if who and plan else set()
        in_log = self.app.quest_logs.get(who, set()) if who else set()
        parts = [("%s\n" % q["name"], "head"), *(self._elites(q, quest_id, who, row["level"]) if row and quest_id not in done else ()),
                 ("\n", "")]
        card_index = "%d.0" % len(parts)
        self._quest_header(parts, q, quest_id, who, plan, row)

        def show_spot(zone, spot):
            label = spot.get("label") or q["name"]
            self.app.zones_tab.open_outdoor(zone=zone, who=who, stop=(spot["x"], spot["y"], None, label, "Quest notes"))

        parts.extend(self.quest_book.details(quest_id, show_spot))
        editor_index = "%d.0" % (1 + sum(p[0].count("\n") for p in parts))
        parts.append(("\n", ""))
        chain = QuestChain(self)
        chain_parts = chain.run(quest_id, who, done, in_log, guidance=False)
        parts.extend(chain_parts)
        self._quest_objectives(parts, q, None if quest_id in done else who, chain.zx)
        self._quest_rewards(q, plan, who, quest_id, parts, chain_parts, done)
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", weblinks.WOWHEAD_QUEST_PAGE % quest_id))]
        def reopen():
            person = choice.who if choice.who in self.app.by_name else self.detail_who()
            self.open_quest(quest_id, choice, person)

        text = self.detail_window(key, q["name"], reopen, who=key[-1], after=panelpages.redraw,
                                  follow=lambda other: self.open_quest(quest_id, who=other))
        self.rich_text(text, parts)
        editor = self._quest_editor(text, quest_id, q, choice, editor_index)
        checklist = questchecklist.read(Progress(self.app, who), quest_id, q) if quest_id in in_log - done else None
        questcard.attach(self, queststops.facts(chain, who, q), choice, editor, checklist, card_index)

    def _quest_header(self, parts, q, quest_id, who, plan, row):
        where = "Level %d" % q["level"] if q["level"] else "Level ?"
        if q["req"] and q["req"] != q["level"]:
            where += " (can start at %d)" % q["req"]
        parts.append((where, "dim"))
        if q["zone"]:
            parts += [("  -  ", "dim"), self.app.links.place(q["zone"], q["zone"], "dim", who, quest=quest_id)]
        parts.append(("\n", "dim"))
        if q.get("partial"):
            parts.append(("Full details unavailable for quest %d.\n" % quest_id, "dim"))
        done = plan.completed.get(who, set()) if who and plan else set()
        in_log = self.app.quest_logs.get(who, set()) if who else set()
        if who and quest_id in done:
            parts.append(("%s has done this quest.\n" % who, "gain"))
        elif who and (not plan or who not in plan.completed):
            parts.append(("No quest history recorded for %s, so whether it's done "
                          "isn't known.\n" % who, "dim"))
        elif who and quest_id in in_log:
            found = Progress(self.app, who).quest(quest_id, q)
            parts.append(("In %s's quest log: %s%s.\n" % (who, found.summary(), ", hand it in" if found.ready else ""), "gain"))
        elif who and row and self.app.reference.zones is not None:
            base = self.app.reference.zones.base_xp.get(quest_id)
            if base:
                xp = experience.quest_xp(base[1], base[0] or q["level"],
                                       max(row["level"], q["req"]))
                if xp:
                    parts.append(("Worth %s XP to %s at level %d%s\n"
                                  % (format(xp, ","), who, row["level"], self._kills(who, quest_id)), ""))
        if who and row and quest_id not in done and self.app.reference.zones is not None:
            parts.append((self._time(who, quest_id, quest_id in in_log), "dim"))

    def _kills(self, who, quest_id):
        """What the kills give on top. Not in a dungeon, or for an elite that takes a group: there the XP is shared."""
        zones, row = self.app.reference.zones, self.app.by_name[who]
        record = zones.info(quest_id)
        if not record or zones.instance_of(record["zone"]) or not danger.alone(
                row["level"], Progress(self.app, who).elites(quest_id), record["level"]):
            return ""
        found = self.app.zones_tab.work.of(who, quest_id, zones.zone_name(record["zone"]))
        said = fights({**found, "needs": found["asks"]})
        return ", and " + said if said else ""

    def _time(self, who, quest_id, begun):
        """How long it takes, and what that rests on. In a dungeon only what somebody timed says anything."""
        zones = self.app.reference.zones
        record = zones.info(quest_id)
        if not record:
            return ""
        zone = zones.zone_name(record["zone"])
        found = self.app.zones_tab.work.of(who, quest_id, zone)
        if found["minutes"] is None or zones.instance_of(record["zone"]) and found["how"] not in ("timed", "players"):
            return ""
        return takes(found, self.app.zones_tab.zone_pace(), quest_id, zone, begun)

    def _elites(self, q, quest_id, who, level):
        """The line under the name of a quest that needs an elite, until the fighting is over."""
        progress = Progress(self.app, who)
        elites = progress.elites(quest_id)
        if not elites or progress.quest(quest_id, q).hand_in:
            return ()
        if danger.alone(level, elites, q["level"]):
            return ("%s. %s is far enough above to try it alone.\n" % (elite_words(elites), who), "dim"),
        return ("Bring a group: %s.\n" % elite_words(elites), "bad"),

    def _quest_editor(self, text, quest_id, q, choice, index):
        from forever_app.quests.questnotesui import Editor, embed

        def redraw():
            self.app.gear_tab.planner.nearby = {}
            self.nav["stack"].pop()
            self.open_quest(quest_id, choice)

        candidates = self.quest_book.suggestions(quest_id, self.app.quest_spots.get(quest_id),
                                                self.app.reference.zones, q["targets"])
        editor = Editor(text, self.quest_book, quest_id, self.app.positions.get(choice.who), redraw, candidates)
        self.atlas_widgets.append(editor)
        embed(text, editor, index)
        return editor

    def set_wishes(self, choice, quest_id, wishes):
        """Remember a trip's order while the program is open, for this character only."""
        choice.wishes = wishes
        self.trip_wishes[self.app.who.char_key(choice.who), quest_id] = wishes

    def person_link(self, zx, person, who, role):
        place = next(queststops.known(zx, person, role), None)
        if not place:
            return None

        def show():
            from forever_app.maps import outdoor
            self.app.zones_tab.open_outdoor(zone=outdoor.ZONES[place.map_id][0], who=who,
                                  stop=(place.x, place.y, None, place.name, "Quest destination"))
        return "call", show

    def quest_chain(self, quest_id, who, done, in_log):
        """The 'Quest chain' part of a quest's details: every step with where
        `who` is up to, then how to carry on (or pick the chain up)."""
        return QuestChain(self).run(quest_id, who, done, in_log)

    def quest_log_parts(self, who):
        """The character's quest log for the details panel: see questlog.py."""
        return QuestLog(self.app, who).parts() + droplines.in_quest_log(self.app, who)

    def _quest_objectives(self, parts, q, who, zx):
        def people(label, givers):
            if not givers:
                return
            parts.append(("\n%s: " % label, "sub"))
            for n, (kind, _x, name, zone) in enumerate(givers[:4]):
                text_ = name + (" (%s)" % zone if zone and zone != q["zone"] else "")
                if kind == "object":
                    text_ += " (object)"
                elif kind == "item":
                    text_ += " (item)"
                link = self.person_link(zx, givers[n], who, "start" if label == "Starts with" else "end")
                parts.append(((", " if n else "") + text_, "", link))
            parts.append(("\n", ""))
        people("Starts with", q["starts"])
        people("Hand in to", q["ends"])
        if q["text"]:
            parts.append(("\nObjectives\n", "sub"))
            for line in q["text"]:
                parts.append((line + "\n", ""))
        if q["targets"]:
            verbs = {"kill": "Kill", "credit": "Kill or do", "object": "Use",
                     "item": "Collect"}
            for kind, x, name in q["targets"]:
                if kind != "item":
                    level = zonestory.levels(zx.db.npc(x)) if kind == "kill" and zx else ""
                    parts.append(("\t%s %s%s\n" % (verbs.get(kind, ""), name, level and f" (level {level})"), "dim"))
        self._quest_progress(parts, q, who)

    def _quest_progress(self, parts, q, who):
        """What the quest asks for, with what this character and others hold of it."""
        found = Progress(self.app, who).quest(q.get("id"), q)
        for need in found.items:
            self._quest_item(parts, need, who, "\t")
            if need.made_by:
                qid, name, pieces = need.made_by
                parts.extend([("\t\tfrom the quest ", "dim"), (name, "", ("quest", qid)), (":\n", "dim")])
                for piece in pieces:
                    self._quest_item(parts, piece, who, "\t\t")
        if found.goals:
            parts.append(("\nCounted in the quest log\n", "sub"))
            for g in found.goals:
                parts.append(("\t%s: %d of %d\n" % (g.name or "Objective", g.have, g.need), "gain" if g.met else "dim"))
        if who and found.items:
            parts.append(("Bags, bank and mail are as each character last logged out.\n", "dim"))

    def _quest_item(self, parts, need, who, indent):
        name = self.item_name(need.item) if need.name == f"item {need.item}" else need.name
        style = "gain" if need.met else "dim"
        if who:
            count = f"{need.held} of {need.need}" if need.need else f"{need.held} held"
            parts.append((f"{indent}{count}  ", style))
        else:
            parts.append((indent + "Collect ", "dim"))
        parts.append((name, "", ("item", need.item)) if need.item else (name, ""))
        if who:
            where = [f"{n} in the {place}" for n, place in ((need.bank, "bank"), (need.mail, "mail")) if n]
            parts.append(("  " + ", ".join(where), style) if where else ("", ""))
            if not need.met and need.others:
                places = {"bags": "in bags", "bank": "in the bank", "mail": "in the mail"}
                parts.append(("  ·  " + ", ".join(f"{s.who} has {s.sendable} {places.get(s.where, '')}".rstrip()
                                                  for s in need.others[:3]), "gain"))
        parts.append(("\n", ""))

    def _quest_rewards(self, q, plan, who, quest_id, parts, chain, done):
        if q["rewards"]:
            needs = plan.reward_needs(who, quest_id) if plan else ""
            parts.append(("\nRewards\n", "sub"))
            if needs:
                parts.append(("Reward needs " + needs + " · excluded from upgrades.\n", "bad"))
            for item_id in sorted(q["rewards"], key=lambda i: -((self.upgrade_row(who, i)
                                                                  or {}).get("gain") or 0)):
                parts.append(("\t", ""))
                parts.append((self.item_name(item_id), "", ("item", item_id)))
                r = self.upgrade_row(who, item_id) if who and not needs else None
                if r:
                    parts.append(("  +%.1f upgrade (%s)" % (r["gain"], r["slot"]), "gain"))
                parts.append(("\n", ""))
        if q["rep"]:
            parts.append(("\nReputation\n", "sub"))
            for faction, value in q["rep"]:
                parts.append(("\t%+g %s\n" % (value, self.app.factions.get(faction)
                                               or "faction %d" % faction),
                              "gain" if value > 0 else "bad"))
        for label, quests in (() if chain else
                              (("Comes after", q["pre"]), ("Leads to", q["next"]))):
            if quests:
                parts.append(("\n%s: " % label, "sub"))
                for n, (qid, name) in enumerate(quests):
                    parts.append((", " if n else "", ""))
                    parts.append((name, "", ("quest", qid)))
                    if qid in done:
                        parts.append((" (done)", "dim"))
                parts.append(("\n", ""))


class QuestChain:
    """Evaluate and present prerequisites for one character and quest."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, quest_id, who, done, in_log, guidance=True):
        self.quest_id = quest_id
        self.done = done
        self.in_log = in_log
        self.zx = self.tab.app.reference.zones
        row = self.tab.app.by_name.get(who) or {}
        if self.zx is None:
            return []
        try:
            if who and getattr(self.zx, "rules", None):
                app = self.tab.app
                self.zx = self.zx.route_view(in_log, app.prof_rows.get(who), app.reps.get(who),
                                             row.get("known_spells"), app.factions)
            self.fits = (self.zx.applies(row.get("class"), row.get("race"))
                         if hasattr(self.zx, "applies") else None)
            line = self.zx.chain_line(self.quest_id, row.get("class"), row.get("race"))
            self.others = self.zx.other_endings(self.quest_id, row.get("class"), row.get("race"))
        except Exception:
            errlog.note()
            return []
        if not line:
            return []
        self.steps = [(qid, step) for qid, step, _kind in line]
        self.kind_of = {qid: kind for qid, _step, kind in line}
        self.choices = defaultdict(list)                  # step -> its "one of" quests
        for qid, step, kind in line:
            if kind in ("any", "all"):
                self.choices[step].append(qid)
        self.level = row.get("level") or 0

        self.marks = {"done": ("\u2713", "gain"), "log": ("\u25b6", "gain"),
                 "open": ("\u25cb", ""), "level": ("\u25cb", "dim"),
                 "locked": ("\u00b7", "dim"), "skipped": ("\u2013", "dim")}
        self.notes = {"done": "done", "log": "in the log", "open": "can take it now",
                 "skipped": "not needed: another choice was taken"}
        self.states = {qid: self.state(qid) for qid, _step in self.steps}
        count = len({step for _q, step in self.steps})
        current_step = dict(self.steps).get(self.quest_id)
        upgrades = self.tab.app.zones_tab.zone_upgrades(who)[0] if row else None
        self.inline, self.payoff = chain_rewards(upgrades, self.steps, self.states, current_step, self.tab.item_name)
        self.parts = [("\nQuest chain", "sub")]
        if current_step:
            self.parts.append(("  \u00b7  Step %d of %d" % (current_step, count), "gain"))
        if who:
            self.parts.append(("  for %s" % who, "dim"))
        self.parts.append(("\n", ""))
        self.shown_choice = set()
        self.rows()

        if not guidance:
            return self.parts
        return self.guidance(who)

    def guidance(self, who):
        # Where to go from here.
        self.plan = self.tab.app.reference.plan
        current = [qid for qid, _s in self.steps if self.states[qid] == "log"]
        ready = [qid for qid, _s in self.steps if self.states[qid] == "open" and self.kind_of[qid] != "lead"]
        ready += [qid for qid, _s in self.steps if self.states[qid] == "open" and self.kind_of[qid] == "lead"]
        waiting = [qid for qid, _s in self.steps if self.states[qid] == "level"]
        self.parts.append(("\nWhat next\n", "sub"))

        if current:
            for qid in current:
                d = self.details(qid)
                self.parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
                self.parts.append((" is in the log. ", ""))
                if d.get("ends"):
                    self.parts.append(("Finish it and hand it in to %s.\n" % self.where(d["ends"]), ""))
                else:
                    self.parts.append(("\n", ""))
        if ready and not current:
            qid = ready[0]
            d = self.details(qid)
            first = all(self.states[x] != "done" for x, _s in self.steps)
            self.parts.append(("To %s the chain, pick up " % ("start" if first else "carry on"), ""))
            self.parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
            self.parts.append((" from %s." % self.where(d.get("starts") or []), ""))
            req = (self.zx.info(qid) or {}).get("req") or 0
            if req > 1:
                self.parts.append((" It needs level %d." % req, "dim"))
            self.parts.append(("\n", ""))
            for extra in ready[1:3]:
                d = self.details(extra)
                self.parts.append(("Also open: ", "dim"))
                self.parts.append((d.get("name") or "quest %d" % extra, "", ("quest", extra)))
                self.parts.append((" from %s.\n" % self.where(d.get("starts") or []), "dim"))
        elif not current and waiting:
            qid = waiting[0]
            info = self.zx.info(qid) or {}
            self.parts.append(("The next step, ", ""))
            self.parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
            self.parts.append((", needs level %d (%s is %d).\n" % (info["req"], who, self.level), ""))
        elif not current and all(self.states[x] in ("done", "skipped") or self.kind_of[x] == "lead"
                                 for x, _s in self.steps):
            self.parts.append(("%s has finished this chain.\n" % who, "gain"))
        elif not current:
            self.parts.append(("Nothing in the chain can be picked up yet.\n", "dim"))
        return self.parts

    def single_state(self, qid, who, info):
        self.kind_of, self.steps = {}, [(qid, 1)]
        self.level = (self.tab.app.by_name.get(who) or {}).get("level") or 0
        return self.state(qid, info)

    def state(self, qid, info=None):
        if info is None:
            info = self.zx.info(qid) or {}
        from forever_altstatus.quests import eligibility
        applies = getattr(self, "fits", None)
        status = eligibility.status(qid, info, self.level, self.done, self.in_log,
                                    fits=applies is None or applies(qid))
        step = dict(self.steps).get(qid)
        choices = getattr(self, "choices", {}).get(step, ())
        target = info.get("breadcrumb_for") or info.get("next")
        return eligibility.chain_state(status, self.kind_of.get(qid), target, choices, self.done, self.in_log)

    def where(self, givers):
        bits = []
        for kind, _x, name, zone in givers[:3]:
            if kind == "item":
                bits.append("the item %s (it starts the quest when you loot "
                            "and read it)" % name)
            elif kind == "object":
                bits.append("%s, an object you click%s" % (
                    name, " in %s" % zone if zone else ""))
            else:
                bits.append(name + (" in %s" % zone if zone else ""))
        if len(givers) > 3:
            bits.append("or %d others" % (len(givers) - 3))
        return ", ".join(bits) if bits else "someone the quest data doesn't name"

    def details(self, qid):
        if not self.plan:
            return self.zx.info(qid) or {}
        try:
            return self.plan.db.quest_details(qid, self.plan.zones) or {}
        except Exception:
            errlog.note()
            return {}

    def rows(self):
        for qid, step in self.steps:
            info = self.zx.info(qid) or {}
            kind = self.kind_of.get(qid)
            mark, style = self.marks[self.states[qid]]
            indent = ""
            if kind in ("any", "all"):
                if step not in self.shown_choice:
                    self.shown_choice.add(step)
                    self.parts.append(("    %d. %s\n" % (step, "One of these (each opens the "
                                                     "next step):" if kind == "any" else
                                                     "All of these:"), "dim"))
                indent = "      "
            if kind == "lead":
                target = info.get("breadcrumb_for") or info.get("next")
                self.parts.append(("%s      optional: " % mark, style))
                self.parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                self.parts.append(("  [%d]  sends you on to %s%s\n" % (
                    info.get("level") or 0,
                    (self.zx.info(target) or {}).get("name") or "the next step",
                    ", " + self.notes["done"] if self.states[qid] == "done" else ""), "dim"))
                self.parts.extend(self.inline.get(qid, ()))
                continue
            self.parts.append(("%s  %s" % (mark, indent or "%d. " % step), style))
            self.parts.append((info.get("name") or "quest %d" % qid,
                          "sub" if qid == self.quest_id else "", ("quest", qid)))
            note = self.notes.get(self.states[qid])
            if self.states[qid] == "level":
                note = "needs level %d" % info["req"]
            elif self.states[qid] == "locked":
                note = info.get("gate") or "after the steps before it"
            if self.states[qid] == "skipped" and kind == "any":
                note = "not needed: another one was done"
            self.parts.append(("  [%d]  %s\n" % (info.get("level") or 0, note), "dim"))
            self.parts.extend(self.inline.get(qid, ()))
        self.parts.extend(self.payoff)
        if self.others:
            self.parts.append(("The same start also leads to ", "dim"))
            for n, qid in enumerate(self.others[:4]):
                if n:
                    self.parts.append((" and " if n == len(self.others[:4]) - 1 else ", ", "dim"))
                info = self.zx.info(qid) or {}
                self.parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                zone = self.zx.zone_name(info["zone"]) if (info.get("zone") or 0) > 0 else ""
                if zone:
                    self.parts.append((" (%s)" % zone, "dim"))
            self.parts.append((": the same chain in other places, each with its own "
                          "rewards.\n", "dim"))
