"""One What next calculation. No shared mutable character or journey state."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from forever_altstatus.turns import rest
from . import danger, effort, eligibility, evenings, handins, kills, rounds
from .groups import hubs, settle

from .experience import after
from .ranking import LOG, OVERHEAD, choose_start, gives, priority, score_stop, select_quests, worthwhile


HOME = 2        # how much more a stop is worth to a new character in the zone they are in
SETTLED = 10    # below this level a character has no mount or flight points worth leaving home for


@dataclass(frozen=True)
class Journey:
    """Compare freely. Only the selected hub may spend a cooldown or reagent."""
    estimate: Any
    planner: Any

    @classmethod
    def bind(cls, estimate, planner):
        return cls(partial(estimate, journey=planner), planner)

    def refine(self, pos, hub):
        """The real way to a stop that will be shown."""
        if pos and hasattr(self.planner, "refine"):
            self.planner.refine(pos, hub)

    def by_road(self, pos, hub):
        """Minutes to a place that may be in the same zone."""
        minutes = self.planner.by_road(pos, hub) if pos and hasattr(self.planner, "by_road") else None
        return hub["travel"] if minutes is None else minutes

    def again(self, pos, hub):
        """The real way to a stop of the finished route, with what they can cast by then."""
        if hasattr(self.planner, "again"):
            self.planner.again(pos, hub)

    def careful(self):
        """For the comparison of many routes."""
        return Journey.bind(self.estimate.func, self.planner.careful()) if hasattr(self.planner, "careful") else self

    def fork(self):
        """For another way to go on. What one route casts or uses up is still there for the other."""
        return Journey.bind(self.estimate.func, self.planner.fork()) if hasattr(self.planner, "fork") else self

    def accept(self, hub, pos=None):
        if "quests" in hub:
            settle(hub)
        self.refine(pos, hub)
        if hasattr(self.planner, "accept"):
            self.planner.accept(hub)
        return hub["zone_id"], hub["x"], hub["y"]


class Finished(frozenset):
    """Quests to hand in now. `short` are in the log and known to need more first. `left` says how much of a quest's work is still to
    do, from 0 to 1, where that was counted."""

    short: frozenset
    left: dict

    def __new__(cls, ready=(), short=(), left=None):
        made = super().__new__(cls, ready)
        made.short, made.left = frozenset(short), left or {}
        return made


@dataclass(frozen=True)
class RouteQuests:
    records: dict
    follow: dict
    counted: set
    done: set
    active: set
    finished: set | None
    counted_at: Callable | None = None      # (level, done) -> `counted` for a character who has gained levels


def preparation(zone_name, tasks, where, journey, radius):
    """Visit every outstanding task, including zero-XP attunements at the cap."""
    pending = hubs(tasks, radius)
    route = []
    while pending:
        for hub in pending:
            hub["zone"] = zone_name(hub["zone_id"])
            hub["travel"] = journey.estimate(where, hub)
        best = min(pending, key=lambda h: (h["travel"] is None, h["travel"] or 0, h["zone_id"], h["x"], h["y"]))
        pending.remove(best)
        best.update(xp=sum(q["xp"] for q in best["quests"]),
                    minutes=sum(q["minutes"] for q in best["quests"]), unlocks=[])
        route.append(best)
        where = journey.accept(best, where)
    return {"stops": route, "others": []}


@dataclass(frozen=True)
class Time:
    """How long there is to play, in minutes, and the quests they would rather not do now."""
    budget: float = 240
    stops: int = 5
    skipped: frozenset = frozenset()
    into: int = 0               # XP they already have towards the next level
    rested: int = 0             # XP that comes twice as fast from kills
    follow: frozenset = frozenset()     # the open steps of a chain they want to do first
    planned: tuple = ()         # the quest IDs of each stop that was to follow the one they just did

    def fits(self, hub, elapsed):
        """A stop may run a tenth over: every one of these times is a guess."""
        return elapsed + hub["minutes"] + hub["travel"] + hub.get("onward", 0) <= self.budget * 1.1


@dataclass(frozen=True)
class RouteOptions:
    level: int
    pace: object
    rewards: dict
    time: Time
    first: object
    reach: int = 3          # levels above the character a fight may be
    friends: str = "A"
    home: int | None = None     # the zone a new character is better off staying in


def destination(places, ready, logged):
    if ready:
        return places["end"] or places["do"]
    if logged:
        return places["do"] or places["end"]
    return places["start"] or places["do"]


class QuestRoute:
    """Simulated completions, available quests and travel belong to one run."""

    def __init__(self, source, options, quests, journey):
        self.source = source
        self.options = options
        self.level, self.into = options.level, options.time.into     # these rise with the XP of the stops
        self.records = quests.records
        self.counted, self.counted_at = quests.counted, quests.counted_at
        self.done = set(quests.done)
        self.log = (set(quests.active) - self.done).intersection(self.records)
        self.unknown = len(set(quests.active) - self.done - self.log)       # they take up room in the log all the same
        self.finished = self.log.intersection(quests.finished or ())
        self.short = self.log.intersection(getattr(quests.finished, "short", ()))
        self.left = getattr(quests.finished, "left", {})
        self.rested = options.time.rested
        self.waiting = []
        self.tough = []         # (questID, name, its level, its mobs' level or None)
        self.group = []         # entries that need an elite, too strong for this character alone
        self.journey = journey
        self.follow = quests.follow
        self.entries = {}       # what is known of each quest at a level. All forks share it
        self.spots = {}         # the places of each quest. Shared as well
        self.fixed = {}         # (quest, level): whether it is open, or None where that depends on other quests. Shared as well
        self.affects = {}       # quest: those of them that it can open or close. Shared as well
        self.answers = {}       # quest: whether it is open, for those of them that were asked about since that changed
        self.walks = {}         # the minutes of the walk inside each stop that was looked at. All forks share them too
        self.grown = False      # whether they gained a level and the quests that come with it weren't looked up yet
        self.used = set(options.time.skipped)
        self.carried = set()    # done at an earlier stop, to be handed in at a later one

    def separate_instances(self):
        """A finished dungeon quest can still have an outdoor hand-in."""
        dungeon = []
        for qid in (self.log | self.counted) - self.finished:
            q = self.records[qid]
            instance = self.source.instance_of(q["zone"])
            if instance:
                self.used.add(qid)
                if qid in self.log:
                    dungeon.append((qid, q["name"], self.source.instance_names.get(instance, "")))
        return sorted(dungeon, key=lambda row: (row[2], row[1]))

    def places_of(self, qid):
        if qid not in self.spots:
            self.spots[qid] = self.source.quest_places(qid)
        return self.spots[qid]

    def entry(self, qid, q):
        logged = qid in self.log
        ready = qid in self.finished
        places = self.places_of(qid)
        if qid in self.short and not places["do"] and places["end"]:
            # Nowhere known to work on it, and handing it in would be a wasted trip.
            self.waiting.append((qid, q["name"]))
            return None
        spot = destination(places, ready, logged)
        zone = spot[0] if spot else self.source.top_zone(q["zone"])
        if not zone or zone <= 0 or zone in self.source.instances:
            return None
        level = self.level
        db = getattr(self.source, "db", None)
        mobs = danger.foes(db, qid, self.options.friends) if db and not ready else None
        if not ready and danger.demand(q, mobs, places["do"]) > level + self.options.reach:
            if logged:
                self.tough.append((qid, q["name"], q["level"], mobs))
            return None
        elites = db.elites(qid, self.options.friends) if db and not ready else []
        hard = (mobs or q["level"]) > level + 2 and not ready
        made = {
            "id": qid, "name": q["name"], "level": q["level"], "xp": self.source.xp_at(qid, level),
            **self.effort(qid, zone, hard, places), "carried": qid in self.carried,
            "places": None if ready else {kind: self.outside(places[kind]) for kind in ("do", "end")},
            "status": "log" if logged else "take", "ready": ready, "wanted": qid in self.options.time.follow,
            "upgrade": self.options.rewards.get(qid) or 0, "hard": hard, "mobs": mobs, "elites": elites,
            "zone_id": zone, "where": (spot[1], spot[2]) if spot else None,
            "from": (places["start"] or (0, 0, 0, ""))[3],
            "to": (places["end"] or (0, 0, 0, ""))[3]}
        made.update(minutes=made["work"] + made["way"], kills=made["alone"])
        if danger.alone(level, elites, q["level"]):
            return made
        self.group.append(dict(made, zone=self.source.zone_name(zone)))
        return None

    def effort(self, qid, zone, hard, places):
        """What it asks for ("asks"), the XP of its kills ("alone"), how long it takes ("work"), how that is known ("how"),
        and its part of the walk at a stop ("way"), which is known better once it is clear what else is done there."""
        if qid in self.finished:
            return {"work": kills.HAND_IN, "way": 0, "how": "hand in", "asks": effort.NOTHING, "alone": 0}
        logged = qid in self.log
        way = handins.walk(places, self.journey.estimate, logged)
        whole, minutes, how = effort.of(self.source, qid, self.source.zone_name(zone), self.options.friends, self.options.pace,
                                        lambda _places: way)
        minutes = minutes or 5.0
        way = min(way, minutes)
        left = self.left.get(qid, 1) if logged else 1
        asks = (whole or effort.NOTHING).part(left)
        rest = asks.minutes / whole.minutes if whole else left
        return {"work": max(kills.HAND_IN, (minutes - way) * rest) * (1.5 if hard else 1.0), "way": way, "how": how,
                "asks": asks, "alone": asks.xp(self.level)}

    def outside(self, spot):
        """The place, unless it can't be reached by a stop."""
        return spot if spot and spot[0] > 0 and spot[0] not in self.source.instances else None

    def available(self):
        # A prerequisite or exclusion can change every turn. Location, XP and
        # duration stay fixed within this visit. Keep returned alternatives independent.
        rest()
        for qid in sorted((self.log | self.counted) - self.used):
            q = self.records[qid]
            # The initial character view already applied active-log exclusions.
            # Simulated stops change only the handed-in set. Keep existing log entries.
            if qid not in self.log and not self.is_open(qid, q):
                continue
            key = qid, self.level, qid in self.log, qid in self.finished, qid in self.carried
            if key not in self.entries:
                rest()
                self.entries[key] = self.entry(qid, q)
            if self.entries[key] is not None:
                yield self.entries[key].copy()

    def is_open(self, qid, q):
        """Asked of every quest at every turn. What its level settles is looked up only once, and the rest
        again when a quest that it depends on was done or taken along."""
        key = qid, self.level
        if key not in self.fixed:
            self.fixed[key] = eligibility.whatever_is_done(q, self.level)
            for other in (qid, *eligibility.depends_on(q)):
                self.affects.setdefault(other, set()).add(qid)
        if self.fixed[key] is None:
            if qid not in self.answers:
                self.answers[qid] = eligibility.status(qid, q, self.level, self.done, self.carried) == "open"
            return self.answers[qid]
        return self.fixed[key] and qid not in self.done and qid not in self.carried

    def unlocks(self, ids):
        after = self.done | ids
        following = {other for qid in ids for other in self.follow.get(qid, ())}
        possible = (following & self.counted) - self.used - after
        return sorted(qid for qid in possible
                      if self.records[qid]["req"] <= self.level + 1
                      and eligibility.ready(self.records[qid], after))

    def evaluate(self, hub, pos, left):
        source = self.source
        travel = self.journey.estimate(pos, hub)
        if travel is None:              # across the sea, with no known way there
            return False
        handins.reckon(hub, self.journey.estimate)
        room = max(0, left - travel - OVERHEAD)
        hub["quests"] = select_quests(hub["quests"], source.STOP_MINUTES, source.conflict, room,
                                      LOG - len(self.log) - self.unknown)
        return self.weigh(hub, travel)

    def weigh(self, hub, travel):
        """The time and XP of a stop with just these quests, and its score. False when there is nothing in it."""
        source = self.source
        effort.share(hub["quests"], self.level)
        rounds.share(hub, self.journey.estimate, self.walks)
        quests = hub["quests"]
        unlocks = self.unlocks({q["id"] for q in quests if not q["later"]})
        extra = sum(source.xp_at(qid, self.level) for qid in unlocks
                    if source.top_zone(self.records[qid]["zone"]) == hub["zone_id"])
        if not score_stop(hub, travel, extra, source.zone_name):
            return False
        if hub["zone_id"] == self.options.home and self.level < SETTLED:
            hub["score"] *= HOME
            hub["credit"] *= HOME
        hub["unlocks"] = [(qid, self.records[qid]["name"]) for qid in unlocks]
        return True

    def accept(self, hub, pos):
        hub["quests"].sort(key=lambda q: (q["status"] != "log", -gives(q)))
        pos = self.journey.accept(hub, pos)
        along = {q["id"] for q in hub["quests"] if handins.taken_along(q)}
        later = {q["id"] for q in hub["quests"] if q["later"]} - along
        ids = {q["id"] for q in hub["quests"]} - later - along
        self.log.update(along)
        self.used.update(ids)
        self.done.update(ids)
        self.log.difference_update(ids)
        self.carried.difference_update(ids)
        for carrying in (self.log, self.finished, self.carried):
            carrying.update(later)
        for quest in ids | later | along:
            for other in self.affects.get(quest, ()):
                self.answers.pop(other, None)
        hub["level"], hub["rested"] = self.level, min(hub["kills"], self.rested // 2)
        self.rested -= 2 * hub["rested"]        # what is left of it counts down by all the XP of a kill
        self.gain(hub["xp"] + hub["kills"] + hub["rested"])
        return pos

    def gain(self, xp):
        """What is planned next is planned for the level they will have by then."""
        before = self.level
        self.level, self.into = after(self.level, self.into, xp)
        self.grown = self.grown or self.level > before

    def look_again(self):
        """The quests that are open to them at the level they have by now. Most routes in the making never come this far."""
        if self.grown and self.counted_at:
            self.counted = self.counted_at(self.level, self.done)
            self.separate_instances()
        self.grown = False

    def ranked(self, pos, elapsed, turns):
        """Every stop they could make now, the best first. Those that take too long follow, the shortest first.
        `turns`: how many stops the route has room for."""
        self.look_again()
        time = self.options.time
        found = [h for h in hubs(self.available(), self.source.HUB_RADIUS)
                 if self.evaluate(h, pos, time.budget - elapsed)]
        pace = max((h["rate"] / 60 for h in found if time.fits(h, elapsed)), default=0)
        for hub in found:
            kept = worthwhile(hub["quests"], pace)
            if len(kept) < len(hub["quests"]):
                hub["quests"] = kept
                self.evaluate(hub, pos, time.budget - elapsed)
        owed, waits = handins.owing(found, turns)

        def order(hub):
            followed = any(q["wanted"] for q in hub["quests"])
            if time.fits(hub, elapsed + (0 if followed or handins.carried(hub) else owed)):
                if followed:
                    return 0, -1, hub["travel"]
                return (0, 1, 0) if waits(hub) else (0, *priority(hub, self.source.NEAR_HAND_IN))
            return 1, hub["minutes"] + hub["travel"], 0
        return sorted(found, key=order)

    fork = evenings.fork

    def plan(self, pos, blocked):
        dungeon = self.separate_instances()
        most = self.options.time.stops * 3 // 2         # stops that only take what is handed in come on top
        ranked = self.ranked(pos, 0.0, most) if most else []
        first, others, chosen = choose_start(ranked, self.options.first) if ranked else (None, [], False)
        # Not those that open up on the way, and each only once.
        aside = {kind: list(getattr(self, kind)) for kind in ("group", "waiting", "tough")}
        route = evenings.best(self, pos, [first] if chosen else ranked, most, chosen)
        if route:
            others = [hub for hub in ranked if hub["key"] != route[0]["key"]][:len(others)]
        return {"stops": route, "others": others, "chosen": chosen,
                "dungeon": dungeon, "blocked": blocked, "waiting": sorted(aside["waiting"], key=lambda w: w[1]),
                "tough": sorted(aside["tough"], key=lambda t: (t[3] or t[2], t[1])),
                "group": sorted(aside["group"], key=lambda e: (e["status"] != "log", -e["xp"], e["name"]))}
