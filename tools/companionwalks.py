"""Walks recorded by the companion addon, as paths for the city streets."""
import math

from forever_app.maps import citystreets as streets
from forever_altstatus.journeys import recorded

STEP = 9            # yards between the points added along a straight stretch
APART = 18          # further than this between two legs, the way between them isn't known


def place(mid, x, y):
    return (mid, *streets.world(mid, x, y)) if mid in streets.CAPITALS else None


def filled(points):
    """The addon keeps only the bends. Add the spots along each straight line between them."""
    result = [points[0]]
    for a, b in zip(points, points[1:]):
        count = max(1, math.ceil(math.dist(a, b)/STEP))
        result.extend((a[0]+(b[0]-a[0])*i/count, a[1]+(b[1]-a[1])*i/count) for i in range(1, count+1))
    return result


def stretches(raw):
    """(map, points) of each part of a walk inside a capital that was walked without a break."""
    before = None
    for item in recorded.items(raw.get("legs")):
        leg = recorded.read_leg(item, place)
        if leg is None:
            if before:
                yield before
            before = None
            continue
        mid, points, _, gap = leg
        if before and not gap and before[0] == mid and math.dist(before[1][-1], points[0]) <= APART:
            before = mid, before[1] + points
            continue
        if before:
            yield before
        before = mid, points
    if before:
        yield before


def key(name):
    return " ".join(name.split()).casefold()


def named(rows, names):
    """The walks with these names. Every one must exist, on foot, so a slip isn't built into a map."""
    found = [(raw, recorded.walk(raw, place)) for raw in rows]
    found = [(raw, walk) for raw, walk in found if walk]
    wanted = {key(name): name for name in names}
    missing = [wanted[k] for k in wanted if k not in {key(walk.name) for _, walk in found}]
    if missing or not wanted:
        there = ", ".join(sorted({walk.name for _, walk in found if walk.name})) or "none with a name"
        raise Choice(("No city walk named " + ", ".join(missing) if missing else "Choose the walks with --walk")
                     + f". Walks in a city: {there}")
    chosen = [(raw, walk) for raw, walk in found if key(walk.name) in wanted]
    riding = sorted({walk.name for _, walk in chosen if walk.mounted or walk.swam})
    if riding:
        raise Choice("Not walked on foot all the way: " + ", ".join(riding))
    return [raw for raw, _ in chosen]


class Choice(ValueError):
    """Something the person at the keyboard has to choose differently. Safe to show in full."""


def paths(databases, names):
    """(map, points) of the named walks. Copies of the saved file overlap, so each walk counts once."""
    rows = []
    for data in databases:
        store = data.get("walks")
        for raw in recorded.items(store.get("rows")) if isinstance(store, dict) else ():
            if raw not in rows:
                rows.append(raw)
    for raw in named(rows, names):
        for mid, points in stretches(raw):
            yield mid, filled(points)
