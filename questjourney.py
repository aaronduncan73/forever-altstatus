"""Worker-side travel and map projections for one quest visit."""
from dataclasses import dataclass, field

import gearplan
import outdoor
import travel
import zoneart
from forever_altstatus.maps.request import ZoneRequest
from forever_altstatus.quests.destination import resolve


def position(point):
    mid, x, y = point
    return travel.to_world(mid, x / 100, y / 100)


def location(place):
    zone = outdoor.ZONES.get(place.map_id, (f"Map {place.map_id}",))[0]
    return f"{zone} · {place.x:.2f}, {place.y:.2f}" if place.point else "Coordinates unknown"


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


@dataclass
class Choice:
    """Remember only navigation preferences on the drawer stack, never map images."""
    who: str
    preferred: tuple | None = None
    start: str = ""
    leg: int = -1
    expanded: bool = False


@dataclass
class Journey:
    addons: str
    row: dict
    origin: tuple | None
    taxi: tuple | None
    style: str
    routes: dict = field(default_factory=dict)

    def calculate(self, destination, start_name, cancelled):
        self.om = travel.OpenMap(self.addons)
        self.side = 2 if self.row.get("race") in gearplan.HORDE_RACES else 1
        self.known = self.om.known_ids(self.taxi[0]) if self.taxi and self.om else None
        start = self.om.find(start_name) if start_name else self.origin
        self.label = start_name
        if start and not start_name:
            zone = outdoor.ZONES.get(travel.zone_at(*start), ("Saved position",))[0]
            self.label = self.om.place_name(start) or zone
        if not start or not self.om:
            return self
        nets = travel.walknets(self.addons)
        for place in destination.alternatives:
            if cancelled.is_set():
                return None
            if not place.point or place.point in self.routes:
                continue
            goal = position(place.point)
            route = travel.plan(self.om, start, goal, self.side, self.row.get("level") or 1,
                                nets, self.label, known=self.known, character=self.row)
            if route is not None:
                self.routes[place.point] = route
        return self

    def select(self, facts, preferred):
        seconds = {p: r["seconds"] for p, r in self.routes.items() if r.get("seconds") is not None}
        destination = resolve(*facts, preferred, seconds)
        route = self.routes.get(destination.place.point) if destination.place else None
        return destination, route

    def picture(self, maps, place, leg, width, cache=None):
        """Show just this walk. For a transfer mark its arrival, never draw a walk across water."""
        mid, goal, label = place.map_id, position(place.point), place.name
        walk = {"preview": True, "legs": []}
        if leg:
            if leg.get("dst") != "G":
                goal = leg["end"]
                mid = travel.zone_at(*goal)
                label = leg["to"] if leg["kind"] != "walk" else "Next stop"
            if leg["kind"] == "walk":
                walk["legs"] = [leg]
        if mid not in outdoor.ZONES:
            return None
        known = None if self.known is None else frozenset(self.known)
        request = ZoneRequest(mid, width, self.style, frozenset(("route", "zones")), goal, label,
                              journey=walk, side=self.side, known=known)
        return zoneart.draw(request, zoneart.Sources(self.addons, self.om, maps, cache))
