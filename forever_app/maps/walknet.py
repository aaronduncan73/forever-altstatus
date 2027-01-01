"""The walking network of the Forever Dungeon Journal: the known paths of a continent, and the best way along them.

The addon's file is read where it is installed. Nothing of it is copied. Places are world yards (X, Y), as in travel.py.
"""
from copy import copy
from functools import lru_cache
import heapq
import math
import re

from forever_altstatus.journeys import hazards, water
from forever_altstatus.turns import rest


SIX = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+-"      # the addon's letters for 0 to 63


class WalkNet:
    """The paths of one continent, or the streets of its cities.

    Edges are (a, b, length, cost, flags). Flag 1 / 2: Alliance / Horde may
    use it; 4: open from a towards b; 8: open from b towards a. Mirrors the
    addon's own Systems/WalkNet.lua: a field of costs from the target, joined
    from the player's spot by the nearest edges.

    C is what the addon charges for a path. P is what this character pays: T more where hostile creatures would notice them."""
    OFF = 1.5
    NEAR, FAR, BUCKET = 300, 900, 250
    guard = None        # hazards.Guard when the player's areas and barriers apply
    ground = None       # creatures.Ground when hostile creatures count
    water = None        # water.Water where the addon has a map of it

    def __init__(self, X, Y, edges):
        self.entries, self.open = {}, {}
        self.X, self.Y = X, Y
        self.A, self.B, self.L, self.C, self.F = [], [], [], [], []
        self.buckets = {}
        for a, b, length, cost, flags in edges:
            e = len(self.A)
            self.A.append(a); self.B.append(b)
            self.L.append(max(length, math.dist((X[a], Y[a]), (X[b], Y[b]))))       # the addon rounds
            self.C.append(cost); self.F.append(flags)
            for bx in range(int(min(X[a], X[b]) // self.BUCKET), int(max(X[a], X[b]) // self.BUCKET) + 1):
                for by in range(int(min(Y[a], Y[b]) // self.BUCKET), int(max(Y[a], Y[b]) // self.BUCKET) + 1):
                    self.buckets.setdefault((bx, by), []).append(e)
        self.P, self.T = self.C, [0] * len(self.C)

    def rebuilt(self, guard, turned=False):
        """The same paths with the guard's prices. `turned` swaps every direction."""
        flags = [f & 3 | (f & 4) << 1 | (f & 8) >> 1 for f in self.F] if turned else self.F
        result = WalkNet(*hazards.split(self.X, self.Y, zip(self.A, self.B, self.L, self.C, flags), guard))
        result.guard = guard
        result.water = self.water and self.water.over(result)
        return result

    def wary(self, ground, tolls=None):
        """The same paths, dearer where hostile creatures would notice the character."""
        result = copy(self)
        result.ground, result.T = ground, tolls or ground.tolls(self)
        result.P = [cost + toll if toll else cost for cost, toll in zip(self.C, result.T)]      # most stay the same number
        return result

    def approach(self, spot, joined, leaving):
        """What the straight line between a spot and the network costs extra; None when closed."""
        if not self.guard:
            return 0
        return self.guard.toll(spot, joined) if leaving else self.guard.toll(joined, spot)

    def open_joins(self, found, spot, leaving):
        """The joins the player's rules leave open, each with its extra cost."""
        for join in found:
            toll = self.approach(spot, join[3:], leaving)
            if toll is not None:
                yield *join, toll

    def joins(self, side, x, y, reach, leaving=False):
        X, Y = self.X, self.Y
        found, seen = [], set()
        for bx in range(int((x - reach) // self.BUCKET), int((x + reach) // self.BUCKET) + 1):
            for by in range(int((y - reach) // self.BUCKET), int((y + reach) // self.BUCKET) + 1):
                rest()
                for e in self.buckets.get((bx, by), ()):
                    if e in seen:
                        continue
                    seen.add(e)
                    if side != 3 and not self.F[e] & side:
                        continue
                    a, b = self.A[e], self.B[e]
                    dx, dy = X[b] - X[a], Y[b] - Y[a]
                    length2 = dx * dx + dy * dy
                    t = max(0.0, min(1.0, ((x - X[a]) * dx + (y - Y[a]) * dy) / length2)) if length2 else 0.0
                    qx, qy = X[a] + t * dx, Y[a] + t * dy
                    d = math.hypot(x - qx, y - qy)
                    if d <= reach:
                        found.append((d, e, t, qx, qy))
        found.sort()
        out, limit = [], None
        for j in found:
            if limit is not None and j[0] > limit:
                break
            if self.guard and self.approach((x, y), j[3:], leaving) is None:
                continue
            limit = limit if limit is not None else j[0] * 1.3 + 40
            out.append(j)
            if len(out) >= 12:
                break
        return out

    def _near(self, side, x, y, leaving=False):
        """The ways onto the network from a spot. Every journey asks this of the same flight
        points and docks, so remember them."""
        key = side, x, y, leaving
        found = self.entries.get(key)
        if found is None:
            if len(self.entries) >= 2000:
                self.entries.clear()
            found = (self.joins(side, x, y, self.NEAR, leaving)
                     or self.joins(side, x, y, self.FAR, leaving))
            self.entries[key] = found
        return found

    def leading(self, side):
        """{node: [(path to it, where that path comes from)]} of the paths this side may use."""
        found = self.open.get(side)
        if found is None:
            found = self.open[side] = {}
            for e, (a, b, flags) in enumerate(zip(self.A, self.B, self.F)):
                if side == 3 or flags & side:
                    if flags & 4:
                        found.setdefault(b, []).append((e, a))
                    if flags & 8:
                        found.setdefault(a, []).append((e, b))
        return found

    def field(self, side, target, *, seeds=None):
        """Costs from the nodes around target (X, Y) to it: a dict, or None when the target is
        off the network. `settle` carries it on for as far as somebody asks."""
        seeds = self._near(side, *target) if seeds is None else seeds
        if not seeds:
            return None
        A, B, L, P, T, F = self.A, self.B, self.L, self.P, self.T, self.F
        dist, nxt, enter = {}, {}, {}
        heap = []
        for d, e, t, qx, qy, toll in self.open_joins(seeds, target, False):
            for node, part, bit in ((A[e], t, 4), (B[e], 1 - t, 8)):
                if F[e] & bit:
                    cost = self.OFF * d + part * P[e] + toll
                    if node not in dist or cost < dist[node]:
                        dist[node], nxt[node] = cost, None
                        enter[node] = (qx, qy), d + part * L[e], part * T[e]
                        heapq.heappush(heap, (cost, node))
        return {"side": side, "target": target, "dist": dist, "next": nxt, "enter": enter, "heap": heap, "within": -1}

    def settle(self, field, nodes):
        """Carry a field on until these nodes have their cost, or everything has that can. Nodes leave the heap
        in the order of their costs, so what is within the last of them doesn't change any more."""
        heap, dist, nxt = field["heap"], field["dist"], field["next"]
        wanted = {node for node in nodes if dist.get(node, math.inf) > field["within"]}
        leading, P = self.leading(field["side"]), self.P
        while heap and wanted:
            rest()
            cost, u = heapq.heappop(heap)
            if cost > dist[u]:
                continue
            field["within"] = cost
            wanted.discard(u)
            for e, v in leading.get(u, ()):
                to = cost + P[e]
                if v not in dist or to < dist[v]:
                    dist[v], nxt[v] = to, e
                    heapq.heappush(heap, (to, v))

    def join(self, field, start, *, entries=None):
        """(cost, walking yards, first node, joined spot, yards charged for creatures) from start (X, Y)
        into a field, or None."""
        A, B, L, P, T, F = self.A, self.B, self.L, self.P, self.T, self.F
        dist, nxt = field["dist"], field["next"]
        best = None
        entries = self._near(field["side"], *start, leaving=True) if entries is None else entries
        ways = [(d, e, qx, qy, toll, node, part) for d, e, t, qx, qy, toll in self.open_joins(entries, start, True)
                for node, part, bit in ((A[e], t, 8), (B[e], 1 - t, 4)) if F[e] & bit]
        self.settle(field, {way[5] for way in ways})
        for d, e, qx, qy, toll, node, part in ways:
            if node in dist:
                cost = self.OFF * d + part * P[e] + dist[node] + toll
                if best is None or cost < best[0]:
                    best = cost, node, (qx, qy), d + part * L[e], part * T[e]
        if best is None:
            return None
        cost, first, joined, yards, risk = best
        node = first
        while (e := nxt[node]) is not None:
            yards += L[e]
            risk += T[e]
            node = A[e] + B[e] - node
        _, more, toll = field["enter"][node]
        return cost, yards + more, first, joined, risk + toll

    def line(self, field, start, *, entries=None):
        """(walking yards, [(X, Y), ...]) from start into a field, or None."""
        best = self.join(field, start, entries=entries)
        if best is None:
            return None
        _cost, yards, node, joined, _risk = best
        nxt = field["next"]
        points = [tuple(start), joined, (self.X[node], self.Y[node])]
        while (e := nxt[node]) is not None:
            node = self.A[e] + self.B[e] - node
            points.append((self.X[node], self.Y[node]))
        return yards, [*points, field["enter"][node][0], tuple(field["target"])]

    def route(self, side, start, target):
        """(walking yards, [(X, Y), ...]) from start to target (each (X, Y)),
        or None when either is off the network."""
        field = self.field(side, target)
        return self.line(field, start) if field else None


@lru_cache(maxsize=4)
def _guarded(net, guard):
    result = net.rebuilt(guard)
    result.free = net                   # to tell "closed by a rule" from "no path is known"
    result.outward = net.rebuilt(guard.turned(), turned=True) if guard.directed else result
    return result


def guarded(nets, guards):
    """Networks that keep to the player's rules: {continent: Guard}. The rest are untouched."""
    return {c: _guarded(net, guards[c]) if guards.get(c) and guards[c].rules else net for c, net in nets.items()}


def parse(text):
    """{continent: WalkNet} from the addon's Data/WalkNet.lua."""
    nets = {}
    body = text.partition("FDJ.WALKNET = {")[2].partition("\nFDJ.WALKGRIDS")[0]
    closed_text = text.partition("FDJ.WALKNET_CLOSED = {")[2].partition("\n}")[0]
    closed = {}
    for m in re.finditer(r"\[(\d+)\] = \{([^}]*)\}", closed_text):
        pairs = set()
        for a, b in re.findall(r'"(\d+) (\d+)"', m[2]):
            pairs.add((int(a), int(b)))
            pairs.add((int(b), int(a)))
        closed[int(m[1])] = pairs
    # Other fields can come before the two that are read: 3.0.15 has a mesh and its end.
    for m in re.finditer(r"\[(\d+)\] = \{[^{}]*?\bnodes = \{(.*?)\},\s*edges = \{(.*?)\},", body, re.S):
        c = int(m[1])
        numbers = [int(v) for v in re.findall(r"-?\d+", "".join(re.findall(r'"([^"]*)"', m[2])))]
        X = [None] + numbers[0::2]
        Y = [None] + numbers[1::2]
        values = [int(v) for v in re.findall(r"\d+", "".join(re.findall(r'"([^"]*)"', m[3])))]
        shut = closed.get(c, set())
        edges = []
        for i in range(0, len(values) - 4, 5):
            a, b, length, cost, flags = values[i:i + 5]
            if 0 < a < len(X) and 0 < b < len(X) and (a, b) not in shut:
                edges.append((a, b, length, cost, flags))
        nets[c] = WalkNet(X, Y, edges)
    for c, corner, rows in _wet(text):
        if c in nets:
            nets[c].water = water.Water(corner, rows, nets[c])
    return nets


def _wet(text):
    """(continent, corner, rows) of each map of the water. Every letter holds six squares."""
    body = text.partition("FDJ.WALKWATER = {")[2].partition("\n}\n")[0]
    for m in re.finditer(r"\[(\d+)\] = \{ x0 = (-?[\d.]+), y0 = (-?[\d.]+), rows = \{(.*?)\n    \} \}", body, re.S):
        rows = [sum(SIX.index(letter) << 6 * n for n, letter in enumerate(row)) for row in re.findall(r'"([\w+-]*)"', m[4])]
        yield int(m[1]), (float(m[2]), float(m[3])), rows
