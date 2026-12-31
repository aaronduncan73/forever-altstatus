"""Build one journey graph with explicit movement and transport rules."""
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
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
    flight_pace: float = 1      # a perk divides the time in the air, never the boarding
    town_radius: float = 1000   # two stops of one town: Stormwind's harbour is 884 yards from its flight master
    zone_of: Callable = lambda _spot: None

    def believable(self, start, end, distance):
        """Whether the network's way can be right. Within one zone a very long way means that a path is missing there.
        Between two zones it goes round the mountains."""
        return distance < yards(start, end) * 4 + 400 or self.zone_of(start) != self.zone_of(end)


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


def lasting(net):
    """The walking network itself. What one route remembers of its searches is wrapped around it, takes megabytes and has to
    go with the route, so whatever is kept for longer asks for this one."""
    return getattr(net, "net", net)


def by_street(net, side, start, end):
    """(yards, path) of a walk between two world spots that touches the known streets of a city, or None."""
    return _by_street(lasting(net), side, start, end)


@lru_cache(maxsize=500)
def _by_street(net, side, start, end):       # every journey asks for the same few
    known = hasattr(net, "vicinity") and (net.vicinity(start)[1] or net.vicinity(end)[1])
    return net.route(side, start, end) if known else None


class Nearby:
    """The stops within a short walk of a spot, in the order they were given.

    A dock is departure-only and an arrival is exit-only. A cell is as wide
    as the maximum walk, so a valid destination is at most one cell away.
    """

    def __init__(self, points, radius):
        self.points, self.radius = points, radius
        self.stops = [node for node in points if node not in ("S", "G")]
        self.cells = defaultdict(list)
        for index, node in enumerate(self.stops):
            if node[0] != "a":
                self.cells[cell(points[node], radius)].append(index)

    def of(self, spot, itself=None):
        for index in nearby(self.cells, *cell(spot, self.radius)):
            stop = self.stops[index]
            if stop != itself and yards(spot, self.points[stop]) < self.radius:
                yield stop


def transfers(points, radius):
    """Find short walks in adjacent cells. Retain insertion order on equal costs."""
    around = Nearby(points, radius)
    for src in around.stops:
        if src[0] != "d":
            for dst in around.of(points[src], src):
                yield src, dst


class Stops:
    """Flight points and docks, with the walks and rides between them. They are the same for every journey of one
    traveller, and take longer to put together than the quickest way takes to find: travel.plan keeps them."""

    def __init__(self, om, side, known, docks, speed, rules):
        self.docks, self.speed, self.rules = docks, speed, rules
        self.points, self.labels = {}, {}
        self.locations(om, side)
        self.around = Nearby(self.points, max(rules.transfer_radius, rules.town_radius))
        self.hops = [(a, b) for a, b in transfers(self.points, self.around.radius) if self.joined(b, self.labels[a], self.points[a])]
        self.rides = defaultdict(list)
        self.transport(om, side, known)
        self.edges = None, {}

    def between(self, graph):
        """The walks between stops, then the rides. They stay the same for as long as the walking networks do."""
        used = {continent: lasting(net) for continent, net in graph.nets.items()}
        if self.edges[0] != used:
            edges = defaultdict(list)
            for a, b in self.hops:
                if found := graph.walk(a, b):
                    edges[a].append((b, *found))
            for src, rides in self.rides.items():
                edges[src].extend(rides)
            self.edges = used, edges
        return self.edges[1]

    def joined(self, stop, town, spot):
        """Near enough to walk over, or another stop of the same town."""
        return self.labels[stop] == town or yards(spot, self.points[stop]) < self.rules.transfer_radius

    def locations(self, om, side):
        for nid, name, where, _f in om.flight_points(side):
            self.points["f", nid] = where
            self.labels["f", nid] = name
        for i, (_, route, here, there) in enumerate(self.docks):
            self.points["d", i] = here
            self.points["a", i] = there
            info = om.schedule.get((here, there), {})
            self.labels["d", i] = info.get("origin") or om.place_name(here) or route
            self.labels["a", i] = info.get("destination") or om.place_name(there) or route

    def transport(self, om, side, known):
        for frm, to, length, _line in om.paths:
            if known is not None and to not in known:
                continue
            if ("f", frm) in self.points and ("f", to) in self.points:
                duration, estimated = om.flight(frm, to, side) or (length / self.rules.flight_speed, True)
                seconds = duration / self.rules.flight_pace + self.rules.take_off
                self.rides["f", frm].append((("f", to), seconds,
                                             dict(kind="fly", yards=length, seconds=seconds, estimated=estimated)))
        for i, (kind, route, here, there) in enumerate(self.docks):
            if kind == "portal":
                load = next(p[3] for p in om.travel["portals"] if p[0] == route)
                leg = dict(kind=kind, route=route, seconds=load)
            else:
                leg = om.schedule.get((here, there), dict(kind=kind, route=route, seconds=self.rules.sailing_time))
            self.rides["d", i].append((("a", i), leg["seconds"], leg))


class Network:
    """The stops, with one journey's start and goal."""

    def __init__(self, start, goal, start_label, stops):
        self.stops = stops
        self.points = {"S": start, "G": goal, **stops.points}
        self.labels = {"S": start_label, "G": "the entrance", **stops.labels}
        self.speed = stops.speed
        self.rules = stops.rules
        self.edges = defaultdict(list)
        self.guesses = defaultdict(list)        # walks measured only when they could still be part of the way
        self.landings = []
        self.fields = {}
        self.free = {}      # the same without the player's rules, worked out when needed

    def add(self, src, dst, seconds, leg):
        self.edges[src].append((dst, seconds, leg))

    def casts(self, options, name_at):
        # Cast from the origin only. A landing cannot be used to chain casts. What a cast has to save is charged like time.
        start = self.points["S"]
        for i, (landing, cast) in enumerate(options, len(self.stops.docks)):
            if landing[0] == start[0] and yards(landing, start) < self.rules.arrival_radius:
                continue
            key = ("a", i)
            self.points[key] = landing
            self.labels[key] = name_at(landing)
            self.landings.append(key)
            self.add("S", key, cast["seconds"] + cast.get("worth", 0), cast)

    def walking(self, nets, side):
        self.nets = nets
        self.side = side if side in (1, 2) else 3
        for end in ("S", "G"):
            point = self.points[end]
            net = nets.get(point[0])
            if net is not None:
                if net.guard and end == "S":
                    net = net.outward           # its field is read from the start
                self.fields[end] = net.field(side if side in (1, 2) else 3, point[1:])
        start, goal = self.points["S"], self.points["G"]
        self.connect_endpoints(start, goal)
        for landing in self.landings:
            spot, town = self.points[landing], self.labels[landing]
            for stop in self.stops.around.of(spot):
                if self.stops.joined(stop, town, spot):
                    self.connect(landing, stop)
        for src, legs in self.stops.between(self).items():
            self.edges[src].extend(legs)

    def connect_endpoints(self, start, goal):
        for key, spot in self.points.items():
            if key in ("S", "G"):
                continue
            if spot[0] == start[0] and key[0] != "a":
                self.guess("S", key)
            if spot[0] == goal[0] and key[0] != "d":
                self.guess(key, "G")
        if start[0] == goal[0]:
            self.guess("S", "G")

    def connect(self, a, b):
        found = self.walk(a, b)
        if found:
            self.add(a, b, *found)

    def guess(self, a, b):
        """Measuring a walk to every stop of a continent takes most of a journey's time, and the way uses one or
        two of them. So note the least it can take, a straight line, and let the search ask for the rest."""
        net = self.nets.get(self.points[a][0])
        if net is None:
            self.connect(a, b)
        else:
            self.guesses[a].append((b, yards(self.points[a], self.points[b]) / self.speed))

    def leg(self, distance, toll):
        """(seconds, leg) of a walk. What is charged for dangerous ground is weighed here and never shown as time."""
        leg = {"kind": "walk", "yards": distance}
        return (distance + toll) / self.speed, dict(leg, toll=toll) if toll else leg

    def walk(self, a, b):
        """(seconds, leg) of a walk between two places, or None where the player's rules close it."""
        net = self.nets.get(self.points[a][0])
        if net is not None and net.guard:
            return self.guarded_walk(net, a, b)
        straight = yards(self.points[a], self.points[b])
        distance, toll = straight * self.rules.detour, 0
        end, other = (a, b) if a in self.fields else (b, a)
        field = self.fields.get(end)
        if end in self.fields and (straight > 150 or (field and field.get("hits"))):
            network = self.nets[self.points[end][0]]
            found = field and network.join(field, self.points[other][1:])
            if found and self.rules.believable(self.points[a], self.points[b], found[1]):
                distance, toll = found[1], found[4]
            elif straight > 1000:
                distance = straight * self.rules.off_network
        elif net is not None and end not in self.fields:
            found = by_street(net, self.side, self.points[a][1:], self.points[b][1:])
            if found and self.rules.believable(self.points[a], self.points[b], found[0]):
                distance = found[0]
        return self.leg(distance, toll)

    def guarded_walk(self, net, a, b):
        """A walk under the player's rules. Ground closed by a rule is never crossed on a guess."""
        start, end = self.points[a][1:], self.points[b][1:]
        straight = math.dist(start, end)
        toll = net.guard.toll(start, end)
        found = None
        if a in self.fields or b in self.fields:
            if straight > 150 or toll:
                found = (net.outward.line(self.fields[a], end) if a in self.fields and self.fields[a]
                         else net.line(self.fields[b], start) if self.fields.get(b) else None)
                if found and a in self.fields:
                    found = found[0], found[1][::-1]
        else:
            found = net.route(self.side, start, end) if toll != 0 else by_street(net, self.side, start, end)
        if found and self.rules.believable(self.points[a], self.points[b], found[0]):
            distance, toll = found[0], net.guard.along(found[1])
            if toll is not None and net.ground:
                toll += net.ground.along(found[1])
        elif toll is None or straight > 150 and self.closed(net, a, b):
            return None
        else:
            distance = straight * (self.rules.off_network if straight > 1000 else self.rules.detour)
        return None if toll is None else self.leg(distance, toll)

    def closed(self, net, a, b):
        """True when a rule is all that stops this walk."""
        end, other = (a, b) if a in self.fields else (b, a)
        if end not in self.fields:
            return False
        if end not in self.free:
            self.free[end] = net.free.field(self.side, self.points[end][1:])
        found = self.free[end] and net.free.join(self.free[end], self.points[other][1:])
        return bool(found and self.rules.believable(self.points[a], self.points[b], found[1]))
