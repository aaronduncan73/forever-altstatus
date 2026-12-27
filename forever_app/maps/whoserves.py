"""Everyone who trains, sells or keeps an inn or a bank: the one list that every page asks."""
from collections.abc import Iterator
from typing import NamedTuple

from forever_app.maps import outdoor
from forever_app.quests import questiedb
from forever_app.saved import charread
from forever_altstatus.professions import trainers
from forever_altstatus.professions.addons import SKILLUP_PROFESSIONS
from forever_app.maps import travel, zoneborders
from forever_app.quests import voidquest

PROFESSIONS = {**SKILLUP_PROFESSIONS, 182: "Herbalism", 393: "Skinning", 356: "Fishing"}
COMMON = ("Innkeeper", "Banker", "Auctioneer", "Flight master", "Food", "Drink")
OLD_WORLD = "Shortest Path Forever + classic-db"
CAMP_LIMIT = 6                          # what the trainers of a starting camp teach up to
CAMP_YARDS = 200                        # how far from one of them the others stand
SKYBORNE_CAMP = 2521, .427, .238        # the north of Zephras Isle, which the old world's list doesn't have


class Provider(NamedTuple):
    """Somebody who offers something, and where."""
    name: str
    title: str
    spot: tuple                 # (continent, X, Y)
    zone: int | None            # the map they stand on
    kinds: tuple                # of COMMON and PROFESSIONS, and the class that was asked about
    source: str


def roles(flags, title, name) -> Iterator[str]:
    # Several mount merchants also carry the innkeeper flag in classic-db.
    if flags & 128 and "Innkeeper" in (title + name):
        yield "Innkeeper"
    if flags & 256:
        yield "Banker"
    if flags & 4096:
        yield "Auctioneer"
    if flags & 8:
        yield "Flight master"


def old_world(data, side, cls, level):
    """From Shortest Path, which has the towns and trainers of the original game."""
    teachers = {npc: (charread.CLASSES.get(number), cap) for npc, number, cap in data.get("trainers", ())}
    professions = dict(data.get("professions", ()))
    food, drink = set(data.get("food", ())), set(data.get("drink", ()))
    for npc, name, title, faction, spot, flags, stock in data.get("services", ()):
        if faction & side != side:
            continue
        kinds = list(roles(flags, title, name))
        if food.intersection(stock):
            kinds.append("Food")
        if drink.intersection(stock):
            kinds.append("Drink")
        trained, cap = teachers.get(npc, (None, 0))
        if cls and trained == cls and (not cap or cap >= level):
            kinds.append(cls)
        if professions.get(npc) in PROFESSIONS:
            kinds.append(PROFESSIONS[professions[npc]])
        if kinds:
            yield Provider(name, title, tuple(spot), zoneborders.zone_of(spot), tuple(kinds), OLD_WORLD)


def forever_trainers(data, side, cls, level):
    """The class trainers that Forever added, from VoidQuest. It doesn't say who only teaches beginners, but they stand
    in a starting camp, beside the ones whom Shortest Path gives a limit."""
    teachers = {npc: (charread.CLASSES.get(number), cap) for npc, number, cap in data.get("trainers", ())}
    listed: set[str] = set()
    camps = [travel.to_world(*SKYBORNE_CAMP)]
    for npc, name, _title, _faction, spot, _flags, _stock in data.get("services", ()):
        trained, cap = teachers.get(npc, (None, 0))
        if trained == cls:
            listed.add(name)
        if trained and 0 < cap <= CAMP_LIMIT + 2:
            camps.append(tuple(spot))
    for name, zone, x, y, _faction in voidquest.trainers(cls, side):
        spot = travel.to_world(zone, x, y)
        if not spot or name in listed or level > CAMP_LIMIT and any(
                camp and camp[0] == spot[0] and travel.yards(camp, spot) <= CAMP_YARDS for camp in camps):
            continue
        yield Provider(name, cls + " Trainer", spot, zone, (cls,), voidquest.CREDIT)


def quest_data(plan):
    """[(factions, Provider)] of everyone whom the installed quest data's flags and titles tell apart, read once."""
    db = plan.db
    if getattr(db, "_providers", None) is None:
        db._providers = list(_quest_data(db, plan.zones))
    return db._providers


def _quest_data(db, zones):
    for key in db.npc_meta:
        if not key.startswith("Npc-") or not key.endswith("-S"):
            continue
        npc = int(key[4:-2])
        row = db.npc(npc)
        name, title, flags = row.get(1) or "", row.get(14) or "", row.get(15) or 0
        kinds = list(roles(flags, title, name))
        if flags & 4:
            kinds.extend(k for k in ("Food", "Drink") if k in title or "Innkeeper" in kinds)     # they all sell both
        if flags & 16:
            kinds.extend(p for p, words in trainers.TRAINER_WORDS.items() if any(w in title for w in words))
        if kinds and row.get(13):
            for zone, x, y in db.npc_places(npc, most=3):
                mid = outdoor.zone_id(zones.get(zone, ""))
                spot = travel.to_world(mid, x / 100, y / 100) if None not in (x, y) else None
                if mid and spot:
                    yield row[13], Provider(name, title, spot, mid, tuple(kinds), questiedb.source(db))


def everyone(data, side, cls, level, plan=None):
    """Whoever offers anything to a character of this side (1 or 2), class and level. `data` is Shortest Path's and
    `plan` holds the quest data, when it has been read. Without that, only the zones that Forever added are missing."""
    found = list(old_world(data, side, cls, level))
    known = {provider.zone for provider in found}
    if cls:
        found += forever_trainers(data, side, cls, level)
    if plan:
        faction = "H" if side == 2 else "A"
        found += [provider for factions, provider in quest_data(plan) if faction in factions and provider.zone not in known]
    return found
