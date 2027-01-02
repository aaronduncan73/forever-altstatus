"""A finished route of What next?, made better piece by piece.

The search in evenings.py goes from one stop to the next and treats a quest that isn't in the log yet as one visit: take it, do it, hand
it in. So it can't say "take it along now and do it on the way", and a route can get lost in it that is only good once everything is
handed in. Here whole routes are compared. One change is made at a time, and it stays when the route gives more XP an hour."""
from collections.abc import Iterator
from typing import Any, NamedTuple
import math

from forever_altstatus.turns import rest
from . import effort, handins, kills
from .ranking import LOG, cost, gives

NEAR = 3            # minutes: a giver this close to where a stretch begins is worth asking first
SPARE = 8           # quests that aren't on the route and are tried on it
ROUNDS = 8          # changes at most
TIMED = 8           # of the routes with one change, how many are timed by road, and as many of those that take something along
BUILT = 900         # stops worked out at most. A route of five takes five, or fewer when it begins like one before it
SOONER = 3          # minutes that a change has to save when it gives the same XP
BETTER = 1.01       # times the XP an hour: for less, a route stays as it is


class Stop(NamedTuple):
    """What happens at one place. `along`: quests that are only taken there."""
    quests: frozenset = frozenset()
    along: frozenset = frozenset()

    def without(self, quest):
        return Stop(self.quests - {quest}, self.along - {quest})

    def ids(self):
        """As it is kept between two sittings: what is taken along has a minus."""
        return (*sorted(self.quests), *(-quest for quest in sorted(self.along)))


def stop_of(ids):
    """The Stop that `ids` were kept for."""
    return Stop(frozenset(quest for quest in ids if quest > 0), frozenset(-quest for quest in ids if quest < 0))


def left_of(stop, state):
    """A stop without what is done or taken by then."""
    return Stop(frozenset(quest for quest in stop.quests if quest in state.records and quest not in state.used and quest not in state.done),
                frozenset(quest for quest in stop.along if quest in state.records and quest not in state.log and quest not in state.used))


def outline(stops):
    return tuple(Stop(frozenset(q["id"] for q in hub["quests"] if not handins.taken_along(q)),
                      frozenset(q["id"] for q in hub["quests"] if handins.taken_along(q))) for hub in stops)


def _close(a, b, radius):
    return bool(a and b) and a[0] == b[0] and math.dist(a[1:3], b[1:3]) <= radius


class Refiner:
    """`begin` is the evenings.Draft with no stops, `journey` has the real ways, and `limit` is how many minutes a route may take."""

    def __init__(self, begin, journey, limit, most, locked=0):
        self.begin, self.journey, self.limit, self.most = begin, journey, limit, most
        self.time = begin.state.options.time.budget     # a shorter evening isn't better for its good hour
        self.locked = locked            # stops at the start that stay as they are
        self.source = begin.state.source
        self.known = {(): begin}        # the stops of a route so far -> its Draft
        self.built = 0

    # ---- Working out a route ---------------------------------------------------------
    def entries(self, state, stop) -> Iterator[dict[str, Any]]:
        """The quests of a stop, as far as they can be done by then."""
        for quest in sorted(stop.quests | stop.along):
            record = state.records.get(quest)
            if record is None or quest in state.used or quest in state.done or not (quest in state.log or state.is_open(quest, record)):
                continue
            key = quest, state.level, quest in state.log, quest in state.finished, quest in state.carried
            if key not in state.entries:
                state.entries[key] = state.entry(quest, record)
            entry = state.entries[key]
            if entry is None or not entry["where"]:
                continue
            if quest in stop.quests:
                yield entry.copy()
            elif entry["status"] != "log":
                yield dict(entry, along=True, work=kills.HAND_IN, way=0, xp=0, alone=0, upgrade=0, hard=False, elites=[], asks=effort.NOTHING,
                           places={"do": None, "end": None})

    def hub(self, draft, stop):
        """That stop after this draft, or None when it makes no sense there."""
        state = draft.state
        state.look_again()
        quests = list(self.entries(state, stop))
        if not quests or len({quest["zone_id"] for quest in quests}) > 1:
            return None
        spots = [quest["where"] for quest in quests]
        x, y = (sum(of) / len(spots) for of in zip(*spots))
        hub = {"zone_id": quests[0]["zone_id"], "x": x, "y": y, "quests": quests}
        if any(math.dist(spot, (hub["x"], hub["y"])) > self.source.HUB_RADIUS for spot in spots):
            return None
        taken = [quest["id"] for quest in quests if quest["status"] != "log"]
        free = LOG - len(state.log) - state.unknown + sum(bool(quest["ready"]) for quest in quests)
        if len(taken) > max(0, free) or any(self.source.conflict(a, b) for n, a in enumerate(taken) for b in taken[n + 1:]):
            return None
        travel = state.journey.estimate(draft.pos, hub)
        if travel is None:
            return None
        handins.reckon(hub, state.journey.estimate)
        if len(hub["quests"]) < len(quests) or not state.weigh(hub, travel):
            return None
        hub["key"] = hub["zone_id"], stop.ids()
        return hub

    def draft(self, stops) -> Any:
        """The route with these stops, or None. Routes that begin alike share their beginning."""
        stops = tuple(stops)
        if stops not in self.known:
            before = self.draft(stops[:-1])
            hub = None
            if before is not None and self.built < BUILT:
                rest()
                self.built += 1
                hub = self.hub(before, stops[-1])
            self.known[stops] = before.after(hub) if before and hub else None
        return self.known[stops]

    def value(self, draft):
        """XP a minute, and nothing for a route that takes too long."""
        return draft.rate(self.time) if draft.elapsed <= self.limit and len(draft.stops) <= self.most else 0

    def tidy(self, stops):
        """The same route without what can't be done where it stands, such as handing in what was handed in before."""
        kept, draft = [], self.begin
        for stop in stops:
            here = left_of(stop, draft.state)
            if here == Stop():
                continue
            longer = self.draft([*kept, here])
            if longer is None:
                return None
            joined = self.joined(kept, draft, here, longer)
            kept, draft = joined or ([*kept, here], longer)
        return tuple(kept)

    def joined(self, kept, draft, here, longer):
        """(stops, draft) when `here` only hands in where they are already: that is one stop, not two."""
        if len(kept) <= self.locked or not all(quest["ready"] for quest in longer.stops[-1]["quests"]):
            return None
        last, hub = draft.stops[-1], longer.stops[-1]
        if not _close((last["zone_id"], last["x"], last["y"]), (hub["zone_id"], hub["x"], hub["y"]), 1):
            return None
        stops = [*kept[:-1], Stop(kept[-1].quests | here.quests, kept[-1].along)]
        one = self.draft(stops)
        return (stops, one) if one and len(one.stops[-1]["quests"]) == len(last["quests"]) + len(hub["quests"]) else None

    def fitted(self, stops):
        """It, or what is left when the quests that give least have made way until the time is enough. -> (value, stops)"""
        for _ in range(4):
            stops = self.tidy(stops)
            if not stops:
                break
            draft = self.draft(stops)
            if draft.state.carried:                     # there is no time to hand them in, so they give nothing
                stops = tuple(Stop(stop.quests - draft.state.carried, stop.along - draft.state.carried) for stop in stops)
                continue
            if draft.elapsed <= self.limit:
                return self.value(draft), stops
            least = min((quest for hub in draft.stops[self.locked:] for quest in hub["quests"] if not quest["ready"] and not handins.taken_along(quest)),
                        key=lambda quest: gives(quest) / cost(quest), default=None)
            if least is None:
                break
            stops = tuple(stop.without(least["id"]) for stop in stops)
        return 0, stops

    # ---- What can be changed ---------------------------------------------------------
    def places(self, quest):
        found = self.begin.state.places_of(quest)
        return found["start"], found["do"] or found["end"], found["end"]

    def joins(self, stops, hubs, number, quest, place):
        """With this quest at stop `number`, when its place belongs there."""
        hub = hubs[number]
        if _close(place, (hub["zone_id"], hub["x"], hub["y"]), self.source.HUB_RADIUS):
            yield (*stops[:number], stops[number]._replace(quests=stops[number].quests | {quest}), *stops[number + 1:])

    def together(self, hubs, entry, do):
        """The stop where the same creatures count for this quest too, or None. Apart from it, they would be killed twice."""
        for number, hub in enumerate(hubs):
            others = [quest["asks"] for quest in hub.get("quests", ()) if quest["id"] != entry["id"]]
            if _close(do, (hub["zone_id"], hub["x"], hub["y"]), self.source.HUB_RADIUS) and kills.share([*others, entry["asks"]]) != [*others, entry["asks"]]:
                return number
        return None

    def worked(self, stops, hubs, entry, first):
        """Everywhere from stop `first` on that the work of a quest in the log can go, with a hand-in after it."""
        quest = entry["id"]
        _start, do, end = self.places(quest)
        only = self.together(hubs, entry, do)
        for number in range(first, len(stops) + 1) if only is None else [only] if only >= first else []:
            options = [(*stops[:number], Stop(frozenset({quest})), *stops[number:])] if only is None else []
            if number < len(stops):
                options += self.joins(stops, hubs, number, quest, do)
            for option in options:
                yield from self.handed_in(stops, hubs, option, number, quest, end)

    def handed_in(self, stops, hubs, option, number, quest, end):
        """`option` is `stops` with the work of a quest at `number`. Hand it in at the first or the last stop after that which is near
        enough, or else make a stop of it."""
        added = len(option) - len(stops)
        later = [n for n in range(number, len(stops)) if n + added > number
                 and _close(end, (hubs[n]["zone_id"], hubs[n]["x"], hubs[n]["y"]), self.source.HUB_RADIUS)]
        for other in dict.fromkeys([*later[:1], *later[-1:]]):
            at = other + added
            yield (*option[:at], option[at]._replace(quests=option[at].quests | {quest}), *option[at + 1:])
        if not later:
            yield (*option, Stop(frozenset({quest})))

    def along(self, stops, hubs, entry, least):
        """Take a quest along at the start or at an earlier stop, and do it on the way."""
        quest = entry["id"]
        start, do = (self.begin.state.places_of(quest)[kind] for kind in ("start", "do"))
        pos = self.begin.pos
        bare = tuple(stop.without(quest) for stop in stops)
        if not start or not do:
            return                                      # a delivery is on its way from the giver anyway
        for number in range(least):
            hub = hubs[number]
            if _close(start, (hub["zone_id"], hub["x"], hub["y"]), self.source.HUB_RADIUS):
                taken = (*bare[:number], bare[number]._replace(along=bare[number].along | {quest}), *bare[number + 1:])
                yield from self.worked(taken, hubs, entry, max(number + 1, self.locked))
        if self.locked or not pos or start[0] != pos[0] or (hubs and stops[0].along and not stops[0].quests):
            return                                      # the last: it joined those that are taken first already
        minutes = self.begin.state.journey.estimate(pos, {"zone_id": start[0], "x": start[1], "y": start[2]})
        if minutes is not None and minutes <= NEAR:
            first = Stop(along=frozenset({quest}))
            here = {"zone_id": start[0], "x": start[1], "y": start[2]}
            yield from self.worked((first, *bare), [here, *hubs], entry, 1)

    def changes(self, stops, draft, spare):
        hubs, seen = draft.stops, set()
        for number, hub in enumerate(hubs):
            for quest in hub["quests"]:
                if quest["status"] != "log" and not handins.taken_along(quest) and number >= self.locked:
                    yield from self.along(stops, hubs, quest, number)
                if number >= self.locked and quest["id"] not in seen and not quest["wanted"]:
                    bare = tuple(stop.without(quest["id"]) for stop in stops)
                    yield bare
                    if quest["status"] == "log" and not quest["ready"]:
                        yield from self.worked(bare, hubs, quest, self.locked)
                seen.add(quest["id"])
        for number in range(self.locked, len(stops)):
            left = (*stops[:number], *stops[number + 1:])
            yield from ((*left[:at], stops[number], *left[at:]) for at in range(self.locked, len(stops)) if at != number)
        for quest in spare:
            if quest["id"] in seen:
                continue
            if quest["id"] in self.begin.state.log:
                yield from self.worked(stops, hubs, quest, self.locked)
            else:
                yield from self.along(stops, hubs, quest, len(stops))

    def spare(self, offered, stops):
        """The quests that are worth trying on the route: where it goes, and the best for their time."""
        zones = {hub["zone_id"] for hub in stops}
        found = {quest["id"]: quest for hub in offered if hub["zone_id"] in zones for quest in hub["quests"] if not quest["ready"]}
        used = {quest["id"] for hub in stops for quest in hub["quests"]}
        return sorted((quest for quest in found.values() if quest["id"] not in used), key=lambda quest: -gives(quest) / cost(quest))[:SPARE]

    def by_road(self, stops):
        """XP a minute with the time that every way really takes, and then how little time that is. -> (rate, -minutes)"""
        draft = self.draft(stops).by_road(self.begin.pos, self.journey)
        return draft.rate(self.time), -draft.elapsed

    def better(self, best, offered):
        """The routes that one change makes of this one, the best first, as far as straight lines can tell."""
        draft = self.draft(best)
        found = {}
        for change in self.changes(best, draft, self.spare(offered, draft.stops)):
            value, stops = self.fitted(change)
            if value and stops != best:
                found[stops] = value, -self.draft(stops).elapsed
        ranked = sorted(found, key=lambda stops: found[stops], reverse=True)
        # Straight lines make going out and back from a town look shorter than it is, so taking quests along gets a list of its own.
        along = [stops for stops in ranked if sum(len(stop.along) for stop in stops) > sum(len(stop.along) for stop in best)]
        return list(dict.fromkeys([*ranked[:TIMED], *along[:TIMED]]))

    def refine(self, stops, offered, gain=BETTER):
        """A route at least as good as `stops`, or None. `offered`: every stop they could begin with. `gain`: how much better each change
        has to make it."""
        value, best = self.fitted(outline(stops))
        if not value:
            return None                                 # it isn't made of stops that can be worked out by themselves
        value = self.by_road(best)
        for _ in range(ROUNDS):
            top, change = max(((self.by_road(stops), stops) for stops in self.better(best, offered)), key=lambda pair: pair[0], default=((0, 0), None))
            if top[0] <= value[0] * gain and not (top[0] >= value[0] and top[1] >= value[1] + SOONER):
                break                                   # neither more XP, nor the same when everything is done sooner
            value, best = top, change
        return self.draft(best)


def again(begin, limit, most, planned):
    """The route that was planned before the last stop was done, as far as there is time for it. What is gone is passed over."""
    refiner, kept, draft = Refiner(begin, None, limit, most), (), begin
    for ids in planned:
        if draft.stops and draft.over(begin.state.options.time, most):
            break
        here = left_of(stop_of(ids), draft.state)
        longer = refiner.draft((*kept, here)) if here != Stop() else None
        if longer is not None and longer.elapsed <= limit:
            kept, draft = (*kept, here), longer
    return draft if kept else None
