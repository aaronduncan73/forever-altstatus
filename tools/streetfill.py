"""Streets from positions the recorder noted without a trail running.

They are a dozen yards or more apart, so they show where someone went but not how close they
kept to a corner. Recorded trails always come first. After them the surest steps are used
first, and a step is left out when the streets so far already lead from one end of it to the
other. More walks therefore replace rough steps with better ones, and a trail replaces them all.
"""
from collections import defaultdict
import heapq
import math

SNAP = 2
MEET = 3            # yards from a street at which someone is taken to be on it
DETOUR = 1.4        # a step is known when the streets are at most this much longer,
SPARE = 4           # give or take a few yards
FARTHEST = 32       # yards in one step. The recorder notes a position well before that
LONGEST = 600       # tenths of a second in one step. Nobody strays far without a new position
STRAY = 30          # yards of streets that lead nowhere else and aren't worth keeping
PIECE = 18
CELL = 20


def project(p, a, b):
    x, y = b[0]-a[0], b[1]-a[1]
    t = ((p[0]-a[0])*x + (p[1]-a[1])*y) / max(x*x+y*y, 1e-12)
    t = min(1, max(0, t))
    return a[0]+t*x, a[1]+t*y


def cross(a, b, c, d):
    x, y = b[0]-a[0], b[1]-a[1]
    u, v = d[0]-c[0], d[1]-c[1]
    det = x*v-y*u
    if abs(det) < 1e-9:
        return None
    t = ((c[0]-a[0])*v - (c[1]-a[1])*u)/det
    s = ((c[0]-a[0])*y - (c[1]-a[1])*x)/det
    if 0 <= t <= 1 and 0 <= s <= 1:
        return a[0]+t*x, a[1]+t*y
    return None


def bend(length, tenths, speed):
    """How far, in yards, the way between two positions can have strayed from a straight line."""
    walked = max(length, speed*tenths/10)
    return math.sqrt(walked*walked - length*length)/2


def step(previous, current, speed):
    """(bend, start, end) between two positions that follow each other, or None."""
    (t, mid, p), (now, zone, q) = previous, current
    length = math.dist(p, q)
    if mid != zone or not 0 < now-t <= LONGEST or not 0 < length <= min(FARTHEST, 2.5 + 1.2*(now-t)):
        return None
    return bend(length, now-t, speed), p, q


class Streets:
    """A street map that can be added to: points, and the length of the way between neighbours."""

    def __init__(self, points=(), edges=()):
        self.points, self.ways = list(points), defaultdict(dict)
        self.grid = defaultdict(set)
        for a, b in edges:
            self.join(a, b)

    def cells(self, a, b, margin=0):
        (left, right), (low, high) = sorted((a[0], b[0])), sorted((a[1], b[1]))
        for x in range(math.floor((left-margin)/CELL), math.floor((right+margin)/CELL)+1):
            for y in range(math.floor((low-margin)/CELL), math.floor((high+margin)/CELL)+1):
                yield x, y

    def near(self, a, b, margin=0):
        return sorted(set().union(*(self.grid.get(cell, ()) for cell in self.cells(a, b, margin))))

    def join(self, a, b):
        if a != b:
            p, q = self.points[a], self.points[b]
            self.ways[a][b] = self.ways[b][a] = math.dist(p, q)
            for cell in self.cells(p, q):
                self.grid[cell].add((min(a, b), max(a, b)))

    def part(self, a, b):
        del self.ways[a][b], self.ways[b][a]
        for cell in self.cells(self.points[a], self.points[b]):
            self.grid[cell].discard((min(a, b), max(a, b)))

    def beside(self, p, reach):
        """(distance, spot on the street, street) of the nearest street in reach, or None."""
        found = []
        for a, b in self.near(p, p, reach):
            foot = project(p, self.points[a], self.points[b])
            found.append((math.dist(p, foot), foot, (a, b)))
        best = min(found, default=None)
        return best if best and best[0] <= reach else None

    def split(self, street, spot):
        """The point at a spot on a street, which is made if there is none."""
        for end in street:
            if math.dist(self.points[end], spot) <= .5:
                return end
        self.points.append(spot)
        self.part(*street)
        for end in street:
            self.join(end, len(self.points)-1)
        return len(self.points)-1

    def point(self, p):
        """The point for a position: on a street that runs through it, or a new one."""
        found = self.beside(p, SNAP)
        if found:
            return self.split(found[2], found[1])
        self.points.append(p)
        return len(self.points)-1

    def yards(self, start, end, most):
        """How far apart two finds of `beside` are along the streets, if at most that far."""
        ends = {i: math.dist(end[1], self.points[i]) for i in end[2]}
        best = math.dist(start[1], end[1]) if start[2] == end[2] else math.inf
        todo = [(math.dist(start[1], self.points[i]), i) for i in start[2]]
        heapq.heapify(todo)
        done = set()
        while todo:
            length, i = heapq.heappop(todo)
            if length >= min(best, most):
                break
            if i in done:
                continue
            done.add(i)
            best = min(best, length + ends.get(i, math.inf))
            for j, further in self.ways[i].items():
                heapq.heappush(todo, (length+further, j))
        return best

    def known(self, p, q):
        start, end = self.beside(p, MEET), self.beside(q, MEET)
        most = DETOUR*math.dist(p, q) + SPARE
        return bool(start and end) and self.yards(start, end, most) <= most

    def crossings(self, p, q):
        spots = []
        for a, b in self.near(p, q):
            spot = cross(p, q, self.points[a], self.points[b])
            if spot:
                spots.append(spot)
        return spots

    def add(self, p, q):
        """One step, joined to the streets it crosses and to those its ends lie on."""
        spots = [p, *self.crossings(p, q), q]
        count = math.ceil(math.dist(p, q)/PIECE)
        spots += [(p[0]+(q[0]-p[0])*i/count, p[1]+(q[1]-p[1])*i/count) for i in range(1, count)]
        beside = [(end, self.beside(end, MEET)) for end in (p, q)]
        nodes = [self.point(spot) for spot in sorted(set(spots), key=lambda s: math.dist(s, p))]
        for a, b in zip(nodes, nodes[1:]):
            self.join(a, b)
        for end, found in beside:
            if found and found[0] > SNAP:
                self.link(end, found[1])

    def link(self, end, spot):
        self.join(self.point(end), self.point(spot))

    def pieces(self):
        """The points of each part of the map that isn't connected to the rest."""
        left = {i for i, ways in self.ways.items() if ways}
        while left:
            todo, part = [left.pop()], set()
            while todo:
                i = todo.pop()
                part.add(i)
                new = left.intersection(self.ways[i])
                left -= new
                todo.extend(new)
            yield part

    def edges(self, trails=0):
        """Every street, without the short strays that hold none of the first `trails` points."""
        for part in list(self.pieces()):
            inside = {(a, b) for a in part for b in self.ways[a] if a < b}
            if min(part) < trails or sum(self.ways[a][b] for a, b in inside) >= STRAY:
                yield from inside


def fill(points, edges, steps):
    """(points, edges) of a street map with the steps it doesn't know yet, surest first."""
    result = Streets(points, edges)
    for _, p, q in sorted(steps):
        if not result.known(p, q):
            result.add(p, q)
    return result.points, set(result.edges(len(points)))
