"""The walk inside a stop: to everybody who gives a quest there, to where the quests are done, and back to hand them in.

A stop shows one place, but its quests can lie fifteen map percent around it, and their work farther still. By itself each quest counts
half the ways between its own places (handins.walk), for others go the same ways. Here the others are known, so the walk that takes them
all in is counted instead. On 48 hours of real play straight lines came nearest: whoever plays takes the first creature that is close."""
import math
from functools import cache
from itertools import pairwise

from .handins import taken_along

AGAIN = 2           # times that each quest is taken out of the finished round once more, and put back where it costs least


def places(quest, hub):
    """Where a quest leads in the zone of its stop, in the order it has to be: who gives it, the work, the hand-in."""
    spots = [quest["where"]]
    for kind, spot in (quest["places"] or {}).items():
        if spot and spot[0] == hub["zone_id"] and not (kind == "end" and quest["later"]):
            spots.append(tuple(spot[1:3]))
    return [spot for n, spot in enumerate(spots) if spot and (not n or spot != spots[n - 1])]


def _more(way, at, spot, cost):
    """How much longer a way gets with this place at that turn."""
    before = way[at - 1][0]
    return cost(before, spot) + (cost(spot, way[at][0]) - cost(before, way[at][0]) if at < len(way) else 0)


def _put(way, quest, spots, cost):
    """The same way with the places of one quest in it, one after the other, each where it makes the way longer by the least."""
    first = 1
    for number, spot in enumerate(spots):
        costs = [(_more(way, at, spot, cost), -at if number else at) for at in range(first, len(way) + 1)]
        at = abs(min(costs)[1])             # the last turn of several that are as good, for all but its first place
        way = [*way[:at], (spot, quest), *way[at:]]
        first = at + 1
    return way


def length(begin, quests, cost):
    """What a short round through the places of every quest costs, from `begin` on. `cost(place, place)`."""
    cost = cache(cost)

    def whole(way):
        return sum(cost(a, b) for (a, _), (b, _) in pairwise(way))

    def through(order):
        way = [(begin, None)]
        for quest in order:
            way = _put(way, quest, quests[quest], cost)
        for quest in order * AGAIN:
            way = min(way, _put([step for step in way if step[1] != quest], quest, quests[quest], cost), key=whole)
        return whole(way)
    order = sorted(range(len(quests)), key=lambda quest: sum(cost(a, b) for a, b in pairwise([begin, *quests[quest]])), reverse=True)
    return min(through(order), through(order[::-1]))


def walk(hub, estimate):
    """Minutes for the walk inside a stop. `estimate(place, hub)` gives those from one place to another."""
    zone = hub["zone_id"]
    quests = [spots for spots in (places(quest, hub) for quest in hub["quests"]) if spots]
    if not quests:
        return 0

    def cost(a, b):
        return 0 if a == b else estimate((zone, *a), {"zone_id": zone, "x": b[0], "y": b[1]}) or 0
    middle = hub["x"], hub["y"]
    begin = min((quest["where"] for quest in hub["quests"] if quest["where"]), key=lambda spot: math.dist(spot, middle), default=quests[0][0])
    return length(begin, quests, cost)


def share(hub, estimate, known):
    """Count the walk of a stop in the minutes of its quests, in the place of what each was given for it ("way"). The farther a quest
    leads by itself, the more of the walk is its own. `known`: the walks that were worked out before."""
    quests = hub["quests"]
    key = hub["zone_id"], frozenset((quest["id"], quest["status"], quest["ready"], quest["later"], taken_along(quest)) for quest in quests)
    if key not in known:
        known[key] = walk(hub, estimate)
    ways = sum(quest["way"] for quest in quests)
    more = known[key] - ways
    for quest in quests:
        quest["minutes"] += more * (quest["way"] / ways if ways else 1 / len(quests))
