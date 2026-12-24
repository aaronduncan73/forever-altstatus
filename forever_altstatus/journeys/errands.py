"""Several errands in one trip: which place to use for each, and in which order."""
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from typing import NamedTuple

NEAREST = 3                 # places kept for each errand, besides those where another can be done too
MOST = 8                    # errands in one trip: the search doubles with each


class Option(NamedTuple):
    """One place where an errand can be done."""
    place: Hashable             # equal for two errands done at the same spot
    town: str
    seconds: float              # from where the character is now


class Trip(NamedTuple):
    stops: tuple                # (place, the errands done there), in order
    seconds: float


def worth_trying(errands: Mapping[Hashable, Iterable[Option]]) -> dict[Hashable, list[Option]]:
    """For each errand the nearest places, and the nearest in every town where another errand can be done."""
    towns = defaultdict(set)
    for errand, options in errands.items():
        for option in options:
            towns[option.town].add(errand)
    out = {}
    for errand, options in errands.items():
        kept, seen = [], set()
        for option in sorted(options, key=lambda o: o.seconds):
            if option.town not in seen and (len(kept) < NEAREST or len(towns[option.town]) > 1):
                kept.append(option)
                seen.add(option.town)
        if kept:
            out[errand] = kept
    return out


def shortest(errands: Mapping[Hashable, Sequence[Option]],
             between: Callable[[Hashable], Mapping[Hashable, float]]) -> Trip | None:
    """The quickest trip that does them all. `between(place)` gives the seconds from there to the other places."""
    keys = list(errands)[:MOST]
    at, start = defaultdict(list), {}
    for errand in keys:
        for option in errands[errand]:
            at[option.place].append(errand)
            start[option.place] = min(option.seconds, start.get(option.place, option.seconds))
    everything = frozenset(keys)
    if not everything:
        return None
    # (what is done, where the character is) -> (seconds, the stops so far)
    states = {(frozenset(), None): (0.0, ())}
    finished = None
    while states:
        following = {}
        for (done, here), (seconds, stops) in states.items():
            if done == everything:
                if finished is None or seconds < finished.seconds:
                    finished = Trip(stops, seconds)
                continue
            costs = start if here is None else between(here)
            for place, there in at.items():
                new = [e for e in there if e not in done]
                cost = seconds + costs.get(place, float("inf"))
                if not new or cost == float("inf"):
                    continue
                state = done.union(new), place
                if state not in following or cost < following[state][0]:
                    following[state] = cost, (*stops, (place, tuple(new)))
        states = following
    return finished
