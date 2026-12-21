"""Literal VoidQuest Fast level data. No Lua execution or file access here."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Step:
    kind: str
    level: int
    quests: tuple = ()
    pickups: tuple = ()
    name: str = ""
    point: tuple = ()   # UI map ID and percentage coordinates
    target: tuple = ()  # integer level and percentage into that level
    npc: int = 0
    mob_level: int = 0


def number(raw, low=1, high=99999999):
    if not raw.isdecimal() or not low <= int(raw) <= high:
        raise ValueError(f"Invalid number {raw!r}")
    return int(raw)


def ids(raw):
    return tuple(number(i) for i in raw.split(","))


def point(fields):
    m, x, y = fields
    return number(m), number(x, 0, 1000) / 10, number(y, 0, 1000) / 10


def decode(line):
    fields = line.split("|")
    kind, lv, *args = fields
    level = number(lv, 1, 60)
    picks = ids(args.pop()[2:]) if args and kind in ("q", "d") and args[-1].startswith("p:") else ()
    if kind == "q" and len(args) == 1:
        return Step(kind, level, ids(args[0]), picks)
    if kind == "d" and len(args) == 5 and args[0]:
        return Step(kind, level, ids(args[4]), picks, args[0], point(args[1:4]))
    if kind == "g" and len(args) == 7 and args[-1]:
        target, pct = args[0].split(".")
        return Step(kind, level, name=args[-1], point=point(args[2:5]),
                    target=(number(target, 1, 60), number(pct, 0, 100)),
                    npc=number(args[1]), mob_level=number(args[5]))
    raise ValueError(f"Invalid step {line!r}")


def parse(text):
    """Read the generator's literal tables only. Reject truncated or mixed input."""
    version = re.search(r'(?m)^\s*v\s*=\s*"(\d{4}-\d\d-\d\d)",', text)
    start = re.search(r"(?m)^\s*routes\s*=\s*\{\s*$", text)
    if not version or not start:
        raise ValueError("Missing FastLevelData version or routes")
    routes, key = {}, None
    lines = iter(text[start.end():].splitlines())
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("--"):
            continue
        if key is None:
            if line.rstrip(",") == "}" and routes:
                if next((s.strip() for s in lines if s.strip()), None) != "}":
                    raise ValueError("Incomplete FastLevelData")
                return {"version": version[1], "routes": routes}
            match = re.fullmatch(r'\["([\w -]+:[A-Z]+:(?:tank|damage))"\]\s*=\s*\{', line)
            if not match or match[1] in routes:
                raise ValueError("Invalid or duplicate route")
            key = match[1]
            routes[key] = []
        elif line.rstrip(",") == "}" and routes[key]:
            key = None
        else:
            match = re.fullmatch(r'"([^"\\]+)",?', line)
            if not match:
                raise ValueError(f"Unexpected route entry in {key}")
            decode(match[1])
            routes[key].append(match[1])
    raise ValueError("Incomplete FastLevelData")
