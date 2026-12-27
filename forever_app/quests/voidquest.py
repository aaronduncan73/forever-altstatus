"""Offline vendor unlocks and class trainers from the bundled VoidQuest snapshot."""
from functools import lru_cache
import json
from pathlib import Path

from forever_app.professions import whatstraining
from forever_app.program import folders
from forever_app.saved import charread
from forever_altstatus.facts import STANDINGS, standing
from forever_altstatus.professions.addons import SKILLUP_PROFESSIONS

DATA = Path(folders.PROGRAM)
DATA = DATA / "data" / "voidquest"
CREDIT = "VoidQuest · GPL-3.0"


def load(name):
    try:
        with (DATA / (name + ".json")).open(encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


REP = load("reputation")
VENDORS = REP.get("factions", {})


def unmet(names, reputations):
    """Account-wide, even when a character filter hides some rows."""
    seen = {names.get(fid) for mine in reputations.values() for fid in mine}
    return sorted(VENDORS.keys() - seen)


def standings(name, value):
    """Missing standings are unknown. Only ranks with stock count as unlocks."""
    ranks = VENDORS.get(name, {})
    for rank, (threshold, label) in enumerate(reversed(STANDINGS[:4]), 5):
        gap = None if value is None else max(0, threshold - value)
        yield label, gap, ranks.get(str(rank), [])


def progress(name, value):
    if value is None:
        return "No standing recorded"
    if name not in VENDORS:
        return "No vendor unlocks in this scan"
    for label, gap, items in standings(name, value):
        if items and gap:
            return f"{gap:,} more to {label}"
    return "All listed standings reached"


TRAINING = load("trainers")
SPELLS = TRAINING.get("TrainerSpells", {})
TRAINERS = TRAINING.get("Trainers", {})
RACE_IDS = {name: number for number, name in charread.RACES.items()}


def eligible(mask, race_id):
    # Same bit test as VoidQuest FastLevel.lua, including signed masks.
    return mask == 0 or bool(race_id and race_id > 0 and mask & (1 << (race_id - 1)))


def training(row, catalogue=None):
    """Keep the original standalone VoidQuest view when no catalogue is passed."""
    cls = row.get("class", "").upper()
    race = RACE_IDS.get(row.get("race"))
    side = "Horde" if race in (2, 5, 6, 8, 96) or row.get("race") == "Horde" else "Alliance"
    return whatstraining.groups(catalogue or {}, row, SPELLS.get(cls, ()), race, side, eligible)


def trainers(cls, side):
    """[[name, map, x, y, factions]] of the class's trainers who are friendly to this side (1 or 2)."""
    return [t for t in TRAINERS.get(cls.upper(), ())
            if t[4] == "AH" or (side, t[4]) in ((1, "A"), (2, "H"))]


def rule_table(source):
    """Parse only the literal table. See ForeverZone.lua F:Rule and undonePrev."""
    import re
    from forever_app.saved import luasv
    match = re.search(r"(?ms)^VoidQuest\.ForeverRules\s*=\s*(\{.*?^\})", source)
    if not match:
        raise ValueError("Missing rules")
    rows = luasv.load("data = " + match[1])["data"]
    if not isinstance(rows, dict) or not rows:
        raise ValueError("Invalid rules")
    for qid, row in rows.items():
        if type(qid) is not int or not isinstance(row, dict):
            raise ValueError("Invalid quest")
        for key, value in row.items():
            if key in ("pa", "py", "ex", "sk", "rp", "rx"):
                if not isinstance(value, dict) or set(value) != set(range(1, len(value) + 1)):
                    raise ValueError("Invalid prerequisite")
                if key in ("sk", "rp", "rx") and len(value) != 2:
                    raise ValueError("Invalid threshold")
                row[key] = [value[i] for i in range(1, len(value) + 1)]
                if any(type(n) is not int for n in row[key]):
                    raise ValueError("Invalid value")
            elif key == "hol":
                if type(value) is not bool:
                    raise ValueError("Invalid holiday")
            elif key not in ("lv", "ml", "xl", "r", "c", "db", "bf", "sp") or type(value) is not int:
                raise ValueError("Unexpected quest rule")
    return rows


# Where players took a quest that its rule holds back. None takes a field away.
SEEN_IN_GAME = {
    287: {"db": None},          # Frostmane Hold: still offered after Senir's Observations (420)
    631: {"ml": 27},            # The Thandol Span
    990: {"py": None},          # Trek to Ashenvale: also without either escape from Darkshore (994, 995)
}


def rules(path):
    """Prefer local rule rows, preserving bundled coverage for absent IDs."""
    data = {int(k): v for k, v in load("rules").items()}
    try:
        data.update(rule_table(Path(path).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    for qid, change in SEEN_IN_GAME.items():
        if qid in data:
            data[qid] = {key: value for key, value in {**data[qid], **change}.items() if value is not None}
    return data


def merge_rule(quest, rule):
    # A present row replaces the eligibility fields, including obsolete
    # Questie requirements missing from the Forever row. Preserve locations.
    return dict(quest, level=rule.get("lv", quest["level"]), req=rule.get("ml", 1),
                max_level=rule.get("xl", 0), races=rule.get("r", 0), classes=rule.get("c", 0),
                pre_all=rule.get("pa", ()), pre_any=rule.get("py", ()), parent=0, start_with=0,
                exclusive=rule.get("ex", ()), next=0, until=rule.get("db", 0),
                breadcrumb_for=rule.get("bf", 0), special=False)


def requirements(rule, skills, reps, spells, names):
    """Return a missing requirement or False for permanently ineligible."""
    if "sk" in rule:
        line, need = rule["sk"]
        name = SKILLUP_PROFESSIONS.get(line) or {182: "Herbalism", 356: "Fishing",
                                                 393: "Skinning"}.get(line, f"skill {line}")
        if skills.get(name, (0, 0))[0] < need:
            return f"{name} {need}"
    for key in ("rx", "rp"):
        if key not in rule:
            continue
        fid, target = rule[key]
        value = reps.get(fid)
        label = names.get(fid) or f"faction {fid}"
        if key == "rx" and value is not None and value > target:
            return False
        if value is None or (key == "rp" and value < target):
            sign = "at most" if key == "rx" else "at least"
            return f"{label} {sign} {target:,} ({standing(target)[0]})"
    spell = rule.get("sp")
    if spell:
        if spell < 0 and -spell in spells:
            return False
        if spell > 0 and spell not in spells:
            return f"learning spell {spell}"
        if spell < 0 and not spells:
            return f"confirming spell {-spell} is unknown"
    if rule.get("hol"):
        return "its holiday begins (check in game)"
    return ""

@lru_cache(maxsize=2)
def _paths(path, stamp):
    from forever_altstatus.quests.paths import parse
    if path is None:
        return load("fastlevel")
    try:
        return parse(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def fast_paths(addons):
    """Return separate inputs so each selected key retains its provenance."""
    local = {}
    if addons:
        path = Path(addons) / "VoidQuest" / "FastLevelData.lua"
        try:
            stat = path.stat()
            local = _paths(path, (stat.st_mtime_ns, stat.st_size))
        except OSError:
            pass
    return local, _paths(None, None)
