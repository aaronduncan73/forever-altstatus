"""Areas and barriers the player marked on the map, and what they mean for one character.

A Rule is what was drawn. A Guard is the set of rules that apply on one trip: it prices or
closes any straight piece of a walk. Prices are choices and never change a walk's length
or time. Points are world (X, Y) in yards.
"""
from dataclasses import dataclass, replace
from functools import cached_property
import math

AREA, CIRCLE, LINE = "area", "circle", "line"
PREFER, STRONG, BLOCK = "prefer", "strong", "block"
STRENGTHS = {PREFER: "Prefer to avoid", STRONG: "Strongly avoid", BLOCK: "Do not cross"}
INSIDE = {PREFER: 1, STRONG: 5}         # extra yards charged for a yard inside an area
ACROSS = {PREFER: 100, STRONG: 600}     # and for crossing a barrier once
CAP = 60
GAP = .5            # half the length of the piece of path that crosses a barrier


def levels(low, high):
    """The stored range for two typed levels. Both empty is every level."""
    low, high = (str(v if v is not None else "").strip() for v in (low, high))
    if not low and not high:
        return None
    try:
        pair = int(low), int(high)
    except ValueError:
        raise ValueError("Give both levels as whole numbers, or leave both empty.") from None
    if not 1 <= pair[0] <= pair[1] <= CAP:
        raise ValueError(f"Levels go from low to high, between 1 and {CAP}.")
    return pair


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    kind: str
    continent: int
    points: tuple
    radius: float = 0
    strength: str = STRONG
    way: int = 0            # a line: 1 closes left to right as drawn, -1 right to left, 0 both
    levels: tuple | None = None
    on: bool = True
    by: str = ""            # who shared it with you
    reuse: bool = True

    def reverse(self):
        return replace(self, way=-self.way)

    def state(self, level):
        """(applies?, why). None when the character's level isn't known."""
        if not self.on:
            return False, "Switched off"
        if self.levels is None:
            return True, "Applies"
        low, high = self.levels
        span = f"level {low}" if low == high else f"levels {low}–{high}"
        if not level:
            return None, f"Level unknown ({span} only)"
        if low <= level <= high:
            return True, f"Applies ({span})"
        return False, f"Not at level {level} ({span} only)"

    @cached_property
    def box(self):
        xs, ys = zip(*self.points)
        r = self.radius
        return min(xs)-r, min(ys)-r, max(xs)+r, max(ys)+r

    def near(self, p, q):
        left, low, right, high = self.box
        return (max(p[0], q[0]) >= left and min(p[0], q[0]) <= right
                and max(p[1], q[1]) >= low and min(p[1], q[1]) <= high)

    def holds(self, p):
        if self.kind == CIRCLE:
            return math.dist(p, self.points[0]) < self.radius
        if self.kind == LINE:
            return False
        inside = False
        for a, b in self.sides():
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1]):
                inside = not inside
        return inside

    def sides(self):
        """Its straight edges. Only an area joins its last point to its first."""
        return zip(self.points, self.points[1:] + (self.points[:1] if self.kind == AREA else ()))

    def crossings(self, p, q):
        """[(how far along p to q, side of the edge that q is on)]"""
        if self.kind == CIRCLE:
            return round_crossings(self.points[0], self.radius, p, q)
        return [hit for a, b in self.sides() if (hit := crossing(a, b, p, q))]


def crossing(a, b, p, q):
    """Where p to q passes from one side of a to b to the other, ends included."""
    ex, ey = b[0]-a[0], b[1]-a[1]
    before = ex*(p[1]-a[1]) - ey*(p[0]-a[0])
    after = ex*(q[1]-a[1]) - ey*(q[0]-a[0])
    if (before >= 0) == (after >= 0):       # a point on the line counts as its left, always
        return None
    t = before / (before-after)
    x, y = p[0] + t*(q[0]-p[0]), p[1] + t*(q[1]-p[1])
    along = ((x-a[0])*ex + (y-a[1])*ey) / (ex*ex + ey*ey)
    return (t, 1 if after >= 0 else -1) if -1e-9 <= along <= 1 + 1e-9 else None


def round_crossings(centre, radius, p, q):
    dx, dy = q[0]-p[0], q[1]-p[1]
    fx, fy = p[0]-centre[0], p[1]-centre[1]
    a, b, c = dx*dx + dy*dy, 2*(fx*dx + fy*dy), fx*fx + fy*fy - radius*radius
    root = b*b - 4*a*c
    if a == 0 or root <= 0:
        return []
    root = math.sqrt(root)
    return [(t, side) for t, side in (((-b-root)/(2*a), 1), ((-b+root)/(2*a), -1)) if 0 <= t <= 1]


@dataclass(frozen=True)
class Guard:
    """The rules for one trip. `leaving` names closed areas the player chose to walk out of:
    inside is allowed, going in is not. `back` is for a walk worked out from its end."""
    rules: tuple = ()
    leaving: frozenset = frozenset()
    back: bool = False

    @property
    def directed(self):
        return bool(self.leaving) or any(r.way for r in self.rules)

    def turned(self):
        """The same rules for a walk worked out from its end to its start."""
        return Guard(tuple(r.reverse() for r in self.rules), self.leaving, not self.back)

    def cuts(self, p, q):
        """Where a path must be divided so that each piece has one price."""
        length = math.dist(p, q)
        found = set()
        for rule in self.rules:
            if length and rule.near(p, q):
                for t, _ in rule.crossings(p, q):
                    if rule.kind == LINE or rule.id in self.leaving:
                        found.update((t - GAP/length, t + GAP/length))
                    else:
                        found.add(t)
        return sorted(t for t in found if 1e-6 < t < 1 - 1e-6)

    def toll(self, p, q):
        """Extra yards to charge for going straight from p to q, or None when it is closed."""
        total = 0
        for rule in self.rules:
            if rule.near(p, q):
                extra = self.charge(rule, p, q)
                if extra is None:
                    return None
                total += extra
        return total

    def charge(self, rule, p, q):
        hits = rule.crossings(p, q)
        if rule.kind == LINE:
            # q on the left means it was crossed from right to left.
            count = sum(1 for _, side in hits if rule.way in (0, -side))
            return None if count and rule.strength == BLOCK else count*ACROSS.get(rule.strength, 0)
        marks = [0, *sorted(t for t, _ in hits), 1]
        # A path cut at the edge of an area can touch it by a rounding error.
        parts = [(t-s, rule.holds(tuple(a + (s+t)/2*(b-a) for a, b in zip(p, q))))
                 for s, t in zip(marks, marks[1:]) if t-s > 1e-6]
        inside = [held for _, held in parts]
        if rule.strength == BLOCK:
            if rule.id not in self.leaving:
                return None if any(inside) else 0
            closed = (True, False) if self.back else (False, True)
            if closed in zip(inside, inside[1:]):
                return None
        return sum(part for part, held in parts if held) * math.dist(p, q) * INSIDE.get(rule.strength, INSIDE[STRONG])

    def along(self, path):
        """The toll of a whole walk, or None when part of it is closed."""
        tolls = [self.toll(a, b) for a, b in zip(path, path[1:])]
        return None if None in tolls else sum(tolls)

    def closing(self, point):
        """The Do not cross areas a point is in, apart from the ones being left."""
        return [r for r in self.rules if r.strength == BLOCK and r.id not in self.leaving and r.holds(point)]

    def met(self, path):
        """The rules a walk runs into, in the order they were drawn."""
        single = [replace(self, rules=(r,)) for r in self.rules]
        return [g.rules[0] for g in single if g.along(path) != 0]


def split(xs, ys, edges, guard):
    """A walking network with every path priced or closed by the guard.

    Old points keep their numbers. An edge is (a, b, yards, cost, flags): flag 4 is open from
    a to b and 8 from b to a."""
    xs, ys, result = list(xs), list(ys), []
    for edge in edges:
        a, b, length, cost, flags = edge
        p, q = (xs[a], ys[a]), (xs[b], ys[b])
        if not any(rule.near(p, q) for rule in guard.rules):
            result.append(edge)
            continue
        marks, nodes = [0, *guard.cuts(p, q), 1], [a]
        for t in marks[1:-1]:
            nodes.append(len(xs))
            xs.append(p[0] + t*(q[0]-p[0]))
            ys.append(p[1] + t*(q[1]-p[1]))
        nodes.append(b)
        for i, (s, t) in enumerate(zip(marks, marks[1:])):
            result.extend(priced(guard, [(xs[n], ys[n]) for n in nodes[i:i+2]], nodes[i:i+2],
                                 (length*(t-s), cost*(t-s), flags)))
    return xs, ys, result


def priced(guard, spots, nodes, edge):
    """One piece as one edge, or two when its directions cost different amounts."""
    length, cost, flags = edge
    there, back = guard.toll(*spots), guard.toll(*reversed(spots))
    there = there if flags & 4 else None
    back = back if flags & 8 else None
    if there == back:
        return [] if there is None else [(*nodes, length, cost + there, flags)]
    return [(*nodes, length, cost + toll, flags & ~shut) for toll, shut in ((there, 8), (back, 4)) if toll is not None]
