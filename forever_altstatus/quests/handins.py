"""Quests that are worked on at one stop and handed in at another."""
import math

NEARBY = 20             # map percent: a hand-in this close to the work is part of the same stop
CELL = 20               # and those this close to each other are one trip
FAR = 4.5               # minutes for a way that leads farther, when nobody plans it: several quests share one


def _elsewhere(kind, spot, hub):
    if spot[0] != hub["zone_id"]:
        return True
    return kind == "end" and math.dist(spot[1:3], (hub["x"], hub["y"])) > NEARBY


def reckon(hub, estimate):
    """Begin with each quest of a stop by itself, and note what the ways cost that lead away from it, shared by those that go the same.
    Work in another zone counts there and back in its "minutes". A hand-in somewhere else makes it "later", with the way
    there in "onward". `estimate(place, hub)` gives minutes, or None where there is no way: such quests are left out."""
    trips = {}
    for quest in hub["quests"]:
        quest.update(minutes=quest["work"] + quest["way"], kills=quest["alone"], onward=0, later=taken_along(quest))
        for kind, spot in (quest["places"] or {}).items():
            if spot and _elsewhere(kind, spot, hub):
                key = kind, spot[0], round(spot[1] / CELL), round(spot[2] / CELL)
                trips.setdefault(key, []).append((quest, spot))
    here, lost = (hub["zone_id"], hub["x"], hub["y"]), set()
    for (kind, zone, *_cell), going in trips.items():
        _quest, spot = going[0]
        minutes = estimate(here, {"zone_id": zone, "x": spot[1], "y": spot[2]})
        for quest, _spot in going:
            if minutes is None:
                lost.add(quest["id"])
            elif kind == "do":
                quest["minutes"] += 2 * minutes / len(going)
            else:
                quest.update(onward=minutes / len(going), later=True)
    hub["quests"] = [quest for quest in hub["quests"] if quest["id"] not in lost]


def walk(places, estimate, logged=False, far=0.0):
    """Minutes between the places of one quest: from its giver to the work, and on to the hand-in. Half of them, because the other
    quests of a stop go the same ways: once those are known, rounds.share counts the whole walk in its place. `far` is for each way
    that leads too far off to be part of the stop. A route needs none of that: there it is left to `reckon`."""
    start, do, end = (places[kind] for kind in ("start", "do", "end"))
    last = do or (None if logged else start)
    ways = [(start, do, math.inf)] if start and do and not logged else []
    ways += [(last, end, NEARBY)] if last and end else []
    near = [(a, b) for a, b, most in ways if a[0] == b[0] and math.dist(a[1:3], b[1:3]) <= most]
    return sum(estimate(a, {"zone_id": b[0], "x": b[1], "y": b[2]}) or 0 for a, b in near) / 2 + far * (len(ways) - len(near))


def taken_along(quest):
    """Whether a stop only takes this quest, for a later one to work on."""
    return bool(quest.get("along"))


def carried(hub):
    """Whether something from an earlier stop of the route is handed in here."""
    return any(quest["carried"] for quest in hub["quests"])


def owing(found, turns):
    """-> (the minutes to keep for the farthest hand-in of what was done on the way, whether a stop can wait).
    A hand-in waits while there is work that is nearer, as long as the route has room for it afterwards."""
    due = [hub for hub in found if carried(hub)]
    nearest = min((hub["travel"] for hub in found if not carried(hub)), default=math.inf)

    def waits(hub):
        return carried(hub) and len(due) < turns and nearest < hub["travel"]
    return max((hub["travel"] + hub["minutes"] for hub in due), default=0), waits
