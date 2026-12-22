"""The player's hazards and saved journeys as one checked JSON document."""
from dataclasses import dataclass, replace
import math
from uuid import uuid4

from .edits import Trip
from .hazards import AREA, CIRCLE, LINE, STRENGTHS, Rule, levels

FILE = "map-journeys.json"
MOST = 500          # of either kind
POINTS = {AREA: (3, 200), CIRCLE: (1, 1), LINE: (2, 200)}
LONGEST = {"name": 80, "place": 120, "notes": 4000, "by": 80}
SHARED = {"by": "", "reuse": True}      # who made it, and whether they let others pass it on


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

    @property
    def trip(self):
        return Trip(self.points, self.roads)

    def back(self):
        """The other way round, as a new journey. The walk is worked out again when opened."""
        return replace(self, id=new_id(), name=clip(self.name, " (back)"), start=self.end, end=self.start,
                       start_name=self.end_name, end_name=self.start_name, points=self.points[::-1])

    def copy(self):
        return replace(self, id=new_id(), name=clip(self.name, " (copy)"))


@dataclass(frozen=True)
class Book:
    hazards: tuple = ()
    journeys: tuple = ()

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
    fields(raw, "id name start end start_name end_name points roads quest notes rules on", "journey", SHARED)
    start, end = spot(raw["start"], 3), spot(raw["end"], 3)
    need(type(start[0]) is int and start[0] == end[0], "journey continent")
    need(isinstance(raw["points"], list) and len(raw["points"]) <= 200, "waypoints")
    need(type(raw["roads"]) is bool and type(raw["on"]) is bool, "journey setting")
    need(raw["quest"] is None or type(raw["quest"]) is int and 0 < raw["quest"] < 10**7, "quest")
    rules = raw["rules"]
    need(rules is None or isinstance(rules, list) and len(rules) <= MOST, "journey hazards")
    return Named(words(raw["id"], 64), words(raw["name"], LONGEST["name"]), start, end,
                 words(raw["start_name"], LONGEST["place"]), words(raw["end_name"], LONGEST["place"]),
                 tuple(spot(p) for p in raw["points"]), raw["roads"], raw["quest"],
                 words(raw["notes"], LONGEST["notes"]),
                 None if rules is None else tuple(map(hazard, rules)), raw["on"], *origin(raw))


def parse(doc):
    fields(doc, "version hazards journeys", "map journeys file")
    need(type(doc["version"]) is int and doc["version"] == 1, "file version")
    for key in ("hazards", "journeys"):
        need(isinstance(doc[key], list) and len(doc[key]) <= MOST, key)
    book = Book(tuple(map(hazard, doc["hazards"])), tuple(map(named, doc["journeys"])))
    for items in (book.hazards, book.journeys):
        need(len({item.id for item in items}) == len(items), "repeated ID")
    return book


def plain(item):
    """Dataclasses and tuples as JSON values."""
    if isinstance(item, (Rule, Named)):
        return {key: plain(value) for key in item.__dataclass_fields__
                if (value := getattr(item, key)) != SHARED.get(key, ...)}
    return [plain(v) for v in item] if isinstance(item, tuple) else item


def document(book):
    return {"version": 1, "hazards": plain(book.hazards), "journeys": plain(book.journeys)}
