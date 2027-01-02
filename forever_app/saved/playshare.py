"""What your characters' play looked like, for other players: time, XP, kills, drops and loot by place, without saying who played.

The companion addon records it for each character (companion.recordings). Only what is listed here leaves: a new field of the addon
stays out until somebody adds it. A character becomes a number and a class. Kept apart when it comes from somebody else, and nothing
counts with it yet.
"""
from dataclasses import dataclass
from datetime import date
import json
import math
import re
import time

from forever_app.saved import swaps

STATES = "fight way still town dead flight away".split()
ORIGINS = "kill quest other rest group".split()
SOURCES = "kill skin mine herb fish other".split()
CLASSES = "DRUID HUNTER MAGE PALADIN PRIEST ROGUE SHAMAN WARLOCK WARRIOR".split()
CHARACTERS, ROWS, AREA = 50, 20_000, 180
TOP = 10**10                    # of any number
WHOLE = {"map", "level", "id", "n", "item", "difficulty"}
TIMES = {"map", "level", "kills", "deaths", "grey", "uncertain"}
GROUPS = {"s": STATES, "xp": ORIGINS, "money": ("loot", "quest"), "amounts": SOURCES}

# {the list: (what each row may hold, its groups of numbers)}. "area" is the only text in any of them.
LISTS = {
    "zones": (TIMES, ("s", "xp", "money")),
    "areas": (TIMES | {"area"}, ("s", "xp", "money")),
    "kills": ({"map", "area", "level", "diff", "id", "n", "xp", "rest", "group"}, ()),
    "fights": ({"map", "area", "level", "diff", "n", "seconds", "wait", "gaps"}, ()),
    "drops": ({"map", "area", "item"}, ("amounts",)),
}
RUN = {"map", "difficulty", "seconds", "outside", "partial", "bosses", "parts"}
PART = {"level", "party", "s", "xp", "kills", "deaths", "mobs"}


@dataclass(frozen=True)
class Record:
    """One character's play."""
    number: int
    cls: str
    month: str          # of the newest part, such as 2027-01
    lists: dict
    addon: str = ""     # versions
    game: str = ""
    sender: str = ""
    by: str = ""
    reuse: bool = False

    @property
    def key(self):
        return self.sender, self.number

    @property
    def count(self):
        """Seconds of play, without the breaks."""
        return sum(n for row in self.lists["zones"] for state, n in row.get("s", {}).items() if state != "away")

    @property
    def kills(self):
        return sum(row.get("kills", 0) for row in self.lists["zones"])


# ---- your own

def _numbers(row, keys):
    return {key: row[key] for key in keys if type(row.get(key)) in (int, float) and row[key]}


def _row(row, name, scrub):
    """One of the companion's rows with what its list allows."""
    fields, groups = LISTS[name]
    out = {"map": row["map"], **_numbers(row, sorted(fields - {"map", "area", "item"}))}
    if name == "drops":
        out["item"] = row["id"]
    if "area" in fields and row.get("part"):
        area = " ".join(row["part"].split())[:AREA]
        if area.isprintable() and scrub(area) == area:          # the game's own name of a place, and never anybody's
            out["area"] = area
    for group in groups:
        found = {key: n for key, n in _numbers(row.get(group) or {}, GROUPS[group]).items() if n > 0}
        if found:
            out[group] = found
    return out


def _run(run):
    """A dungeon run with its length in place of the day and hour."""
    parts = [{"level": part["level"], "party": part["party"], **_numbers(part, ("kills", "deaths")),
              "s": part["s"], "xp": part["xp"], "mobs": [[level, mob.get("n", 0), mob.get("xp", 0)] for level, mob in sorted(part["mobs"].items())]}
             for part in run["parts"]]
    return {**_numbers(run, ("map", "difficulty", "outside")), "seconds": max(0, run.get("at", run["start"]) - run["start"]),
            "partial": run["partial"], "bosses": run["bosses"], "parts": parts}


def _month(ledger):
    """Of the newest thing in a ledger."""
    found = [row.get("at", 0) for name in ("rows", "areas", "mobs", "samples", "quests", "runs") for row in ledger.get(name, ())]
    return date.fromtimestamp(max(found, default=0) or time.time()).strftime("%Y-%m")


def mine(ledgers, classes, scrub, report=None):
    """Your own characters with anything recorded, the most played first. `ledgers` is {who: the companion's}, `classes` {who: class},
    `scrub` masks local names, and `report` has the versions of the addon and the game."""
    found = []
    for who, ledger in ledgers.items():
        names = {"zones": "rows", "areas": "areas", "kills": "mobs", "fights": "samples", "drops": "items"}
        lists = {name: [_row(row, name, scrub) for row in ledger.get(part, ())][:ROWS] for name, part in names.items()}
        lists["runs"] = [_run(run) for run in ledger.get("runs", ()) if run["map"] and run["parts"]]
        cls = str(classes.get(who) or "").replace(" ", "").upper()
        if any(lists.values()):
            found.append(Record(0, cls if cls in CLASSES else "", _month(ledger), lists,
                                _version((report or {}).get("addon")), _version((report or {}).get("game"))))
    found.sort(key=lambda record: -record.count)
    return [Record(n, r.cls, r.month, r.lists, r.addon, r.game) for n, r in enumerate(found[:CHARACTERS], 1)]


def _version(text):
    return text if isinstance(text, str) and re.fullmatch(r"[\w.]{1,40}", text) else ""


def fitting(records, room):
    """As many of the characters, in their order, as go into so many bytes."""
    kept = []
    for record in records:
        room -= len(json.dumps(_document(record), ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        if room < 0:
            break
        kept.append(record)
    return kept


# ---- a file for someone else, and what others sent

def _document(record):
    return {"number": record.number, "class": record.cls, "month": record.month, "addon": record.addon, "game": record.game, **record.lists}


def _need(good):
    if not good:
        raise ValueError("Invalid play in the file.")


def _number(value, low=0, high=TOP):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def _group(found, keys):
    _need(isinstance(found, dict) and set(found) <= set(keys) and all(map(_number, found.values())))


def _check_row(row, fields, groups):
    _need(isinstance(row, dict) and not set(row) - fields - set(groups) and "map" in row)
    for key, value in row.items():
        if key in groups:
            _group(value, GROUPS[key])
        elif key == "area":
            _need(isinstance(value, str) and 0 < len(value) <= AREA and value.isprintable())
        else:
            _need(_number(value, -60, 60) if key == "diff" else _number(value) and (key not in WHOLE or type(value) is int))


def _check_run(run):
    _need(isinstance(run, dict) and not set(run) - RUN and {"map", "seconds", "bosses", "parts"} <= set(run) and type(run.get("partial")) is bool)
    _need(all(_number(run.get(key, 0)) for key in ("map", "difficulty", "seconds", "outside")))
    _need(isinstance(run["bosses"], list) and len(run["bosses"]) <= 50 and all(type(boss) is int and 0 < boss < TOP for boss in run["bosses"]))
    _need(isinstance(run["parts"], list) and 1 <= len(run["parts"]) <= 20)
    for part in run["parts"]:
        _need(isinstance(part, dict) and not set(part) - PART and {"level", "party", "s", "xp", "mobs"} <= set(part))
        _need(type(part["level"]) is int and 1 <= part["level"] <= 60 and all(_number(part.get(key, 0)) for key in ("kills", "deaths")))
        _need(isinstance(part["party"], list) and len(part["party"]) <= 4 and all(type(n) is int and 0 <= n <= 63 for n in part["party"]))
        _need(isinstance(part["mobs"], list) and len(part["mobs"]) <= 80 and all(
            isinstance(mob, list) and len(mob) == 3 and all(map(_number, mob)) for mob in part["mobs"]))
        _group(part["s"], STATES)
        _group(part["xp"], ORIGINS)


def _record(raw, sender, by, reuse):
    lists = {*LISTS, "runs"}
    _need(isinstance(raw, dict) and set(raw) == {"number", "class", "month", "addon", "game"} | lists)
    _need(type(raw["number"]) is int and 1 <= raw["number"] <= CHARACTERS and raw["class"] in ("", *CLASSES) and swaps.is_month(raw["month"]))
    _need(all(raw[key] == "" or _version(raw[key]) for key in ("addon", "game")))
    _need(all(isinstance(raw[name], list) and len(raw[name]) <= ROWS for name in lists))
    for name, (fields, groups) in LISTS.items():
        for row in raw[name]:
            _check_row(row, fields, groups)
    for run in raw["runs"]:
        _check_run(run)
    return Record(raw["number"], raw["class"], raw["month"], {name: raw[name] for name in (*LISTS, "runs")}, raw["addon"], raw["game"], sender, by, reuse)


class Play(swaps.Swap):
    """A player's characters belong together: a newer file takes the place of all that they sent before."""

    def add(self, records):
        me, before = self.load()
        senders = {record.sender for record in records}
        self._store(me or swaps.new_sender(), [*(r for r in before if r.sender not in senders), *records])

    def state(self, records):
        """What one player's characters are beside what they sent before."""
        old = [r for r in self.load()[1] if r.sender == records[0].sender]
        if not old:
            return swaps.NEW
        if sorted(map(json.dumps, map(_document, old))) == sorted(map(json.dumps, map(_document, records))):
            return swaps.SAME
        then, now = ((max(r.month for r in found), sum(r.count for r in found)) for found in (old, records))
        return swaps.OLDER if then > now else swaps.NEWER


SWAP = Play("play", "characters", _document, _record, "", most=CHARACTERS, kept=5000)
