"""Your own flights: timed by the companion addon, kept in a private file, and summed up.

The addon holds the newest 500 flights, so they are copied into `flight-log.json` whenever the
saved data is read. Every flight counts, also one that agrees with the time in use. A flight
that can't be judged stays in the file but never changes a time. No character is named.
"""
from collections import defaultdict
from dataclasses import dataclass
import math
from pathlib import Path
import re
from statistics import median
from typing import NamedTuple

from forever_app.maps import outdoor, travel
from forever_app.program import errlog, folders, safefile
from forever_altstatus.journeys import recorded

FILE = "flight-log.json"
PATH = Path(folders.HERE).resolve() / FILE
MOST = 20_000
AT_STOP = 300       # yards from the flight master where a landing still counts
ODD = .05           # further than this from the usual time stands out
ENOUGH = 3          # flights that make a time you can rely on
FIELDS = ("at", "from", "to", "side", "seconds", "hops", "via", "flier", "build", "land")


@dataclass(frozen=True)
class Flight:
    at: int                     # when it landed
    start: int
    end: int
    side: int | None            # 1 Alliance, 2 Horde
    seconds: float              # in the air, as flown
    hops: int | None = None
    via: tuple | None = None    # flight points passed on the way, when they are known
    flier: bool | None = None   # Frequent Flier. None when it wasn't recorded
    build: str = ""
    land: tuple | None = None   # map ID, x, y

    @property
    def key(self):
        return self.at, self.start, self.end, self.side

    @property
    def base(self):
        """Seconds without the perk, which is how every time is stored."""
        return self.seconds * travel.FLIER if self.flier else self.seconds


def _whole(value, low, high):
    return value if type(value) is int and low <= value <= high else None


def _items(value):
    """A Lua list as luasv reads it, or a JSON one."""
    return [value[k] for k in sorted(value)] if isinstance(value, dict) and all(
        type(k) is int for k in value) else value if isinstance(value, list) else None


def flight(row):
    """One saved row, or None when it isn't a flight this program understands."""
    if not isinstance(row, dict):
        return None
    at, start, end = (_whole(row.get(k), 1, top) for k, top in (("at", 2**40), ("from", 10**6), ("to", 10**6)))
    seconds = row.get("seconds")
    if None in (at, start, end) or start == end or type(seconds) not in (int, float) or not 5 <= seconds <= 3600:
        return None
    hops, via, land = _whole(row.get("hops"), 1, 50), _items(row.get("via")), None
    if via is not None and (hops is None or len(via) != hops - 1 or any(_whole(n, 1, 10**6) is None for n in via)):
        via = None
    place = row.get("land")
    if isinstance(place, dict) and _whole(place.get("map"), 1, 10**6) and all(
            type(place.get(k)) in (int, float) and 0 <= place[k] <= 1 for k in "xy"):
        land = place["map"], place["x"], place["y"]
    build = row.get("build")
    return Flight(at, start, end, _whole(row.get("side"), 1, 2), seconds, hops,
                  None if via is None else tuple(via), row["flier"] if type(row.get("flier")) is bool else None,
                  build if isinstance(build, str) and re.fullmatch(r"[\w.]{1,40}", build) else "", land)


def collect(saved):
    """{flights, skipped, off} from the companion addon's saved table."""
    store = (saved or {}).get("flights") if isinstance(saved, dict) else None
    store = store if isinstance(store, dict) else {}
    skipped = store.get("skipped") if isinstance(store.get("skipped"), dict) else {}
    return dict(flights=tuple(filter(None, map(flight, _items(store.get("rows")) or ()))),
                skipped=sum(n for n in skipped.values() if _whole(n, 1, 10**9)), off=store.get("off") is True)


def recordings(saved):
    """The timed flights and the recorded walks, for the program's snapshot."""
    return {"flights": collect(saved), "walks": recorded.collect(saved, travel.to_world)}


def combine(parts):
    """The flights of several accounts together."""
    parts = [p for p in parts if p]
    return dict(flights=tuple(f for p in parts for f in p["flights"]),
                skipped=sum(p["skipped"] for p in parts), off=bool(parts) and all(p["off"] for p in parts))


# ---- the private file

def _row(f):
    place = f.land and dict(zip(("map", "x", "y"), f.land))
    values = (f.at, f.start, f.end, f.side, f.seconds, f.hops, None if f.via is None else list(f.via),
              f.flier, f.build or None, place)
    return {k: v for k, v in zip(FIELDS, values) if v is not None}


def valid(path):
    data = safefile.read_object(Path(path))
    if set(data) != {"version", "flights"} or data["version"] != 1 or not isinstance(data["flights"], list):
        raise ValueError("Unknown flight log")
    if len(data["flights"]) > MOST or not all(isinstance(r, dict) and not set(r) - set(FIELDS) and flight(r)
                                             for r in data["flights"]):
        raise ValueError("Invalid flight in the log")
    return data


def stored(path=None):
    """Every flight kept so far. A damaged file raises, so that it is never written over."""
    path = path or PATH
    if not path.exists() and not safefile.backup(path).is_file():
        return ()
    return tuple(map(flight, safefile.read_json(path, valid)["flights"]))


def keep(flights, path=None):
    """Add what is new. Reading the same saved data again adds nothing. -> how many were added."""
    if not flights:
        return 0
    old = {f.key: f for f in stored(path)}
    new = {f.key: f for f in flights if f.key not in old}
    if new:
        rows = sorted({**old, **new}.values(), key=lambda f: (f.at, f.start, f.end))[-MOST:]
        safefile.replace_json(path or PATH, dict(version=1, flights=list(map(_row, rows))), valid)
    return len(new)


# ---- what they add up to

@dataclass(frozen=True)
class Times:
    """The flights of one route in one direction that can be trusted, in seconds without the perk."""
    side: int
    start: int
    end: int
    via: tuple
    samples: tuple
    last: int
    changed: bool = False       # an update changed the time, so older flights no longer count
    build: str = ""             # the newest game version among them

    @property
    def seconds(self):
        return round(median(self.samples), 1)

    @property
    def unusual(self):
        usual = self.seconds
        return sum(abs(s - usual) > max(3, usual * ODD) for s in self.samples) if len(self.samples) >= ENOUGH else 0

    @property
    def words(self):
        """Such as "3 flights, 178-181 s"."""
        low, high = round(min(self.samples)), round(max(self.samples))
        text = f"{len(self.samples)} flight{'s' * (len(self.samples) > 1)}, {low}"
        return text + (f"–{high}" if high > low else "") + " s" + (f", {self.unusual} unusual" if self.unusual else "")


def problem(f, om):
    """Why a flight doesn't count, or "" when it does."""
    if f.side is None or f.start not in om.nodes or f.end not in om.nodes:
        return "unknown flight point"
    if f.flier is None:
        return "Frequent Flier not recorded"
    if f.via is None:
        return "stops not known"
    spot = travel.to_world(*f.land) if f.land and f.land[0] in outdoor.ZONES else None
    if spot is None:
        return "landing place not recorded"
    _, continent, x, y, _ = om.nodes[f.end]
    if spot[0] != continent or math.dist(spot[1:], (x, y)) > AT_STOP:
        return "landed somewhere else"
    return ""


def total(route, flights):
    """Keep every flight, unless the newest game version made this route clearly longer or shorter."""
    versions = defaultdict(list)
    for f in sorted(flights, key=lambda f: f.at):
        versions[f.build].append(f)
    newest = versions[max(flights, key=lambda f: f.at).build]
    older = [f.base for f in flights if f.build != newest[0].build]
    now = median(f.base for f in newest)
    changed = bool(older) and abs(median(older) - now) > max(3, now * ODD)
    used = newest if changed else flights
    return Times(*route, tuple(round(f.base, 1) for f in used), last=max(f.at for f in used),
                 changed=changed, build=newest[0].build)


def summarise(om, flights):
    """({(side, start, end, stops): Times}, {reason: how many didn't count})."""
    routes, left_out = defaultdict(list), defaultdict(int)
    for f in flights:
        why = problem(f, om)
        if why:
            left_out[why] += 1
        else:
            routes[f.side, f.start, f.end, f.via].append(f)
    return {route: total(route, found) for route, found in routes.items()}, dict(left_out)


class Yours(NamedTuple):
    """Everything this computer knows of your own flights."""
    om: travel.OpenMap
    flights: tuple
    flown: dict             # summarise's routes
    left_out: dict
    trouble: bool           # the private file can't be read or saved, so these are only what the addon still holds


def yours(loaded, addons):
    """Keep the flights that were just read, and sum up all of them. `loaded` is the snapshot's data."""
    om, trouble = travel.OpenMap(addons), False
    fresh = (loaded.get("flights") or {}).get("flights") or ()
    try:
        keep(fresh)
        fresh = stored()
    except (OSError, ValueError, RecursionError):
        errlog.note()
        trouble = True
    return Yours(om, fresh, *summarise(om, fresh), trouble)


@dataclass(frozen=True)
class Route:
    """A line of the "what to time next" list."""
    start: int
    end: int
    via: tuple
    current: float | None       # seconds the planner uses, None for a journey with stops
    estimated: bool
    times: Times | None

    @property
    def advice(self):
        count = len(self.times.samples) if self.times else 0
        if self.via:
            return "Whole journey, for interest"
        if count >= ENOUGH:
            return "Timed"
        if count:
            return "One or two more would settle it"
        return "Only an estimate: fly this one" if self.estimated else ""


def coverage(om, side, known, found):
    """Routes worth a flight first, then the rest you have flown. `known` limits it to learned points."""
    rows = []
    for start, end, length, _ in om.paths:
        times = found.get((side, start, end, ()))
        if not om.nodes[start][4] & om.nodes[end][4] & side:
            continue
        current, estimated = om.flight(start, end, side) or (length / 30, True)
        reachable = known is None or {start, end} <= known
        if times or estimated and reachable:
            rows.append(Route(start, end, (), current, estimated, times))
    rows += [Route(t.start, t.end, t.via, None, False, t) for t in found.values() if t.via and t.side == side]

    def order(row):
        count = len(row.times.samples) if row.times else 0
        return bool(row.via), count >= ENOUGH, not row.estimated, count, row.current or 0, row.start, row.end
    return sorted(rows, key=order)
