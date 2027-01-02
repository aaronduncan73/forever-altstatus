"""Flight times measured by you, other players or the InFlight addon, kept in a private file on this computer.

`check` compares them with the times in use and changes nothing. `save`
stores what can be trusted. The planner reads only that file, so InFlight stays optional.
InFlight's Lua is read as data and never run. Its times are for a flight without speed
perks, without the time it takes to board.
"""
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
from pathlib import Path
import re
from typing import Any

from forever_app.program import folders, safefile
from forever_app.saved import luasv

FILE = "flight-times.json"
PATH = Path(folders.HERE).resolve() / FILE
LIMIT = 8 * 1024 * 1024
SIDES = {"Alliance": 1, "Horde": 2}
PACE = 25, 35       # yards a second. Known Forever flights keep to 28-30
CLOSE = .05         # times this near each other agree
CLASSIC, FOREVER, MINE, OTHERS = "Classic Era", "Forever", "your flight", "other players"
USE, REVIEW, SAME = "use", "review", "same"


class Unsupported(ValueError):
    """InFlight's files aren't in a form this program knows."""


@dataclass(frozen=True)
class Row:
    """One direct flight InFlight has a time for."""
    side: int
    start: int
    end: int
    seconds: int
    source: str
    current: float      # what the planner would use without InFlight
    estimated: bool     # whether that is only a guess
    pace: float         # yards a second InFlight's time works out to
    advice: str
    flown: str = ""     # the timed flights in words, when they are the source

    @property
    def key(self):
        return f"{self.side}:{self.start}:{self.end}"

    @property
    def reason(self):
        if self.flown:
            odd = not PACE[0] <= self.pace <= PACE[1]
            return ("" if self.source == OTHERS else "Yours: ") + self.flown + (" (unusual speed)" if odd else "")
        if self.advice == REVIEW:
            return ("An unusual speed for this distance" if not PACE[0] <= self.pace <= PACE[1] else
                    "Differs from a measured time")
        return "Replaces an estimate" if self.estimated else "Your own measurement"


@dataclass
class Report:
    version: str = ""
    digest: str = ""
    rows: list = field(default_factory=list)
    agree: int = 0          # already the same as a measured time
    longer: int = 0         # whole journeys through several flight points, never used as one flight
    unknown: int = 0        # flight points the map doesn't have
    rejected: int = 0       # times that can't be right
    missing: str = ""       # why InFlight couldn't be read, when your own flights were


def table(text, name):
    """One literal `local name = { ... }`, read without running anything."""
    found = re.search(r"(?ms)^local " + name + r" = (\{.*?^\})", text)
    if not found:
        raise Unsupported(f"InFlight has no {name} table")
    try:
        return luasv.load(f"{name} = {found[1]}")[name]
    except (ValueError, RecursionError) as err:
        raise Unsupported(f"InFlight's {name} table could not be read") from err


def read(path):
    if path.stat().st_size > LIMIT:
        raise Unsupported(path.name + " is too large")
    return path.read_bytes()


def times(nodes, source, found, report):
    """Add {(side, start, end): (seconds, source)} from one of InFlight's tables."""
    if not isinstance(nodes, dict) or not set(nodes) & set(SIDES):
        raise Unsupported("InFlight's times aren't grouped by faction")
    for faction, side in SIDES.items():
        for start, ends in (nodes.get(faction) or {}).items():
            for end, seconds in ends.items() if isinstance(ends, dict) else ():
                if end == "name":
                    continue
                if type(start) is int and type(end) is int and type(seconds) in (int, float) and 5 <= seconds < 3600:
                    found[side, start, end] = seconds, source
                else:
                    report.rejected += 1


def collect(addon, saved=None):
    """InFlight's own Forever times, over its Classic Era ones, under this player's flights."""
    try:
        toc = (addon / "InFlight.toc").read_text(encoding="utf-8-sig")
        raw = read(addon / "Defaults.lua")
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as err:
        raise Unsupported("InFlight isn't installed") from err
    version = re.search(r"(?mi)^##\s*Version:\s*(\S+)", toc)
    report, found = Report(version[1] if version else "unknown"), {}
    digest = hashlib.sha256(raw)
    times(table(text, "global_classic"), CLASSIC, found, report)
    times(table(text, "global_forever"), FOREVER, found, report)
    if saved and saved.is_file():
        raw = read(saved)
        digest.update(raw)
        try:
            mine = luasv.load(raw.decode("utf-8-sig")).get("InFlightDB") or {}
        except (ValueError, UnicodeDecodeError, RecursionError) as err:
            raise Unsupported("InFlight's saved flights could not be read") from err
        # Other game versions share the format, never the times. No flights saved is normal.
        if mine.get("version") == "forever" and mine.get("global"):
            times(mine["global"], MINE, found, report)
    report.digest = digest.hexdigest()
    return found, report


def advise(seconds, source, current, estimated, pace):
    if abs(seconds-current) <= max(2, current*CLOSE) and not estimated:
        return SAME
    if not PACE[0] <= pace <= PACE[1]:
        return REVIEW
    return USE if estimated or source == MINE else REVIEW


def advise_flown(times, current, estimated, pace):
    """One clean flight beats an estimate. A measured time takes two that say otherwise."""
    advice = advise(times.seconds, MINE, current, estimated, pace)
    return REVIEW if advice == USE and not estimated and len(times.samples) < 2 else advice


def check(om, addon, saved=None, flown=None, others=None):
    """Compare with the times in use. `om` is a travel.OpenMap. Nothing is written.

    `flown` is flightlog.summarise's routes and `others` is flightshare.together's. Your own flights
    come first, then those of other players, then the times that come with InFlight.
    """
    flown = {(t.side, t.start, t.end): t for t in (flown or {}).values() if not t.via}
    try:
        found, report = collect(Path(addon), saved)
    except Unsupported as err:
        if not flown and not others:
            raise
        found, report = {}, Report(missing=str(err))
    others = {k: v for k, v in (others or {}).items() if k not in flown and found.get(k, (0, ""))[1] != MINE}
    found.update((key, (seconds, OTHERS)) for key, (seconds, _) in others.items())
    found.update((key, (t.seconds, MINE)) for key, t in flown.items())
    direct = {(a, b): length for a, b, length, _ in om.paths}
    for (side, start, end), (seconds, source) in sorted(found.items()):
        if start not in om.nodes or end not in om.nodes:
            report.unknown += 1
        elif (start, end) not in direct:
            report.longer += 1
        elif om.nodes[start][4] & om.nodes[end][4] & side:
            length = direct[start, end]
            current, estimated = om.standard(start, end, side) or (length/30, True)
            mine, pace = flown.get((side, start, end)), length/seconds
            row = Row(side, start, end, seconds, source, current, estimated, pace,
                      advise_flown(mine, current, estimated, pace) if mine else
                      advise(seconds, source, current, estimated, pace),
                      mine.words if mine else others[side, start, end][1] if source == OTHERS else "")
            if row.advice == SAME:
                report.agree += 1
            else:
                report.rows.append(row)
    return report


# ---- the private file

def valid(path):
    data = safefile.read_object(Path(path))
    if set(data) != {"version", "source", "times", "choices"} or data["version"] != 1:
        raise ValueError("Unknown flight times file")
    if not isinstance(data["source"], dict) or not isinstance(data["choices"], dict) or not isinstance(data["times"], dict):
        raise ValueError("Invalid flight times file")
    theirs = data["source"].get("others", [])
    if not isinstance(theirs, list) or not all(isinstance(key, str) and key in data["times"] for key in theirs):
        raise ValueError("Invalid flight times file")
    for key, value in data["times"].items():
        if not re.fullmatch(r"[12]:\d{1,6}:\d{1,6}", key) or type(value) not in (int, float) or not 5 <= value < 3600:
            raise ValueError("Invalid flight time")
    if not all(type(v) is bool for v in data["choices"].values()):
        raise ValueError("Invalid choice")
    return data


def stamp(path=None):
    try:
        found = (path or PATH).stat()
        return found.st_mtime_ns, found.st_size
    except OSError:
        return None


def stored(path=None) -> dict[str, Any]:
    try:
        return safefile.read_json(path or PATH, valid)
    except (OSError, ValueError, RecursionError):
        return dict(version=1, source={}, times={}, choices={})


@lru_cache(maxsize=2)
def _load(path, _stamp):
    return {tuple(map(int, key.split(":"))): seconds for key, seconds in stored(path)["times"].items()}


def load():
    """{(side, start, end): seconds} for the planner."""
    found = stamp()
    return _load(PATH, found) if found else {}


def document(report, choices, before=None):
    """What to store. `choices` are the player's own yes or no, and outlast every update.
    Without InFlight, the times it gave `before` stay as they are. Another player's time goes when their flights go."""
    listed = {r.key for r in report.rows} | set((before or {}).get("source", {}).get("others", ()))
    used = {k: v for k, v in (before or {}).get("times", {}).items() if report.missing and k not in listed}
    used |= {r.key: r.seconds for r in report.rows if choices.get(r.key, r.advice == USE)}
    source: dict[str, Any] = dict((before or {}).get("source", {})) if report.missing else dict(
        addon="InFlight", version=report.version, sha256=report.digest)
    source.pop("others", None)
    theirs = [r.key for r in report.rows if r.source == OTHERS and r.key in used]
    if theirs:
        source["others"] = theirs
    return dict(version=1, source=source,
                times=used, choices=dict(sorted(choices.items())))


def save(report, choices, path=None):
    """Store the times. False when nothing had to change."""
    path = path or PATH
    before = stored(path)
    data = document(report, choices, before)
    if stamp(path) and before == data:
        return False
    safefile.replace_json(path, data, valid)
    return True


def fill(report, path=None):
    """Use other players' times where there is only an estimate so far, and leave every other time as it is. -> how many."""
    path = path or PATH
    data = stored(path)
    theirs = set(data["source"].get("others", ()))
    new = {r.key: r.seconds for r in report.rows if r.source == OTHERS and r.advice == USE and data["choices"].get(r.key, True)
           and (r.key not in data["times"] or r.key in theirs)}
    if any(data["times"].get(key) != seconds for key, seconds in new.items()):
        source = {**data["source"], "others": sorted(theirs | set(new))}
        safefile.replace_json(path, {**data, "source": source, "times": {**data["times"], **new}}, valid)
    return len(new)


def withdraw(left, path=None):
    """Stop using other players' times for the routes that aren't in `left` any more."""
    path = path or PATH
    data = stored(path)
    gone = {k for k in data["source"].get("others", ()) if tuple(map(int, k.split(":"))) not in left}
    if gone:
        source = {**data["source"], "others": [k for k in data["source"]["others"] if k not in gone]}
        safefile.replace_json(path, {**data, "source": source,
                                     "times": {k: v for k, v in data["times"].items() if k not in gone}}, valid)


def undo(path=None):
    """Go back to the file before the last update."""
    path = path or PATH
    safefile.replace_json(path, valid(safefile.backup(path)), valid)
