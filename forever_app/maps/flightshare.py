"""Flight times that players swap: the ones of your own that can be shared, and what everyone's add up to.

A flight is shared as its flight points, the seconds without the Frequent Flier perk, the month and the game version. See swaps.py.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from statistics import median

from forever_app.maps import flightlog, flighttimes
from forever_app.saved import swaps

SAMPLES = 50        # flights of one route
ODD, UNKNOWN = "Unusual speed", "No such direct flight"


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
    def count(self):
        return len(self.samples)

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


# ---- a file for someone else, and what others sent

def _row(record):
    return {"side": record.side, "from": record.start, "to": record.end, "seconds": list(record.samples),
            "month": record.month, "build": record.build}


def _record(raw, sender, by, reuse):
    if not isinstance(raw, dict) or set(raw) != {"side", "from", "to", "seconds", "month", "build"}:
        raise ValueError("Unexpected flight in the file.")
    samples, whole = raw["seconds"], (raw["side"], raw["from"], raw["to"])
    if not (all(type(n) is int and 1 <= n <= 10**6 for n in whole) and whole[0] <= 2 and whole[1] != whole[2]
            and isinstance(samples, list) and 1 <= len(samples) <= SAMPLES
            and all(type(s) in (int, float) and 5 <= s < 3600 for s in samples) and swaps.is_month(raw["month"])
            and isinstance(raw["build"], str) and re.fullmatch(r"[\w.]{0,40}", raw["build"])):
        raise ValueError("Invalid flight in the file.")
    return Record(*whole, tuple(sorted(samples)), raw["month"], raw["build"], sender, by, reuse)


SWAP = swaps.Swap("flight times", "flights", _row, _record, UNKNOWN)


def against(om, record):
    """What speaks against a flight that another player sent."""
    return UNKNOWN if direct(om, record.route) is None else "" if usual(om, record) else ODD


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
