"""What a quest in the log still asks for, in words: done, left, and how to get each."""
from dataclasses import dataclass

from forever_app.maps import outdoor
from forever_app.program import errlog
from forever_app.quests import questiedb
from forever_altstatus.quests import checklist
from forever_altstatus.wording import listed
from forever_app.quests.questjourney import duration

FISHING = " Fishing Location"       # how the quest data names a place to fish something up


@dataclass(frozen=True)
class Line:
    mark: str
    text: str
    detail: str = ""
    met: bool = False


@dataclass(frozen=True)
class Checklist:
    summary: str
    rows: tuple[checklist.Row, ...]
    how: tuple[str, ...]            # one for each row
    hand_in: str = ""

    @property
    def title(self):
        if len(self.rows) < 2 or all(r.met for r in self.rows):
            return self.summary
        return f"{sum(r.met for r in self.rows)} of {len(self.rows)} objectives done"

    @property
    def held(self):
        return [r.name for r in self.rows if r.met]

    def lines(self, trip=None):
        """Done first, then what is left in the order of the trip. No numbers until the trip is known."""
        done, left = [], []
        places = _places(trip)
        for i, (row, how) in enumerate(zip(self.rows, self.how)):
            text = " · ".join(filter(None, (row.name, row.count)))
            if row.met:
                done.append(Line("✓", text, _fetch(row), True))
                continue
            number, where = places.get(row.target, (None, ""))
            if row.target and trip and ("do", *row.target) in {o.key for o in trip.excluded}:
                where = "left out of this trip"
            if how and where.split(" · ")[0] in how:
                where = where.partition(" · ")[2]
            detail = " · ".join(filter(None, (where, how, _fetch(row), _others(row))))
            left.append((number or len(places) + 1, i, Line(f"{number}." if number else "○", text, detail)))
        lines = done + [line for _number, _i, line in sorted(left, key=lambda entry: entry[:2])]
        if self.hand_in:
            stops = trip.stops if trip else ()
            last = next((n for n, s in enumerate(stops, 1) if s.role == "end"), None)
            detail = _where(stops[last - 1]) if last else ""
            lines.append(Line(f"{last}." if last else "○", "Hand in to " + self.hand_in, detail))
        return lines


def _places(trip):
    return {o.key[1:]: (n, _where(stop)) for n, stop in enumerate(trip.stops, 1)
            for o in stop.objectives if stop.role == "do"} if trip else {}


def _where(stop):
    zone = outdoor.ZONES.get(stop.place.map_id, ("",))[0]
    return " · ".join(filter(None, (zone, duration(stop.seconds) if stop.seconds is not None else "")))


def _fetch(row):
    return ", ".join(f"{n} in the {place}" for n, place in ((row.bank, "bank"), (row.mail, "mail")) if n)


def _others(row):
    found = {}
    for stock in row.others:
        found[stock.who] = found.get(stock.who, 0) + stock.sendable
    return ", ".join(f"{who} has {n}" for who, n in list(found.items())[:2])


def _names(ids, name):
    known = list(dict.fromkeys(filter(None, map(name, ids[:12]))))
    return ", ".join(known[:2]) + (" and others" if len(known) > 2 else "")


def _waters(db, zones, objects):
    """" in Feralas", where it is known."""
    found = [zones.get(place[0]) for object_id in objects[:2] for place in db.object_places(object_id)]
    return " in " + listed(list(dict.fromkeys(filter(None, found)))) if any(found) else ""


def _source(progress, row):
    """How an item is found, when the quest's own words don't say."""
    db = progress.db
    if row.source:
        return f"from the quest {row.source}"
    if not db or not row.target or row.target[0] != "item":
        return ""
    found = db.item_sources(row.target[1]) or {}
    if drops := _names(found.get("drops") or (), lambda npc: (db.npc(npc) or {}).get(1)):
        return "dropped by " + drops
    if objects := _names(found.get("objects") or (), db.object_name):
        return "fish for it" + _waters(db, progress.zones, found["objects"]) if FISHING in objects else "found in " + objects
    sellers = _names(found.get("vendors") or (), lambda npc: (db.npc(npc) or {}).get(1))
    return "sold by " + sellers if sellers else ""


def _how(progress, row, text):
    if row.met:
        return ""
    if words := checklist.hint(row.name, text):
        return words
    try:
        return _source(progress, row)
    except (*questiedb.DAMAGED, AttributeError, TypeError):     # missing or unexpected quest data
        errlog.note()
        return ""


def read(progress, qid, record):
    """-> Checklist for a quest in the log, or None when nothing is left to say."""
    found = progress.quest(qid, record)
    rows = checklist.rows(found, record.get("targets") or ())
    if not rows or found.ready or found.state == -1:
        return None
    people = record.get("ends") or ()
    return Checklist(found.summary(), rows, tuple(_how(progress, r, record.get("text") or ()) for r in rows),
                     people[0][2] if people else "")
