"""One What next calculation. No shared mutable character or journey state."""
from collections.abc import Callable
from dataclasses import dataclass

from . import danger, eligibility, handins
from .groups import hubs, settle

from .experience import MAX_LEVEL, XP_TO_LEVEL
from .ranking import OVERHEAD, choose_start, priority, score_stop, select_quests, worthwhile


HOME = 2        # how much more a stop is worth to a new character in the zone they are in
SETTLED = 10    # below this level a character has no mount or flight points worth leaving home for


@dataclass(frozen=True)
class Journey:
    """Compare freely. Only the selected hub may spend a cooldown or reagent."""
    estimate: Callable
    planner: object

    @classmethod
    def bind(cls, estimate, planner):
        from functools import partial
        return cls(partial(estimate, journey=planner), planner)

    def refine(self, pos, hub):
        """The real way to a stop that will be shown."""
        if pos and hasattr(self.planner, "refine"):
            self.planner.refine(pos, hub)

    def accept(self, hub, pos=None):
        if "quests" in hub:
            settle(hub)
        self.refine(pos, hub)
        if hasattr(self.planner, "accept"):
            self.planner.accept(hub)
        return hub["zone_id"], hub["x"], hub["y"]


class Finished(frozenset):
    """Quests to hand in now. `short` are in the log and known to need more first."""

    short: frozenset

    def __new__(cls, ready=(), short=()):
        made = super().__new__(cls, ready)
        made.short = frozenset(short)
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
    follow: frozenset = frozenset()     # the open steps of a chain they want to do first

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


def quest_minutes(pace, qid, zone):
    """-> (minutes, how): how long a quest is likely to take. how is
    "timed" (median of your own times for it), "zone" (your average for
    quests in that zone) or "overall" (your average for any quest); None
    when nothing has been timed at all."""
    times = pace["quests"].get(qid) if pace else None
    if times:
        times = sorted(times)
        mid = len(times) // 2
        median = times[mid] if len(times) % 2 else (times[mid - 1] + times[mid]) / 2
        return max(0.5, median / 60.0), "timed"
    z = pace["zones"].get(zone) if pace else None
    if z and z["quests"] >= 5:
        return max(0.5, z["secs"] / z["quests"] / 60.0), "zone"
    if pace and pace["count"] >= 5:
        return max(0.5, pace["secs"] / pace["count"] / 60.0), "overall"
    return None, None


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
        self.finished = self.log.intersection(quests.finished or ())
        self.short = self.log.intersection(getattr(quests.finished, "short", ()))
        self.waiting = []
        self.tough = []         # (questID, name, its level, its mobs' level or None)
        self.group = []         # entries that need an elite, too strong for this character alone
        self.journey = journey
        self.follow = quests.follow
        self.entries = {}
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

    def entry(self, qid, q):
        logged = qid in self.log
        ready = qid in self.finished
        places = self.source.quest_places(qid)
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
        if ready:
            minutes, how = 1.0, "hand in"
        else:
            minutes, how = quest_minutes(self.options.pace, qid, self.source.zone_name(zone))
        made = {
            "id": qid, "name": q["name"], "level": q["level"], "xp": self.source.xp_at(qid, level),
            "work": (minutes or 5.0) * (1.5 if hard else 1.0), "how": how, "carried": qid in self.carried,
            "places": None if ready else {kind: self.outside(places[kind]) for kind in ("do", "end")},
            "status": "log" if logged else "take", "ready": ready, "wanted": qid in self.options.time.follow,
            "upgrade": self.options.rewards.get(qid) or 0, "hard": hard, "mobs": mobs, "elites": elites,
            "zone_id": zone, "where": (spot[1], spot[2]) if spot else None,
            "from": (places["start"] or (0, 0, 0, ""))[3],
            "to": (places["end"] or (0, 0, 0, ""))[3]}
        made["minutes"] = made["work"]
        if danger.alone(level, elites, q["level"]):
            return made
        self.group.append(dict(made, zone=self.source.zone_name(zone)))
        return None

    def outside(self, spot):
        """The place, unless it can't be reached by a stop."""
        return spot if spot and spot[0] > 0 and spot[0] not in self.source.instances else None

    def available(self):
        # A prerequisite or exclusion can change every turn. Location, XP and
        # duration stay fixed within this visit. Keep returned alternatives independent.
        for qid in sorted((self.log | self.counted) - self.used):
            q = self.records[qid]
            # The initial character view already applied active-log exclusions.
            # Simulated stops change only the handed-in set. Keep existing log entries.
            if qid not in self.log and eligibility.status(qid, q, self.level, self.done, self.carried) != "open":
                continue
            if qid not in self.entries:
                self.entries[qid] = self.entry(qid, q)
            if self.entries[qid] is not None:
                yield self.entries[qid].copy()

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
        quests = select_quests(hub["quests"], source.STOP_MINUTES, source.conflict, max(0, left - travel - OVERHEAD))
        hub["quests"] = quests
        unlocks = self.unlocks({q["id"] for q in quests if not q["later"]})
        extra = sum(source.xp_at(qid, self.level) for qid in unlocks
                    if source.top_zone(self.records[qid]["zone"]) == hub["zone_id"])
        if not score_stop(hub, travel, extra, source.zone_name):
            return False
        if hub["zone_id"] == self.options.home and self.level < SETTLED:
            hub["score"] *= HOME
        hub["unlocks"] = [(qid, self.records[qid]["name"]) for qid in unlocks]
        return True

    def accept(self, hub, pos):
        hub["quests"].sort(key=lambda q: (q["status"] != "log", -q["xp"]))
        pos = self.journey.accept(hub, pos)
        later = {q["id"] for q in hub["quests"] if q["later"]}
        ids = {q["id"] for q in hub["quests"]} - later
        self.used.update(ids)
        self.done.update(ids)
        self.log.difference_update(ids)
        self.carried.difference_update(ids)
        for carrying in (self.log, self.finished, self.carried):
            carrying.update(later)
        for qid in later:
            self.entries.pop(qid, None)         # from now on it is a hand-in
        hub["level"] = self.level
        self.gain(hub["xp"])
        return pos

    def gain(self, xp):
        """What is planned next is planned for the level they will have by then."""
        before, self.into = self.level, self.into + xp
        while self.level < MAX_LEVEL and self.into >= XP_TO_LEVEL[self.level - 1]:
            self.into -= XP_TO_LEVEL[self.level - 1]
            self.level += 1
        if self.level > before and self.counted_at:
            self.counted = self.counted_at(self.level, self.done)
            self.entries.clear()
            self.separate_instances()

    def ranked(self, pos, elapsed, turns):
        """Every stop they could make now, the best first. Those that take too long follow, the shortest first.
        `turns`: how many stops the route has room for."""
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

    def plan(self, pos, blocked):
        dungeon = self.separate_instances()
        route, others, chosen = [], [], False
        elapsed = 0.0
        time = self.options.time
        aside = {}
        working, most = 0, time.stops * 3 // 2      # stops that only take what is handed in come on top
        for turn in range(most):
            ranked = self.ranked(pos, elapsed, most - turn)
            # Not those that open up on the way, and each only once.
            aside = aside or {kind: list(getattr(self, kind)) for kind in ("group", "waiting", "tough")}
            if turn == 0 and ranked:
                best, others, chosen = choose_start(ranked, self.options.first)
            else:
                best = next((h for h in ranked if time.fits(h, elapsed)), None)
            if best is None:
                break
            pos = self.accept(best, pos)
            route.append(best)
            best["start"] = elapsed
            elapsed += best["minutes"] + best["travel"]
            working += not all(q["ready"] for q in best["quests"])
            if (elapsed >= time.budget or working >= time.stops) and not self.carried:
                break
        return {"stops": route, "others": others, "chosen": chosen,
                "dungeon": dungeon, "blocked": blocked, "waiting": sorted(aside.get("waiting", ()), key=lambda w: w[1]),
                "tough": sorted(aside.get("tough", ()), key=lambda t: (t[3] or t[2], t[1])),
                "group": sorted(aside.get("group", ()), key=lambda e: (e["status"] != "log", -e["xp"], e["name"]))}
