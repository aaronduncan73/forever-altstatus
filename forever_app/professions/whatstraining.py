"""Forever trainer prices. Only parse selected table literals, never execute Lua."""
from functools import lru_cache
import json
from pathlib import Path
import re

from forever_app.program import errlog, folders
from forever_app.saved import luasv

ROOT = Path(folders.PROGRAM)
BUNDLE = ROOT / "data/whatstraining/whatstraining.json"
PIN = "11abb23383f87fc6b7434418ca735630fb6baa28"
CLASSES = "Druid Hunter Mage Paladin Priest Rogue Shaman Warlock Warrior".split()
FILES = CLASSES + ["HunterPets", "WarlockTomes", "QuestSpells", "TrainerFactions"]
VERSION = (12, 1, 0, 1, 1)  # 12.1.0-beta1


def table(folder, filename, key):
    text = (folder / (filename + ".lua")).read_text(encoding="utf-8-sig")
    match = re.search(r"^" + re.escape(key) + r" = (\{.*?^})", text, re.M | re.S)
    if not match:
        raise ValueError("Missing " + key)
    return luasv.load("data = " + match[1])["data"]


def number(n, low=1):
    if type(n) is not int or n < low:
        raise ValueError("Invalid number")
    return n


def convert(folder):
    factions = table(folder, "TrainerFactions", "wt.TrainerFactions")
    roles = {role: {side: [number(n) for n in values.values()] for side, values in sides.items()}
             for role, sides in factions["roles"].items()}
    pets = table(folder, "HunterPets", "class.petAbilityIds")
    quests = table(folder, "QuestSpells", "local QuestSpells")
    tomes = table(folder, "WarlockTomes", "class.tomesByLevel")
    taught = table(folder, "WarlockTomes", "class.tomeTaughtSpells")
    data = dict(format=1, source="WhatsTraining/Camelot", roles=roles, classes={}, tomes=[],
                quests={cls: sorted(map(number, rows)) for cls, rows in quests.items()})
    for name in CLASSES:
        cls = name.upper()
        rows = data["classes"][cls] = {}
        for level, lessons in table(folder, name, "class.spellsByLevel").items():
            for entry in lessons.values():
                key = str(number(entry["id"]))
                row = dict(level=number(level), cost=number(entry["cost"], 0))
                if key in rows or level > 60:
                    raise ValueError("Unexpected spell or level")
                if "requiredIds" in entry:
                    row["requires"] = [number(n) for n in entry["requiredIds"].values()]
                if "requiredTalentId" in entry:
                    row["talent"] = number(entry["requiredTalentId"])
                if "race" in entry:
                    row["race"] = number(entry["race"])
                if "faction" in entry:
                    if entry["faction"] not in ("Alliance", "Horde"):
                        raise ValueError("Unexpected faction")
                    row["faction"] = entry["faction"]
                if "skills" in entry:
                    row["skills"] = [[number(s["skill"]), number(s["level"], 0)]
                                     for s in entry["skills"].values()]
                if cls == "HUNTER" and int(key) in pets:
                    row["pet"] = True
                rows[key] = row
        if not rows or cls not in roles:
            raise ValueError("Incomplete class data")
    for level, entries in tomes.items():
        for entry in entries.values():
            item = number(entry["itemId"])
            family = entry["family"]
            if not isinstance(family, str) or not family:
                raise ValueError("Missing pet family")
            data["tomes"].append(dict(level=number(level), item=item, family=family,
                                      cost=number(entry["cost"], 0), spell=number(taught[item])))
    if not data["tomes"] or "PET" not in roles or not pets:
        raise ValueError("Incomplete pet data")
    return data


def version(text):
    m = re.search(r"(?mi)^##\s*Version:\s*v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)(\d+))?\s*$", text)
    if not m:
        return ()
    stage = {None: 3, "alpha": 0, "beta": 1, "rc": 2}[(m[4] or "").lower() or None]
    return int(m[1]), int(m[2]), int(m[3]), stage, int(m[5] or 0)


def stamp(path):
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size
    except OSError:
        return None


def load(addons=None, bundle=BUNDLE):
    folder = Path(addons) / "WhatsTraining" if addons else None
    files = [folder / "WhatsTraining.toc", *(folder / "Classes/Camelot" / (n + ".lua")
             for n in FILES)] if folder else []
    return _load(bundle, stamp(bundle), folder, tuple(map(stamp, files)))


@lru_cache(maxsize=4)
def _load(bundle, bundle_stamp, folder, stamps):
    if folder and all(stamps):
        try:
            toc = (folder / "WhatsTraining.toc").read_text(encoding="utf-8-sig")
            if version(toc) > VERSION and re.search(r"(?mi)^##\s*Interface:.*\b160\d\d\b", toc):
                return dict(convert(folder / "Classes/Camelot"), installed=True)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            errlog.note("the installed What's Training, the program's own copy is used")
    try:
        obj = json.loads(bundle.read_text(encoding="utf-8"))
        if obj.get("format") == 1 and all(isinstance(obj.get(k), dict)
                                          for k in ("classes", "roles", "quests")):
            return obj
    except (OSError, ValueError, AttributeError):
        pass
    return {}


def discount(data, role, side, reputations):
    """One eligible faction per role. No speculative PvP or TBC discounts."""
    eligible = data.get("roles", {}).get(role, {}).get(side, ())
    return next((f for f in eligible if reputations.get(f, 0) >= 9000), None)


def price(cost, pct=0):
    return None if cost is None else (cost * (100 - pct) + 50) // 100


def total(entries, lessons, pct):
    """Return the known subtotal plus a count of unknown fees."""
    values = [price(lessons.get(spell, {}).get("cost"), pct) for spell, _, _ in entries]
    return sum(n for n in values if n is not None), values.count(None)


def merge(data, cls, base):
    """One record per spell ID (including distinct ranks). Keep provenance off screen."""
    rows = {spell: dict(level=level, requires=[prev] if prev else [], mask=mask,
                        source="VoidQuest") for spell, level, prev, mask in base}
    for key, entry in data.get("classes", {}).get(cls, {}).items():
        spell = int(key)
        rows[spell] = dict(entry, source="WhatsTraining",
                           mask=rows.get(spell, {}).get("mask", 0))
    return rows


def with_earlier(known, lessons):
    """These spells and the lower ranks of each. A recorded top rank implies its prerequisites. Some ranks have two."""
    known = set(known)
    pending = list(known)
    while pending:
        for prev in lessons.get(pending.pop(), {}).get("requires", ()):
            if prev not in known:
                pending.append(prev)
                known.add(prev)
    return known


def groups(data, row, base, race, side, eligible):
    cls = row.get("class", "").upper()
    level = row.get("level") or 0
    result = {k: [] for k in ("known", "now", "later", "blocked", "unknown",
                              "pet", "conditional", "extra", "tomes")}
    lessons = result["lessons"] = merge(data, cls, base)
    quest = set(data.get("quests", {}).get(cls, ()))
    talents = {s["talent"] for s in lessons.values() if s.get("talent")}
    known = with_earlier(row.get("known_spells") or (), lessons)
    for spell, s in sorted(lessons.items(), key=lambda pair: (pair[1]["level"], pair[0])):
        at = s["level"]
        if s.get("race", race) != race or s.get("faction", side) != side:
            continue
        if s["source"] == "VoidQuest":
            if spell in quest or spell in talents or not eligible(s["mask"], race):
                continue
        missing = [i for i in s.get("requires", ()) if i not in known]
        if spell in known:
            target = "known"
        elif at > level + 10:
            continue
        elif s.get("pet"):
            target = "pet"
        elif s["source"] == "VoidQuest" and data.get("classes", {}).get(cls):
            target = "extra"
        elif s.get("skills") or (s.get("talent") and s["talent"] not in known):
            target = "conditional"
        elif at > level:
            target = "later"
        elif not known:
            target = "unknown"
        elif missing:
            target = "blocked"
        else:
            target = "now"
        result[target].append((spell, at, missing[0] if missing else 0))
    if cls == "WARLOCK":
        result["tomes"] = [t for t in data.get("tomes", ()) if t["level"] <= level + 10
                           and t["spell"] not in known]
    return result
