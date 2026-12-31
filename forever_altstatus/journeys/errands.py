"""Several errands in one trip: which place to use for each, and in which order."""
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
import math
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


def on_the_way(trip: Trip | None, stop: Hashable, options: Iterable[Hashable], start: Mapping[Hashable, float],
               between: Callable[[Hashable], Mapping[Hashable, float]], after: int = 0, most: float = float("inf")) -> Trip | None:
    """The trip with one more stop, at whichever of the `options` adds the least. Not before the first `after` stops. `start`
    gives the seconds from where the character is now. None when it would add more than `most`."""
    options, far = [place for place in options if place in start], float("inf")
    if trip is None:
        place = min(options, key=start.__getitem__, default=None)
        return Trip(((place, (stop,)),), start[place]) if place is not None else None
    path, best = [place for place, _done in trip.stops], (far, 0, None)
    for n in range(after, len(path) + 1):
        there, following = between(path[n-1]) if n else start, path[n] if n < len(path) else None
        for place in options:
            added = there.get(place, far)
            if following is not None:
                added += between(place).get(following, far) - there.get(following, far)
            if math.isfinite(added) and round(added) < best[0]:                  # among equals the earliest
                best = round(added), n, place
    added, n, place = best
    if place is None or added > most:
        return None
    return Trip((*trip.stops[:n], (place, (stop,)), *trip.stops[n:]), trip.seconds + max(0, added))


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
