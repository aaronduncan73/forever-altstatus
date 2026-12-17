"""VoidGather observations, keyed by UiMap. Keep only kind, coordinates and name."""
from functools import lru_cache
import json
from pathlib import Path
import sys

import maplayers
import travel

DATA = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DATA = DATA / "data" / "voidgather" / "nodes.json"
KINDS = {"herb": "h", "mining": "m", "skin": "s", "lumber": "l"}
SKILLS = {"h": "Herbalism", "m": "Mining", "s": "Skinning", "l": "Lumber"}
COLOURS = dict(red="#fa4545", orange="#ff832a", yellow="#ffeb31", green="#49d855",
               grey="#a6a6a6", unknown="#bda4ff")


@lru_cache(maxsize=1)
def bundled():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        return ({int(mid): tuple(map(tuple, nodes)) for mid, nodes in data["maps"].items()},
                data["requirements"])
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return {}, {}


def observations(db):
    def entries(value):
        return value.items() if isinstance(value, dict) else ()

    result = {}
    for table in ("nodes", "shared"):
        for mid, records in entries(db.get(table) if isinstance(db, dict) else None):
            if type(mid) is not int or mid <= 0:
                continue
            for _, node in entries(records):
                if not isinstance(node, dict):
                    continue
                name, kind = node.get("n"), node.get("k")
                if not isinstance(name, str) or not name.strip() or len(name) > 120 or not isinstance(kind, str):
                    continue
                coords = node.get("x"), node.get("y")
                if not all(type(v) in (int, float) and 0 <= v <= 1 for v in coords):
                    continue
                key = KINDS.get(kind, kind)
                if key in SKILLS:
                    x, y = (min(9999, round(v*10000)) for v in coords)
                    result.setdefault(mid, set()).add((key, x, y, name.strip()))
    return result


def nodes(mid, saved):
    seed, _ = bundled()
    return sorted(set(seed.get(mid, ())).union(saved.get(mid, ())))


def band(skill, need):
    if skill is None or need is None:
        return "unknown"
    for delta, colour in ((0, "red"), (25, "orange"), (50, "yellow"), (100, "green")):
        if skill < need + delta:
            return colour
    return "grey"


def ranges(mid, saved, short=False):
    _, req = bundled()
    groups = {}
    for k, x, y, name in nodes(mid, saved):
        need = req.get(k, {}).get(name)
        if need:
            groups.setdefault(k, set()).add(need)
    spans = []
    for k, values in sorted(groups.items()):
        lo, hi = min(values), max(values)
        label = SKILLS[k][0] if short else SKILLS[k] + " "
        spans.append(label + (str(lo) if lo == hi else f"{lo}–{hi}"))
    return "  ".join(spans)


def features(mid, saved, professions):
    _, req = bundled()
    for kind, x, y, name in nodes(mid, saved):
        point = travel.to_world(mid, x/10000, y/10000)
        if not point:
            continue
        skill = SKILLS[kind]
        need = req.get(kind, {}).get(name)
        rank = (professions.get(skill) or (0,))[0] if professions is not None else None
        label = f"{name} · {skill} {need or 'requirement unknown'}"
        yield maplayers.Feature(point, label, COLOURS[band(rank, need)])
