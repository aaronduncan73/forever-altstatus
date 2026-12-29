"""A whole character as the companion addon (1.19.0 on) or Alts Forever saved them, so that Altoholic isn't needed.

Each addon's record becomes a `Person`. Altoholic's own is used as long as it is as new: see `joined`. The other parts are
handed on in the shapes that Altoholic's files give, so nothing after the readers has to know where they came from.
"""
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
import math
import os
from types import MappingProxyType
from typing import Any, NamedTuple

from . import characters, companion, datastore, endings
from ..quests.headway import numbered

COMPANION, ALTS_FOREVER, ALTOHOLIC = "Companion", "Alts Forever", "Altoholic"
SIDES = {1: "Alliance", 2: "Horde"}
TOKENS = {name.upper().replace(" ", ""): name for name in characters.CLASSES.values()}
SAME = 600                          # seconds. All addons are saved together at a logout, each at its own moment
BAGS, KEYRING = range(5), 6         # the backpack and the four bags. 5 is the reagent bag
AF_KEYRING, AF_BANK = -1, 5         # how Alts Forever numbers them: its bank tabs are 6 and on

# The files that can have characters in them, and what says that one does.
FILES = {"DataStore_Characters.lua": None, "ForeverAltStatus.lua": b'["xpMax"]', "AltsForever.lua": b'["xpMax"]'}


class Bag(NamedTuple):
    item: int | None                # the bag's own ID
    slots: tuple[dict[str, Any] | None, ...]


class Person(NamedTuple):
    """Everything one addon knew about one character when it last saw them."""
    source: str
    at: int                         # when that was
    name: str                       # in full
    level: int
    cls: str
    race: str                       # their side, where only that is known
    record: dict[str, Any]          # what `characters.observation` asks for, under DataStore's names
    guid: str | None = None
    resting: bool = False
    guild: str | None = None
    ilvl: tuple[float, float] = (0, 0)              # of what they wear, and with the bags
    gear: Mapping[int, str] = MappingProxyType({})  # equipment slot -> link
    bags: Mapping[int, Bag] = MappingProxyType({})
    bank: Mapping[int, Bag] | None = None           # by tab. None: never seen
    mail: tuple[dict[str, Any], ...] | None = None  # as `altdata.collect_mail` lists them. None: never seen
    mail_at: int = 0
    stacks: tuple[dict[str, Any], ...] | None = None    # what is in the mail, where that is all there is to know
    reps: Mapping[int, int] = MappingProxyType({})
    spells: frozenset[int] | None = None
    quests: frozenset[int] | None = None
    newest: bool = True             # later than Altoholic, or not with Altoholic at all

    def links(self) -> Iterator[str]:
        """Every link there is, for the names in them."""
        yield from self.gear.values()
        for bag in (*self.bags.values(), *(self.bank or {}).values()):
            yield from (slot["link"] for slot in bag.slots if slot and slot["link"])


NOBODY: Mapping[str, Person] = MappingProxyType({})


def whole(value: object, most: float = math.inf) -> int | None:
    return value if type(value) is int and 0 <= value <= most else None


def _amount(value: object) -> float:
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else 0  # type: ignore[arg-type,return-value]


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _table(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _record(**amounts: object) -> dict[str, Any]:
    return {key: value for key, value in amounts.items() if value is not None}


def _slot(item: int, count: int, names: Mapping[int, tuple[int, str]], bound: bool | None, link: object) -> dict[str, Any]:
    """One stack, as `altdata.collect_bags` has them. A link says which random bonus the item has."""
    quality, name = names.get(item, (1, f"item {item}"))
    link = _text(link)
    found = datastore.ITEM_LINK.search(link) if link else None
    return {"id": item, "count": count, "quality": quality, "name": found.group(2) if found else name, "bound": bound, "link": link}


# ---- What the companion addon saved -------------------------------------------------------------------------------
def item_names(fas: Mapping) -> dict[int, tuple[int, str]]:
    """{itemID: (quality, name)}"""
    out = {}
    for item, text in _table(fas.get("items")).items():
        quality, _, name = text.partition(":") if isinstance(text, str) else ("", "", "")
        if type(item) is int and name and quality.isdigit():
            out[item] = int(quality), name
    return out


def _stacks(text: object) -> Iterator[tuple[int, int, bool] | None]:
    """"itemID:count:1", with commas between the slots and nothing for an empty one."""
    for part in text.split(",") if isinstance(text, str) else ():
        numbers = part.split(":")
        yield (int(numbers[0]), max(1, int(numbers[1])), len(numbers) > 2) if len(numbers) > 1 and all(
            n.isdigit() for n in numbers) else None


def _companion_bags(saved: object, names: Mapping[int, tuple[int, str]]) -> dict[int, Bag]:
    out = {}
    for n, bag in (saved.items() if isinstance(saved, dict) else numbered(saved)):
        if type(n) is int and isinstance(bag, dict) and isinstance(bag.get("slots"), str):
            links = dict(numbered(bag.get("links")))
            out[n] = Bag(whole(bag.get("item")), tuple(
                stack and _slot(stack[0], stack[1], names, stack[2], links.get(at))
                for at, stack in enumerate(_stacks(bag["slots"]), 1)))
    return out


def _letters(saved: object, seen: int, names: Mapping[int, tuple[int, str]], now: float) -> Iterator[dict[str, Any]]:
    """One line for each thing in a letter, and one for its money or for a letter with nothing in it."""
    for _n, letter in sorted(numbered(saved)):
        if not isinstance(letter, dict):
            continue
        checked = whole(letter.get("at")) or seen
        money = int(_amount(letter.get("money")))
        common = {"left": _amount(letter.get("left")) - max(0, now - checked) / 86400, "returned": bool(letter.get("back")),
                  "sender": _text(letter.get("from")) or "", "read": checked <= seen + 60, "bound": False, "source": COMPANION}
        stacks = [stack for stack in _stacks(letter.get("items")) if stack]
        for item, count, _bound in stacks:
            slot = _slot(item, count, names, None, None)
            yield {**common, "item_id": item, "name": slot["name"], "quality": slot["quality"], "count": count, "money": 0}
        if money or not stacks:
            yield {**common, "item_id": None, "name": _text(letter.get("subject")) or "a letter", "quality": 1, "count": 1, "money": money}


def _companion(name: str, c: Mapping, names: Mapping[int, tuple[int, str]], now: float) -> Person | None:
    s = c.get("status")
    level, cls = whole(companion.level(c), characters.MAX_LEVEL), TOKENS.get(str(c.get("class")))
    if not isinstance(s, dict) or not level or not cls or not whole(s.get("at")):
        return None
    side = SIDES.get(whole(s.get("side")) or 1, "Alliance")
    spells = _text(s.get("spells"))
    mail_at = whole(s.get("mailAt")) or 0
    return Person(
        COMPANION, s["at"], name, level, cls, characters.RACES.get(whole(s.get("race")) or 0, side),
        _record(XP=whole(s.get("xp")), maxXP=whole(s.get("xpMax")), restXP=whole(s.get("rest")), money=whole(s.get("money")),
                zone=_text(s.get("zone")), subZone=_text(s.get("subzone")), bindLocation=_text(s.get("bind")),
                played=_amount(c.get("played")) or None),
        guid=_text(s.get("guid")), resting=s.get("resting") is True, guild=_text(s.get("guild")),
        ilvl=(_amount(s.get("ilvl")), _amount(s.get("ilvlAll"))),
        gear={n: link for n, link in numbered(s.get("gear")) if isinstance(link, str)},
        bags=_companion_bags(s.get("bags"), names), bank=_companion_bags(s["bank"], names) if s.get("bank") else None,
        mail=tuple(_letters(s["mail"], mail_at, names, now)) if "mail" in s else None, mail_at=mail_at,
        reps={n: value for n, value in numbered(s.get("reps")) if type(value) is int},
        spells=frozenset(int(n) for n in spells.split(",") if n.isdigit()) if spells else None,
        quests=frozenset(qid for qid, _state in numbered(c.get("quests"))) if isinstance(c.get("quests"), dict) else None)


# ---- What Alts Forever saved ----------------------------------------------------------------------------------------
def _packed_bag(slots: Mapping, links: Mapping) -> Bag:
    """Each slot is itemID * 1000 + count, and 0 when empty. Slot 0 is the bag itself. It doesn't say what is soulbound."""
    out = []
    for at in range(1, max((n for n in slots if type(n) is int), default=0) + 1):
        packed = whole(slots.get(at)) or 0
        out.append(_slot(packed // 1000, packed % 1000 or 1, {}, None, links.get(at)) if packed >= 1000 else None)
    return Bag(whole(slots.get(0)) or None, tuple(out))


def _altsforever(name: str, c: Mapping) -> Person | None:
    level, cls, seen = whole(c.get("level"), characters.MAX_LEVEL), TOKENS.get(str(c.get("class"))), whole(c.get("updated"))
    if not level or not cls or not seen or whole(c.get("xpMax")) is None:
        return None
    links = _table(c.get("links"))
    layout = {n: _packed_bag(slots, _table(links.get(n))) for n, slots in _table(c.get("layout")).items()
              if type(n) is int and isinstance(slots, dict)}
    mail = _table(c.get("mail"))
    return Person(
        ALTS_FOREVER, seen, name, level, cls, "Horde" if c.get("faction") == "Horde" else "Alliance",
        _record(XP=whole(c.get("xp")), maxXP=whole(c.get("xpMax")), restXP=whole(c.get("rested")), money=whole(c.get("money")),
                zone=_text(c.get("zone")), bindLocation=_text(c.get("hearth")), played=_amount(c.get("played")) or None),
        resting=c.get("resting") is True, ilvl=(_amount(c.get("ilvl")), 0),
        gear={n: link for n, link in numbered(c.get("gear")) if isinstance(link, str)},
        bags={**{n: bag for n, bag in layout.items() if 0 <= n <= 5}, **({KEYRING: layout[AF_KEYRING]} if AF_KEYRING in layout else {})},
        bank={n - AF_BANK: bag for n, bag in layout.items() if n > AF_BANK} if whole(c.get("bankAt")) else None,
        stacks=tuple(dict(_slot(item, count, {}, None, None), left=None) for item, count in mail.items()
                     if whole(item) and whole(count)) if whole(c.get("mailAt")) else None,
        mail_at=whole(c.get("mailAt")) or 0,
        reps={n: value for n, value in numbered(c.get("reps")) if type(value) is int})


# ---- Everybody ------------------------------------------------------------------------------------------------------
def read(fas: Mapping, af: Mapping, *, now: float) -> dict[str, Person]:
    """{full name: whoever one of the two addons saw, as the one that saw them last has them}"""
    names = item_names(fas)
    kept = {full(key): c for key, c in _table(fas.get("chars")).items() if isinstance(c, dict)}
    theirs = {full(key): c for key, c in _table(af.get("chars")).items() if isinstance(c, dict)}
    out = {}
    for name in {**kept, **theirs}:
        own = _companion(name, kept[name], names, now) if name in kept else None
        other = _altsforever(name, theirs[name]) if name in theirs else None
        if own and other:
            own = own if own.at >= other.at - SAME else other
        found = own or other
        if found:
            out[name] = found
    return out


def full(key: object) -> str:
    """The name in "First Last - Realm" or "First Last-Realm"."""
    return str(key).split("-")[0].strip()


def _seen(record: Mapping) -> float:
    """When Altoholic last saw one of its characters."""
    logout, update = _amount(record.get("lastLogoutTimestamp")), _amount(record.get("lastUpdate"))
    return logout if 0 < logout < characters.ONLINE_TIMESTAMP else update


def still_there(people: Mapping[str, Person], deleted: set[str], records: Iterable[Mapping]) -> dict[str, Person]:
    """Without those who were deleted in Altoholic, unless they played since."""
    newest = max(map(_seen, records), default=0)
    return {name: person for name, person in people.items() if name not in deleted or person.at > newest + SAME}


def _their(person: Person, people: Mapping[str, Person], rows: Iterable[Mapping]) -> str | None:
    """Which of the rows is this person: by ID, by name, or by first name where Altoholic has nothing more."""
    first = person.name.split(" ")[0]
    alone = sum(name.split(" ")[0] == first for name in people) == 1
    for row in rows:
        name = full(row["name"])
        if name == person.name or (person.guid and row.get("guid") == person.guid) or (alone and name == first):
            return row["name"]
    return None


def joined(rows: list[dict], people: Mapping[str, Person], *, now: float, with_spells: bool) -> tuple[list[dict], dict[str, Person]]:
    """-> (one row for everybody, {the name in that row: Person}). Altoholic's row stays unless it is older."""
    out: dict[str, dict] = {row["name"]: dict(row, source=ALTOHOLIC) for row in rows}
    known = {}
    for person in people.values():
        name = _their(person, people, rows)
        row = out.get(name) if name else None
        if row is None or person.at > (row["zone_at"] or 0) + SAME:
            older = row or {}
            fresh = characters.observation(
                dict(person.record, name=person.name, lastLogoutTimestamp=person.at,
                     played=max(person.record.get("played") or 0, older.get("played") or 0)),
                level=person.level, cls=person.cls, race=person.race, resting=person.resting,
                guid=person.guid or older.get("guid"), now=now)
            if row and person.source == ALTS_FOREVER:
                fresh["race"] = row["race"]             # that one only knows their side
            fresh["source"] = person.source
            if name and row:
                fresh["name"], fresh["known_spells"] = row["name"], row.get("known_spells")
            row = out[name or person.name] = fresh
        else:
            person = person._replace(newest=False)
        if with_spells:
            row["known_spells"] = person.spells if person.newest and person.spells else row.get("known_spells") or person.spells
        else:
            row.pop("known_spells", None)
        known[row["name"]] = person
    return list(out.values()), known


# ---- Their parts, in the shapes that Altoholic's files give -----------------------------------------------------------
def _summary(bag: Bag, kind: str, names: Mapping[int, str]) -> dict[str, Any]:
    name = names.get(bag.item) if bag.item else None
    return {"name": name, "slots": len(bag.slots), "free": sum(slot is None for slot in bag.slots), "bound": None,
            "quality": 1 if name else None, "item_id": bag.item,
            "kind": kind if bag.item or kind in ("backpack", "bank") else "empty"}


def bags(person: Person, names: Mapping[int, str]) -> dict[str, Any]:
    """As `altdata.collect_bags` has them."""
    nothing = Bag(None, ())
    carried = [person.bags.get(n, nothing) for n in BAGS]
    out: dict[str, Any] = {"bags": [_summary(bag, "bag" if n else "backpack", names) for n, bag in enumerate(carried)],
                           "bag_slots": [list(bag.slots) for bag in carried], "bank": None, "bank_slots": None}
    out["bags"][0]["name"] = "Backpack"
    if KEYRING in person.bags:
        out["keyring_slots"] = list(person.bags[KEYRING].slots)
    tabs = sorted((person.bank or {}).items())
    if tabs:
        out["bank"], out["bank_slots"] = [], [list(bag.slots) for _tab, bag in tabs]
        for tab, bag in tabs:
            summary = _summary(bag, "bank" if tab == 1 else "bag", names)
            summary.update(tab_id=tab, source=person.source, name=summary["name"] or ("Bank" if tab == 1 else f"Tab {tab}"))
            out["bank"].append(summary)
    if person.stacks is not None:
        out["mail_slots"] = list(person.stacks)
    return out


def held(person: Person, *, bank: bool = True) -> Counter:
    """Counter of (kind, whether it is bound) in everything they carry, and in their bank."""
    out: Counter = Counter()
    for bag in (*person.bags.values(), *((person.bank or {}).values() if bank else ())):
        for slot in bag.slots:
            if slot:
                out[endings.of(slot), slot["bound"]] += slot["count"]
    return out


def factions(fas: Mapping) -> tuple[dict[int, str], dict[int, int]]:
    """-> ({factionID: name}, {factionID: the ID of the heading it is under, or 0})"""
    names, under = {}, {}
    for faction, row in _table(fas.get("factions")).items():
        if type(faction) is int and isinstance(row, dict) and _text(row.get("name")):
            names[faction], under[faction] = row["name"], whole(row.get("under")) or 0
    return names, under


# ---- Which folders have characters in them -----------------------------------------------------------------------------
_looked: dict[str, tuple[tuple[int, int], bool]] = {}      # path -> (the file's stamp, whether it has characters)


def _has(path: str, mark: bytes | None) -> int | None:
    """When this file was written, if it has characters in it."""
    try:
        stat = os.stat(path)
        stamp = stat.st_mtime_ns, stat.st_size
        if not stat.st_size:
            return None
        if mark is not None and _looked.get(path, (None,))[0] != stamp:
            with open(path, "rb") as stream:
                _looked[path] = stamp, mark in stream.read()
    except OSError:
        return None
    return stat.st_mtime_ns if mark is None or _looked[path][1] else None


def saved_in(folder: object) -> int | None:
    """When the game last saved a character in this SavedVariables folder. None when there are none in it."""
    return max(filter(None, (_has(os.path.join(os.fspath(folder), name), mark) for name, mark in FILES.items())), default=None)  # type: ignore[call-overload]
