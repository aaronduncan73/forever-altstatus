"""Validated, optional street overlays. All routing costs use the Journal's WalkNet."""
from collections import defaultdict
from copy import copy
from datetime import date
from functools import lru_cache
import json
import math
from pathlib import Path

from forever_app.maps import outdoor
from forever_app.program import folders

ROOT = Path(folders.PROGRAM) / "data/citystreets"
CAPITALS = range(1453, 1459)
REACH = 12      # yards from a street to a spot that is on it
SIDE = 40       # and to a shop or doorway beside it, if no Journal path is nearer
GATE = 24
DOOR = 5        # how close to a listed stop counts as that stop
TOUCH = 5       # inside the city, only where a Journal path runs along a street


def world(mid, x, y):
    _, south, east, north, west = outdoor.ZONES[mid][1]
    return north - y*(north-south), west - x*(west-east)


def inside(mid, point, margin=0):
    _, s, e, n, w = outdoor.ZONES[mid][1]
    x, y = point
    return s+margin <= x <= n-margin and e+margin <= y <= w-margin


def validate(doc, mid):
    if not isinstance(doc, dict) or set(doc)-{"doors"} != {"version", "map", "source_date", "nodes", "edges"}:
        raise ValueError("Invalid street fields")
    if (type(doc["version"]) is not int or doc["version"] != 1 or mid not in CAPITALS
            or type(doc["map"]) is not int or doc["map"] != mid or not isinstance(doc["source_date"], str)):
        raise ValueError("Invalid city header")
    if date.fromisoformat(doc["source_date"]).isoformat() != doc["source_date"]:
        raise ValueError("Use YYYY-MM-DD")
    nodes, edges, doors = doc["nodes"], doc["edges"], doc.get("doors", [])
    if not isinstance(nodes, list) or not isinstance(edges, list) or not edges:
        raise ValueError("Missing streets")
    if not isinstance(doors, list) or not all(isinstance(d, list) and len(d) == 2 for d in doors):
        raise ValueError("Invalid doors")
    for point in nodes + [p for door in doors for p in door]:
        if not isinstance(point, list) or len(point) != 2 or any(
                type(v) not in (int, float) or not 0 <= v <= 1 for v in point):
            raise ValueError("Invalid zone point")
    check_edges([world(mid, *p) for p in nodes], edges)
    return doc


def check_edges(points, edges):
    seen = set()
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 3:
            raise ValueError("Invalid street")
        a, b, length = edge
        if type(a) is not int or type(b) is not int or not 0 <= a < b < len(points) or (a, b) in seen:
            raise ValueError("Unknown, duplicate or reversed street")
        seen.add((a, b))
        if (type(length) not in (int, float) or not 0 < length <= 32
                or abs(math.dist(points[a], points[b])-length) > .02):
            raise ValueError("Invalid street length")
    if len({i for pair in seen for i in pair}) != len(points):
        raise ValueError("Unused street nodes")


def read(path):
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("Street file is too large")
    doc = validate(json.loads(path.read_text(encoding="utf-8-sig")), int(path.stem))
    if path.name != f"{doc['map']}.json":
        raise ValueError("Unexpected city filename")
    return doc


def gates(base, mid, points, offset):
    """Stitch near the map perimeter, and further in only where the two run together.
    Never bridge a central building."""
    cells = defaultdict(list)           # as wide as a gate, so that whatever is near enough is at most one cell away
    for j, (x, y) in enumerate(points):
        cells[x // GATE, y // GATE].append(j)
    for i in dict.fromkeys(node for path in zip(base.A, base.B) for node in path):
        p = base.X[i], base.Y[i]
        if not inside(mid, p, -GATE):
            continue
        column, row = p[0] // GATE, p[1] // GATE
        distance, k = min(((math.dist(p, points[j]), j) for x in (column-1, column, column+1) for y in (row-1, row, row+1)
                           for j in cells.get((x, y), ())), default=(math.inf, 0))
        if distance <= (TOUCH if inside(mid, p, 130) else GATE):
            yield i, offset+k, distance, distance, 15


class Overlay:
    """Select streets for covered pairs, the joined graph when one end is on a street
    and the original graph elsewhere."""

    guard = ground = None

    def __init__(self, base, docs, factory):
        self.base, self.factory = base, factory
        self.cities = [d["map"] for d in docs]
        self.doors = [(world(d["map"], *stop), world(d["map"], *way)) for d in docs for stop, way in d.get("doors", ())]
        x, y, edges, links = [], [], [], []
        for doc in docs:
            points = [world(doc["map"], *p) for p in doc["nodes"]]
            offset = len(x)
            links.extend(gates(base, doc["map"], points, len(base.X)+offset))
            x.extend(p[0] for p in points)
            y.extend(p[1] for p in points)
            edges.extend((a+offset, b+offset, d, d, 15) for a, b, d in doc["edges"])
        self.local = factory(x, y, edges)
        old = list(zip(base.A, base.B, base.L, base.C, base.F))
        n = len(base.X)
        shifted = [(a+n, b+n, d, c, f) for a, b, d, c, f in edges]
        self.through = factory(base.X+x, base.Y+y, old+shifted+links) if links else None

    @property
    def water(self):
        return self.base.water

    def rebuilt(self, guard, turned=False):
        """The same streets and paths, priced by the player's areas and barriers."""
        result = copy(self)
        result.guard = guard
        base, local = (net.rebuilt(guard, turned) for net in (self.base, self.local))
        result.base, result.local = base, local
        if self.through:
            old, shift = self.through, len(base.X)-len(self.base.X)
            first = len(self.base.A)+len(self.local.A)
            links = [(a, b+shift, d, c, f) for a, b, d, c, f in
                     zip(*(part[first:] for part in (old.A, old.B, old.L, old.C, old.F)))]
            streets = [(a+len(base.X), b+len(base.X), d, c, f)
                       for a, b, d, c, f in zip(local.A, local.B, local.L, local.C, local.F)]
            joined = self.factory(base.X+local.X, base.Y+local.Y, links).rebuilt(guard, turned)
            result.through = self.factory(joined.X, joined.Y, [
                *zip(base.A, base.B, base.L, base.C, base.F), *streets,
                *zip(joined.A, joined.B, joined.L, joined.C, joined.F)])
            result.through.guard = guard
        return result

    def wary(self, ground):
        """The same, with paths that are dearer where hostile creatures would notice the character. The streets are safe."""
        result = copy(self)
        result.ground, result.base = ground, self.base.wary(ground)
        if self.through:        # the paths come first in it
            tolls = result.base.T
            result.through = self.through.wary(ground, tolls + [0] * (len(self.through.A) - len(tolls)))
        return result

    def vicinity(self, point, leaving=False):
        city = next((mid for mid in self.cities if inside(mid, point)), None)
        if city is None:
            return None, []
        way = next((way for stop, way in self.doors if math.dist(stop, point) <= DOOR), None)
        if way:
            extra = math.dist(way, point)
            return city, [(d + extra, *rest) for d, *rest in self.local.joins(3, *way, REACH, leaving)[:1]]
        hits = self.local.joins(3, *point, SIDE, leaving)
        if hits and hits[0][0] > REACH:
            near = self.base._near(3, *point, leaving)
            if near and near[0][0] <= hits[0][0]:
                hits = []
        return city, [h for h in hits if h[0] <= hits[0][0]+.4]

    def field(self, side, target):
        city, hits = self.vicinity(target)
        return dict(side=side, target=target, city=city, hits=hits, fields={})

    def street_joins(self, graph, hits):
        offset = len(self.base.A) if graph is self.through else 0
        return [(d, e+offset, t, x, y) for d, e, t, x, y in hits]

    def attempt(self, graph, field, start, hits, line):
        side, target = field["side"], field["target"]
        if hits and field["hits"] and hits[0][1] == field["hits"][0][1]:
            a, b = hits[0], field["hits"][0]
            gap = math.dist(a[3:], b[3:])
            total = a[0] + gap + b[0]
            if line:
                return total, [tuple(start), a[3:], b[3:], tuple(target)]
            return total, total, None, a[3:], 0
        if graph not in field["fields"]:
            seeds = self.street_joins(graph, field["hits"]) or self.base._near(side, *target)
            field["fields"][graph] = graph.field(side, target, seeds=seeds)
        costs = field["fields"][graph]
        if not costs:
            return None
        entries = self.street_joins(graph, hits) or self.base._near(side, *start, True)
        return (graph.line if line else graph.join)(costs, start, entries=entries)

    def lookup(self, field, start, line):
        city, hits = self.vicinity(start, True)
        target = field["hits"]
        if hits and target and city == field["city"]:
            found = self.attempt(self.local, field, start, hits, line)
            if found:
                return found
        elif self.through and (hits or target):
            found = self.attempt(self.through, field, start, hits, line)
            if found:
                return found
        if self.base not in field["fields"]:
            field["fields"][self.base] = self.base.field(field["side"], field["target"])
        costs = field["fields"][self.base]
        if costs:
            return (self.base.line if line else self.base.join)(costs, start)
        return None

    def join(self, field, start):
        return self.lookup(field, start, False)

    def line(self, field, start):
        return self.lookup(field, start, True)

    def route(self, side, start, target):
        return self.line(self.field(side, target), start)


@lru_cache(maxsize=4)
def combine(base, files, factory):
    docs = []
    for path, _ in files:
        try:
            docs.append(read(path))
        except (OSError, ValueError, RecursionError, OverflowError):
            continue
    return Overlay(base or factory([None], [None], []), docs, factory) if docs else base


def roads(nets, continent):
    """Keep the existing background road layer independent of personal walks."""
    net = (nets or {}).get(continent)
    return getattr(net, "base", net)


def attach(nets, factory):
    if not ROOT.is_dir():
        return nets
    files = {}
    for mid in CAPITALS:
        path = ROOT / f"{mid}.json"
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            continue
        files.setdefault(outdoor.ZONES[mid][1][0], []).append((path, stamp))
    result = nets.copy()
    for continent, items in files.items():
        net = combine(nets.get(continent), tuple(items), factory)
        if net:
            result[continent] = net
    return result
