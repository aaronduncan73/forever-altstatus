"""Getting to a dungeon or raid entrance, and the landmarks to draw on the
outdoor map.

Data sources:
  * OpenMap (MIT): flight points and flight paths (Data/Forever/FlightData.lua),
    boats, zeppelins and instance entrances (Places.lua), and named subzones
    (Explore.lua): an installed addon's copies, else the ones bundled in
    data/openmap.
  * ForeverDungeonJournal: its walking network (Data/WalkNet.lua), for the
    path from the last flight point or dock to the entrance.
  * Shortest Path Forever (optional): see data/shortestpath/NOTICE.txt.
Nothing of the Dungeon Journal is copied.

Coordinates are world yards (continent, X, Y) as the game and both addons use
them: X grows to the north, Y grows to the west.
"""
import heapq
import math
import re
from pathlib import Path

import journal
import outdoor
import shortestpath

RUN = 7.0          # yards a second on foot
RIDE = 11.2        # on a 60% mount
MOUNT_LEVEL = 40
FLY = 30.0         # flight master's gryphons and wyverns
TAKE_OFF = 20      # seconds to talk to a flight master and take off
SAIL = 240         # seconds for a boat or zeppelin, waiting included
HEARTH = 10        # seconds to cast Hearthstone
DETOUR = 1.25      # roads and hills: walking is longer than a straight line
NEAR_STOP = 700    # a dock and a flight point this close are one stop
ALREADY_THERE = 250  # a teleport landing this close to the start is no journey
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


_B64 = {ch: i for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")}


def outline(map_id, code):
    """OpenMap's outline code -> [[(c, X, Y), ...], ...] world loops. Each
    point is four base-64 characters: across, then down, each
    n / 4095 * 1.25 - 0.125 of the zone map; loops are split by spaces."""
    loops = []
    for part in code.split():
        points = []
        for i in range(0, len(part) - 3, 4):
            try:
                a = _B64[part[i]] * 64 + _B64[part[i + 1]]
                b = _B64[part[i + 2]] * 64 + _B64[part[i + 3]]
            except KeyError:
                break
            spot = to_world(map_id, a / 4095 * 1.25 - 0.125, b / 4095 * 1.25 - 0.125)
            if spot:
                points.append(spot)
        if len(points) >= 3:
            loops.append(points)
    return loops


def _explore(text):
    """[(name, map_id, (c, X, Y))] for each named piece of a zone map; the
    pieces' outlines are kept in _OUTLINES[(map_id, name)]."""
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
        m = re.match(r'\s*\["[^"]+"\] = \{ \d+, \{[^}]*\}, %s, %s,(?: "([^"]*)")?.*--\s*(.+?)\s*$'
                     % (_NUM, _NUM), line)
        if m and art in art_map:
            spot = to_world(art_map[art], float(m[1]), float(m[2]))
            if spot:
                found.append((m[4], art_map[art], spot))
                if m[3]:
                    _OUTLINES[(art_map[art], m[4])] = m[3]
    return found


_OUTLINES = {}


def _bundled():
    """data/openmap beside the program (beside the .exe when built)."""
    import sys
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return here / "data" / "openmap"


BUNDLED = _bundled()


def parked(row, position, subzones):
    """Return a readable location and a separate parent-first sort key."""
    place = (row.get("zone") or row.get("bind") or "").strip()
    key = place.casefold().replace("’", "'")
    known = {"lion's pride inn": (1429, "Goldshire"), "trade district": (1453, "")}
    hint, town = known.get(key, (None, ""))
    candidates = {mid for name, mid, _ in subzones if name.casefold().replace("’", "'") == key}
    if hint:
        candidates.add(hint)
    pos = position or {}
    mid = pos.get("map") if not pos.get("instance") else None
    recorded = outdoor.zone_id(row.get("parent_zone"))
    if mid in outdoor.ZONES and pos.get("at", 0) > row.get("zone_at", row.get("logout", 0)):
        parent = mid
        if (candidates and mid not in candidates) or (not row.get("zone") or
                (not row.get("subzone") and recorded and recorded != mid)):
            place = ""
    elif recorded in candidates or not candidates and recorded:
        parent = recorded
    elif mid in candidates:
        parent = mid
    else:
        parent = next(iter(candidates)) if len(candidates) == 1 else None
    zone = "Stormwind" if parent == 1453 else outdoor.ZONES.get(parent, ("",))[0]
    if parent == 1453 and key == "stormwind city":
        place = zone
    parts = [place]
    if town and parent == hint:
        parts.append(town)
    if zone and zone.casefold() != place.casefold():
        parts.append(zone)
    return ", ".join(filter(None, parts)), ((zone or place).casefold(), place.casefold())


class OpenMap:
    """OpenMap's Forever data: an installed OpenMap addon's when there is one
    (it may be newer), else the copy bundled in data/openmap (MIT)."""

    def __init__(self, addons, bundled=None):
        installed = Path(addons) / "OpenMap/Data/Forever" if addons else None
        if installed is not None and (installed / "FlightData.lua").is_file():
            base = installed
        else:
            base = BUNDLED if bundled is None else Path(bundled)
        self.source = base
        self.travel = shortestpath.load(addons)
        self.times = {(a, b): (seconds, estimate)
                      for a, b, seconds, estimate in self.travel.get("taxi", ())}
        self.nodes, self.paths = _cached(base / "FlightData.lua", _flights) or ({}, [])
        self.transports, self.instances = _cached(base / "Places.lua", _places) or ([], [])
        self.subzones = _cached(base / "Explore.lua", _explore) or []
        # Only overlay Forever stops on a compatible OpenMap network.
        # A missing or unrelated map must not gain phantom connections.
        if not any((a, b) in self.times for a, b, _, _ in self.paths):
            self.travel, self.times = {}, {}
        self.schedule = _timetable(self)
        self.transports = _stops(self, self.transports)
        self.docks = {}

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

    def known_ids(self, known):
        """The node IDs a character knows, from the companion addon's
        {flight point name: node ID or True}; None when nothing is recorded."""
        if not known:
            return None
        names = {str(n).casefold() for n in known}
        ids = {v for v in known.values() if isinstance(v, int) and not isinstance(v, bool)}
        return {nid for nid, n in self.nodes.items()
                if nid in ids or n[0].casefold() in names}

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
        if map_id and name.casefold() == outdoor.ZONES[map_id][0].casefold():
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

def _timetable(om):
    """Use the next arrival after departure, including wrap and intermediate stops."""
    scheduled = {}
    for number, kind, side, period, stops in om.travel.get("routes", ()):
        names = [om.place_name(p, 600) or outdoor.ZONES.get(zone_at(*p), ("",))[0]
                 for p, _, _ in stops]
        if number in (11398, 11457):
            kind = "airship"
            names = ["Alterac Mountains" if side == 1 else "Mulgore", "Zephras Isle"]
        if number == 11616:
            names[1] = "Stormwind"
        for i, (here, _, depart) in enumerate(stops):
            for j, (there, arrive, _) in enumerate(stops):
                if i == j:
                    continue
                crossing = (arrive - depart) % period / 1000
                wait = period / 2000
                route = "Deeprun Tram" if kind == "tram" else " - ".join(names)
                key = tuple(here), tuple(there)
                # Parallel services use the quicker expected arrival. A rider
                # staying aboard at Southshore pays only one average wait.
                if key not in scheduled or crossing + wait < scheduled[key]["seconds"]:
                    scheduled[key] = dict(kind=kind, route=route, side=side, wait=wait,
                                          crossing=crossing, seconds=crossing + wait,
                                          origin=names[i], destination=names[j])
    return scheduled


def _stops(om, original):
    stops = [(info["kind"], info["route"], a, b) for (a, b), info in om.schedule.items()]
    for kind, name, a, b in original:
        if not any(a[0] == x[0] and b[0] == y[0] and yards(a, x) < 50 and yards(b, y) < 50
                   for x, y in om.schedule):
            stops.append((kind, name, a, b))
    return stops


def _usable_docks(om, side):
    """Transports a faction can sensibly take: not from or to a town whose
    flight point belongs only to the other faction."""
    hostile = [where for _nid, _name, where, f in om.flight_points()
               if side in (1, 2) and not f & side]
    friendly = [where for _nid, _name, where, f in om.flight_points(side)]

    mapped = {box[0] for _, box in outdoor.ZONES.values()}

    def ok(spot):
        if spot[0] not in mapped:
            return False
        near_bad = min((yards(spot, h) for h in hostile if h[0] == spot[0]), default=1e9)
        near_good = min((yards(spot, g) for g in friendly if g[0] == spot[0]), default=1e9)
        return not (near_bad < 600 and near_bad < near_good)

    usable = []
    for t in om.transports:
        info = om.schedule.get(t[2:])
        if info:
            if info["side"] & side and t[2][0] in mapped and t[3][0] in mapped:
                usable.append(t)
        elif ok(t[2]) and ok(t[3]):
            usable.append(t)
    return usable


# Minimum levels match the bundled VoidQuest trainer spells. Restrict this
# list deliberately: an unknown spell from a newer addon isn't a free ride.
SPELLS = {
    3561: ("Mage", 20, 1, "Stormwind"), 3562: ("Mage", 20, 1, "Ironforge"),
    3563: ("Mage", 20, 2, "Undercity"), 3567: ("Mage", 20, 2, "Orgrimmar"),
    3565: ("Mage", 30, 1, "Darnassus"), 3566: ("Mage", 30, 2, "Thunder Bluff"),
    18960: ("Druid", 10, 3, "Moonglade"), 556: ("Shaman", 30, 3, "Astral Recall"),
}
DEVICES = {23442: ("Everlook", 20222), 23453: ("Gadgetzan", 20219)}


def teleports(om, character, side, level):
    """Available from the origin only. Unknown spellbooks cannot confirm a spell."""
    if not character:
        return
    bags = character.get("bags", {})
    learned = character.get("known_spells") or ()
    # With no optional data keep the original ten-second bound-inn estimate,
    # but require a carried Hearthstone just as the normal path does.
    casts = om.travel.get("teleports", [(8690, 6948, None, HEARTH, (), False)])
    for spell, item, dest, seconds, reagents, equip in casts:
        if spell in character.get("used", ()) or (item and bags.get(item, 0) < 1):
            continue
        if any(bags.get(i, 0) < count for i, count in reagents):
            continue
        bind = character.get("bind")
        if spell in SPELLS:
            cls, minimum, faction, city = SPELLS[spell]
            if (character.get("class", "").casefold() != cls.casefold() or level < minimum
                    or spell not in learned or side & faction != side):
                continue
            name = "Teleport to " + city if dest else "Cast Astral Recall to " + (bind or "")
        elif spell == 8690 and item == 6948:
            name = "Hearth to " + (bind or "")
        elif spell in DEVICES and item:
            city, specialisation = DEVICES[spell]
            if character.get("engineering", 0) < 260 or specialisation not in learned:
                continue
            name = ("Equip and use" if equip else "Use") + " the transporter to " + city
        else:
            continue
        landing = tuple(dest) if dest else om.find(bind)
        if landing:
            yield landing, dict(kind="teleport", seconds=seconds, action=name, spell=spell,
                                reagents=reagents, cooldown=bool(item or not dest))


def ground_speed(om, character, level):
    """The recorded General tab includes passive riding skill spells."""
    known = (character or {}).get("known_spells")
    speeds = om.travel.get("speeds")
    if known is None or not speeds:
        return RIDE if level >= MOUNT_LEVEL else RUN
    bonus = max((pct for spell, pct in speeds if spell in known), default=0)
    return RUN * (100 + bonus) / 100


def plan(om, start, goal, side=3, level=60, nets=None, start_label="your position",
         known=None, character=None, *, reach=None):
    """The quickest way from start to goal (each (continent, X, Y)), as a dict:
        legs: [{"kind": walk/fly/boat/zeppelin/airship/tram/portal/teleport, "from", "to",
                "seconds", "yards", "path"?, "route"?}]
        seconds: total
    known: the flight point (node) IDs the character has learned, or None to
    assume every flight point of the faction is known. A flight can only land
    at a known point, but can leave from an unknown one: you learn it when you
    talk to its flight master (that leg carries "learn": True)."""
    if not start or not goal:
        return None
    speed = ground_speed(om, character, level)
    points = {"S": start, "G": goal}
    labels = {"S": start_label, "G": "the entrance"}
    for nid, name, where, _f in om.flight_points(side):
        points[("f", nid)] = where
        labels[("f", nid)] = name
    # Allow journeys to and from the island without treating a starter
    # area as an unrestricted shortcut between the two main continents.
    allowed = {0, 1, start[0], goal[0]}
    if side not in om.docks:
        om.docks[side] = _usable_docks(om, side)
    docks = [t for t in om.docks[side] if {t[2][0], t[3][0]} <= allowed]
    for name, a, b, seconds, faction in om.travel.get("portals", ()):
        if side & faction == side and {a[0], b[0]} <= allowed:
            docks.append(("portal", name, tuple(a), tuple(b)))
    for i, (kind, route, here, there) in enumerate(docks):
        points[("d", i)] = here
        points[("a", i)] = there
        info = om.schedule.get((here, there), {})
        labels[("d", i)] = info.get("origin") or om.place_name(here) or route
        labels[("a", i)] = info.get("destination") or om.place_name(there) or route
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

    # A spell or item can be used immediately. Never walk to its landing
    # point to "cast" it, or chain a second use in the same journey.
    for i, (landing, cast) in enumerate(teleports(om, character, side, level)):
        # Hearthing to the inn you're standing in only looks quicker because
        # the landing point sits a little nearer the road.
        if landing[0] == start[0] and yards(landing, start) < ALREADY_THERE:
            continue
        k = ("a", len(docks) + i)
        points[k] = landing
        labels[k] = om.place_name(landing) or outdoor.ZONES.get(zone_at(*landing), ("arrival",))[0]
        add("S", k, cast["seconds"], cast)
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
        if known is not None and to not in known:
            continue
        if ("f", frm) in points and ("f", to) in points:
            duration, estimate = om.times.get((frm, to), (length / FLY, True))
            add(("f", frm), ("f", to), duration + TAKE_OFF,
                {"kind": "fly", "yards": length, "seconds": duration + TAKE_OFF, "estimated": estimate})
    for i, (kind, route, _here, _there) in enumerate(docks):
        if kind == "portal":
            # Public portals are free. Include only the upstream loading time.
            load = next(p[3] for p in om.travel["portals"] if p[0] == route)
            leg = dict(kind=kind, route=route, seconds=load)
        else:
            leg = om.schedule.get((_here, _there), dict(kind=kind, route=route, seconds=SAIL))
        add(("d", i), ("a", i), leg["seconds"], leg)
    best = {"S": 0.0}
    back = {}
    heap = [(0.0, 0, "S")]
    order = 1
    while heap:
        cost, _o, u = heapq.heappop(heap)
        if u == "G" and reach is None:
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
    if reach is not None:
        # A final walk can leave the origin, a flight master or an arrival.
        # Reuse settled distances instead of rebuilding the graph per NPC.
        for node, cost in best.items():
            if node == "S" or node[0] in ("a", "f"):
                spot = points[node]
                reach.setdefault(spot[0], []).append((spot, cost))
        return None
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
            legs[-1]["seconds"] += leg["seconds"] - TAKE_OFF
            legs[-1]["estimated"] |= leg["estimated"]
            legs[-1]["via"] = legs[-1].get("via", []) + [legs[-1]["to"]]
            legs[-1]["to"], legs[-1]["end"], legs[-1]["dst"] = leg["to"], leg["end"], leg["dst"]
            legs[-1]["yards"] += leg["yards"]
        elif legs and leg["kind"] == "walk" and legs[-1]["kind"] == "walk":
            legs[-1]["to"], legs[-1]["end"], legs[-1]["dst"] = leg["to"], leg["end"], leg["dst"]
            legs[-1]["yards"] += leg["yards"]
        else:
            legs.append(leg)
    if len(legs) > 1:
        legs = [leg for leg in legs if leg["kind"] != "walk"
                or leg["yards"] >= (1 if leg["dst"] == "G" else 80)]
    # The last walk follows the journal's walking network where it can.
    last = legs[-1]
    if last["kind"] == "walk" and fields.get("G"):
        found = nets[last["end"][0]].line(fields["G"], last["start"][1:])
        if found and found[0] < yards(last["start"], last["end"]) * 4 + 400:
            last["yards"], last["path"] = found[0], found[1]
    for leg in legs:
        if leg["kind"] == "fly" and known is not None and leg["src"][1] not in known:
            leg["learn"] = True
        if leg["kind"] == "walk":
            leg["seconds"] = leg["yards"] / speed
    kinds = {("d", i): kind for i, (kind, *_rest) in enumerate(docks)}
    return {"legs": legs, "seconds": sum(leg["seconds"] for leg in legs), "speed": speed,
            "kinds": kinds}


def minutes(seconds):
    m = max(1, round(seconds / 60))
    return "about %d min" % m


class QuestJourneys:
    """One What next calculation, including negative results for missing routes."""

    def __init__(self, om, zone_name, side, level, known, character=None):
        self.character = dict(character or {})
        self.character.update(bags=dict(self.character.get("bags", {})), used=set())
        self.om, self.zone_name = om, zone_name
        self.side, self.level, self.known = side, level, known
        self.cache = {}

    def _spot(self, zone, x, y):
        mid = outdoor.zone_id(self.zone_name(zone))
        return to_world(mid, x / 100, y / 100) if mid else None

    def __call__(self, pos, hub):
        if not pos or pos[0] == hub["zone_id"] or None in pos[1:3]:
            return None
        # Preserve the 20% grid used for scoring. Keep the same plan (and
        # learned-flight flags) for the explanation, without another search.
        key = (pos[0], round(pos[1] / 20), round(pos[2] / 20), hub["zone_id"],
               round(hub["x"] / 20), round(hub["y"] / 20))
        if key not in self.cache:
            a = self._spot(*pos[:3])
            b = self._spot(hub["zone_id"], hub["x"], hub["y"])
            self.cache[key] = plan(self.om, a, b, self.side, self.level, None,
                                   self.zone_name(pos[0]), known=self.known,
                                   character=self.character) if a and b else None
        return self.cache[key]

    def accept(self, hub):
        """Spend reagents only for the selected stop, never for competing hubs."""
        for leg in (hub.get("journey") or {}).get("legs", ()):
            if leg["kind"] == "teleport":
                for item, count in leg["reagents"]:
                    self.character["bags"][item] -= count
                if leg["cooldown"]:
                    self.character["used"].add(leg["spell"])
                self.cache.clear()

    def directions(self, hub):
        """Only format the few selected stops, not every scored candidate."""
        route = hub.get("journey")
        return describe(self.om, route, hub["zone"], compact=True) if route else []


def describe(om, journey, goal_name, *, compact=False):
    """One sentence per leg. What next already shows the total travel time."""
    lines = []
    for leg in journey["legs"]:
        kind = leg["kind"]
        if kind == "fly":
            via = " (via %s)" % ", ".join(leg["via"]) if leg.get("via") else ""
            text = "Fly from %s to %s%s." % (leg["from"], leg["to"], via)
            if leg.get("learn"):
                text = "Learn the %s flight path, then fly to %s%s." % (leg["from"], leg["to"], via)
        elif kind == "portal":
            text = "Take the " + leg["route"] + "."
        elif kind == "teleport":
            text = leg["action"]
            if leg["reagents"]:
                text += " (uses a Rune of Teleportation)"
            if leg["cooldown"]:
                text += " if ready"
            text += "."
        elif kind in ("boat", "zeppelin", "airship", "tram"):
            text = "Take the %s from %s to %s." % (kind, leg["from"], leg["to"])
            if not compact:
                if "wait" in leg:
                    text = text[:-1] + " (%.0f s crossing + %.0f s average wait)." % (
                        leg["crossing"], leg["wait"])
                else:
                    text = text[:-1] + " (%s)." % leg["route"]
        else:
            towards = compass(leg["start"], leg["end"])
            if compact:
                # Adjacent transport sentences already name the dock or flight master.
                lines.append("Head %s to %s." % (towards, goal_name) if len(journey["legs"]) == 1
                             else "Head %s." % towards)
                continue
            if leg["dst"] == "G":
                dest = goal_name
            elif leg["dst"][0] == "d":
                vehicle = journey["kinds"].get(leg["dst"], "boat")
                dest = {"tram": "the Deeprun Tram station", "portal": "the portal at " + leg["to"]}.get(
                    vehicle, "the %s dock" % vehicle)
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
        duration = "%.0f s" % leg["seconds"] if leg["seconds"] < 60 else minutes(leg["seconds"])
        lines.append(text if compact else "%s — %s" % (text, duration))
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
FACTION_INK = {1: "#1d56b0", 2: "#a8221a", 3: "#2a7a1c"}       # the same on the clean map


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


def game_bounds(map_id, extra, width):
    """Preserve the full native frame for local walks. For a crossing,
    reserve 10% of the final view (at least 24 px) around the walk."""
    native = outdoor.ZONES[map_id][1]
    spots = [p for p in extra if p and p[0] == native[0]]
    c, south, east, north, west = view_bounds(map_id, spots, margin=0)
    if (c, south, east, north, west) == tuple(native):
        return native
    # Allow for padding at both ends, including the change of scale as
    # the view grows wider. Labels can sit on either side of their marker.
    fraction = min(0.25, max(0.10, 24 / max(1, width)))
    dx = (west - east) * fraction / (1 - 2 * fraction)
    east = min(east, min(p[2] for p in spots) - dx)
    west = max(west, max(p[2] for p in spots) + dx)
    dy = max((north - south) / 8, 24 * (west - east) / max(1, width))
    south = min(south, min(p[1] for p in spots) - dy)
    north = max(north, max(p[1] for p in spots) + dy)
    return c, south, east, north, west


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


SEA = (46, 72, 86)
LAND = (196, 180, 140)
LAND_HERE = (222, 208, 170)
LAND_TONES = ((196, 180, 140), (186, 176, 138), (200, 176, 134), (190, 184, 146))  # tell zones apart
EDGE = (150, 132, 98)
ROAD = (122, 98, 62)


COAST = (84, 74, 52)
LAND_ORIGIN = {0: (1280, 1280), 1: (0, 0)}    # see tools/make_landmask.py


def land_mask(bounds, W, H):
    """The bundled coastline (data/landmask) cropped to the view and scaled
    to W x H: 255 land, 0 sea. None when it isn't there."""
    c, south, east, north, west = bounds
    path = BUNDLED.parent / "landmask" / ("land%d.png" % c)
    if c not in LAND_ORIGIN or not path.is_file():
        return None
    from PIL import Image
    key = ("landmask", c)
    hit = _cache.get(key)
    if hit is None:
        with Image.open(path) as im:
            hit = _cache[key] = im.convert("L")

    def pixel(yards):
        return (32 - yards / (1600 / 3)) * 64

    ox, oy = LAND_ORIGIN[c]
    box = (pixel(west) - ox, pixel(north) - oy, pixel(east) - ox, pixel(south) - oy)
    part = hit.transform((max(1, W // 2), max(1, H // 2)), Image.Transform.EXTENT, box,
                         Image.Resampling.BILINEAR)
    from PIL import ImageFilter
    part = part.resize((W, H), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(1.5))
    return part.point(lambda v: 255 if v > 127 else 0)


def clean_base(om, bounds, width, map_id, nets=None):
    """A clear, flat map of the view drawn from OpenMap's place outlines (no
    game art): sea, land, the zone's places a shade lighter, thin borders
    between places, and roads from the walking network when there is one."""
    from PIL import Image, ImageDraw, ImageFilter
    c, south, east, north, west = bounds
    W = int(width)
    H = max(1, round(W * (north - south) / (west - east)))

    def px(X, Y):
        return (west - Y) / (west - east) * W, (north - X) / (north - south) * H

    pieces = []
    for name, zid, spot in om.subzones:
        code = _OUTLINES.get((zid, name))
        if spot[0] != c or not code:
            continue
        for loop in outline(zid, code):
            pts = [px(X, Y) for _c, X, Y in loop]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if max(xs) < 0 or min(xs) > W or max(ys) < 0 or min(ys) > H:
                continue
            pieces.append((zid, pts))
    mask = land_mask(bounds, W, H)
    if mask is None and not pieces:
        # OpenMap supplies docks but no coastline or exploration polygons
        # on Zephras. Draw a coordinate chart, never an invented shoreline.
        image = Image.new("RGBA", (W, H), "#203946")
        draw = ImageDraw.Draw(image)
        _, s, e, n, w = outdoor.ZONES[map_id][1]
        l, t = px(n, w)
        r, b = px(s, e)
        font = _font(10)
        for i in range(0, 101, 20):
            x, y = l + (r-l)*i/100, t + (b-t)*i/100
            draw.line((x, t, x, b), fill="#416071")
            draw.line((l, y, r, y), fill="#416071")
            draw.text((x, t-2), str(i), font=font, fill="#c1d4d7", anchor="ms")
            draw.text((l-4, y), str(i), font=font, fill="#c1d4d7", anchor="rm")
        draw.rectangle((l, t, r, b), outline="#89a8ad")
        image.info["schematic"] = True
        return image
    if mask is None:
        # No coastline: the places, grown a little to close the gaps between them.
        mask = Image.new("L", (W, H), 0)
        mdraw = ImageDraw.Draw(mask)
        for _zid, pts in pieces:
            mdraw.polygon(pts, fill=255)
        grow = max(3, (W // 90) | 1)
        mask = mask.filter(ImageFilter.MaxFilter(grow)).filter(ImageFilter.GaussianBlur(grow / 2))
        mask = mask.point(lambda v: 255 if v > 110 else 0)
    land = Image.new("RGBA", (W, H), LAND + (255,))
    ldraw = ImageDraw.Draw(land)
    for zid, pts in pieces:
        fill = LAND_HERE if zid == map_id else LAND_TONES[zid % len(LAND_TONES)]
        ldraw.polygon(pts, fill=fill, outline=EDGE)
    image = Image.new("RGBA", (W, H), SEA + (255,))
    image.paste(land, (0, 0), mask)
    coast = mask.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 60 else 0)
    image.paste(Image.new("RGBA", (W, H), COAST + (255,)), (0, 0), coast)
    draw = ImageDraw.Draw(image)
    # Roads.
    net = (nets or {}).get(c)
    if net is not None:
        X, Y = net.X, net.Y
        for e in range(len(net.A)):
            if net.C[e] > net.L[e] * 0.85:      # roads cost less than open ground
                continue
            a, b = net.A[e], net.B[e]
            if not (south <= X[a] <= north and east <= Y[a] <= west) and \
                    not (south <= X[b] <= north and east <= Y[b] <= west):
                continue
            draw.line([px(X[a], Y[a]), px(X[b], Y[b])], fill=ROAD, width=2)
    return image


def draw_map(addons, om, map_id, width, entrance=None, entrance_name="", journey=None, side=3,
             style="clean", game_maps=None, known=None, pins=(), enabled=None, features=(), target_layer=None):
    """The map around a zone with landmarks and the journey's final walk:
    style "clean" (drawn from OpenMap's data) or "terrain" (OpenMap's terrain
    tiles) or "game" (local Forever art). Both fall back to clean. None when there
    is nothing to draw it from. known: the character's flight point IDs (or
    None); their faction's other flight points are drawn as hollow rings."""
    extra = []
    walk = None
    if journey:
        last = journey["legs"][-1]
        if last["kind"] == "walk" and last["end"][0] == outdoor.ZONES[map_id][1][0]:
            walk = last
            extra.extend((last["start"], last["end"]))
            extra += [(last["end"][0], x, y) for x, y in last.get("path", [])]
    if entrance:
        extra.append(entrance)
    bounds = view_bounds(map_id, extra)
    if entrance and entrance[0] == bounds[0]:
        bounds = focus(bounds, [entrance] + extra)
    image = outdoor.render_bounds(addons, bounds, width) if style == "terrain" else None
    terrain = image is not None
    game = False
    if style == "game":
        import gamemaps
        import errlog
        try:
            if game_maps is None:
                import sys
                home = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
                game_maps = gamemaps.local(addons, home)
            native = game_bounds(map_id, extra, width)
            art = game_maps.render_bounds(map_id, native, width)
            if art.getextrema()[3][0] < 255:
                from PIL import Image
                base = clean_base(om, native, width, map_id, walknets(addons))
                art = Image.alpha_composite(base.convert("RGBA"), art)
            bounds, image, game = native, art, True
        except Exception:
            errlog.note()
    if image is None:
        if not om.subzones:
            return None
        image = clean_base(om, bounds, width, map_id, walknets(addons))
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
    if terrain:
        sea = Image.new("RGBA", image.size, (8, 14, 11, 255))
        image = Image.alpha_composite(sea, image.convert("RGBA"))
        image = Image.alpha_composite(image, Image.new("RGBA", image.size, (0, 0, 0, 50)))
    draw = ImageDraw.Draw(image)
    label_scale = min(2, max(1, W / 950))
    small, normal, big = (_font(round(n * label_scale), n > 11) for n in (11, 12, 15))
    taken = [(W - 30, 0, W, 44)]      # the north arrow
    # Terrain: light text with a dark halo. Clean: dark ink on a light halo, as on the game's maps.
    halo = "#000000" if terrain else "#f4ecd6"
    ink = {"zone": "#ffe7a0", "near": "#f3c860", "place": "#ffffff", "dock": "#e8e8e8",
           "instance": "#d9b8ff", "entrance": "#ffdc52"} if terrain else \
          {"zone": "#3b2408", "near": "#6b4512", "place": "#2c2414", "dock": "#1d3c52",
           "instance": "#5b2a86", "entrance": "#8a5a00"}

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
                  stroke_width=stroke, stroke_fill=halo)
        return True

    def beside(x, y, text, font, fill, gap=8, force=False):
        """A label to the right of a marker, else left, below or above."""
        for dx, dy, anchor in ((gap, 4, "ls"), (-gap, 4, "rs"), (0, gap + 10, "ms"), (0, -gap, "ms")):
            if label(x + dx, y + dy, text, font, fill, anchor):
                return True
        return force and label(x + gap, y + 4, text, font, fill, force=True)

    import maplayers
    import worldmap
    if enabled is None:
        enabled = maplayers.layers({}, "outdoor")
    if target_layer and target_layer not in enabled:
        entrance = None
    if "route" not in enabled:
        walk = None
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
        title = entrance_name or "Entrance"
        # Keep the title off the star when it would be clamped at the right edge.
        if game and x + 15 + draw.textlength(title, font=normal) > W:
            label(x - 12, y + 4, title, normal, ink["entrance"], anchor="rs", force=True)
        else:
            label(x + 12, y + 4, title, normal, ink["entrance"], force=True)
    # Flight points, the walk's start first.
    def first(spot):
        return not (walk and yards(spot, walk["start"]) < 80)
    for _nid, name, where, f in sorted(om.flight_points() if "flights" in enabled else (), key=lambda p: first(p[2])):
        if where[0] != c or not inside(*where[1:]):
            continue
        x, y = px(*where[1:])
        colour = (FACTION_COLOUR if terrain else FACTION_INK).get(f & 3 or 3, "#ffffff")
        if side in (1, 2) and not f & side:
            colour = "#9a9a9a" if terrain else "#6f6a60"
        if known is not None and f & side and _nid not in known:
            # Not learned yet: a hollow ring in the faction's colour.
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), outline="black", width=4)
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), outline=colour, width=2)
            image.info["unknown_fp"] = True
        else:
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=colour, outline="black", width=1)
        taken.append((x - 4, y - 4, x + 4, y + 4))
        beside(x, y, name, small, colour, force=bool(walk) and yards(where, walk["start"]) < 80)
    # Boats and zeppelins.
    shown = set()
    for kind, route, here, there in sorted(om.transports if "boats" in enabled else (), key=lambda t: first(t[2])):
        if here[0] != c or not inside(*here[1:]):
            continue
        key = (round(here[1], -1), round(here[2], -1))
        if key in shown:
            continue
        shown.add(key)
        x, y = px(*here[1:])
        draw.rectangle((x - 3, y - 3, x + 3, y + 3), fill="#e8e8e8", outline="black")
        where = om.place_name(there, 600) or outdoor.ZONES.get(zone_at(*there), ("",))[0]
        if kind == "airship" and " - " in route:
            # A nearby flight master may be in a different zone. Use the
            # published route's opposite endpoint when one side is known.
            ends = route.split(" - ", 1)
            for index, end in enumerate(ends):
                if outdoor.zone_id(end) == zone_at(*here):
                    where = ends[1-index]
                    break
        text = "%s to %s" % (kind.capitalize(), where) if where else kind.capitalize()
        beside(x, y, text, small, ink["dock"], force=bool(walk) and yards(here, walk["start"]) < 80)
    # Other instance entrances.
    for name, where, raid, low, high in om.instances:
        if ("raids" if raid else "dungeons") not in enabled:
            continue
        if game and entrance and journal.place_key(name) == journal.place_key(entrance_name):
            continue
        if where[0] != c or not inside(*where[1:]) or (entrance and yards(where, entrance) < 120):
            continue
        x, y = px(*where[1:])
        draw.polygon([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], fill="#c58cff", outline="black")
        beside(x, y, name, small, ink["instance"])
    # Zone names, at the middle of their named places in view (zone maps'
    # rectangles overlap a lot, so their middles mislead): the zone shown first.
    order = [] if game else sorted(outdoor.ZONES, key=lambda z: z != map_id)
    for zid in order:
        zname, (zc, zs, ze, zn, zw) = outdoor.ZONES[zid]
        if zid in worldmap.CITIES:
            if "cities" not in enabled:
                continue
        else:
            levels = worldmap.OFFLINE.get(zid, (None, None))[1]
            zname = "  ".join(filter(None, (zname if "zones" in enabled else "",
                                           worldmap.span(levels) if levels and "levels" in enabled else "")))
            if not zname:
                continue
        if zc != c:
            continue
        spots = [where for _n, sub_map, where in om.subzones
                 if sub_map == zid and (zid == map_id or inside(*where[1:], -20))]
        if spots:
            X = sum(w[1] for w in spots) / len(spots)
            Y = sum(w[2] for w in spots) / len(spots)
        elif zid == map_id or zid in worldmap.CITIES:
            X, Y = (zs + zn) / 2, (ze + zw) / 2
        else:
            continue
        if not inside(X, Y):
            continue
        x, y = px(X, Y)
        if zid == map_id:
            label(x, y, zname.upper(), big, ink["zone"], anchor="ms", force=True)
        else:
            label(x, y, zname, normal, ink["near"], anchor="ms")
    # The client's exploration overlays already label these.
    places = () if game or "zones" not in enabled else om.subzones
    for name, zid, where in places:
        if where[0] == c and inside(*where[1:], -10):
            x, y = px(*where[1:])
            label(x, y, name, small, ink["place"], anchor="ms", stroke=2)
    # North arrow.
    draw.polygon([(W - 18, 8), (W - 24, 24), (W - 18, 20), (W - 12, 24)], fill="#ffffff", outline="black")
    draw.text((W - 18, 38), "N", font=normal, fill="#ffffff", anchor="ms", stroke_width=2,
              stroke_fill="black")
    maplayers.features(image, bounds, features, enabled)
    maplayers.draw(image, bounds, pins, enabled, taken)
    image.info["bounds"] = bounds
    image.info["map_style"] = "game" if game else "terrain" if terrain else "clean"
    return image
