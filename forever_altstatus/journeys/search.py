"""Settle travel costs and turn the chosen path into directions."""
import heapq
from itertools import count

from .network import yards


def departures(graph, node, back):
    """A through-flight pays the departure overhead only once."""
    arriving_by_air = node in back and back[node][1]["kind"] == "fly"
    for dest, seconds, leg in graph.edges.get(node, ()):
        if arriving_by_air and leg["kind"] == "fly":
            seconds -= graph.rules.take_off
        yield dest, seconds, leg


def shortest(graph, all_stops=False):
    best = {"S": 0.0}
    back = {}
    order = count()
    heap = [(0.0, next(order), "S")]
    while heap:
        cost, _, node = heapq.heappop(heap)
        if node == "G" and not all_stops:
            break
        if cost > best[node]:
            continue
        for dest, seconds, leg in departures(graph, node, back):
            total = cost + seconds
            if total < best.get(dest, 1e18):
                best[dest], back[dest] = total, (node, leg)
                heapq.heappush(heap, (total, next(order), dest))
    return best, back


def steps(graph, back):
    result = []
    node = "G"
    while node != "S":
        prev, leg = back[node]
        result.append(dict(leg, src=prev, dst=node,
                           **{"from": graph.labels[prev], "to": graph.labels[node]},
                           start=graph.points[prev], end=graph.points[node]))
        node = prev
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
        last["to"], last["end"], last["dst"] = leg["to"], leg["end"], leg["dst"]
        last["yards"] += leg["yards"]
    if len(legs) <= 1:
        return legs
    return [leg for leg in legs if leg["kind"] != "walk"
            or leg["yards"] >= (1 if leg["dst"] == "G" else 80)]


def final_walk(graph, last):
    if last["kind"] != "walk" or not graph.fields.get("G"):
        return
    network = graph.nets[last["end"][0]]
    found = network.line(graph.fields["G"], last["start"][1:])
    if found and found[0] < yards(last["start"], last["end"]) * 4 + 400:
        last["yards"], last["path"] = found[0], found[1]


def street_walk(graph, leg):
    """Also draw the walk to a flight or dock when it touches recorded streets."""
    net = graph.nets.get(leg["start"][0])
    if not hasattr(net, "vicinity"):
        return
    start, end = leg["start"][1:], leg["end"][1:]
    if net.vicinity(start)[1] or net.vicinity(end)[1]:
        found = net.route(graph.side, start, end)
        if found and found[0] < yards(leg["start"], leg["end"])*4 + 400:
            leg["yards"], leg["path"] = found


def result(graph, known, docks, reach):
    best, back = shortest(graph, reach is not None)
    if reach is not None:
        # Service searches reuse the cost to every possible last walking origin.
        for node, cost in best.items():
            if node == "S" or node[0] in ("a", "f"):
                spot = graph.points[node]
                reach.setdefault(spot[0], []).append((spot, cost))
        return None
    if "G" not in back:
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
