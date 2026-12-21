"""Build one journey graph with explicit movement and transport rules."""
from collections import defaultdict
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class TravelRules:
    flight_speed: float
    take_off: float
    sailing_time: float
    detour: float
    transfer_radius: float
    arrival_radius: float
    off_network: float


def yards(a, b):
    return math.hypot(a[1] - b[1], a[2] - b[2])


def cell(spot, size):
    continent, x, y = spot
    return continent, math.floor(x / size), math.floor(y / size)


def nearby(cells, continent, x, y):
    candidates = []
    for i in range(x - 1, x + 2):
        for j in range(y - 1, y + 2):
            candidates.extend(cells.get((continent, i, j), ()))
    return sorted(candidates)


def transfers(points, radius):
    """Find short walks in adjacent cells. Retain insertion order on equal costs.

    A dock is departure-only and an arrival is exit-only. A cell is as wide
    as the maximum walk, so a valid destination is at most one cell away.
    """
    stops = [node for node in points if node not in ("S", "G")]
    cells = defaultdict(list)
    for index, node in enumerate(stops):
        if node[0] != "a":
            cells[cell(points[node], radius)].append(index)

    for src in stops:
        if src[0] == "d":
            continue
        continent, x, y = cell(points[src], radius)
        for index in nearby(cells, continent, x, y):
            dst = stops[index]
            if src != dst and yards(points[src], points[dst]) < radius:
                yield src, dst


class Network:
    def __init__(self, start, goal, start_label, speed, rules):
        self.points = {"S": start, "G": goal}
        self.labels = {"S": start_label, "G": "the entrance"}
        self.speed = speed
        self.rules = rules
        self.edges = defaultdict(list)
        self.fields = {}

    def add(self, src, dst, seconds, leg):
        self.edges[src].append((dst, seconds, leg))

    def locations(self, om, side, docks):
        for nid, name, where, _f in om.flight_points(side):
            self.points["f", nid] = where
            self.labels["f", nid] = name
        for i, (_, route, here, there) in enumerate(docks):
            self.points["d", i] = here
            self.points["a", i] = there
            info = om.schedule.get((here, there), {})
            self.labels["d", i] = info.get("origin") or om.place_name(here) or route
            self.labels["a", i] = info.get("destination") or om.place_name(there) or route

    def casts(self, options, offset, name_at):
        # Cast from the origin only. A landing cannot be used to chain casts.
        start = self.points["S"]
        for i, (landing, cast) in enumerate(options):
            if landing[0] == start[0] and yards(landing, start) < self.rules.arrival_radius:
                continue
            key = ("a", offset + i)
            self.points[key] = landing
            self.labels[key] = name_at(landing)
            self.add("S", key, cast["seconds"], cast)

    def walking(self, nets, side):
        self.nets = nets
        self.side = side if side in (1, 2) else 3
        for end in ("S", "G"):
            point = self.points[end]
            net = nets.get(point[0])
            if net is not None:
                self.fields[end] = net.field(side if side in (1, 2) else 3, point[1:])
        start, goal = self.points["S"], self.points["G"]
        self.connect_endpoints(start, goal)
        for a, b in transfers(self.points, self.rules.transfer_radius):
            self.walk(a, b)

    def connect_endpoints(self, start, goal):
        for key, spot in self.points.items():
            if key in ("S", "G"):
                continue
            if spot[0] == start[0] and key[0] != "a":
                self.walk("S", key)
            if spot[0] == goal[0] and key[0] != "d":
                self.walk(key, "G")
        if start[0] == goal[0]:
            self.walk("S", "G")

    def walk(self, a, b):
        straight = yards(self.points[a], self.points[b])
        distance = straight * self.rules.detour
        end, other = (a, b) if a in self.fields else (b, a)
        field = self.fields.get(end)
        if end in self.fields and (straight > 150 or (field and field.get("hits"))):
            network = self.nets[self.points[end][0]]
            found = field and network.join(field, self.points[other][1:])
            if found and found[1] < straight * 4 + 400:
                distance = found[1]
            elif straight > 1000:
                distance = straight * self.rules.off_network
        self.add(a, b, distance / self.speed, {"kind": "walk", "yards": distance})

    def transport(self, om, known, docks):
        for frm, to, length, _line in om.paths:
            if known is not None and to not in known:
                continue
            if ("f", frm) in self.points and ("f", to) in self.points:
                duration, estimated = om.times.get((frm, to), (length / self.rules.flight_speed, True))
                seconds = duration + self.rules.take_off
                self.add(("f", frm), ("f", to), seconds,
                         dict(kind="fly", yards=length, seconds=seconds, estimated=estimated))
        for i, (kind, route, here, there) in enumerate(docks):
            if kind == "portal":
                load = next(p[3] for p in om.travel["portals"] if p[0] == route)
                leg = dict(kind=kind, route=route, seconds=load)
            else:
                leg = om.schedule.get((here, there), dict(kind=kind, route=route, seconds=self.rules.sailing_time))
            self.add(("d", i), ("a", i), leg["seconds"], leg)
