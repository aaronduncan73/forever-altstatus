"""Where a character is, for a route to start from."""
from forever_app.maps import outdoor
from forever_altstatus.maps import towns


def last_quest_time(events):
    # collect_journeys sorts observations oldest first.
    return next((e["Timestamp"] for e in reversed(events) if e.get("Event") == "Quest"), 0)


def estimated_origin(pos, events, zone, spot):
    """A newer known quest beats a stale logout zone. Keep pre-1.9 guesses otherwise."""
    if spot and (spot[0] == zone or (pos and last_quest_time(events) > pos["at"])):
        return spot[:3]
    if zone:
        return zone, None, None
    return spot[:3] if spot else None


def middle(place):
    """Where a journey starts from when only the zone is known: the middle of it."""
    return (place[0], 50.0, 50.0) if place and None in place[1:3] else place


def saved_origin(pos, events, zones, zx):
    """Return ((AreaTable ID, percent x, percent y), display name) or None."""
    if not pos:
        return None
    last = last_quest_time(events)
    if pos["at"] <= last:
        return None

    def point(record):
        mid = record["map"]
        if mid not in outdoor.ZONES:
            return None
        label = outdoor.ZONES[mid][0]
        # Prefer the actual parent over a sub-zone sharing its map.
        zone = zones.get(label)
        if not zone:
            zone = next((z for name, z in zones.items() if outdoor.zone_id(name) == mid), None)
        if zone:
            return (zone, record["x"] * 100, record["y"] * 100), towns.named(label, record["x"] * 100, record["y"] * 100)
        return None

    if not pos.get("instance"):
        return point(pos)
    doors = zx.entrance(pos["instance"]) if zx else []
    outside = pos.get("outside")
    old = point(outside) if outside else None
    if doors:
        door = doors[0]
        if old:
            z, x, y = old[0]
            door = min(doors, key=lambda p: (p[0] != z, (p[1]-x)**2 + (p[2]-y)**2 if p[0] == z else 0))
        return door, pos["instance"] + " entrance"
    # An old outdoor fix isn't evidence of the current instance entrance.
    return None
