"""Worker-side travel and map projections for one quest's remaining visits."""
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field

from forever_app.equipment import gearplan
from forever_app.maps import flighttimes, outdoor, travel, zoneart, zoneborders
from forever_altstatus.maps import towns
from forever_altstatus.maps.request import ZoneRequest
from forever_altstatus.quests import itinerary
from forever_altstatus.quests.destination import resolve


def position(point):
    mid, x, y = point
    return travel.to_world(mid, x / 100, y / 100)


def location(place):
    zone = outdoor.ZONES.get(place.map_id, (f"Map {place.map_id}",))[0]
    return f"{towns.named(zone, place.x, place.y)} · {place.x:.2f}, {place.y:.2f}" if place.point else "Coordinates unknown"


def duration(seconds):
    if seconds is None:
        return "time unknown"
    return travel.minutes(seconds) if seconds >= 60 else f"about {max(1, round(seconds))} s"


def leg_label(route, index, name):
    leg = route["legs"][index]
    mode = leg["kind"].title()
    end = name if leg.get("dst") == "G" else leg["to"]
    if leg["kind"] == "walk" and leg.get("dst") != "G":
        end = "next stop"
    return f"{index + 1}/{len(route['legs'])} · {mode} · {leg['from']} → {end}"


def objectives(facts):
    """Everything left to visit for the quest that comes next."""
    dest = resolve(*facts)
    places = {role: found for (quest, role), found in facts[2].items() if quest == dest.quest}
    return itinerary.outstanding(dest.role, places)


def summary(plan):
    """The whole trip in a line or two: [(text, good news?)]."""
    trip = plan.trip
    if len(trip.stops) < 2 and trip.complete or not trip.stops:
        return []
    count = f"{len(trip.stops)} stop" + "s" * (len(trip.stops) != 1)
    if trip.complete:
        lines = [(f"Whole quest · {duration(trip.seconds)} travelling · {count}", True)]
    else:
        known = "time unknown" if trip.seconds is None else duration(trip.seconds) + " travelling"
        if trip.seconds is not None and (trip.missing or trip.unresolved):
            known = "at least " + known
        lines = [(f"Partial trip · {known} · {count}", False)]
    if trip.approximate:
        lines.append(("Best route found. There are too many places to compare every order.", False))
    if plan.extra is not None and plan.extra >= 1:
        lines.append((f"Your choices add {duration(plan.extra)} to the recommended order.", False))
    elif trip is plan.recommended and plan.nearest and plan.saving >= 30:
        lines.append((f"{plan.nearest} is closer, but starting there makes the whole trip "
                      f"{duration(plan.saving)} longer.", False))
    return lines


class Walks:
    """A walking network that remembers the costs around each stop. A trip times
    the same few stops against each other many times."""

    def __init__(self, net):
        self.net, self.fields = net, {}

    def __getattr__(self, name):
        return getattr(self.net, name)

    def field(self, side, target, *, seeds=None):
        if seeds is not None:
            return self.net.field(side, target, seeds=seeds)
        key = side, tuple(target)
        if key not in self.fields:
            self.fields[key] = self.net.field(side, target)
        return self.fields[key]

    def route(self, side, start, target):
        field = self.field(side, target)
        return self.net.line(field, start) if field else None


class Cancelled(Exception):
    pass


@dataclass
class Choice:
    """Remember only navigation preferences on the drawer stack, never map images."""
    who: str
    wishes: itinerary.Wishes = itinerary.Wishes()
    preferred: tuple | None = None  # a place without coordinates, picked to fill it in
    start: str = ""
    leg: int = -1
    expanded: bool = False
    timed: tuple | None = None      # (travel inputs, legs already timed with them)


@dataclass
class Journey:
    addons: str
    row: dict
    origin: tuple | None
    taxi: tuple | None
    style: str
    walking: Callable = lambda addons, row: travel.walknets(addons)     # networks under the player's hazards
    hazards: tuple = ()             # and walked paths: a change to either means new timings
    legs: dict = field(default_factory=dict)
    label: str = ""
    om: object = None
    known: set | None = None
    plan: itinerary.Itinerary | None = None

    def reuse(self, choice):
        """Keep the timings of an earlier page while nothing that affects them has changed."""
        inputs = deepcopy((self.addons, self.row, self.taxi, self.hazards, flighttimes.stamp()))
        if choice.timed and choice.timed[0] == inputs:
            self.legs = choice.timed[1]
        choice.timed = inputs, self.legs

    def calculate(self, facts, start_name, wishes, cancelled):
        """Plan the rest of the quest. None when a newer request replaced this one."""
        self.om = travel.OpenMap(self.addons)
        self.side = 2 if self.row.get("race") in gearplan.HORDE_RACES else 1
        self.known = self.om.known_ids(self.taxi[0]) if self.taxi and self.om else None
        self.start = self.om.find(start_name) if start_name else self.origin
        self.label = start_name
        if self.start and not start_name:
            zone = outdoor.ZONES.get(zoneborders.zone_of(self.start) or 0, ("Saved position",))[0]
            self.label = self.om.place_name(self.start) or zone
        if not self.om:
            return self
        self.nets = self.walking(self.addons, self.row)
        return self.arrange(facts, wishes, cancelled)

    def arrange(self, facts, wishes, cancelled):
        """Apply the player's choices, timing only the legs not seen before."""
        nets = {c: Walks(net) for c, net in self.nets.items()}  # only for now: they grow to megabytes, and the page keeps self

        def legs(a, b, state):
            return self.ways(a, b, state, nets, cancelled)

        try:
            plan = itinerary.plan(objectives(facts), legs, None, (frozenset(), ()), wishes)
        except Cancelled:
            return None
        if cancelled.is_set():
            return None
        self.plan = plan
        return self

    def ways(self, a, b, state, nets, cancelled):
        """The quickest way, then the quickest without the ability it used, and so on.
        `state` is (abilities on cooldown, reagents spent) on this trip so far."""
        key = self.start_key if a is None else a.point, b.point, state
        if key in self.legs:
            return self.legs[key]
        origin = position(a.point) if a else self.start
        if not origin:
            return ()
        used, spent = state
        bags = dict(self.row.get("bags") or {})
        for item, count in spent:
            bags[item] = bags.get(item, 0) - count
        found, blocked = [], set(used)
        while True:
            if cancelled.is_set():
                raise Cancelled
            route = travel.plan(self.om, origin, position(b.point), self.side, self.row.get("level") or 1,
                                nets, a.name if a else self.label, known=self.known,
                                character=dict(self.row, bags=bags, used=blocked))
            if route is None:
                break
            cast = next((leg for leg in route["legs"] if leg["kind"] == "teleport"), None)
            found.append((route["seconds"], self.after(state, cast), route))
            if cast is None:
                break
            blocked = blocked | {cast["spell"]}
        self.legs[key] = tuple(found)
        return self.legs[key]

    @property
    def start_key(self):
        return "start", self.start

    @staticmethod
    def after(state, cast):
        if cast is None:
            return state
        used, spent = state
        if cast["cooldown"]:
            used = used | {cast["spell"]}
        total = dict(spent)
        for item, count in cast["reagents"]:
            total[item] = total.get(item, 0) + count
        return used, tuple(sorted(total.items()))

    @property
    def trip(self):
        return self.plan.trip if self.plan else itinerary.Trip()

    def select(self, facts, preferred=None):
        """The next visit of the planned trip, and the way there."""
        stop = self.trip.stops[0] if self.trip.stops else None
        dest = resolve(*facts, preferred)
        if preferred or not stop or stop.role != dest.role:
            return dest, None
        return resolve(*facts, stop.place.key), stop.route

    def picture(self, maps, place, leg, width, cache=None):
        """Show just this walk. For a transfer mark its arrival, never draw a walk across water."""
        mid, goal, label = place.map_id, position(place.point), place.name
        walk = {"preview": True, "legs": []}
        if leg:
            if leg.get("dst") != "G":
                goal = leg["end"]
                mid = zoneborders.zone_of(goal)
                label = leg["to"] if leg["kind"] != "walk" else "Next stop"
            if leg["kind"] == "walk":
                walk["legs"] = [leg]
        if mid not in outdoor.ZONES:
            return None
        known = None if self.known is None else frozenset(self.known)
        request = ZoneRequest(mid, width, self.style, frozenset(("route", "zones")), goal, label,
                              journey=walk, side=self.side, known=known)
        return zoneart.draw(request, zoneart.Sources(self.addons, self.om, maps, cache))
