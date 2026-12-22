"""Hazards and saved journeys as a file for another player, and what importing one would change.

A document holds only the chosen records: positions in world yards (X north, Y west) on a
continent, with the zone they are in for reference. Nothing here reads or writes files.
"""
from dataclasses import dataclass, replace
import math

from .tracks import Track
from .book import LONGEST, MOST, Book, Named, edition, fields, hazard, named, need, new_id, plain, track, words

FORMAT = "forever-altstatus.map-routes"
LICENCE = "CC-BY-4.0"
UNITS = "world yards: X north, Y west"
HAZARDS, JOURNEYS, PATHS = "hazards", "journeys", "paths"
KINDS = {HAZARDS: hazard, JOURNEYS: named, PATHS: track}

NEW, SAME, CHANGED = "New", "Already yours", "Different from yours"
SKIP, ADD, THEIRS, BOTH = "Skip", "Add", "Use theirs", "Keep both"
CHOICES = {NEW: (ADD, SKIP), SAME: (SKIP,), CHANGED: (SKIP, THEIRS, BOTH)}


def spots(item):
    """Every position in a record, as (continent, X, Y)."""
    if isinstance(item, Named):
        return [item.start, *((item.start[0], *p) for p in item.points), item.end]
    return [(item.continent, *p) for p in item.points]


def kind(item):
    return JOURNEYS if isinstance(item, Named) else PATHS if isinstance(item, Track) else HAZARDS


def zone(item, zone_of):
    """The zone a record belongs to. Every record needs one position this program has a map for."""
    return next((mid for mid in (zone_of(*spot) for spot in spots(item)) if mid), None)


def shareable(item):
    """A record from someone who didn't allow it to be passed on stays here."""
    return not item.by or item.reuse


def outgoing(item, credit, reuse, scrub):
    """The record exactly as it will be sent."""
    clean = {key: scrub(getattr(item, key)) for key in ("name", "notes", "start_name", "end_name") if hasattr(item, key)}
    clean["name"] = clean["name"].strip() or "Unnamed"
    if getattr(item, "rules", None):
        clean["rules"] = tuple(outgoing(r, credit, reuse, scrub) for r in item.rules if shareable(r))
    if not item.by:
        alias = credit.strip()
        clean.update(by=alias if scrub(alias) == alias else "", reuse=reuse)
    return replace(item, on=True, **clean)


def pack(chosen, credit, reuse, scrub, zone_of):
    """The document for the chosen hazards and journeys."""
    records = {name: [] for name in KINDS}
    version = edition([i for i in chosen if kind(i) == JOURNEYS], any(kind(i) == PATHS for i in chosen))
    for item in chosen:
        need(shareable(item), "choice: its author didn't allow it to be passed on")
        sent = outgoing(item, credit, reuse, scrub)
        records[kind(item)].append({"zone": zone(sent, zone_of), **plain(sent)})
    need(chosen, "choice: tick something to share")
    if not records[PATHS]:
        del records[PATHS]
    doc = dict(format=FORMAT, version=version, units=UNITS, licence=LICENCE if reuse else "", **records)
    unpack(doc, zone_of)
    return doc


def unpack(doc, zone_of):
    """The records of a document as a Book. Raises ValueError on anything unexpected."""
    fields(doc, "format version units licence hazards journeys", "file", {PATHS})
    need(doc["format"] == FORMAT, "file: it doesn't hold shared journeys")
    need(type(doc["version"]) is int and doc["version"] in ((2,) if PATHS in doc else (1, 2)), "file version")
    need(doc["units"] == UNITS and doc["licence"] in ("", LICENCE), "file details")
    found = {}
    for name, parse in KINDS.items():
        rows = doc.get(name, [])
        need(isinstance(rows, list) and len(rows) <= MOST, name)
        found[name] = tuple(received(raw, parse, zone_of) for raw in rows)
        need(len({item.id for item in found[name]}) == len(rows), "repeated ID")
    need(any(found.values()), "file: it is empty")
    return Book(**found)


def received(raw, parse, zone_of):
    need(isinstance(raw, dict) and type(raw.get("zone")) is int, "zone")
    item = parse({key: value for key, value in raw.items() if key != "zone"})
    for text in (item.id, item.name, item.by, getattr(item, "start_name", ""), getattr(item, "end_name", "")):
        need(text.isprintable(), "text")
    need("\x00" not in getattr(item, "notes", ""), "notes")
    need(item.id and item.name.strip(), "name")
    need(zone(item, zone_of), "position: this program has no map there")
    return item


def same(a, b):
    """Whether two records say the same thing, whoever sent them and whether or not they are on."""
    def core(item):
        rules = getattr(item, "rules", None)
        inner = {"rules": tuple(map(core, rules))} if rules else {}
        return replace(item, id="", on=True, by="", reuse=True, **inner)
    return core(a) == core(b)


@dataclass(frozen=True)
class Offer:
    """One record in a file beside what is here already."""
    kind: str
    item: object
    state: str
    old: object = None

    @property
    def choices(self):
        return CHOICES[self.state]


def offers(book, incoming):
    out = []
    for kind in KINDS:
        mine = getattr(book, kind)
        for item in getattr(incoming, kind):
            old = next((m for m in mine if m.id == item.id), None)
            if any(same(m, item) for m in mine):
                out.append(Offer(kind, item, SAME, old))
            else:
                out.append(Offer(kind, item, CHANGED if old else NEW, old))
    return out


def accept(book, chosen):
    """The book after importing [(offer, choice)]. The given book is never changed."""
    for offer, choice in chosen:
        need(choice in offer.choices, "choice")
        if choice == SKIP:
            continue
        item = offer.item
        if choice == THEIRS:
            item = replace(item, on=offer.old.on)
        elif choice == BOTH:
            item = replace(item, id=new_id())
        book = book.put(offer.kind, item)
    need(all(len(getattr(book, kind)) <= MOST for kind in KINDS), f"import: more than {MOST} saved")
    return book


def length(points):
    return sum(map(math.dist, points, points[1:]))


def differences(old, new):
    """What would change, in plain words."""
    names = dict(name="name", notes="notes", points="route", start="start", end="destination", radius="size",
                 strength="rule", way="direction", levels="levels", roads="road preference", quest="quest",
                 rules="hazards kept with it", kind="shape", walked="whether it was walked")
    return [text for key, text in names.items() if hasattr(new, key) and getattr(old, key, None) != getattr(new, key)]


def credit(text):
    return words(text.strip(), LONGEST["by"], "credit")
