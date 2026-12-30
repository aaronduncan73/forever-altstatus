"""Send the last walk of a journey through chosen points, or along the roads.

A journey is never changed: `follow` answers with a new one. Flights, boats and the
earlier legs stay as planned. Every piece of the walk has to be found on the walking
network, so an edit can fail but can never draw a line through a cliff.
"""
from copy import copy
from dataclasses import dataclass, replace
import math

ROAD = .85          # the network charges less than this for a yard of road
OFF_ROAD = 1.25     # what Prefer roads charges for the rest. A choice, never travel time
SNAP = 150          # how far a dropped point may be from a known path


class Problem(ValueError):
    """Why a change can't be made, in words for the player."""


@dataclass(frozen=True)
class Trip:
    """What the player chose for one walk. Points are world (X, Y), in walking order."""
    points: tuple = ()
    roads: bool = False

    def insert(self, index, point):
        return replace(self, points=(*self.points[:index], tuple(point), *self.points[index:]))

    def move(self, index, point):
        return replace(self, points=(*self.points[:index], tuple(point), *self.points[index+1:]))

    def remove(self, index):
        return replace(self, points=(*self.points[:index], *self.points[index+1:]))


@dataclass(frozen=True)
class Plan:
    """A trip that works: its journey, and one line for each piece between two points."""
    trip: Trip
    journey: dict
    pieces: tuple


def last_walk(journey):
    """The walk that can be edited, or None. A straight line without a path is a guess."""
    legs = (journey or {}).get("legs")
    walk = legs[-1] if legs else None
    return walk if walk and walk["kind"] == "walk" and walk.get("path") else None


def original(journey):
    return Plan(Trip(), journey, (tuple(map(tuple, last_walk(journey)["path"])),))


def _dearer(net, streets=None):
    """The same paths with a higher price off the road. City streets keep theirs."""
    result = copy(net)
    result.P = [price if cost <= length*ROAD or (streets is not None and e >= streets) else price + cost*(OFF_ROAD-1)
                for e, (price, cost, length) in enumerate(zip(net.P, net.C, net.L))]
    return result


def prefer_roads(net):
    base = getattr(net, "base", None)
    if base is None:
        return _dearer(net)
    result = copy(net)
    result.base = _dearer(base)
    if net.through:
        result.through = _dearer(net.through, len(base.A))
    return result


def nearest(net, side, point):
    """The closest spot on a street or path, or a Problem."""
    guard = getattr(net, "guard", None)
    closed = guard.closing(point) if guard else ()
    if closed:
        raise Problem(f"That point is inside “{closed[0].name}”, marked Do not cross.")
    streets = net.vicinity(point)[1] if hasattr(net, "vicinity") else ()
    hits = streets or getattr(net, "base", net).joins(side, *point, SNAP)
    if not hits:
        raise Problem("No known path near that point.")
    return tuple(hits[0][3:5])


def approach(net, side, point):
    """The closest spot beside a closed area that a walk can end at, or None. Never inside."""
    open_ground = copy(getattr(net, "base", net))
    open_ground.guard = None                    # measured from inside, where the rule closes everything
    for reach in (SNAP, 300, 900):
        for _, e, _, x, y in open_ground.joins(side, *point, reach):
            ends = [(open_ground.X[n], open_ground.Y[n]) for n in (open_ground.A[e], open_ground.B[e])]
            far = max(ends, key=lambda end: math.dist(end, point))
            step = min(1, 1/max(math.dist((x, y), far), 1e-9))      # off the border itself
            spot = x + (far[0]-x)*step, y + (far[1]-y)*step
            if not net.guard.closing(spot):
                return spot
    return None


class Editor:
    """Works out trips for one journey. It keeps the pieces it has already found, so
    moving one point leaves the rest of the walk as it was."""

    def __init__(self, journey, net, side):
        self.journey, self.net = journey, net
        self.side = side if side in (1, 2) else 3
        self.walk = last_walk(journey)
        self.roads = None
        self.found = {}

    def piece(self, roads, start, end):
        key = roads, start, end
        if key not in self.found:
            if roads and self.roads is None:
                self.roads = prefer_roads(self.net)
            found = (self.roads if roads else self.net).route(self.side, start, end)
            if found is None or found[0] > math.dist(start, end)*4 + 400:
                raise Problem(self.why(start, end))
            self.found[key] = found[0], tuple(map(tuple, found[1]))
        return self.found[key]

    def why(self, start, end):
        """Name the rule that closes the way, when there is one."""
        guard = getattr(self.net, "guard", None)
        free = guard and self.net.free.route(self.side, start, end)
        names = [f"“{r.name}”" for r in guard.met(free[1]) if r.strength == "block"] if free else ()
        return f"{names[0]} closes the way through that point." if names else "No way on foot was found through that point."

    def solve(self, trip):
        if trip == Trip():
            return original(self.journey)
        points = tuple(nearest(self.net, self.side, p) for p in trip.points)
        trip = replace(trip, points=points)
        stops = [tuple(self.walk["start"][1:]), *points, tuple(self.walk["end"][1:])]
        pieces = [self.piece(trip.roads, a, b) for a, b in zip(stops, stops[1:])]
        yards = sum(length for length, _ in pieces)
        path = [p for _, line in pieces for p in line]
        walk = dict(self.walk, yards=yards, path=path, seconds=yards/self.journey["speed"])
        legs = [*self.journey["legs"][:-1], walk]
        journey = dict(self.journey, legs=legs, seconds=sum(leg["seconds"] for leg in legs))
        return Plan(trip, journey, tuple(line for _, line in pieces))
