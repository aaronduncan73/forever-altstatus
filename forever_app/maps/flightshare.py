"""Flight times as a file for another player, and what other players sent.

A file holds only the times the player ticked: the flight points, the seconds without the Frequent
Flier perk, the month and the game version. No character, account or exact moment is in it. A random
number stands for the copy of the program that made it, so that the same flights never count twice.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
import re
from statistics import median
from uuid import uuid4

from forever_app.maps import flightlog, flighttimes, journeyshare
from forever_app.program import folders, safefile
from forever_altstatus.journeys import exchange

FORMAT = "forever-altstatus.flight-times"
ENDING = ".flights.json"
FILES = [("Flight times", "*" + ENDING), ("JSON", "*.json")]
FILE = "shared-flights.json"
PATH = Path(folders.HERE).resolve() / FILE
MOST = 5000         # routes in a file, and kept
SAMPLES = 50        # flights of one route
NEW, SAME, NEWER, OLDER, ODD, UNKNOWN = (
    "New", "You have this", "Newer than you have", "Older than you have", "Unusual speed", "No such direct flight")
TAKEN = NEW, NEWER  # ticked to start with


@dataclass(frozen=True)
class Record:
    """What one player timed on one direct flight, in one direction."""
    side: int
    start: int
    end: int
    samples: tuple      # seconds without the perk, shortest first
    month: str          # of the last one, such as 2026-12
    build: str = ""
    sender: str = ""
    by: str = ""
    reuse: bool = False

    @property
    def route(self):
        return self.side, self.start, self.end

    @property
    def key(self):
        return self.sender, *self.route

    @property
    def seconds(self):
        return round(median(self.samples), 1)


def direct(om, route):
    """The yards of a direct flight that this faction can take, or None."""
    side, start, end = route
    if start in om.nodes and end in om.nodes and om.nodes[start][4] & om.nodes[end][4] & side:
        return next((length for a, b, length, _ in om.paths if (a, b) == (start, end)), None)
    return None


def usual(om, record):
    low, high = flighttimes.PACE
    return low <= direct(om, record.route) / record.seconds <= high


def mine(om, flown):
    """Your own flights that can be shared: whole direct ones that count."""
    out = [Record(t.side, t.start, t.end, tuple(sorted(t.samples[-SAMPLES:])),
                  date.fromtimestamp(t.last).strftime("%Y-%m"), t.build)
           for t in flown.values() if not t.via and direct(om, (t.side, t.start, t.end))]
    return sorted(out, key=lambda r: (r.side, om.nodes[r.start][0], om.nodes[r.end][0]))


# ---- a file for someone else

def _row(record):
    return {"side": record.side, "from": record.start, "to": record.end, "seconds": list(record.samples),
            "month": record.month, "build": record.build}


def pack(records, sender, credit, reuse):
    if not records:
        raise ValueError("Tick at least one flight.")
    doc = dict(format=FORMAT, version=1, sender=sender, by=credit, licence=exchange.LICENCE if reuse else "",
               flights=list(map(_row, records)))
    unpack(doc)
    return doc


def _record(raw, sender, by, reuse):
    if not isinstance(raw, dict) or set(raw) != {"side", "from", "to", "seconds", "month", "build"}:
        raise ValueError("Unexpected flight in the file.")
    samples, whole = raw["seconds"], (raw["side"], raw["from"], raw["to"])
    if not (all(type(n) is int and 1 <= n <= 10**6 for n in whole) and whole[0] <= 2 and whole[1] != whole[2]
            and isinstance(samples, list) and 1 <= len(samples) <= SAMPLES
            and all(type(s) in (int, float) and 5 <= s < 3600 for s in samples)
            and isinstance(raw["month"], str) and re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", raw["month"])
            and isinstance(raw["build"], str) and re.fullmatch(r"[\w.]{0,40}", raw["build"])):
        raise ValueError("Invalid flight in the file.")
    return Record(*whole, tuple(sorted(samples)), raw["month"], raw["build"], sender, by, reuse)


def unpack(doc):
    """The records of a file. ValueError when anything in it is unexpected."""
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError("This isn't a file of flight times.")
    if type(doc.get("version")) is not int or doc["version"] != 1:
        raise ValueError("The file is from a newer version of the program.")
    if set(doc) != {"format", "version", "sender", "by", "licence", "flights"} or doc["licence"] not in ("", exchange.LICENCE) \
            or not isinstance(doc["sender"], str) or not re.fullmatch(r"[0-9a-f]{32}", doc["sender"]) \
            or not isinstance(doc["by"], str) or not doc["by"].isprintable() or exchange.credit(doc["by"]) != doc["by"] \
            or not isinstance(doc["flights"], list) or not 1 <= len(doc["flights"]) <= MOST:
        raise ValueError("Unexpected content in the file.")
    found = [_record(raw, doc["sender"], doc["by"], bool(doc["licence"])) for raw in doc["flights"]]
    if len({r.route for r in found}) != len(found):
        raise ValueError("The file has the same flight twice.")
    return found


def read(path):
    return unpack(journeyshare.document(path, "a file of flight times"))


# ---- the private file

def valid(path):
    data = safefile.read_object(Path(path))
    if set(data) != {"version", "me", "flights"} or data["version"] != 1 or not isinstance(data["flights"], list) \
            or not isinstance(data["me"], str) or not re.fullmatch(r"[0-9a-f]{32}", data["me"]) or len(data["flights"]) > MOST:
        raise ValueError("Unknown file of shared flights")
    list(map(_kept, data["flights"]))
    return data


def _kept(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("sender"), str) or not isinstance(raw.get("by"), str) \
            or type(raw.get("reuse")) is not bool:
        raise ValueError("Invalid shared flight")
    return _record({k: v for k, v in raw.items() if k not in ("sender", "by", "reuse")}, raw["sender"], raw["by"], raw["reuse"])


def load(path=None):
    """(this copy's random number, what others sent). A damaged file raises, so that it is never written over."""
    path = path or PATH
    if not path.exists() and not safefile.backup(path).is_file():
        return "", ()
    data = safefile.read_json(path, valid)
    return data["me"], tuple(map(_kept, data["flights"]))


def store(me, records, path=None):
    rows = [dict(_row(r), sender=r.sender, by=r.by, reuse=r.reuse) for r in sorted(records, key=lambda r: r.key)]
    if len(rows) > MOST:
        raise ValueError("That is more flights than can be kept.")
    safefile.replace_json(path or PATH, dict(version=1, me=me, flights=rows), valid)


def sender(path=None):
    """This copy's random number, made the first time something is shared."""
    me, records = load(path)
    if not me:
        me = uuid4().hex
        store(me, records, path)
    return me


def offers(om, incoming, path=None):
    """[(record, what it is beside what you have)] of a file, or ValueError when it is your own."""
    me, records = load(path)
    if incoming[0].sender == me:
        raise ValueError("You made this file yourself, so there is nothing new in it.")
    have = {r.key: r for r in records}

    def state(record):
        old = have.get(record.key)
        if direct(om, record.route) is None:
            return UNKNOWN
        if old and (old.samples, old.month, old.build) == (record.samples, record.month, record.build):
            return SAME
        if old and (old.month, len(old.samples)) > (record.month, len(record.samples)):
            return OLDER
        return ODD if not usual(om, record) else NEWER if old else NEW
    return [(record, state(record)) for record in incoming]


def add(records, path=None):
    """Keep these. What the same player sent before for a flight is replaced, never added to."""
    me, before = load(path)
    store(me or uuid4().hex, {r.key: r for r in (*before, *records)}.values(), path)


def remove(keys, path=None):
    me, before = load(path)
    store(me, [r for r in before if r.key not in keys], path)


# ---- what they add up to

def _flights(record):
    year, month = map(int, record.month.split("-"))
    at = int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp())
    return [flightlog.Flight(at, record.start, record.end, record.side, s, 1, (), False, record.build) for s in record.samples]


def together(records):
    """{(side, start, end): (seconds, words)} of every player's flights on a route."""
    routes = defaultdict(list)
    for record in records:
        routes[record.route].append(record)
    out = {}
    for route, found in routes.items():
        times = flightlog.total((*route, ()), [f for r in found for f in _flights(r)])
        who = f"{len(found)} players" if len(found) > 1 else found[0].by or "another player"
        out[route] = times.seconds, f"From {who}: {times.words}"
    return out
