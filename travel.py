"""Getting to a dungeon or raid entrance, and the landmarks to draw on the
outdoor map.

Everything is read at runtime from addons the player already has:
  * OpenMap (MIT): flight points and flight paths (Data/Forever/FlightData.lua),
    boats, zeppelins and instance entrances (Places.lua), and named subzones
    (Explore.lua).
  * ForeverDungeonJournal: its walking network (Data/WalkNet.lua), for the
    path from the last flight point or dock to the entrance.
Nothing from either addon is copied into this repository.

Coordinates are world yards (continent, X, Y) as the game and both addons use
them: X grows to the north, Y grows to the west.
"""
import heapq
import math
import re
from pathlib import Path

import outdoor

RUN = 7.0          # yards a second on foot
RIDE = 11.2        # on a 60% mount
MOUNT_LEVEL = 40
FLY = 30.0         # flight master's gryphons and wyverns
TAKE_OFF = 20      # seconds to talk to a flight master and take off
SAIL = 240         # seconds for a boat or zeppelin, waiting included
HEARTH = 10        # seconds to cast Hearthstone
DETOUR = 1.25      # roads and hills: walking is longer than a straight line
NEAR_STOP = 700    # a dock and a flight point this close are one stop
OFF_NETWORK = 2.5  # a long walk the walking network can't find: mountains or sea

_cache = {}


def _cached(path, build):
    """build(text) for a file, kept until the file changes."""
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return None
    hit = _cache.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    value = build(text)
    _cache[path] = (stamp, value)
    return value


# ---------------------------------------------------------------- positions

def to_world(map_id, x, y):
    """(continent, X, Y) for a spot (0..1) on a zone map, or None."""
    zone = outdoor.ZONES.get(map_id)
    if not zone or x is None or y is None:
        return None
    c, south, east, north, west = zone[1]
    return c, north - y * (north - south), west - x * (west - east)


def to_zone(map_id, c, X, Y):
    """(x, y) 0..1 of a world spot on a zone's map (may be outside 0..1)."""
    zc, south, east, north, west = outdoor.ZONES[map_id][1]
    return (west - Y) / (west - east), (north - X) / (north - south)


def zone_at(c, X, Y):
    """The smallest zone of ZONES holding a world spot, or None."""
    best = None
    for map_id, (_name, (zc, south, east, north, west)) in outdoor.ZONES.items():
        if zc == c and south <= X <= north and east <= Y <= west:
            area = (north - south) * (west - east)
            if best is None or area < best[0]:
                best = (area, map_id)
    return best and best[1]


def yards(a, b):
    return math.hypot(a[1] - b[1], a[2] - b[2])


def compass(a, b):
    """'north-east' and so on, from world spot a to b."""
    dx, dy = b[1] - a[1], a[2] - b[2]        # north, east
    if not dx and not dy:
        return ""
    angle = math.degrees(math.atan2(dy, dx)) % 360
    names = ("north", "north-east", "east", "south-east",
             "south", "south-west", "west", "north-west")
    return names[int((angle + 22.5) // 45) % 8]


# ---------------------------------------------------------------- OpenMap

_NUM = r"(-?\d+(?:\.\d+)?)"


def _flights(text):
    nodes, paths = {}, []
    head, _, tail = text.partition("paths = {")
    for m in re.finditer(r'\[(\d+)\] = \{ "([^"]*)", (\d+), %s, %s, (\d+)' % (_NUM, _NUM), head):
        nodes[int(m[1])] = (m[2], int(m[3]), float(m[4]), float(m[5]), int(m[6]))
    for m in re.finditer(r"\{ (\d+), (\d+), (\d+(?:\.\d+)?), \d+, \{([^}]*)\}", tail):
        points = [float(v) for v in m[4].replace(",", " ").split()]
        paths.append((int(m[1]), int(m[2]), float(m[3]),
                      list(zip(points[0::2], points[1::2]))))
    return nodes, paths


def _places(text):
    transports, instances = [], []
    for m in re.finditer(r'\{ "(boat|zeppelin|airship)", "([^"]*)", (\d+), %s, %s, (\d+), %s, %s \}'
                         % (_NUM, _NUM, _NUM, _NUM), text):
        transports.append((m[1], m[2], (int(m[3]), float(m[4]), float(m[5])),
                           (int(m[6]), float(m[7]), float(m[8]))))
    block = text.partition("instances = {")[2].partition("\n\t},")[0]
    for line in block.splitlines():
        m = re.match(r"\s*\{ (\d+|nil), %s, %s, \{(.*)\}(?:, map = (\d+))? \},?\s*$" % (_NUM, _NUM), line)
        if not m:
            continue
        if m[1] == "nil":
            spot = to_world(int(m[5] or 0), float(m[2]), float(m[3]))
        else:
            spot = (int(m[1]), float(m[2]), float(m[3]))
        if not spot:
            continue
        for inner in re.finditer(r'\{ \d+, "([^"]*)", (true|false), (\d+), (\d+) \}', m[4]):
            instances.append((inner[1], spot, inner[2] == "true", int(inner[3]), int(inner[4])))
    return transports, instances


def _explore(text):
    """[(name, map_id, (c, X, Y))] for each named piece of a zone map."""
    art_map = {}
    for m in re.finditer(r"\[\d+\] = \{ (\d+), (\d+) \}", text.partition("pieces = {")[0]):
        art_map[int(m[2])] = int(m[1])
    found = []
    art = None
    for line in text.partition("pieces = {")[2].splitlines():
        head = re.match(r"\s*\[(\d+)\] = \{\s*$", line)
        if head:
            art = int(head[1])
            continue
        m = re.match(r'\s*\["[^"]+"\] = \{ \d+, \{[^}]*\}, %s, %s,.*--\s*(.+?)\s*$' % (_NUM, _NUM), line)
        if m and art in art_map:
            spot = to_world(art_map[art], float(m[1]), float(m[2]))
            if spot:
                found.append((m[3], art_map[art], spot))
    return found


class OpenMap:
    """OpenMap's Forever data, or empty lists when it isn't installed."""

    def __init__(self, addons):
        base = Path(addons) / "OpenMap/Data/Forever" if addons else Path("/nonexistent")
        self.nodes, self.paths = _cached(base / "FlightData.lua", _flights) or ({}, [])
        self.transports, self.instances = _cached(base / "Places.lua", _places) or ([], [])
        self.subzones = _cached(base / "Explore.lua", _explore) or []

    def __bool__(self):
        return bool(self.nodes)

    def node_spot(self, nid):
        name, c, X, Y, _f = self.nodes[nid]
        return c, X, Y

    @staticmethod
    def short(name):
        return name.split(",")[0].strip()

    def flight_points(self, side=3):
        """[(id, short name, spot, factions)] usable by side (1 A, 2 H, 3 both)."""
        return [(nid, self.short(n[0]), (n[1], n[2], n[3]), n[4]) for nid, n in self.nodes.items()
                if n[4] & side and n[1] in (0, 1)]

    def find(self, name):
        """A world spot for a place name: a subzone or a flight point."""
        if not name:
            return None
        key = name.casefold()
        for sub, _map, spot in self.subzones:
            if sub.casefold() == key:
                return spot
        for nid, n in self.nodes.items():
            if self.short(n[0]).casefold() == key:
                return n[1], n[2], n[3]
        map_id = outdoor.zone_id(name)
        if map_id:
            return to_world(map_id, 0.5, 0.5)
        return None

    def place_name(self, spot, reach=450):
        """The nearest flight point or subzone name to a spot, or ''."""
        best = None
        for _nid, name, where, _f in self.flight_points():
            if where[0] == spot[0]:
                d = yards(where, spot)
                if d < reach and (best is None or d < best[0]):
                    best = (d, name)
        if best:
            return best[1]
        for name, _map, where in self.subzones:
            if where[0] == spot[0]:
                d = yards(where, spot)
                if d < reach and (best is None or d < best[0]):
                    best = (d, name)
        return best[1] if best else ""


# ---------------------------------------------------------------- WalkNet

class WalkNet:
    """ForeverDungeonJournal's walking network for one continent.

    Edges are (a, b, length, cost, flags). Flag 1 / 2: Alliance / Horde may
    use it; 4: open from a towards b; 8: open from b towards a. Mirrors the
    addon's own Systems/WalkNet.lua: a field of costs from the target, joined
    from the player's spot by the nearest edges."""
    OFF = 1.5
    NEAR, FAR, BUCKET = 300, 900, 250

    def __init__(self, X, Y, edges):
        self.X, self.Y = X, Y
        self.A, self.B, self.L, self.C, self.F = [], [], [], [], []
        self.at = {}
        self.buckets = {}
        for a, b, length, cost, flags in edges:
            e = len(self.A)
            self.A.append(a); self.B.append(b); self.L.append(length)
            self.C.append(cost); self.F.append(flags)
            self.at.setdefault(a, []).append(e)
            self.at.setdefault(b, []).append(e)
            for bx in range(int(min(X[a], X[b]) // self.BUCKET), int(max(X[a], X[b]) // self.BUCKET) + 1):
                for by in range(int(min(Y[a], Y[b]) // self.BUCKET), int(max(Y[a], Y[b]) // self.BUCKET) + 1):
                    self.buckets.setdefault((bx, by), []).append(e)

    def joins(self, side, x, y, reach):
        X, Y = self.X, self.Y
        found, seen = [], set()
        for bx in range(int((x - reach) // self.BUCKET), int((x + reach) // self.BUCKET) + 1):
            for by in range(int((y - reach) // self.BUCKET), int((y + reach) // self.BUCKET) + 1):
                for e in self.buckets.get((bx, by), ()):
                    if e in seen:
                        continue
                    seen.add(e)
                    if side != 3 and not self.F[e] & side:
                        continue
                    a, b = self.A[e], self.B[e]
                    dx, dy = X[b] - X[a], Y[b] - Y[a]
                    length2 = dx * dx + dy * dy
                    t = max(0.0, min(1.0, ((x - X[a]) * dx + (y - Y[a]) * dy) / length2)) if length2 else 0.0
                    qx, qy = X[a] + t * dx, Y[a] + t * dy
                    d = math.hypot(x - qx, y - qy)
                    if d <= reach:
                        found.append((d, e, t, qx, qy))
        found.sort()
        out, limit = [], None
        for j in found:
            if limit is not None and j[0] > limit:
                break
            limit = limit if limit is not None else j[0] * 1.3 + 40
            out.append(j)
            if len(out) >= 12:
                break
        return out

    def _near(self, side, x, y):
        return self.joins(side, x, y, self.NEAR) or self.joins(side, x, y, self.FAR)

    def field(self, side, target):
        """Costs from every node to target (X, Y): a dict, or None when the
        target is off the network."""
        tx, ty = target
        seeds = self._near(side, tx, ty)
        if not seeds:
            return None
        A, B, L, C, F = self.A, self.B, self.L, self.C, self.F
        dist, walk, nxt, enter = {}, {}, {}, {}
        heap = []
        for d, e, t, qx, qy in seeds:
            for node, part, bit in ((A[e], t, 4), (B[e], 1 - t, 8)):
                if F[e] & bit:
                    cost = self.OFF * d + part * C[e]
                    if node not in dist or cost < dist[node]:
                        dist[node], walk[node], nxt[node] = cost, d + part * L[e], None
                        enter[node] = (qx, qy)
                        heapq.heappush(heap, (cost, node))
        while heap:
            cost, u = heapq.heappop(heap)
            if cost > dist[u]:
                continue
            for e in self.at.get(u, ()):
                f = F[e]
                if side != 3 and not f & side:
                    continue
                if B[e] == u:
                    v, open_ = A[e], f & 4
                else:
                    v, open_ = B[e], f & 8
                if not open_:
                    continue
                to = cost + C[e]
                if v not in dist or to < dist[v]:
                    dist[v], walk[v], nxt[v] = to, walk[u] + L[e], u
                    heapq.heappush(heap, (to, v))
        return {"side": side, "target": target, "dist": dist, "walk": walk, "next": nxt, "enter": enter}

    def join(self, field, start):
        """(cost, walking yards, first node, joined spot) from start (X, Y)
        into a field, or None."""
        A, B, L, C, F = self.A, self.B, self.L, self.C, self.F
        dist, walk = field["dist"], field["walk"]
        best = None
        for d, e, t, qx, qy in self._near(field["side"], *start):
            for node, part, bit in ((A[e], t, 8), (B[e], 1 - t, 4)):
                if F[e] & bit and node in dist:
                    cost = self.OFF * d + part * C[e] + dist[node]
                    if best is None or cost < best[0]:
                        best = (cost, d + part * L[e] + walk[node], node, (qx, qy))
        return best

    def line(self, field, start):
        """(walking yards, [(X, Y), ...]) from start into a field, or None."""
        best = self.join(field, start)
        if best is None:
            return None
        _cost, total, node, joined = best
        nxt, enter = field["next"], field["enter"]
        points = [tuple(start), joined]
        while node is not None:
            points.append((self.X[node], self.Y[node]))
            if nxt[node] is None:
                points.append(enter[node])
            node = nxt[node]
        points.append(tuple(field["target"]))
        return total, points

    def route(self, side, start, target):
        """(walking yards, [(X, Y), ...]) from start to target (each (X, Y)),
        or None when either is off the network."""
        field = self.field(side, target)
        return self.line(field, start) if field else None


def _walknet(text):
    nets = {}
    body = text.partition("FDJ.WALKNET = {")[2].partition("\nFDJ.WALKGRIDS")[0]
    closed_text = text.partition("FDJ.WALKNET_CLOSED = {")[2].partition("\n}")[0]
    closed = {}
    for m in re.finditer(r"\[(\d+)\] = \{([^}]*)\}", closed_text):
        pairs = set()
        for a, b in re.findall(r'"(\d+) (\d+)"', m[2]):
            pairs.add((int(a), int(b)))
            pairs.add((int(b), int(a)))
        closed[int(m[1])] = pairs
    for m in re.finditer(r"\[(\d+)\] = \{\s*mesh = \d+,\s*nodes = \{(.*?)\},\s*edges = \{(.*?)\},", body, re.S):
        c = int(m[1])
        numbers = [int(v) for v in re.findall(r"-?\d+", "".join(re.findall(r'"([^"]*)"', m[2])))]
        X = [None] + numbers[0::2]
        Y = [None] + numbers[1::2]
        values = [int(v) for v in re.findall(r"\d+", "".join(re.findall(r'"([^"]*)"', m[3])))]
        shut = closed.get(c, set())
        edges = []
        for i in range(0, len(values) - 4, 5):
            a, b, length, cost, flags = values[i:i + 5]
            if 0 < a < len(X) and 0 < b < len(X) and (a, b) not in shut:
                edges.append((a, b, length, cost, flags))
        nets[c] = WalkNet(X, Y, edges)
    return nets


def walknets(addons):
    """{continent: WalkNet} from ForeverDungeonJournal, or {}."""
    if not addons:
        return {}
    return _cached(Path(addons) / "ForeverDungeonJournal/Data/WalkNet.lua", _walknet) or {}


# ---------------------------------------------------------------- journeys

def _usable_docks(om, side):
    """Transports a faction can sensibly take: not from or to a town whose
    flight point belongs only to the other faction."""
    hostile = [where for _nid, _name, where, f in om.flight_points()
               if side in (1, 2) and not f & side]
    friendly = [where for _nid, _name, where, f in om.flight_points(side)]

    def ok(spot):
        if spot[0] not in (0, 1):
            return False
        near_bad = min((yards(spot, h) for h in hostile if h[0] == spot[0]), default=1e9)
        near_good = min((yards(spot, g) for g in friendly if g[0] == spot[0]), default=1e9)
        return not (near_bad < 600 and near_bad < near_good)

    return [t for t in om.transports if ok(t[2]) and ok(t[3])]


def plan(om, start, goal, side=3, level=60, nets=None, start_label="your position"):
    """The quickest way from start to goal (each (continent, X, Y)), as a dict:
        legs: [{"kind": "walk"|"fly"|"boat"|"zeppelin"|"airship", "from", "to",
                "seconds", "yards", "path"?, "route"?}]
        seconds: total
    Assumes every flight point of the faction is known."""
    if not start or not goal:
        return None
    speed = RIDE if level >= MOUNT_LEVEL else RUN
    points = {"S": start, "G": goal}
    labels = {"S": start_label, "G": "the entrance"}
    for nid, name, where, _f in om.flight_points(side):
        points[("f", nid)] = where
        labels[("f", nid)] = name
    docks = _usable_docks(om, side)
    for i, (kind, route, here, there) in enumerate(docks):
        points[("d", i)] = here
        points[("a", i)] = there
        labels[("d", i)] = om.place_name(here) or route
        labels[("a", i)] = om.place_name(there) or route
    graph = {}

    def add(a, b, seconds, leg):
        graph.setdefault(a, []).append((b, seconds, leg))

    nets = nets or {}
    net_side = side if side in (1, 2) else 3
    fields = {}
    for end in ("S", "G"):
        net = nets.get(points[end][0])
        if net is not None:
            fields[end] = net.field(net_side, points[end][1:])

    def walk_leg(a, b):
        straight = yards(points[a], points[b])
        d = straight * DETOUR
        end, other = (a, b) if a in fields else (b, a)
        if end in fields and straight > 150:
            # Walking from other to end (the network's fields lead to their root).
            found = fields[end] and nets[points[end][0]].join(fields[end], points[other][1:])
            if found and found[1] < straight * 4 + 400:
                d = found[1]
            elif straight > 1000:
                d = straight * OFF_NETWORK     # mountains and water the network avoids
        return d / speed, {"kind": "walk", "yards": d}

    keys = list(points)
    for k in keys:
        if k in ("S", "G"):
            continue
        if points[k][0] == start[0] and k[0] != "a":
            add("S", k, *walk_leg("S", k))
        if points[k][0] == goal[0] and k[0] != "d":
            add(k, "G", *walk_leg(k, "G"))
    if start[0] == goal[0]:
        add("S", "G", *walk_leg("S", "G"))
    # Short walks between a flight point and a dock, or two docks in one harbour.
    stops = [k for k in keys if k not in ("S", "G")]
    for a in stops:
        for b in stops:
            if a != b and a[0] != "d" and b[0] != "a" and points[a][0] == points[b][0] \
                    and yards(points[a], points[b]) < NEAR_STOP:
                add(a, b, *walk_leg(a, b))
    for frm, to, length, line in om.paths:
        if ("f", frm) in points and ("f", to) in points:
            add(("f", frm), ("f", to), length / FLY + TAKE_OFF, {"kind": "fly", "yards": length})
    for i, (kind, route, _here, _there) in enumerate(docks):
        add(("d", i), ("a", i), SAIL, {"kind": kind, "route": route})
    best = {"S": 0.0}
    back = {}
    heap = [(0.0, 0, "S")]
    order = 1
    while heap:
        cost, _o, u = heapq.heappop(heap)
        if u == "G":
            break
        if cost > best.get(u, 1e18):
            continue
        for v, seconds, leg in graph.get(u, ()):
            # Taking off again straight after landing costs nothing extra.
            if leg["kind"] == "fly" and back.get(u, (None, {}))[1].get("kind") == "fly":
                seconds -= TAKE_OFF
            to = cost + seconds
            if to < best.get(v, 1e18):
                best[v], back[v] = to, (u, leg)
                heapq.heappush(heap, (to, order, v))
                order += 1
    if "G" not in back:
        return None
    steps = []
    node = "G"
    while node != "S":
        prev, leg = back[node]
        steps.append(dict(leg, src=prev, dst=node, **{"from": labels[prev], "to": labels[node]},
                          start=points[prev], end=points[node]))
        node = prev
    steps.reverse()
    # Join a run of flights into one: the flight master flies you straight on.
    legs = []
    for leg in steps:
        if legs and leg["kind"] == "fly" and legs[-1]["kind"] == "fly":
            legs[-1]["via"] = legs[-1].get("via", []) + [legs[-1]["to"]]
            legs[-1]["to"], legs[-1]["end"], legs[-1]["dst"] = leg["to"], leg["end"], leg["dst"]
            legs[-1]["yards"] += leg["yards"]
        elif legs and leg["kind"] == "walk" and legs[-1]["kind"] == "walk":
            legs[-1]["to"], legs[-1]["end"], legs[-1]["dst"] = leg["to"], leg["end"], leg["dst"]
            legs[-1]["yards"] += leg["yards"]
        else:
            legs.append(leg)
    legs = [leg for leg in legs if not (leg["kind"] == "walk" and leg["yards"] < 80
                                         and leg["dst"] != "G" and len(legs) > 1)]
    # The last walk follows the journal's walking network where it can.
    last = legs[-1]
    if last["kind"] == "walk" and fields.get("G"):
        found = nets[last["end"][0]].line(fields["G"], last["start"][1:])
        if found and found[0] < yards(last["start"], last["end"]) * 4 + 400:
            last["yards"], last["path"] = found[0], found[1]
    for leg in legs:
        if leg["kind"] == "walk":
            leg["seconds"] = leg["yards"] / speed
        elif leg["kind"] == "fly":
            leg["seconds"] = leg["yards"] / FLY + TAKE_OFF
        else:
            leg["seconds"] = SAIL
    kinds = {("d", i): kind for i, (kind, *_rest) in enumerate(docks)}
    return {"legs": legs, "seconds": sum(leg["seconds"] for leg in legs), "speed": speed,
            "kinds": kinds}


def minutes(seconds):
    m = max(1, round(seconds / 60))
    return "about %d min" % m


def describe(om, journey, goal_name):
    """Numbered sentences for a journey from plan()."""
    lines = []
    for leg in journey["legs"]:
        kind = leg["kind"]
        if kind == "fly":
            via = " (via %s)" % ", ".join(leg["via"]) if leg.get("via") else ""
            text = "Fly from %s to %s%s." % (leg["from"], leg["to"], via)
        elif kind in ("boat", "zeppelin", "airship"):
            text = "Take the %s from %s to %s (%s)." % (kind, leg["from"], leg["to"], leg["route"])
        else:
            towards = compass(leg["start"], leg["end"])
            if leg["dst"] == "G":
                dest = goal_name
            elif leg["dst"][0] == "d":
                dest = "the %s dock" % journey["kinds"].get(leg["dst"], "boat")
            elif leg["dst"][0] == "f":
                dest = "the %s flight master" % leg["to"]
            else:
                dest = leg["to"]
            src = leg["from"]
            passing = _passing(om, leg) if leg["dst"] == "G" else []
            how = "Follow the cyan path" if leg.get("path") else "Head"
            if leg["src"] == "S":
                text = "From %s, %s %s to %s" % (src, how.lower(), towards, dest)
            else:
                text = "At %s, %s %s to %s" % (src, how.lower(), towards, dest)
            text += " (about %s yards" % format(int(round(leg["yards"], -1)), ",")
            text += ", passing %s)." % " and ".join(passing) if passing else ")."
        lines.append("%s — %s" % (text, minutes(leg["seconds"])))
    return lines


def _passing(om, leg):
    """Subzones the final walk goes past, in order (at most three)."""
    c = leg["end"][0]
    line = leg.get("path") or [leg["start"][1:], leg["end"][1:]]
    pts = []
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        steps = max(1, int(math.hypot(bx - ax, by - ay) // 60))
        pts += [(ax + (bx - ax) * k / steps, ay + (by - ay) * k / steps) for k in range(steps)]
    names = []
    start_name = om.place_name(leg["start"], 300)
    for x, y in pts[len(pts) // 8: -max(1, len(pts) // 8)]:
        for name, _map, where in om.subzones:
            if where[0] == c and math.hypot(where[1] - x, where[2] - y) < 220 \
                    and name not in names and name != start_name \
                    and yards(where, leg["start"]) > 300:
                names.append(name)
    return names[:3]


# ---------------------------------------------------------------- drawing

FACTION_COLOUR = {1: "#5aa0ff", 2: "#ff5a4a", 3: "#7ddc6a"}


def _font(size, bold=False):
    from PIL import ImageFont
    names = (("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if bold
             else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"))
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def view_bounds(map_id, extra=(), margin=0.12):
    """(continent, south, east, north, west) around a zone, widened by a
    margin and to take in extra world spots on its continent."""
    c, south, east, north, west = outdoor.ZONES[map_id][1]
    for spot in extra:
        if spot and spot[0] == c:
            south, north = min(south, spot[1]), max(north, spot[1])
            east, west = min(east, spot[2]), max(west, spot[2])
    dx, dy = (north - south) * margin, (west - east) * margin
    return c, south - dx, east - dy, north + dx, west + dy


def focus(bounds, spots, big=7000, span=4500, margin=0.15):
    """A big zone's view narrowed to the spots that matter (the entrance and
    the walk to it), at least span yards across, kept inside bounds."""
    c, south, east, north, west = bounds
    if max(north - south, west - east) <= big:
        return bounds
    spots = [s for s in spots if s and s[0] == c]
    lo_x, hi_x = min(s[1] for s in spots), max(s[1] for s in spots)
    lo_y, hi_y = min(s[2] for s in spots), max(s[2] for s in spots)
    out = []
    for lo, hi, low_edge, high_edge in ((lo_x, hi_x, south, north), (lo_y, hi_y, east, west)):
        size = max(span, (hi - lo) * (1 + 2 * margin))
        mid = (lo + hi) / 2
        a, b = mid - size / 2, mid + size / 2
        if a < low_edge:
            a, b = low_edge, low_edge + size
        if b > high_edge:
            a, b = high_edge - size, high_edge
        out.append((max(a, low_edge), min(b, high_edge)))
    (s2, n2), (e2, w2) = out
    return c, s2, e2, n2, w2


def draw_map(addons, om, map_id, width, entrance=None, entrance_name="", journey=None, side=3):
    """The outdoor terrain around a zone with landmarks and the journey's
    final walk. Returns a PIL image or None without OpenMap's terrain."""
    extra = []
    walk = None
    if journey:
        last = journey["legs"][-1]
        if last["kind"] == "walk" and last["end"][0] == outdoor.ZONES[map_id][1][0]:
            walk = last
            extra.append(last["start"])
            extra += [(last["end"][0], x, y) for x, y in last.get("path", [])]
    if entrance:
        extra.append(entrance)
    bounds = view_bounds(map_id, extra)
    if entrance and entrance[0] == bounds[0]:
        bounds = focus(bounds, [entrance] + extra)
    image = outdoor.render_bounds(addons, bounds, width)
    if image is None:
        return None
    from PIL import ImageDraw
    c, south, east, north, west = bounds
    W, H = image.size

    def px(X, Y):
        return (west - Y) / (west - east) * W, (north - X) / (north - south) * H

    def inside(X, Y, pad=0):
        x, y = px(X, Y)
        return -pad <= x <= W + pad and -pad <= y <= H + pad

    # Darken a little so labels read on bright terrain.
    from PIL import Image
    sea = Image.new("RGBA", image.size, (8, 14, 11, 255))
    image = Image.alpha_composite(sea, image.convert("RGBA"))
    image = Image.alpha_composite(image, Image.new("RGBA", image.size, (0, 0, 0, 50)))
    draw = ImageDraw.Draw(image)
    small, normal, big = _font(11), _font(12, True), _font(15, True)
    taken = [(W - 30, 0, W, 44)]      # the north arrow

    def free(box):
        return all(box[2] < t[0] or box[0] > t[2] or box[3] < t[1] or box[1] > t[3] for t in taken)

    def label(x, y, text, font, fill, anchor="ls", force=False, stroke=2):
        box = draw.textbbox((x, y), text, font=font, anchor=anchor, stroke_width=stroke)
        if box[0] < 1:
            x += 1 - box[0]
        if box[2] > W - 1:
            x -= box[2] - (W - 1)
        if box[1] < 1:
            y += 1 - box[1]
        if box[3] > H - 1:
            y -= box[3] - (H - 1)
        box = draw.textbbox((x, y), text, font=font, anchor=anchor, stroke_width=stroke)
        if not force and not free(box):
            return False
        taken.append(box)
        draw.text((x, y), text, font=font, fill=fill, anchor=anchor,
                  stroke_width=stroke, stroke_fill="#000000")
        return True

    def beside(x, y, text, font, fill, gap=8, force=False):
        """A label to the right of a marker, else left, below or above."""
        for dx, dy, anchor in ((gap, 4, "ls"), (-gap, 4, "rs"), (0, gap + 10, "ms"), (0, -gap, "ms")):
            if label(x + dx, y + dy, text, font, fill, anchor):
                return True
        return force and label(x + gap, y + 4, text, font, fill, force=True)

    # The walk to the entrance.
    if walk:
        line = walk.get("path") or [walk["start"][1:], walk["end"][1:]]
        pts = [px(X, Y) for X, Y in line]
        draw.line(pts, fill="#000000", width=6, joint="curve")
        draw.line(pts, fill="#38e8ff", width=3, joint="curve")
        sx, sy = px(*walk["start"][1:])
        draw.ellipse((sx - 5, sy - 5, sx + 5, sy + 5), fill="#38e8ff", outline="black", width=2)
    # Entrance first: it must always show.
    if entrance and inside(*entrance[1:]):
        x, y = px(*entrance[1:])
        star = []
        for i in range(10):
            r = 9 if i % 2 == 0 else 4
            a = math.radians(i * 36)
            star.append((x + r * math.sin(a), y - r * math.cos(a)))
        draw.polygon(star, fill="#ffdc52", outline="#000000")
        taken.append((x - 9, y - 9, x + 9, y + 9))
        label(x + 11, y + 4, entrance_name or "Entrance", normal, "#ffdc52", force=True)
    # Flight points, the walk's start first.
    def first(spot):
        return not (walk and yards(spot, walk["start"]) < 80)
    for _nid, name, where, f in sorted(om.flight_points(), key=lambda p: first(p[2])):
        if where[0] != c or not inside(*where[1:]):
            continue
        x, y = px(*where[1:])
        colour = FACTION_COLOUR.get(f & 3 or 3, "#ffffff")
        if side in (1, 2) and not f & side:
            colour = "#9a9a9a"
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=colour, outline="black", width=1)
        taken.append((x - 4, y - 4, x + 4, y + 4))
        beside(x, y, name, small, colour, force=bool(walk) and yards(where, walk["start"]) < 80)
    # Boats and zeppelins.
    shown = set()
    for kind, route, here, there in sorted(om.transports, key=lambda t: first(t[2])):
        if here[0] != c or not inside(*here[1:]):
            continue
        key = (round(here[1], -1), round(here[2], -1))
        if key in shown:
            continue
        shown.add(key)
        x, y = px(*here[1:])
        draw.rectangle((x - 3, y - 3, x + 3, y + 3), fill="#e8e8e8", outline="black")
        where = om.place_name(there, 600) or (outdoor.ZONES.get(zone_at(*there), ("",))[0]
                                              if there[0] in (0, 1) else "Zephras Isle")
        text = "%s to %s" % (kind.capitalize(), where) if where else kind.capitalize()
        beside(x, y, text, small, "#e8e8e8", force=bool(walk) and yards(here, walk["start"]) < 80)
    # Other instance entrances.
    for name, where, raid, low, high in om.instances:
        if where[0] != c or not inside(*where[1:]) or (entrance and yards(where, entrance) < 120):
            continue
        x, y = px(*where[1:])
        draw.polygon([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], fill="#c58cff", outline="black")
        beside(x, y, name, small, "#d9b8ff")
    # Zone names, at the middle of their named places in view (zone maps'
    # rectangles overlap a lot, so their middles mislead): the zone shown first.
    order = sorted(outdoor.ZONES, key=lambda z: z != map_id)
    for zid in order:
        zname, (zc, zs, ze, zn, zw) = outdoor.ZONES[zid]
        if zc != c:
            continue
        spots = [where for _n, sub_map, where in om.subzones
                 if sub_map == zid and (zid == map_id or inside(*where[1:], -20))]
        if spots:
            X = sum(w[1] for w in spots) / len(spots)
            Y = sum(w[2] for w in spots) / len(spots)
        elif zid == map_id:
            X, Y = (zs + zn) / 2, (ze + zw) / 2
        else:
            continue
        if not inside(X, Y):
            continue
        x, y = px(X, Y)
        if zid == map_id:
            label(x, y, zname.upper(), big, "#ffe7a0", anchor="ms", force=True)
        else:
            label(x, y, zname, normal, "#f3c860", anchor="ms")
    # Named subzones, where there's room.
    for name, zid, where in om.subzones:
        if where[0] == c and inside(*where[1:], -10):
            x, y = px(*where[1:])
            label(x, y, name, small, "#ffffff", anchor="ms", stroke=2)
    # North arrow.
    draw.polygon([(W - 18, 8), (W - 24, 24), (W - 18, 20), (W - 12, 24)], fill="#ffffff", outline="black")
    draw.text((W - 18, 38), "N", font=normal, fill="#ffffff", anchor="ms", stroke_width=2, stroke_fill="black")
    return image
