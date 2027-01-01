"""Shared stop grouping for journeys, preparation and hearth suggestions."""
import math

from forever_altstatus.turns import rest
from .ranking import gives


def hubs(entries, radius):
    """Group quests into stops: per zone, each within HUB_RADIUS of the
    middle of its stop. Quests with no known place join their zone's
    biggest stop."""
    hubs, loose = [], []
    for e in sorted(entries, key=lambda e: -gives(e)):
        rest()
        if e["where"] is None:
            loose.append(e)
            continue
        x, y = e["where"]
        near = None
        for h in hubs:
            if h["zone_id"] == e["zone_id"] and \
                    math.hypot(h["x"] - x, h["y"] - y) <= radius:
                near = h
                break
        if near is None:
            hubs.append({"zone_id": e["zone_id"], "x": x, "y": y, "quests": [e]})
        else:
            near["quests"].append(e)
            n = len(near["quests"])
            near["x"] += (x - near["x"]) / n
            near["y"] += (y - near["y"]) / n
    for e in loose:
        same = [h for h in hubs if h["zone_id"] == e["zone_id"]]
        if same:
            max(same, key=lambda h: len(h["quests"]))["quests"].append(e)
        else:
            hubs.append({"zone_id": e["zone_id"], "x": 50.0, "y": 50.0,
                         "quests": [e]})
    return hubs


def settle(hub):
    """Move a chosen stop from the middle of its quests, where there may be nothing, to the
    quest place nearest it. "at" is that quest's name."""
    placed = [q for q in hub["quests"] if q["where"]]
    if placed:
        middle = hub["x"], hub["y"]
        nearest = min(placed, key=lambda q: math.dist(q["where"], middle))
        hub["x"], hub["y"] = nearest["where"]
        hub["at"] = nearest.get("name")
