"""Offline Legacy Forever data. Read literal Lua only, never load addon code."""
from datetime import date
import json
from pathlib import Path
import re

from forever_app.program import errlog, folders
from forever_app.saved import luasv

ROOT = Path(folders.PROGRAM)
BUNDLE = ROOT / "data" / "legacy" / "legacy.json"


def version(data):
    return tuple(map(int, data["build"].split("."))), date.fromisoformat(data["snapshot"])


def parse(source):
    """Reduce ns.Data, including the ForeverCore release wrapper, to catalogue facts."""
    stamp = re.search(r"Source snapshot: (\d{4}-\d\d-\d\d)", source)
    block = re.search(r"^ns\.Data\s*=\s*(\{.*?^\})", source, re.M | re.S)
    if not stamp or not block:
        raise ValueError("Missing Legacy snapshot or table")
    raw = luasv.load("data = " + block[1])["data"]
    rewards = sorted(k for k, reward in raw["rewards"].items() if reward is True)
    if not rewards or any(type(k) is not int or k <= 0 for k in rewards):
        raise ValueError("Bad reward IDs")
    feeds = {str(k): sorted(v.values()) for k, v in raw["feeds"].items()}
    if any(i not in rewards for targets in feeds.values() for i in targets):
        raise ValueError("Unknown Legacy feed target")
    places = {}
    factions = {}

    def place(zone, aid, cid):
        return places.setdefault((zone, aid, cid), dict(zone=zone, achievement=aid, id=cid))

    for zone, rows in raw["zones"].items():
        areas = {}
        for area in raw["completion"].get(zone, {}).get("areas", {}).values():
            if "key" in area:
                areas[area["key"]] = area["name"]
            elif "criteria" in area:
                place(zone, area["achievement"], area["criteria"])["name"] = area["name"]
        for row in rows.values():
            obj = place(zone, row["achievement"], row["criteria"])
            obj.update({k: row[k] for k in ("kind", "instance", "x", "y", "raid") if k in row})
            if row.get("key") in areas:
                obj["name"] = areas[row["key"]]
    # Completion also lists wings without map pins. Join on achievement AND
    # criterion, since both client variants can describe the same place.
    for zone, info in raw["completion"].items():
        for faction in info.get("reputations", {}).values():
            factions[str(faction["faction"])] = faction["name"]
        for key in ("dungeons", "raids", "legacy"):
            for item in info.get(key, {}).values():
                for step in item.get("bosses", {1: item}).values():
                    for pair in step["refs"].values():
                        obj = place(zone, pair[1], pair[2])
                        obj["name"] = step["name"]
                        if key == "legacy":
                            obj["kind"] = "quest" if "quest" in step["name"].lower() else "other"
                        else:
                            obj.update(kind="instance", dungeon=item["name"], raid=key == "raids")
    result = dict(build=raw["build"], snapshot=stamp[1], rewards=rewards, feeds=feeds,
                  places=[places[k] for k in sorted(places)], factions=factions)
    version(result)
    for p in result["places"]:
        if (any(type(p[k]) is not int for k in ("id", "zone", "achievement"))
                or not isinstance(p["kind"], str)
                or any(not isinstance(p.get(k, ""), str) for k in ("name", "dungeon"))
                or any(not isinstance(p[k], (int, float)) or not 0 <= p[k] <= 1
                       for k in ("x", "y") if k in p)):
            raise ValueError("Invalid Legacy location")
    if any(not key.isdecimal() or not isinstance(name, str) for key, name in factions.items()):
        raise ValueError("Invalid Legacy faction")
    return result


def catalogue(addons=None, bundle=BUNDLE):
    with open(bundle, encoding="utf-8") as f:
        data = json.load(f)
    if addons:
        path = Path(addons) / "LegacyForever" / "Data" / "Legacy.lua"
        try:
            if path.is_file() and path.stat().st_size <= 8_000_000:
                other = parse(path.read_text(encoding="utf-8-sig"))
                if version(other) > version(data) and other["places"]:
                    return other, "Legacy Forever"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
            errlog.note("the installed Legacy Forever, the program's own copy is used")
    return data, "Bundled"
