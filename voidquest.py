"""Offline vendor unlocks and class trainers from the bundled VoidQuest snapshot."""
import json
from pathlib import Path
import sys

import altstatus
from altdata import STANDINGS

DATA = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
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
RACE_IDS = {name: number for number, name in altstatus.RACES.items()}


def eligible(mask, race_id):
    # Same bit test as VoidQuest FastLevel.lua, including signed masks.
    return mask == 0 or bool(race_id and race_id > 0 and mask & (1 << (race_id - 1)))


def training(row):
    """Keep blocked ranks out of the count. A higher rank implies earlier ones."""
    cls = row.get("class", "").upper()
    level = row.get("level") or 0
    race = RACE_IDS.get(row.get("race"))
    known = set(row.get("known_spells") or ())
    result = {"now": [], "later": [], "blocked": [], "known": [], "unknown": []}
    ranks = [s for s in SPELLS.get(cls, ()) if eligible(s[3], race)]
    previous = {spell: prev for spell, _, prev, _ in ranks if prev}
    for spell in tuple(known):
        while spell in previous and previous[spell] not in known:
            spell = previous[spell]
            known.add(spell)
    for spell, required, prev, _ in ranks:
        if spell in known:
            group = "known"
        elif required > level + 10:
            continue
        elif required > level:
            group = "later"
        elif not known:
            group = "unknown"
        elif prev and prev not in known:
            group = "blocked"
        else:
            group = "now"
        result[group].append((spell, required, prev if prev not in known else 0))
    return result


def candidates(cls, side):
    return [t for t in TRAINERS.get(cls.upper(), ())
            if t[4] == "AH" or (side, t[4]) in ((1, "A"), (2, "H"))]


def quickest(om, trainers, start, label, side, level, known):
    """Rank reachable trainers by the same journey model as What next."""
    import travel
    if not om or not start:
        return None
    best = None
    for trainer in trainers:
        _, mid, x, y, _ = trainer
        goal = travel.to_world(mid, x, y)
        journey = travel.plan(om, start, goal, side, level, None, label, known=known)
        if journey and (not best or journey["seconds"] < best[1]["seconds"]):
            best = trainer, journey
    return best
