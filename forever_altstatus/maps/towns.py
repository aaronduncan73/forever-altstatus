"""A city inside a zone, without a map of its own. The game's data only names the zone, so its edge is drawn here."""

# zone: (the city, its edge in percent of the zone's map). Dalaran's holds its people, shops and mailboxes in Questie's data, and
# leaves out the summoners and slaves outside.
EDGES = {"Alterac Mountains": ("Dalaran", ((8, 61), (10, 50.5), (14, 50.5), (17.5, 55), (20.5, 59.5), (22.5, 61.5), (24.3, 64),
                                           (24.3, 69.5), (23, 74), (22.3, 75.8), (14, 75.5), (10.5, 72.5), (8.3, 67)))}
NAMES = {"%s, %s" % (town, zone): zone for zone, (town, _edge) in EDGES.items()}


def inside(edge, x, y):
    """Whether a spot lies within the edge: a line from it to the east crosses that an odd number of times."""
    return sum((ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay)
               for (ax, ay), (bx, by) in zip(edge, edge[1:] + edge[:1])) % 2 == 1


def named(zone, x, y):
    """What to call a spot, x and y in percent: "Dalaran, Alterac Mountains" in the city, and the zone's own name elsewhere."""
    town, edge = EDGES.get(zone, ("", ()))
    return "%s, %s" % (town, zone) if town and None not in (x, y) and inside(edge, x, y) else zone
