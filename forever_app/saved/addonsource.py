"""What other addons keep in their folders: which are here, their tables, and place names."""
from pathlib import Path
import re

from forever_app.saved import luasv

FOLDER = "ForeverDungeonJournal"
# Alternative entry points in reader priority order.
REFERENCES = {
    "QuestieDB": ("QuestieDB/QuestieDB_Forever.toc", "QuestieDB/QuestieDB.toc"),
    "AtlasLootClassic": ("AtlasLootClassic_DungeonsAndRaids/data.lua",),
    "ForeverDungeonJournal": ("ForeverDungeonJournal/Data/Dungeons.lua",),
}


def reference(addons, key):
    choices = [Path(addons) / path for path in REFERENCES[key]]
    return next((p for p in choices if p.is_file()), choices[-1])


def stamp(addons):
    """Changes when one of the addons this program reads from is installed, updated or removed."""
    found = []
    for folder in ("QuestieDB", "AtlasLootClassic_DungeonsAndRaids", FOLDER, "VoidQuest", "Skillet") if addons else ():
        for path in sorted((Path(addons) / folder).glob("*.toc")):
            try:
                info = path.stat()
            except OSError:                         # being replaced just now
                continue
            found.append((path.name, info.st_mtime_ns, info.st_size))
    return tuple(found)


def installed(addons, folder):
    if not addons:
        return False
    if folder in REFERENCES:
        return reference(addons, folder).is_file()
    directory = Path(addons) / folder
    return any((directory / (folder + suffix)).is_file()
               for suffix in (".toc", "_Forever.toc", "_Classic.toc"))


def _closing(text, start):
    """Where the table opening at `start` closes, passing over strings and comments."""
    depth, at, end = 0, start, len(text)
    while at < end:
        c = text[at]
        if c in "\"'":
            at += 1
            while at < end and text[at] != c:
                at += 2 if text[at] == "\\" else 1
        elif text.startswith("--", at):
            at = text.find("\n", at)
            if at < 0:
                return at
        elif c in "{}":
            depth += 1 if c == "{" else -1
            if not depth:
                return at
        at += 1
    return at


def _blocks(text, head):
    """(match, "{...}") for each assignment matching the regex `head`, which
    must end at (or just before) the table's opening brace."""
    found = ((m, text.find("{", m.end() - 1)) for m in re.finditer(head, text, re.M))
    return [(m, text[i:_closing(text, i) + 1]) for m, i in found if i >= 0]


_DIVIDE = re.compile(r"(?<![\w\"'])(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)(?![\w\"'])")
_NAME_VALUE = re.compile(r"(=\s*)([A-Za-z_][\w.]*)(?=\s*[,}\n;])")


def _table(text):
    """A Lua table literal from addon source as Python (arrays as dicts from 1,
    like luasv)."""
    text = _DIVIDE.sub(lambda m: repr(float(m.group(1)) / float(m.group(2))), text)
    text = _NAME_VALUE.sub(lambda m: m.group(1) + (
        m.group(2) if m.group(2) in ("true", "false", "nil") else "nil"), text)
    return luasv.load("x = " + text)["x"]


def _list(value):
    """A Lua array (dict keyed 1..n) as a list; anything else as []."""
    if isinstance(value, dict):
        keys = sorted(k for k in value if isinstance(k, int))
        return [value[k] for k in keys]
    return value if isinstance(value, list) else []


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def place_key(name):
    """'The Shapers Terrace Forever', "Shaper's Terrace" -> 'shapersterrace'."""
    key = re.sub(r"[^a-z]", "", (name or "").lower().replace("forever", ""))
    return key[3:] if key.startswith("the") else key


def same_place(a, b):
    """Whether two dungeon names mean the same place ("Stratholme" and
    "Stratholme: Living" do; so do "Sunken Temple" and "Sunken Temple
    (Atal'Hakkar)")."""
    ka, kb = place_key(a), place_key(b)
    return bool(ka and kb) and (ka == kb or ka.startswith(kb) or kb.startswith(ka))


def paired(journal, dungeons):
    """[(name, the Dungeon Journal's record, AtlasLoot's dungeon or None)], each of AtlasLoot's used once."""
    out, used = [], set()
    for name in (journal.order if journal else ()):
        match = next((d for d in dungeons if same_place(d["name"], name) and d["key"] not in used and not d["raid"]), None)
        if match:
            used.add(match["key"])
        out.append((name, journal.dungeons[name], match))
    return out


def levels(record, listed):
    """(enter, recommended from, to): the Dungeon Journal's, or AtlasLoot's where it has none."""
    low, high = record["levels"] or (listed["levels"][1:] if listed else (1, 60))
    return min(listed["levels"][0], low) if listed else low, low, high


def picture_slug(name):
    """A file name for an instance's own picture: "Onyxia's Lair" -> "onyxia-s-lair"."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).casefold()).strip("-") or "map"
