"""Shared rich text for What next, ranked starts and dungeon preparation."""
import math
from functools import partial

from forever_app.program import errlog
from forever_altstatus.journeys.casts import HEARTHSTONE, RECALL
from forever_altstatus.maps import towns
from forever_altstatus.quests import danger
from forever_altstatus.quests.chains import NOW
from forever_altstatus.quests.handins import taken_along
from forever_altstatus.wording import listed, plural
from forever_app.quests import chainlines
from forever_app.quests.killwords import fights, worth
from forever_app.quests.referencedata import NO_QUESTS
from forever_app.saved import whereabouts
from forever_app.window.theme import dense


def title(h):
    return "%s %.0f,%.0f" % (towns.named(h["zone"], h["x"], h["y"]), h["x"], h["y"])


APART = 3       # map percent: a place this far from the one that a stop is shown at is named


def spot(e, h):
    """' at 60,64' for a quest whose giver, work or hand-in isn't where the stop is shown."""
    where = e.get("where")
    return " at %.0f,%.0f" % where if where and math.dist(where, (h["x"], h["y"])) > APART else ""


def _cast(leg):
    """'hearthstone to Lakeshire': what they cast, and where it takes them."""
    action = leg.get("action", "")
    what = ("hearthstone" if leg.get("spell") == HEARTHSTONE else "Astral Recall" if leg.get("spell") == RECALL else
            "transporter" if "transporter" in action else "teleport")
    return what + "".join(action.rpartition(" to ")[1:])


def _by(legs):
    """' by boat', ' by hearthstone to Lakeshire, then on foot'. A walk is named where it is at least half of the way."""
    modes = list(dict.fromkeys("flight" if leg["kind"] == "fly" else leg["kind"] for leg in legs if leg["kind"] not in ("walk", "teleport")))
    walked = sum(leg.get("seconds", 0) for leg in legs if leg["kind"] == "walk")
    far = walked and walked * 2 >= sum(leg.get("seconds", 0) for leg in legs)
    ways = (["by " + " and ".join(modes)] if modes else []) + (["on foot"] if far else [])
    casts = ["by " + _cast(leg) for leg in legs if leg["kind"] == "teleport"]       # always the first thing on the way
    return " " + ", then ".join(casts + ([" and ".join(ways)] if ways else [])) if casts or ways else " on foot"


def travel(h):
    if h["travel"] is None:
        return "across the sea, travel time not known,"
    legs = (h.get("journey") or {}).get("legs", [])
    return ("%d min" % round(h["travel"]) if h["travel"] >= 1 else "<1 min") + (_by(legs) if legs else " estimated")


def hand_in(e, progress):
    if e.get("carried"):
        return "hand in"
    found = progress.quest(e["id"])
    if found.hand_in and found.state != 1:
        return found.summary() + ", hand in"
    return "probably done, hand in" if progress.uncertain else "done, hand in"


def still_collecting(parts, waiting, progress):
    """Unfinished quests with no known place to work on them, left out of the route."""
    if not waiting:
        return
    parts.append(("\nIn your log, not finished yet\n", "sub"))
    parts.append(("The quest data doesn't say where to work on these, so they are left out of the route. "
                  "Open one to see what it still needs.\n", "dim"))
    for qid, name in waiting:
        parts.extend([("\t", ""), (name, "", ("quest", qid)),
                      ("  " + progress.quest(qid).summary() + "\n", "dim")])


def too_hard(parts, tough, who, reach):
    """Log quests whose fights are too far above the character, left out of the route."""
    if not tough:
        return
    parts.append(("\nIn your log, too hard for now\n", "sub"))
    parts.append(("These are more than %d levels above %s, so they are left out of the route. "
                  "They join it as %s levels up.\n" % (reach, who, who), "dim"))
    for qid, name, level, mobs in tough:
        parts.extend([("\t", ""), (name, "", ("quest", qid)),
                      ("  (level %d%s)\n" % (level, ", mobs from level %d" % mobs if mobs else ""), "dim")])


def left_out(parts, route, who, reach, progress):
    """Unfinished log quests that the route can't use, with the reason."""
    still_collecting(parts, route.get("waiting"), progress)
    too_hard(parts, route.get("tough"), who, reach)


GROUP = 6       # how many quests for a group are listed


def worth_a_group(parts, group, who):
    """Quests that need an elite `who` can't take alone, for when somebody else is about."""
    if not group:
        return
    parts.append(("\nWorth a group\n", "sub"))
    parts.append(("Each needs an elite, too strong for %s alone, so the route leaves them out. "
                  "%s can try one alone from about %d levels above it.\n" % (who, who, danger.ALONE), "dim"))
    for e in group[:GROUP]:
        bits = ["%d" % e["level"], "in the log" if e["status"] == "log" else "from " + e["from"] if e["from"] else "", e["zone"]]
        parts.extend([("\t", ""), (e["name"], "", ("quest", e["id"])), ("  (%s)" % ", ".join(filter(None, bits)), "dim"),
                      ("  %s XP" % format(e["xp"], ",") if e["xp"] else "", ""),
                      ("  +%.1f upgrade" % e["upgrade"] if e["upgrade"] else "", "gain"),
                      ("  " + elite_words(e["elites"]) + "\n", "dim")])
    if len(group) > GROUP:
        parts.append(("\tand %d more\n" % (len(group) - GROUP), "dim"))


def elite_words(elites):
    """'Hogger, level 11 elite', or 'Mo'grosh Ogre, Mo'grosh Brute and 1 more, level 18 to 19 elites'."""
    names = [name for name, _level in elites[:2]] + (["%d more" % (len(elites) - 2)] if len(elites) > 2 else [])
    levels = sorted({level for _name, level in elites if level})
    level = "" if not levels else "level %d " % levels[0] if len(levels) == 1 else "level %d to %d " % (levels[0], levels[-1])
    return "%s, %s%s" % (listed(names), level, "elites" if len(elites) > 1 else "elite")


def handed_in(e, turn_ins):
    """Where a quest goes that isn't handed in where it is done."""
    if not e.get("later"):
        return []
    stop = turn_ins.get(e["id"])
    return ["hand in at stop %d" % stop if stop else "hand in" + (" to " + e["to"] if e["to"] else "") + " another time"]


class Visits:
    """At which stop of a route each quest is taken along, worked on and handed in."""

    def __init__(self, hubs=()):
        every = [(n, e) for n, h in enumerate(hubs, 1) for e in h["quests"]]
        self.taken = {e["id"]: n for n, e in every if taken_along(e)}
        self.done = {e["id"]: n for n, e in reversed(every) if not taken_along(e)}
        self.handed_in = {e["id"]: n for n, e in every if e.get("carried")}


def to_take(parts, e, h, stop):
    """One line for a quest that is only picked up here."""
    bits = ["%d" % e["level"]] + (["from %s" % e["from"] + spot(e, h)] if e["from"] else [])
    parts += [("\t", ""), ("Pick up ", ""), (e.get("label") or e["name"], "", ("quest", e["id"])),
              ("  (%s)" % ", ".join(bits + (["do it at stop %d" % stop] if stop else [])) + "\n", "dim")]


def quests(parts, h, progress, visits=None, chosen=((), None)):
    """`visits`: see Visits. `chosen`: the steps of the chain they follow, and what follows another one."""
    visits = visits or Visits()
    for e in h["quests"]:
        if taken_along(e):
            to_take(parts, e, h, visits.done.get(e["id"]))
            continue
        parts.append(("\t", ""))
        parts.append((e.get("label") or e["name"], "", ("quest", e["id"])))
        bits = ["%d" % e["level"]]
        if e.get("action") and not e.get("ready"):
            bits.append(e["action"].lower())
        if e.get("ready"):
            bits.append(hand_in(e, progress) + (" to %s" % e["to"] if e["to"] else "") + spot(e, h))
        elif e["status"] == "log":
            taken = visits.taken.get(e["id"])
            bits += ["picked up at stop %d" % taken if taken else "in the log, " + progress.quest(e["id"]).summary()] + ["work" + place for place in [spot(e, h)] if place]
        elif e["from"]:
            bits.append("from %s" % e["from"] + spot(e, h))
        bits += handed_in(e, visits.handed_in)
        parts.append(("  (%s)" % ", ".join(bits), "dim"))
        parts.append(("  %s XP" % format(e["xp"], ","), ""))
        if fights(e):
            parts.append((", " + fights(e), "dim"))
        if e["upgrade"]:
            parts.append(("  +%.1f upgrade" % e["upgrade"], "gain"))
        if e["hard"]:
            parts.append(("  harder" + (" (level %d mobs)" % e["mobs"] if e.get("mobs") else ""), "bad"))
        if e.get("elites"):
            parts.append(("  elite", "dim"))
        parts.append(("\n", ""))
    chainlines.lines(parts, h, *chosen)
    chainlines.leads_on(parts, h)


def contents(hub):
    """'3 quests and 1 to pick up · 2,400 XP'"""
    along = sum(taken_along(e) for e in hub["quests"])
    if along == len(hub["quests"]):
        return "%s to pick up" % plural(along, "quest")
    return "%s%s · %s" % (plural(len(hub["quests"]) - along, "quest"), " and %d to pick up" % along if along else "", worth(hub))


def credit(hub):
    others = len(hub["quests"]) - 1
    return "Quest stop" + (f" · {others} more quest{'' if others == 1 else 's'} around it" if others else "")


def stops(parts, route, journey, progress, show_map, own=None, chosen=((), None)):
    """`own` gives more links for a stop. `chosen`: see quests."""
    hubs = route["stops"]
    visits = Visits(hubs)
    level = hubs[0].get("level")
    parts.append(("\nYour route: %s in order\n" % plural(len(hubs), "stop"), "head"))
    for n, h in enumerate(hubs, 1):
        risen = "" if h.get("level") == level else " · about level %d by then" % h["level"]
        level = h.get("level")
        parts.append(("\n%s · %s to %s%s\n" % ("Then" if n > 1 else "Start", travel(h), towns.named(h["zone"], h["x"], h["y"]), risen), "dim"))
        parts.append((f"{n}. {title(h)}", "sub"))
        directions = []
        if h.get("journey") and journey:
            try:
                directions = journey.directions(h)
            except Exception:
                errlog.note()
        if directions:
            stop = (h["x"], h["y"], h["journey"], h.get("at") or "Quest stop", credit(h))
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        elif any(e.get("action") for e in h["quests"]):
            stop = (h["x"], h["y"], None, "Preparation", "Quest stop")
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        parts.extend(own(h) if own else ())
        parts.append(("\n%s · about %s min incl. travel\n" % (contents(h), round(h["minutes"] + (h["travel"] or 0)) or "1"), "dim"))
        if directions:
            parts.append((" ".join(directions) + "\n", "directions"))
        quests(parts, h, progress, visits, chosen)
        if hubs[n:] and any(chain.answer != NOW for chain in h.get("chains", ())):
            after = hubs[n]
            parts.append(("\tNow go on to stop %d: %s in about %d min.\n" % (
                n + 1, worth(after), round(after["minutes"] + after["travel"])), "dim"))


def coming_up(parts, blocked, label):
    """Quests that open up later. `label(quest ID, name)` tells quests of one name apart."""
    if not blocked:
        return
    parts.append(("\nComing up  ·  quest requirements\n", "sub"))
    for qid, name, reasons in blocked:
        parts.append((label(qid, name), "", ("quest", qid)))
        parts.append(("\nUnlocks after ", "dim"))
        for index, (reason, pre) in enumerate(reasons):
            if index:
                parts.append((", ", "dim"))
            parts.append((label(pre, reason), "", ("quest", pre)) if pre else (reason, ""))
        parts.append(("\n", ""))


def inside(parts, dungeon, known, link):
    """Log quests done inside an instance: left out of the route."""
    if not dungeon:
        return
    parts.append(("\nIn your log, done inside a dungeon or instance\n", "sub"))
    parts.append(("These are left out of the route above until they're done%s.\n"
                  % ("" if known else " (the companion addon notes when a quest's objectives are done)"), "dim"))
    for qid, name, place in dungeon:
        parts.append(("\t", ""))
        parts.append((name, "", ("quest", qid)))
        if place:
            parts.append((": ", "dim"))
            parts.append(link(place, place, "dim", quest=qid))
        parts.append(("\n", ""))


def alternatives(parts, text, others, expanded, choose, progress):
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
        parts.append((f"\n{worth(h)} · {total} min incl. travel: {travel(h)}\n", "dim"))
        body = []
        quests(body, h, progress)
        for part in body:
            parts.append((*part[:2], part[2] if len(part) > 2 else None, tag))
        parts.append(("Start the route here\n", "link", ("call", partial(choose, key))))


def invitation(app, who):
    """Keep What next's ranked stops available alongside the authored path."""
    from forever_app.quests import fastguide
    parts = [(f"What next for {who}\n", "head")]
    if app.by_name[who]["level"] >= 60:
        return parts
    choice, _, _ = fastguide.selection(app, who)
    if choice.steps:
        parts.extend([("Levelling route", "link", ("call", partial(app.routes.open_levelling, who))),
                      (f"  ·  {choice.role.title()}  ·  {len(choice.steps)} steps\n", "dim")])
    else:
        parts.append((choice.note + " Showing What next suggestions.\n", "dim"))
    return parts


def role_picker(app, text, selected, changed):
    from tkinter import ttk
    values = ("Use Equipment", "Damage", "Tank")
    box = ttk.Frame(text)
    ttk.Label(box, text="Role").pack(side="left", padx=(0, 8))
    picker = ttk.Combobox(box, width=16, state="readonly", values=values)
    picker.current({"": 0, "damage": 1, "tank": 2}[selected])
    picker.pack(side="left")
    picker.bind("<<ComboboxSelected>>", lambda _: changed(("", "damage", "tank")[picker.current()]))
    text.configure(state="normal")
    text.window_create("2.0", window=box, pady=dense(4))
    text.configure(state="disabled")
    app.panel.keep_widget(box)


class Levelling:
    """The short and full paths share one drawer, with ordinary Back navigation."""

    def __init__(self, app, who, full):
        self.app, self.who, self.full = app, who, full
        self.key = ("fast", who, full)

    def open(self):
        from forever_app.quests import fastguide
        app, who = self.app, self.who
        row = app.by_name.get(who)
        if not row:
            return
        choice, selected, equipment = fastguide.selection(app, who)
        if fastguide.why_not(app, who):
            app.routes.open_next(who)
            return
        plan = app.reference.plan
        zx = app.reference.zones
        self.text = app.panel.detail_window(self.key, f"Levelling route · {who}", self.open, who=who,
                                             follow=lambda other: app.routes.open_levelling(other, self.full))
        if self.text is None:
            return
        if plan is None or zx is None:
            app.panel.rich_text(self.text, [("Levelling route\n", "head"),
                                      (NO_QUESTS, "dim")])
            return
        self.guide = fastguide.Guide(app, who, choice)
        self.render(row, selected, equipment)

    def render(self, row, selected, equipment):
        guide = self.guide
        choice, p = guide.choice, guide.progress
        self.current, visits = guide.resolve(self.full)
        self.parts = [(f"Levelling route · {self.who}\n\n", "head"),
                      (f"{row['race']} {row['class']} · Level {p.level} · {choice.role.title()}\n", "sub")]
        if not selected:
            self.parts.append((f"Equipment role: {equipment}\n", "dim"))
        if choice.note:
            self.parts.append((choice.note + "\n", "dim"))
        self.parts.append((f"VoidQuest · {choice.source} · {len(choice.steps)} steps\n", "dim"))
        if self.who not in self.app.reference.plan.completed:
            self.parts.append(("History unknown. Unconfirmed quests may appear again.\n", "bad"))
        self.navigation()
        if not self.current:
            self.parts.append(("\nNo open step at this level. Check the full route for requirements.\n", "dim"))
        for visit in visits:
            self.show_visit(visit)
        self.app.panel.rich_text(self.text, self.parts)
        role_picker(self.app, self.text, selected, self.change_role)
        self.text.yview_moveto(0)

    def navigation(self):
        label = "Current + next five" if self.full else "Full route"
        self.parts.extend([("\n" + label, "link", ("call", partial(self.app.routes.open_levelling, self.who, not self.full))),
                           ("   What next?", "link", ("call", partial(self.app.routes.open_next, self.who)))])
        if self.full and self.current:
            self.parts.append(("   Jump to current", "link", ("call", self.jump)))
        self.parts.append(("\n", ""))

    def jump(self):
        offset = self.text.search(f"Now · {self.current}.", "1.0", stopindex="end")
        if offset:
            self.text.yview(offset)

    def change_role(self, role):
        from forever_app.quests import fastguide
        app = self.app
        if not app.panel.nav["stack"] or app.panel.nav["stack"][-1][0] != self.key:
            return
        fastguide.save_role(app, self.who, role)
        app.panel.nav["stack"].pop()
        self.open()
        app.zones_tab.renew(self.who)

    def show_visit(self, visit):
        step = visit.step
        now = visit.index == self.current
        title = f"{visit.index}. Level {step.level}"
        if now:
            self.parts.append((f"\nNow · {title}\n", "gain"))
        else:
            style = "sub" if visit.state == "Open" else "dim"
            self.parts.append((f"\n{title} · {visit.state}\n", style))
        if visit.reason and not visit.actions:
            self.parts.append((visit.reason + "\n", "dim"))
        if step.kind == "g":
            self.camp(step, now)
        if step.kind == "d":
            self.parts.extend([("Dungeon · ", "dim"), (step.name + "\n", "link",
                               ("call", partial(self.app.links.open_dungeon, step.name, who=self.who, page="quests")))])
        for qid, label, allowed in visit.actions:
            record = self.guide.view.records.get(qid) or {}
            name = record.get("name") or f"Quest {qid}"
            action = label
            if allowed and visit.state != "Open":
                action = "planned"
            elif allowed and qid in step.pickups:
                action = "also pick up"
            self.parts.extend([(name, "link", ("call", partial(self.app.panel.open_quest, qid, who=self.who))),
                               (f"  ·  {action}\n", "dim")])
        if now or step.point or (not self.full and visit.state == "Open"):
            self.location(visit, now)

    def camp(self, step, now):
        level, pct = step.target
        self.parts.append((f"Grind {step.name} (level {step.mob_level}) until {pct}% into level {level}.\n", ""))
        p = self.guide.progress
        if now and p.xp is not None and p.maximum:
            self.parts.append((f"XP now: {p.xp:,} / {p.maximum:,} ({100*p.xp/p.maximum:.1f}%)\n", "dim"))

    def location(self, visit, now):
        stop = self.guide.stop(visit)
        if not stop:
            if now:
                self.parts.append(("Location unknown. Open a quest for details or add a spot.\n", "dim"))
            return
        h = stop.hub
        trip = None
        if now:
            origin = whereabouts.middle(self.app.routes.where_is(self.who))
            planner = self.app.routes.quest_journey(self.guide.view, self.guide.row, self.who) if origin else None
            trip = self.guide.estimate(stop, origin, planner)
        action = partial(self.app.zones_tab.open_outdoor, zone=stop.zone, who=self.who, stop=stop.pin())
        self.parts.extend([(f"{stop.zone} · {h['x']:.1f}, {h['y']:.1f}   ", ""),
                           ("Map", "link", ("call", action)), ("\n", "")])
        if now:
            label = "Travel · " + travel(h) if trip else "Travel time unknown"
            self.parts.append((label + "\n", "directions"))
            forecast = self.guide.forecast(stop, trip)
            if forecast:
                level, following, place = forecast
                self.parts.append((f"After hand-in · level {level}, step {following.index} · "
                                   f"{place.zone} · {travel(place.hub)}\n", "gain"))
