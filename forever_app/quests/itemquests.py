"""Passive reader for the three generated VoidQuest item tables."""
import json
import re
from pathlib import Path

from forever_app.quests import voidquest


def _body(text, key):
    parts = re.findall(r"^VoidQuest\.Forever" + key + r" = \{\n(.*?)^\}$", text, re.M | re.S)
    if len(parts) != 1 or not parts[0].strip():
        raise ValueError(key)
    return parts[0]


def convert(folder):
    text = (folder / "ForeverItemQuests.lua").read_text(encoding="utf-8-sig")
    uses = {}
    for key in ("ItemQuests", "ItemGiven"):
        seen = set()
        for line in _body(text, key).splitlines():
            m = re.fullmatch(r"\[([1-9]\d*)\]=\{([1-9]\d*(?:,[1-9]\d*)*)\},", line)
            if not m or m[1] in seen:
                raise ValueError(key)
            seen.add(m[1])
            uses.setdefault(m[1], set()).update(map(int, m[2].split(",")))
    flags = _body(text, "Repeatable")
    if not re.fullmatch(r"(?:\[[1-9]\d*\]=true,\s*)+", flags):
        raise ValueError("Repeatable")
    names = {}
    titles = folder / "ForeverQuests.lua"
    if titles.is_file():
        ids = set().union(*uses.values())
        for key, title in re.findall(r'^\[(\d+)\]=\{("(?:[^"\\]|\\.)*"),',
                                     titles.read_text(encoding="utf-8-sig"), re.M):
            if int(key) in ids:
                names[key] = json.loads(title)
    return {"uses": {k: sorted(v) for k, v in uses.items()}, "names": names,
            "repeatable": sorted(map(int, re.findall(r"\d+", flags)))}


def load(folder):
    folder = Path(folder)
    data = voidquest.load("itemquests")
    if (folder / "ForeverItemQuests.lua").is_file():
        # Replace complete rows. A malformed local export cannot prove safety.
        local = convert(folder)
        data.setdefault("uses", {}).update(local["uses"])
        data.setdefault("names", {}).update(local["names"])
        data["repeatable"] = local["repeatable"]
    if not all(key in data for key in ("uses", "names", "repeatable")):
        return None
    return ({int(k): v for k, v in data["uses"].items()},
            {int(k): v for k, v in data["names"].items()}, set(data["repeatable"]),
            voidquest.rules(folder / "ForeverRules.lua"))
