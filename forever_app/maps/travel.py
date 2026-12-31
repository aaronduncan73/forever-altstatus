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
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from forever_app.maps import bundledflights, citystreets, flighttimes, outdoor, shortestpath, zoneborders
from forever_app.maps.walknet import WalkNet, parse
from forever_app.program import folders
from forever_altstatus.maps import canvas, geometry, landmarks
from forever_altstatus.screen import dense
from forever_altstatus.journeys import network, search, tracks as walked
from forever_altstatus.journeys.casts import HEARTHSTONE, RECALL

RUN = 7.0          # yards a second on foot
RIDE = 11.2        # on a 60% mount
MOUNT_LEVEL = 40
FLY = 30.0         # flight master's gryphons and wyverns
TAKE_OFF = 20      # seconds to talk to a flight master and take off
SAIL = 240         # seconds for a boat or zeppelin, waiting included
HEARTH = 10        # seconds to cast Hearthstone
DETOUR = 1.25      # roads and hills: walking is longer than a straight line
NEAR_STOP = 700    # a dock and a flight point this close are one stop
WORTH_A_CAST = 300   # seconds a hearthstone or teleport must save: it takes a cooldown or a rune
WORTH_RECALL = 60    # and Astral Recall, which is ready again after a quarter of an hour
ALREADY_THERE = 250  # a teleport landing this close to the start is no journey
FLIER = 1.2        # Frequent Flier, a Legacy perk: flights are 20% faster
OFF_NETWORK = 2.5  # a long walk the walking network can't find: mountains or sea
SHORT = 200        # yards through a zone that its directions don't mention
SHORE = 40         # and yards to the water that they don't

_cache = {}

INN_IN = {"Thunderbrew Distillery": "Kharanos"}        # GetBindLocation names the inn there, and the lists only know the town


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


zone_at = outdoor.zone_at
yards = network.yards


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
    return Path(folders.PROGRAM) / "data" / "openmap"


BUNDLED = _bundled()


JUST_BEFORE = 600           # seconds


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
        if not candidates and mid in outdoor.ZONES and pos.get("at", 0) >= (row.get("logout") or 0) - JUST_BEFORE:
            parent = mid                # a place no map names, but they stood there as they logged out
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
        self.measured = flighttimes.load()
        self.shipped = bundledflights.load()
        self.schedule = _timetable(self)
        self.transports = _stops(self, self.transports)
        self.docks = {}
        self.stops, self.landings = {}, {}      # what plan() keeps: network.Stops, and names of places to cast to

    def __bool__(self):
        return bool(self.nodes)

    def flight(self, start, end, side):
        """(seconds in the air, whether that is an estimate) for one direct flight, or None."""
        seconds = self.measured.get((side, start, end))
        return (seconds, False) if seconds else self.standard(start, end, side)

    def standard(self, start, end, side):
        """The same as it comes with the program, without the times this player chose to use."""
        seconds = self.shipped.get((side, start, end))
        return (seconds, False) if seconds else self.times.get((start, end))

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
        """A world spot for a place name: a subzone, a flight point, or an inn that a hearthstone names instead of its town."""
        if not name:
            return None
        key = (INN_IN.get(name) or name).casefold()
        for sub, _map, spot in self.subzones:
            if sub.casefold() == key:
                return spot
        for n in self.nodes.values():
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


# ---------------------------------------------------------------- walking

@lru_cache(maxsize=8)
def _tracked(net, tracks):
    result = WalkNet(*walked.join(net, tracks))
    result.water = net.water and net.water.over(result, len(net.X))
    return result


def walknets(addons, paths=()):
    """Journal networks with optional recorded streets, including standalone cities.
    `paths` are walked Tracks to use as well."""
    nets = _cached(Path(addons) / "ForeverDungeonJournal/Data/WalkNet.lua", parse) if addons else None
    for continent in {p.continent for p in paths} & set(nets or ()):
        nets = {**nets, continent: _tracked(nets[continent], tuple(p for p in paths if p.continent == continent))}
    return citystreets.attach(nets or {}, WalkNet)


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


def _docks(om, side, allowed):
    """The boats, zeppelins, trams and portals this side can take between these continents."""
    if side not in om.docks:
        om.docks[side] = _usable_docks(om, side)
    docks = [t for t in om.docks[side] if {t[2][0], t[3][0]} <= allowed]
    for name, a, b, _seconds, faction in om.travel.get("portals", ()):
        if side & faction == side and {a[0], b[0]} <= allowed:
            docks.append(("portal", name, tuple(a), tuple(b)))
    return docks


# Minimum levels match the bundled VoidQuest trainer spells. Restrict this
# list deliberately: an unknown spell from a newer addon isn't a free ride.
SPELLS = {
    3561: ("Mage", 20, 1, "Stormwind"), 3562: ("Mage", 20, 1, "Ironforge"),
    3563: ("Mage", 20, 2, "Undercity"), 3567: ("Mage", 20, 2, "Orgrimmar"),
    3565: ("Mage", 30, 1, "Darnassus"), 3566: ("Mage", 30, 2, "Thunder Bluff"),
    18960: ("Druid", 10, 3, "Moonglade"), RECALL: ("Shaman", 30, 3, "Astral Recall"),
}
DEVICES = {23442: ("Everlook", 20222), 23453: ("Gadgetzan", 20219)}


def teleports(om, character, side, level):
    """Available from the origin only. Unknown spellbooks cannot confirm a spell. With "careful" in `character` Astral Recall
    has to save as much as a hearthstone."""
    if not character:
        return
    bags = character.get("bags", {})
    learned = character.get("known_spells") or ()
    # With no optional data keep the original ten-second bound-inn estimate,
    # but require a carried Hearthstone just as the normal path does.
    casts = om.travel.get("teleports", [(HEARTHSTONE, 6948, None, HEARTH, (), False)])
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
        elif spell == HEARTHSTONE and item == 6948:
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
                                reagents=reagents, cooldown=bool(item or not dest),
                                worth=WORTH_RECALL if spell == RECALL and not character.get("careful") else WORTH_A_CAST)


def without_casts(om, character) -> dict:
    """The same character with nothing ready to cast."""
    return dict(character, used={cast[0] for cast in om.travel.get("teleports", ())} | {HEARTHSTONE})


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
    talk to its flight master (that leg carries "learn": True).
    A hearthstone or a teleport is used only where it saves WORTH_A_CAST, and Astral Recall where it saves WORTH_RECALL."""
    if not start or not goal:
        return None
    speed = ground_speed(om, character, level)
    pace = FLIER if (character or {}).get("flier") else 1
    # Allow journeys to and from the island without treating a starter
    # area as an unrestricted shortcut between the two main continents.
    allowed = frozenset((0, 1, start[0], goal[0]))
    key = side, speed, pace, allowed, None if known is None else frozenset(known)
    stops = om.stops.get(key)
    if stops is None:
        rules = network.TravelRules(FLY, TAKE_OFF, SAIL, DETOUR, NEAR_STOP, ALREADY_THERE, OFF_NETWORK, pace,
                                    zone_of=zoneborders.zone_of)
        stops = om.stops[key] = network.Stops(om, side, known, _docks(om, side, allowed), speed, rules)

    def landing_name(point):
        if point not in om.landings:
            om.landings[point] = om.place_name(point) or outdoor.ZONES.get(zone_at(*point) or 0, ("arrival",))[0]
        return om.landings[point]

    graph = network.Network(start, goal, start_label, stops)
    graph.casts(teleports(om, character, side, level), landing_name)
    graph.walking(nets or {}, side)
    return search.result(graph, known, stops.docks, reach)


def minutes(seconds):
    m = max(1, round(seconds / 60))
    return "about %d min" % m


def _spots(path, step):
    """Points along a path, `step` yards or less apart, with both ends."""
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        count = max(1, math.ceil(math.hypot(bx - ax, by - ay) / step))
        yield from ((ax + (bx - ax) * n / count, ay + (by - ay) * n / count) for n in range(count))
    yield path[-1]


class Part(NamedTuple):
    """One zone of a walk."""
    zone: str
    way: str                # the direction through it, "" where that is short
    water: tuple = ()       # where the water begins that leads out of it, and the direction across


def _zones(leg, goal=None):
    """The zones that a walk goes through. A corner that it only touches is left out, and without a known path only the
    zones of its two ends are sure. `goal` is the zone it ends in, where that is known: for one place in sixty the borders
    say another."""
    continent, parts = leg["start"][0], []
    for spot in _spots(leg["path"], 30) if leg.get("path") else (leg["start"][1:], leg["end"][1:]):
        zone = zoneborders.zone_of((continent, *spot))
        if zone is None:
            continue
        if not parts or parts[-1][0] != zone:
            parts.append([zone, spot, spot])
        parts[-1][2] = spot
    if goal and parts:
        parts[-1][0] = goal
    water = {zone: (begin, end) for begin, end in leg.get("water", ()) if (zone := zoneborders.zone_of((continent, *begin)))}

    kept = []
    for n, (zone, first, last) in enumerate(parts):
        if kept and kept[-1][0] == zone:
            kept[-1][2] = last
        elif n in (0, len(parts) - 1) or zone in water or math.dist(first, last) >= SHORT:
            kept.append([zone, first, last])

    def way(a, b, least=0):
        return "" if math.dist(a, b) < least else compass((continent, *a), (continent, *b))
    found = []
    for zone, first, last in kept:
        if zone in water:
            begin, end = water[zone]
            x, y = to_zone(zone, continent, *begin)
            found.append(Part(outdoor.ZONES[zone][0], way(first, begin, SHORE), (f"{x * 100:.0f},{y * 100:.0f}", way(begin, end))))
        else:
            found.append(Part(outdoor.ZONES[zone][0], way(first, last, SHORT)))
    return found


def heading(leg, goal_name=None, alone=True):
    """"east through Deadwind Pass to Swamp of Sorrows, then north to Riverglades": a walk by the zones it goes through.
    One that isn't `alone` names its goal only when that is in another zone. Nobody finds the way through water by its
    direction, so the place where it begins is named: "north-east to 74,3, north across the water to Riverglades"."""
    whole, zones = compass(leg["start"], leg["end"]), _zones(leg, outdoor.zone_id(goal_name))
    if len(zones) > 1 and goal_name:
        zones[-1] = Part(goal_name, zones[-1].way)
    if len(zones) < 2:
        return f"{whole} to {goal_name}" if goal_name and alone else whole
    steps = []          # [direction, what it leads to]
    for here, there in zip(zones, zones[1:]):
        way, lead = here.way or there.way or whole, [there.zone]
        if here.water:
            place, across = here.water
            if steps and steps[-1][0] == here.way:
                steps[-1][1][-1] = f"{place} in {here.zone}"
            elif here.way:
                steps.append([here.way, [place]])
            steps.append([f"{across} across the water", lead])
        elif steps and steps[-1][0] == way:
            steps[-1][1] += lead
        else:
            steps.append([way, lead])
    words = [f"{way} through {' and '.join(through)} to {zone}" if through else f"{way} to {zone}" for way, (*through, zone) in steps]
    if zones[-1].way not in ("", steps[-1][0].split()[0]):
        words.append(zones[-1].way)
    return ", ".join(words[:-1]) + ", then " + words[-1] if len(words) > 1 else words[0]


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
            if compact:
                # Adjacent transport sentences already name the dock or flight master.
                lines.append("Head %s." % heading(leg, goal_name if leg["dst"] == "G" else None, len(journey["legs"]) == 1))
                continue
            text = _follow(om, journey, leg, goal_name)
        duration = "%.0f s" % leg["seconds"] if leg["seconds"] < 60 else minutes(leg["seconds"])
        lines.append(text if compact else "%s — %s" % (text, duration))
    return lines


def _follow(om, journey, leg, goal_name):
    """A walk as a quest's page and the maps have it, with the length and what it goes past."""
    if leg["dst"] == "G":
        dest = goal_name
    elif leg["dst"][0] == "d":
        vehicle = journey["kinds"].get(leg["dst"], "boat")
        dest = {"tram": "the Deeprun Tram station", "portal": "the portal at " + leg["to"]}.get(vehicle, "the %s dock" % vehicle)
    elif leg["dst"][0] == "f":
        dest = "the %s flight master" % leg["to"]
    else:
        dest = leg["to"]
    how = "Follow the cyan path" if leg.get("path") else "Head"
    notes = ["about %s yards" % format(int(round(leg["yards"], -1)), ",")]
    if passing := _passing(om, leg) if leg["dst"] == "G" else []:
        notes.append("passing " + " and ".join(passing))
    if leg.get("water"):
        notes += [f"crossing the water {part.water[1]} of {part.water[0]} in {part.zone}" for part in _zones(leg) if part.water]
    return "%s %s, %s %s to %s (%s)." % ("From" if leg["src"] == "S" else "At", leg["from"], how.lower(),
                                         compass(leg["start"], leg["end"]), dest, ", ".join(notes))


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

FACTION_COLOUR = landmarks.FACTION_COLOUR
FACTION_INK = landmarks.FACTION_INK


_font = canvas.font
focus = geometry.focus


def view_bounds(map_id, extra=(), margin=0.12):
    return geometry.view_bounds(outdoor.ZONES[map_id][1], extra, margin)


def game_bounds(map_id, extra, width):
    return geometry.game_bounds(outdoor.ZONES[map_id][1], extra, width)


SEA = (46, 72, 86)
LAND = (196, 180, 140)
LAND_HERE = (222, 208, 170)
LAND_TONES = ((196, 180, 140), (186, 176, 138), (200, 176, 134), (190, 184, 146))  # tell zones apart
EDGE = (150, 132, 98)
ROAD = (122, 98, 62)


COAST = (84, 74, 52)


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
    mask = outdoor.land_mask(bounds, W, H)
    if mask is None and not pieces:
        # OpenMap supplies docks but no coastline or exploration polygons
        # on Zephras. Draw a coordinate chart, never an invented shoreline.
        image = Image.new("RGBA", (W, H), "#203946")
        draw = ImageDraw.Draw(image)
        _, s, e, n, w = outdoor.ZONES[map_id][1]
        l, t = px(n, w)
        r, b = px(s, e)
        font = _font(dense(10))
        for i in range(0, 101, 20):
            x, y = l + (r-l)*i/100, t + (b-t)*i/100
            draw.line((x, t, x, b), fill="#416071")
            draw.line((l, y, r, y), fill="#416071")
            draw.text((x, t-2), str(i), font=font, fill="#c1d4d7", anchor="ms")
            draw.text((l-dense(4), y), str(i), font=font, fill="#c1d4d7", anchor="rm")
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
    coast = mask.filter(ImageFilter.FIND_EDGES).point([255 * (value > 60) for value in range(256)])
    image.paste(Image.new("RGBA", (W, H), COAST + (255,)), (0, 0), coast)
    draw = ImageDraw.Draw(image)
    # Roads.
    net = citystreets.roads(nets, c)
    if net is not None:
        X, Y = net.X, net.Y
        for e in range(len(net.A)):
            if net.C[e] > net.L[e] * 0.85:      # roads cost less than open ground
                continue
            a, b = net.A[e], net.B[e]
            if not (south <= X[a] <= north and east <= Y[a] <= west) and \
                    not (south <= X[b] <= north and east <= Y[b] <= west):
                continue
            draw.line([px(X[a], Y[a]), px(X[b], Y[b])], fill=ROAD, width=dense(2))
    return image
