"""Whether to carry on with a quest chain that a stop opens up, or to move on. The answers follow the route: they explain it."""
from collections.abc import Callable
from dataclasses import dataclass, replace
import math
from typing import Any

from . import danger, logroom
from forever_altstatus.maps import towns

NOW, LATER, NOT_YET, NO_ROOM = "now", "later", "not yet", "no room"
HERE = 15               # map percent: a giver this close belongs to the stop
CLOSE_BY = 6            # minutes between a chain's next place and a stop that goes well with it
FULL = 2                # chains explained at one stop


@dataclass(frozen=True)
class Reader:
    """What is known of the quests, for one character."""
    source: object
    line: Callable              # quest ID -> [(quest ID, step, kind)], see ZoneXP.chain_line
    done: frozenset
    rewards: dict
    reach: int                  # levels above the character that a fight may be
    friends: str
    journey: Any                # routes.Journey: the ways between two places
    held: int = 0               # quests in the log now


@dataclass(frozen=True)
class Hurdle:
    """Why a step can't be done yet: from which `level`, or else that it takes a `group`."""
    quest: int
    name: str
    level: int = 0
    group: bool = False


@dataclass(frozen=True)
class Chain:
    quest: int
    name: str
    step: int
    steps: int
    answer: str
    left: int                   # steps, this one included
    xp: int
    upgrade: float
    stop: int | None = None     # of the route, where it goes on
    giver: str = ""             # who starts it, when that is somewhere else
    zone: str = ""              # where it leads, when that is away from here
    minutes: float | None = None        # to get there, None when nobody knows
    back: bool = False          # whether the step after it returns here
    hurdle: Hurdle | None = None
    near: str = ""              # another stop close to where it leads


def steps_left(line, quest, done):
    """The steps from `quest` on. Quests that only send you to a step don't count."""
    first = next((step for qid, step, _kind in line if qid == quest), 0)
    return [qid for qid, step, kind in line if step >= first and kind != "lead" and qid not in done]


def open_steps(line, done, log):
    """The steps to put first when somebody follows the chain. Of several that open the next one, only one they have."""
    return frozenset(qid for qid, _step, kind in line if qid not in done and (not kind or qid in log))


def _hurdle(read, quest, level):
    record, db = read.source.records[quest], getattr(read.source, "db", None)
    mobs = danger.foes(db, quest, read.friends) if db else None
    needs = max(record["req"], danger.demand(record, mobs, read.source.quest_places(quest)["do"]) - read.reach)
    if needs > level:
        return Hurdle(quest, record["name"], needs)
    elites = db.elites(quest, read.friends) if db else []
    return None if danger.alone(level, elites, record["level"]) else Hurdle(quest, record["name"], group=True)


def _away(place, hub):
    return bool(place) and (place[0] != hub["zone_id"] or math.dist(place[1:3], (hub["x"], hub["y"])) > HERE)


def _minutes(read, start, zone, x, y, most=math.inf):
    """By road: a straight line can cross mountains. None when the way isn't known or takes more than `most`. A guess for the
    way between two zones isn't good enough to put in words."""
    goal: dict[str, Any] = {"zone_id": zone, "x": x, "y": y}
    goal["travel"] = read.journey.estimate(start, goal)
    if goal["travel"] is None or goal["travel"] > most:
        return None                                 # not worth the search
    read.journey.refine(start, goal)                # between two zones
    minutes = read.journey.by_road(start, goal)     # within one
    return minutes if minutes <= most and (zone == start[0] or goal.get("journey")) else None


def _way(read, left, hub, others) -> dict[str, Any]:
    """Where the next step leads: the fields of a Chain about it."""
    places = read.source.quest_places(left[0])
    goal = next((places[kind] for kind in ("do", "end") if places[kind] and places[kind][0] != hub["zone_id"]), None)
    if not goal:
        return {}
    then = read.source.quest_places(left[1])
    back = any(then[kind] and then[kind][0] == hub["zone_id"] for kind in ("do", "end"))
    near = [(minutes, "%s %.0f,%.0f" % (towns.named(h["zone"], h["x"], h["y"]), h["x"], h["y"])) for h in others if h["zone_id"] != hub["zone_id"]
            if (minutes := _minutes(read, goal[:3], h["zone_id"], h["x"], h["y"], CLOSE_BY)) is not None]
    return dict(zone=read.source.zone_name(goal[0]), back=back, near=min(near, default=(0, ""))[1],
                minutes=_minutes(read, (hub["zone_id"], hub["x"], hub["y"]), *goal[:3]))


def _chain(read, quest, number, stops, others):
    """The answer for one quest that opens up at stop `number`, or None when it is the end of its chain."""
    line = read.line(quest)
    left = steps_left(line, quest, read.done)
    if len(left) < 2:
        return None
    hub, source = stops[number - 1], read.source
    level = hub["level"]
    given = source.quest_places(quest)["start"]
    facts: dict[str, Any] = dict(quest=quest, name=source.records[quest]["name"], left=len(left),
                 step=next(step for qid, step, _kind in line if qid == quest), steps=max(step for _qid, step, _kind in line),
                 xp=sum(source.xp_at(qid, level) for qid in left), upgrade=max(read.rewards.get(qid) or 0 for qid in left))
    stop = next((n for n, h in enumerate(stops, 1) if n > number and any(q["id"] == quest for q in h["quests"])), None)
    if stop:
        return Chain(answer=NOW, stop=stop, **facts)
    hurdle = next(filter(None, (_hurdle(read, qid, level) for qid in left)), None)
    elsewhere = not given or _away(given, hub)
    wait = elsewhere or (hurdle is not None and hurdle.quest == quest)
    giver = "%s in %s" % (given[3], source.zone_name(given[0])) if given and given[3] and elsewhere else ""
    return Chain(answer=NOT_YET if wait else LATER, hurdle=hurdle, giver=giver, **_way(read, left, hub, others), **facts)


def explain(route, read):
    """Give each stop its "chains": those that go on first, then the ones that are worth most."""
    stops, along = route["stops"], 0        # how many were picked up for later by then
    for number, hub in enumerate(stops, 1):
        others = [*stops[number:], *route["others"]]
        found = filter(None, (_chain(read, quest, number, stops, others) for quest, _name in hub["unlocks"]))
        hub["chains"] = sorted(found, key=lambda c: (c.answer != NOW, c.answer != LATER, -c.xp, c.quest))[:FULL]
        spare = logroom.spare(stops, read.held, number) - along
        for place, chain in enumerate(hub["chains"]):
            if chain.answer == LATER and spare > 0:
                spare, along = spare - 1, along + 1
            elif chain.answer == LATER:
                hub["chains"][place] = replace(chain, answer=NO_ROOM)
    return route
