"""Walks recorded by the companion addon: reading, trimming and turning them into journeys.

A recorded walk is what someone did, not what the program worked out. Its stretches are never
joined across a pause, a flight, a boat or a jump, and one walk shows only that this way can be
walked in this direction.
"""
from dataclasses import dataclass, field
import math
import re

from .edits import Problem, nearest

NEAR = 60           # yards between two legs that still belong together
MOST = 200          # points in a journey or track
AWAY = 25           # further than this from every known path is new ground
SHORT = 40          # yards of new ground worth keeping
STEP = 10           # yards between looks along a walk
CLOSE = 40          # how near the directions keep to the walk
STOPS = 25          # waypoints used for that
LOOP, SHUT = 40, 12
GAPS = {"paused": "paused", "flight": "a flight", "dead": "died", "carried": "a boat, tram or lift",
        "loading": "a loading screen", "unknown": "no position", "jump": "a teleport or jump"}


@dataclass(frozen=True)
class Stretch:
    """Ground walked without a break. Points are world (X, Y) on one continent."""
    continent: int
    points: tuple
    seconds: float = 0
    gap: str = ""           # why it doesn't follow on from the stretch before

    @property
    def yards(self):
        return length(self.points)


@dataclass(frozen=True)
class Recorded:
    at: int
    name: str
    level: int | None
    side: int | None
    mounted: bool
    swam: bool
    full: bool
    stretches: tuple = field(default=())

    @property
    def yards(self):
        return sum(s.yards for s in self.stretches)


def length(points):
    return sum(map(math.dist, points, points[1:]))


def items(value):
    return [value[k] for k in sorted(value)] if isinstance(value, dict) and all(
        type(k) is int for k in value) else value if isinstance(value, list) else []


def _whole(value, low, high):
    return value if type(value) is int and low <= value <= high else None


def read_leg(raw, to_world):
    """(continent, points, seconds, gap) of one saved leg, or None."""
    if not isinstance(raw, dict) or type(raw.get("map")) is not int or not isinstance(raw.get("xy"), str):
        return None
    spots = [to_world(raw["map"], float(x), float(y))
             for x, y in re.findall(r"(?:^|;)([01]\.\d{1,6}),([01]\.\d{1,6})(?=;|$)", raw["xy"])]
    if len(spots) < 2 or len(spots) > 5000 or None in spots:
        return None
    seconds, gap = raw.get("seconds"), raw.get("gap")
    return (spots[0][0], tuple(s[1:] for s in spots),
            seconds if type(seconds) in (int, float) and 0 <= seconds < 1e6 else 0,
            "" if gap is None else GAPS.get(gap, "a break") if isinstance(gap, str) else "a break")


def walk(raw, to_world):
    """One saved walk, or None. A leg this program has no map for breaks the walk."""
    if not isinstance(raw, dict) or _whole(raw.get("at"), 1, 2**40) is None:
        return None
    found, broken = [], ""
    for item in items(raw.get("legs"))[:400]:
        leg = read_leg(item, to_world)
        if leg is None:
            broken = broken or "a place without a map"
            continue
        continent, points, seconds, gap = leg
        gap, broken = gap or broken, ""
        before = found[-1] if found else None
        if before and not gap and (before.continent != continent or math.dist(before.points[-1], points[0]) > NEAR):
            gap = "a jump"
        if before and not gap:
            found[-1] = Stretch(continent, before.points + points, before.seconds + seconds, before.gap)
        else:
            found.append(Stretch(continent, points, seconds, gap if before else ""))
    if not found:
        return None
    name = raw.get("name") if isinstance(raw.get("name"), str) else ""
    return Recorded(raw["at"], "".join(c for c in name if c.isprintable())[:80].strip(), _whole(raw.get("level"), 1, 100),
                    _whole(raw.get("side"), 1, 2), raw.get("mounted") is True, raw.get("swam") is True,
                    raw.get("full") is True, tuple(found))


def collect(saved, to_world):
    """The walks in the companion addon's saved table, newest first."""
    store = saved.get("walks") if isinstance(saved, dict) else None
    rows = items(store.get("rows")) if isinstance(store, dict) else []
    return tuple(sorted(filter(None, (walk(r, to_world) for r in rows)), key=lambda w: -w.at))


# ---- trimming

def at(points, yards):
    """(index, spot) that many yards along the points."""
    for i, (a, b) in enumerate(zip(points, points[1:])):
        step = math.dist(a, b)
        if yards <= step:
            t = yards/step if step else 0
            return i, (a[0] + t*(b[0]-a[0]), a[1] + t*(b[1]-a[1]))
        yards -= step
    return len(points)-2, points[-1]


def trim(points, begin, end):
    """The part between two shares (0..1) of the way."""
    whole = length(points)
    (i, first), (j, last) = at(points, whole*begin), at(points, whole*end)
    kept = [first, *points[i+1:j+1], last]
    return tuple(p for k, p in enumerate(kept) if not k or p != kept[k-1])


def straighten(points):
    """(points, yards saved) without the loops: places where the walk came back to itself."""
    kept, i, total = [], 0, [0]
    for a, b in zip(points, points[1:]):
        total.append(total[-1] + math.dist(a, b))
    while i < len(points):
        kept.append(points[i])
        back = next((j for j in range(len(points)-1, i, -1)
                     if total[j]-total[i] > LOOP and math.dist(points[i], points[j]) <= SHUT), None)
        i = back if back is not None else i+1
    return tuple(kept), max(0, total[-1] - length(kept))


def _off_line(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    whole = dx*dx + dy*dy
    t = max(0, min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/whole)) if whole else 0
    return math.dist(p, (a[0]+t*dx, a[1]+t*dy))


def _simple(points, slack):
    keep, todo = {0, len(points)-1}, [(0, len(points)-1)]
    while todo:
        i, j = todo.pop()
        if j-i < 2:
            continue
        far, k = max((_off_line(points[n], points[i], points[j]), n) for n in range(i+1, j))
        if far > slack:
            keep.add(k)
            todo += [(i, k), (k, j)]
    return tuple(points[n] for n in sorted(keep))


def thin(points, most=MOST):
    """As few points as keep the shape, and never more than `most`."""
    slack = 2
    while len(found := _simple(points, slack)) > most:
        slack *= 1.5
    return tuple((round(x, 1), round(y, 1)) for x, y in found)


def paced(points, step=STEP):
    """Spots at even steps along the way, with both ends."""
    whole = length(points)
    count = max(1, math.ceil(whole/step))
    out, i, done = [tuple(points[0])], 0, 0
    for n in range(1, count):
        want = whole*n/count
        while done + (leg := math.dist(points[i], points[i+1])) < want:
            done, i = done+leg, i+1
        t = (want-done)/leg
        (x, y), (u, v) = points[i], points[i+1]
        out.append((x + t*(u-x), y + t*(v-y)))
    return [*out, tuple(points[-1])]


# ---- beside the walking network

def _known(net, side, spot):
    """Whether a path or street the program knows runs here."""
    if hasattr(net, "vicinity") and net.vicinity(spot)[1]:
        return True
    return bool(getattr(net, "base", net).joins(side, *spot, AWAY))


def new_ground(points, net, side):
    """The parts of a walk that follow no known path. Each starts and ends on one if the walk did."""
    spots = paced(points)
    away = [not _known(net, side, p) for p in spots]
    found, i = [], 0
    while i < len(spots):
        if not away[i]:
            i += 1
            continue
        j = i
        while j+1 < len(spots) and (away[j+1] or j+2 < len(spots) and away[j+2]):
            j += 1
        if (j-i)*STEP >= SHORT:
            found.append(thin(spots[max(0, i-1):j+2]))
        i = j+1
    return found


def far_from(spots, line):
    """(yards, index) of the spot furthest from a line."""
    return max((min(_off_line(p, a, b) for a, b in zip(line, line[1:])), n) for n, p in enumerate(spots))


def follow(points, net, side):
    """(waypoints, yards) that make the program's own directions keep to a walk.

    The walk is split where the directions leave it most, until they stay close. A waypoint is
    always on a path the program knows, as it is when a player places one."""
    spots = paced(points)
    on_path = {0: spots[0], len(spots)-1: spots[-1]}
    todo, total = [(0, len(spots)-1)], 0
    while todo:
        i, j = todo.pop()
        route = net.route(side, on_path[i], on_path[j])
        worst = far_from(spots[i:j+1], route[1]) if route else None
        if route and (j-i < 2 or worst[0] <= CLOSE):
            total += route[0]
            continue
        k = min(max(i + worst[1] if route else (i+j)//2, i+1), j-1)
        if j-i < 4 or len(on_path) >= STOPS+2 or math.dist(near := nearest(net, side, spots[k]), spots[k]) > CLOSE:
            raise Problem("The program's paths don't come near this walk. Keep its new paths, or trim it.")
        on_path[k] = near
        todo += [(i, k), (k, j)]
    return tuple((round(x, 1), round(y, 1)) for _, (x, y) in sorted(on_path.items())[1:-1]), total
