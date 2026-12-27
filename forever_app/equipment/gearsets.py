"""Forever gear set catalogue. Set ID alone does not distinguish role versions."""
from collections import defaultdict
from functools import lru_cache

from forever_app.quests import voidquest


def source(code, side=None):
    """Return (description, destination), or None for the other faction."""
    kind, *args = code.split("|")
    if kind in ("v", "p", "t") and side and args[-1] and side not in args[-1]:
        return None
    if kind in ("q", "r"):
        label = "Raid quest" if kind == "r" else "Quest"
        return f"{label} {args[0]}", ("quest", int(args[0]))
    if kind == "d":
        boss, place, pct = args
        chance = f" · {pct}%" if pct else ""
        return f"{boss} · {place}{chance}", ("boss", place, boss)
    if kind in ("v", "p", "t"):
        role = {"v": "Vendor", "p": "PvP vendor", "t": "T0.5 quest"}[kind]
        faction = {"H": "Horde", "A": "Alliance", "AH": "Both factions", "": ""}[args[-1]]
        return " · ".join(x for x in (role, *args[:-1], faction) if x), ("npc", args[0])
    if kind == "c":
        return "Crafted by " + args[0], None
    if kind == "b":
        return "Box · " + args[1], ("item", int(args[0]))
    raise ValueError("Unexpected gear source")


def label(row):
    return " · ".join(x for x in (row[1], row[2], row[4] or row[3].title()) if x)


@lru_cache(maxsize=1)
def catalogue():
    return sorted(voidquest.load("gearsets").get("sets", []), key=label)


def choices(cls):
    return [row for row in catalogue() if not cls or not row[5] or cls in row[5].split(", ")]


def holdings(who, equipment, items):
    places = defaultdict(set)
    for slot in equipment.get(who, {}).get("slots", {}).values():
        places[slot.get("item_id")].add("equipped")
    for row in items:
        if row.get("character") == who and row.get("count", 1) > 0:
            places[row.get("id")].add(row.get("where"))
    return {item: ", ".join(p for p in ("equipped", "bags", "bank", "mail") if p in seen)
            for item, seen in places.items() if item}


def progress(row, stock):
    return f"{sum(bool(stock.get(p[0])) for p in row[6])}/{len(row[6])} owned"
