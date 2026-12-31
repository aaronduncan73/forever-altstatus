"""Settle travel costs and turn the chosen path into directions."""
import heapq
from itertools import count

from .network import by_street


def departures(graph, node, flying):
    """A through-flight pays the departure overhead only once."""
    for dest, seconds, leg in graph.edges.get(node, ()):
        if flying and leg["kind"] == "fly":
            seconds -= graph.rules.take_off
        yield dest, seconds, leg


def shortest(graph, all_stops=False):
    """The cheapest cost to each node, with how much of it is only what a cast has to save, and how each (node, arrived by
    air) was reached.

    Arriving by air can be the dearer way to a flight point and still the cheaper
    way through it, so both arrivals stay open until neither can win.
    A guessed walk waits on the heap at the least it can cost, and is measured when its
    turn comes. That never happens once the goal is reached for less."""
    start = "S", False
    costs, worth = {start: 0.0}, {start: 0}
    best, back = {}, {}
    order = count()
    heap = [(0.0, next(order), start, None)]

    def reached(state, dest, total, leg):
        arrival = dest, leg["kind"] == "fly"
        if total < costs.get(arrival, 1e18):
            costs[arrival], back[arrival], worth[arrival] = total, (state, leg), worth[state] + leg.get("worth", 0)
            heapq.heappush(heap, (total, next(order), arrival, None))

    while heap:
        cost, _, state, dest = heapq.heappop(heap)
        node, flying = state
        if dest:
            found = graph.walk(node, dest) if dest not in best else None
            if found:
                reached(state, dest, costs[state] + found[0], found[1])
            continue
        if cost > costs[state]:
            continue
        if node in best and not flying:
            continue  # already reached in the air for less, which leaves every option open
        best.setdefault(node, (cost, worth[state]))
        if node == "G" and not all_stops:
            break
        for dest, seconds, leg in departures(graph, node, flying):
            reached(state, dest, cost + seconds, leg)
        for dest, least in graph.guesses.get(node, ()):
            heapq.heappush(heap, (cost + least, next(order), state, dest))
    return best, back


def steps(graph, back):
    result = []
    state = "G", False
    while state[0] != "S":
        before, leg = back[state]
        prev, node = before[0], state[0]
        result.append(dict(leg, src=prev, dst=node,
                           **{"from": graph.labels[prev], "to": graph.labels[node]},
                           start=graph.points[prev], end=graph.points[node]))
        state = before
    return reversed(result)


def combine(path, take_off):
    """Collapse through-flights and consecutive walks on copies of the edges."""
    legs = []
    for leg in path:
        kind = leg["kind"]
        if not legs or kind not in ("fly", "walk") or legs[-1]["kind"] != kind:
            legs.append(leg)
            continue
        last = legs[-1]
        if kind == "fly":
            last["seconds"] += leg["seconds"] - take_off
            last["estimated"] |= leg["estimated"]
            last["via"] = last.get("via", []) + [last["to"]]
        elif "toll" in leg:
            last["toll"] = last.get("toll", 0) + leg["toll"]
        last["to"], last["end"], last["dst"] = leg["to"], leg["end"], leg["dst"]
        last["yards"] += leg["yards"]
    if len(legs) <= 1:
        return legs
    return [leg for leg in legs if leg["kind"] != "walk"
            or leg["yards"] >= (1 if leg["dst"] == "G" else 80)]


def draw(graph, leg, network, found):
    """Give a walk its path, and the places where it crosses water into another zone."""
    leg["yards"], leg["path"] = found
    if network.water and (crossings := network.water.crossings(found[1], lambda spot: graph.rules.zone_of((leg["end"][0], *spot)))):
        leg["water"] = crossings


def final_walk(graph, last):
    if last["kind"] != "walk" or not graph.fields.get("G"):
        return
    network = graph.nets[last["end"][0]]
    found = network.line(graph.fields["G"], last["start"][1:])
    if found and graph.rules.believable(last["start"], last["end"], found[0]):
        draw(graph, last, network, found)


def street_walk(graph, leg):
    """Also draw the walk to a flight or dock when it touches recorded streets, or when the player's rules bend it."""
    start, end = leg["start"], leg["end"]
    net = graph.nets.get(start[0])
    if net is None:
        return
    walk = graph.side, start[1:], end[1:]
    found = net.route(*walk) if net.guard else by_street(net, *walk)
    if found and graph.rules.believable(start, end, found[0]):
        draw(graph, leg, net, found)


def result(graph, known, docks, reach):
    best, back = shortest(graph, reach is not None)
    if reach is not None:
        # Service searches reuse the cost to every possible last walking origin.
        for node, (cost, worth) in best.items():
            if node == "S" or node[0] in ("a", "f"):
                spot = graph.points[node]
                reach.setdefault(spot[0], []).append((spot, cost, worth))
        return None
    if "G" not in best:
        return None
    legs = combine(steps(graph, back), graph.rules.take_off)
    final_walk(graph, legs[-1])
    for leg in legs:
        if leg["kind"] == "fly" and known is not None and leg["src"][1] not in known:
            leg["learn"] = True
        if leg["kind"] == "walk":
            if leg is not legs[-1]:
                street_walk(graph, leg)
            leg["seconds"] = leg["yards"] / graph.speed
    kinds = {("d", i): kind for i, (kind, *_rest) in enumerate(docks)}
    return {"legs": legs, "seconds": sum(leg["seconds"] for leg in legs),
            "speed": graph.speed, "kinds": kinds}
