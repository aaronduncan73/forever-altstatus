"""A whole evening of What next?, instead of the best next stop again and again.

The best stop now can be the wrong start: it leads away from better ones, or uses up the time they would take. So several routes
are planned side by side, and the one with the most XP by the hour is kept. The route made stop by stop is always among them."""
from copy import copy
from dataclasses import dataclass, field
from typing import Any

from . import refine

KEPT, TRIED = 6, 4      # the routes that go on after each stop, and the next stops tried in each of them
FINAL = 4               # how many of them are compared by road
REFINED = 3             # and how many of those are made better piece by piece
ON_THE_WAY = 3          # minutes: a hand-in this near goes first, whatever else there is
FULL = .9               # of the time there is, which counts in any case: a shorter evening isn't better for its good hour
OVER = 1.1              # times the budget: a route may run a tenth over, for every one of these times is a guess
KEPT_UNLESS = 1.05      # times the XP an hour: what a change to the later stops of such an evening has to give
STEADY = 1.2            # the rest of an evening stays as it was planned, unless another way gives a fifth more XP an hour


def worth(stops):
    """Their XP, with the credit that a stop gets for rewards better than what is worn, and for being where a new character lives."""
    return sum((hub["xp"] + hub["kills"]) * hub["credit"] for hub in stops)


@dataclass(frozen=True)
class Draft:
    """A route in the making, and the character as it leaves them."""
    state: Any              # routes.QuestRoute
    pos: tuple | None
    stops: list = field(default_factory=list)
    elapsed: float = 0.0
    working: int = 0        # stops with something to do, and not only to hand in

    def rate(self, least=1.0):
        """XP a minute, over at least so many minutes."""
        return worth(self.stops) / max(least, self.elapsed)

    def ahead(self, pace):
        """How much more it has than `pace` gives in the same time."""
        return worth(self.stops) - pace * self.elapsed

    def next_stops(self, firsts, most):
        """Those that can follow, the best first."""
        return self.state.ranked(self.pos, self.elapsed, most - len(self.stops)) if self.stops else firsts

    def after(self, chosen):
        hub: dict = dict(chosen, quests=list(chosen["quests"]), start=self.elapsed)
        state = self.state.fork()
        pos = state.accept(hub, self.pos)
        return Draft(state, pos, [*self.stops, hub], self.elapsed + hub["minutes"] + hub["travel"],
                     self.working + (not all(quest["ready"] for quest in hub["quests"])))

    def over(self, time, most):
        return len(self.stops) >= most or (self.elapsed >= time.budget or self.working >= time.stops) and not self.state.carried

    def by_road(self, start, journey):
        """The same stops, with the time that every way really takes. `journey`: the ways of somebody who has cast nothing yet."""
        pos, stops, elapsed, journey = start, [], 0.0, journey.fork()
        for hub in self.stops:
            stops.append(dict(hub, start=elapsed))
            journey.again(pos, stops[-1])
            pos, elapsed = (hub["zone_id"], hub["x"], hub["y"]), elapsed + hub["minutes"] + stops[-1]["travel"]
        return Draft(self.state, self.pos, stops, elapsed, self.working)


def to_try(ranked, tried):
    """The ones to try: only the first when it is a hand-in on the way, or a step of the chain they follow."""
    first = ranked[0]
    settled = first["travel"] <= ON_THE_WAY and any(quest["ready"] for quest in first["quests"])
    return ranked[:1] if settled or any(quest["wanted"] for quest in first["quests"]) else ranked[:tried]


def grow(begin, firsts, most, kept, tried, pace=0.0):
    """Finished routes: `kept` of them go on after each stop, those that are ahead of `pace` (XP a minute) by the most."""
    time, drafts, finished = begin.state.options.time, [begin], []
    while drafts:
        grown = []
        for draft in drafts:
            fitting = [hub for hub in draft.next_stops(firsts, most) if time.fits(hub, draft.elapsed)]
            longer = [draft.after(hub) for hub in to_try(fitting, tried)] if fitting else []
            finished += [d for d in longer if d.over(time, most)] or ([] if longer else [draft])
            grown += [d for d in longer if not d.over(time, most)]
        grown.sort(key=lambda draft: draft.ahead(pace))
        better = {frozenset(d.state.done | d.state.carried): d for d in grown}      # of the same quests in another order
        drafts = sorted(better.values(), key=lambda draft: -draft.ahead(pace))[:kept]
    return finished


def as_planned(draft, firsts, most, stops):
    """These stops (the quest IDs of each), as far as they are still there, and then on as usual."""
    time = draft.state.options.time
    for quests in map(set, stops):
        found = [(len(quests.intersection(quest["id"] for quest in hub["quests"])), hub) for hub in draft.next_stops(firsts, most)]
        same, hub = max(found, key=lambda pair: pair[0], default=(0, None))
        draft = draft.after(hub) if same else draft
        if draft.over(time, most):
            return draft
    return grow(draft, firsts, most, 1, 1)[0]


def other_starts(draft):
    """The stops of a route with each of them in turn as the first."""
    stops = [[quest["id"] for quest in hub["quests"]] for hub in draft.stops]
    return [[stops[at], *stops[:at], *stops[at + 1:]] for at in range(1, len(stops))]


def _stays(firsts, chosen):
    """Whether the first stop is settled: they chose it, it belongs to the chain they follow, or it is a hand-in on the way."""
    return chosen or len(to_try(firsts, TRIED)) < min(len(firsts), TRIED) or any(quest["wanted"] for quest in firsts[0]["quests"])


def best(state, pos, firsts, most, chosen=False):
    """The stops of the best route that begins with one of `firsts`."""
    begin = Draft(state.fork(), pos)
    begin.state.journey = state.journey.careful()
    usual, = grow(begin, firsts, most, 1, 1)
    if not usual.stops:
        return []
    # Each start by itself, or those with a good first stop would crowd out one that is better in the end.
    starts = to_try(firsts, TRIED)
    others = [draft for first in starts for draft in grow(begin, [first], most, KEPT, TRIED, usual.rate())]
    time = state.options.time
    full = FULL * min(time.budget, max(draft.elapsed for draft in [usual, *others]))

    def good(draft):
        return draft.rate(full), -draft.elapsed

    def refined(draft, locked, gain=refine.BETTER):
        """Made better piece by piece, without its first `locked` stops, and timed by road."""
        found = refine.Refiner(begin, state.journey, time.budget * OVER, most, locked).refine(draft.stops, firsts, gain)
        return found.by_road(pos, state.journey) if found else draft
    if len(starts) > 1:
        others += [as_planned(begin, firsts, most, stops) for stops in other_starts(max([usual, *others], key=good))]
    final = [usual, *sorted(others, key=good, reverse=True)[:FINAL]]
    timed = {refine.outline(draft.stops): draft for draft in (draft.by_road(pos, state.journey) for draft in final)}
    found = max((refined(draft, int(_stays(firsts, chosen))) for draft in sorted(timed.values(), key=good, reverse=True)[:REFINED]), key=good)
    if not time.planned:
        return found.stops
    before = [as_planned(begin, firsts, most, time.planned), refine.again(begin, time.budget * OVER, most, time.planned)]
    planned = refined(max((draft.by_road(pos, state.journey) for draft in before if draft), key=good), 1, KEPT_UNLESS)
    return planned.stops if planned.rate(full) * STEADY >= found.rate(full) else found.stops


def fork(state):
    """The same moment once more, for another way to go on from it."""
    other = copy(state)
    for name in ("done", "log", "finished", "short", "used", "carried"):
        setattr(other, name, set(getattr(state, name)))
    for name in ("waiting", "tough", "group"):
        setattr(other, name, list(getattr(state, name)))
    other.answers = dict(state.answers)
    other.journey = state.journey.fork()
    return other
