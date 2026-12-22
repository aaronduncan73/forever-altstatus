"""The player's hazards and saved journeys as one checked JSON document."""
from dataclasses import dataclass, replace
import math
from uuid import uuid4

from .edits import Trip
from .hazards import AREA, CIRCLE, LINE, STRENGTHS, Rule, levels
from .tracks import Track

FILE = "map-journeys.json"
MOST = 500          # of either kind
POINTS = {AREA: (3, 200), CIRCLE: (1, 1), LINE: (2, 200)}
LONGEST = {"name": 80, "place": 120, "notes": 4000, "by": 80}
SHARED = {"by": "", "reuse": True}      # who made it, and whether they let others pass it on
WALKED = {**SHARED, "walked": False}    # what a file may leave out when it says nothing new


@dataclass(frozen=True)
class Named:
    """A walk worth keeping. Start and end are world (continent, X, Y)."""
    id: str
    name: str
    start: tuple
    end: tuple
    start_name: str = ""
    end_name: str = ""
    points: tuple = ()
    roads: bool = False
    quest: int | None = None
    notes: str = ""
    rules: tuple | None = None      # the hazards as they were, when asked for. None uses today's
    on: bool = True
    by: str = ""
    reuse: bool = True
    walked: bool = False            # someone recorded this very walk, in this direction

    @property
    def trip(self):
        return Trip(self.points, self.roads)

    def back(self):
        """The other way round, as a new journey. The walk is worked out again when opened."""
        return replace(self, id=new_id(), name=clip(self.name, " (back)"), start=self.end, end=self.start,
                       start_name=self.end_name, end_name=self.start_name, points=self.points[::-1], walked=False)

    def copy(self):
        return replace(self, id=new_id(), name=clip(self.name, " (copy)"))


@dataclass(frozen=True)
class Book:
    hazards: tuple = ()
    journeys: tuple = ()
    paths: tuple = ()

    def put(self, field, item):
        """Replace the one with this ID, or add it."""
        items = getattr(self, field)
        found = any(old.id == item.id for old in items)
        return replace(self, **{field: tuple(item if old.id == item.id else old for old in items)
                                + (() if found else (item,))})

    def drop(self, field, id):
        return replace(self, **{field: tuple(old for old in getattr(self, field) if old.id != id)})


def new_id():
    return uuid4().hex


def clip(name, ending):
    return name[:LONGEST["name"]-len(ending)] + ending


def need(ok, what):
    if not ok:
        raise ValueError(f"Invalid {what}")


def number(value, what="number"):
    need(type(value) in (int, float) and math.isfinite(value) and abs(value) < 1e6, what)
    return value


def words(value, limit, what="text"):
    need(isinstance(value, str) and len(value) <= limit, what)
    return value


def spot(value, size=2):
    need(isinstance(value, list) and len(value) == size, "position")
    return tuple(number(v, "position") for v in value)


def fields(raw, known, what, optional=()):
    need(isinstance(raw, dict) and set(raw) - set(optional) == set(known.split()), what)


def origin(raw):
    """(by, reuse) of a record. Your own have neither in the file."""
    need(type(raw.get("reuse", True)) is bool, "permission")
    return words(raw.get("by", ""), LONGEST["by"], "credit"), raw.get("reuse", True)


def hazard(raw):
    fields(raw, "id name kind continent points radius strength way levels on", "hazard", SHARED)
    need(raw["kind"] in POINTS, "hazard shape")
    least, most = POINTS[raw["kind"]]
    need(isinstance(raw["points"], list) and least <= len(raw["points"]) <= most, "hazard points")
    need(raw["strength"] in STRENGTHS and type(raw["on"]) is bool, "hazard rule")
    need(type(raw["way"]) is int and raw["way"] in ((-1, 0, 1) if raw["kind"] == LINE else (0,)), "hazard direction")
    need(type(raw["continent"]) is int, "continent")
    radius = number(raw["radius"], "radius")
    need(0 < radius <= 5000 if raw["kind"] == CIRCLE else radius == 0, "radius")
    span = raw["levels"]
    if span is not None:
        need(isinstance(span, list) and len(span) == 2 and all(type(v) is int for v in span), "level range")
        span = levels(*span)
    return Rule(words(raw["id"], 64), words(raw["name"], LONGEST["name"]), raw["kind"], raw["continent"],
                tuple(spot(p) for p in raw["points"]), radius, raw["strength"], raw["way"], span, raw["on"],
                *origin(raw))


def named(raw):
    fields(raw, "id name start end start_name end_name points roads quest notes rules on", "journey", WALKED)
    start, end = spot(raw["start"], 3), spot(raw["end"], 3)
    need(type(start[0]) is int and start[0] == end[0], "journey continent")
    need(isinstance(raw["points"], list) and len(raw["points"]) <= 200, "waypoints")
    need(all(type(v) is bool for v in (raw["roads"], raw["on"], raw.get("walked", False))), "journey setting")
    need(raw["quest"] is None or type(raw["quest"]) is int and 0 < raw["quest"] < 10**7, "quest")
    rules = raw["rules"]
    need(rules is None or isinstance(rules, list) and len(rules) <= MOST, "journey hazards")
    return Named(words(raw["id"], 64), words(raw["name"], LONGEST["name"]), start, end,
                 words(raw["start_name"], LONGEST["place"]), words(raw["end_name"], LONGEST["place"]),
                 tuple(spot(p) for p in raw["points"]), raw["roads"], raw["quest"],
                 words(raw["notes"], LONGEST["notes"]),
                 None if rules is None else tuple(map(hazard, rules)), raw["on"], *origin(raw), raw.get("walked", False))


def track(raw):
    fields(raw, "id name continent points way on", "path", SHARED)
    need(type(raw["continent"]) is int and type(raw["on"]) is bool, "path setting")
    need(type(raw["way"]) is int and raw["way"] in (0, 1), "path direction")
    need(isinstance(raw["points"], list) and 2 <= len(raw["points"]) <= 200, "path points")
    return Track(words(raw["id"], 64), words(raw["name"], LONGEST["name"]), raw["continent"],
                 tuple(spot(p) for p in raw["points"]), raw["way"], raw["on"], *origin(raw))


def parse(doc):
    fields(doc, "version hazards journeys", "map journeys file", {"paths"})
    need(type(doc["version"]) is int and doc["version"] in ((2,) if "paths" in doc else (1, 2)), "file version")
    for key in ("hazards", "journeys", "paths"):
        need(isinstance(doc.get(key, []), list) and len(doc.get(key, [])) <= MOST, key)
    book = Book(tuple(map(hazard, doc["hazards"])), tuple(map(named, doc["journeys"])),
                tuple(map(track, doc.get("paths", []))))
    for items in (book.hazards, book.journeys, book.paths):
        need(len({item.id for item in items}) == len(items), "repeated ID")
    return book


def plain(item):
    """Dataclasses and tuples as JSON values."""
    if isinstance(item, (Rule, Named, Track)):
        return {key: plain(value) for key in item.__dataclass_fields__
                if (value := getattr(item, key)) != WALKED.get(key, ...)}
    return [plain(v) for v in item] if isinstance(item, tuple) else item


def edition(journeys, paths):
    """1 as long as an older program can read it all, 2 with recorded walks."""
    return 2 if paths or any(j.walked for j in journeys) else 1


def document(book):
    doc = {"version": edition(book.journeys, book.paths), "hazards": plain(book.hazards), "journeys": plain(book.journeys)}
    return {**doc, "paths": plain(book.paths)} if book.paths else doc
