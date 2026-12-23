"""The Dungeon Journal addon (ForeverDungeonJournal), read at run time from
the AddOns folder: its dungeons, bosses, loot, quests and dungeon maps.
Nothing of it is copied into this program; without the addon the Dungeons
tab falls back to AtlasLoot and Questie.

    j = journal.Journal(journal.find(sv_dir))
    j.order                     # dungeon names, lowest level first
    j.dungeons["The Deadmines"] # levels, bosses (with loot), quests, map
    j.floor_image(name, 1)      # the map picture (needs Pillow)
    j.route(name, 1)            # a walking route along the map's corridors

The addon's data files are Lua source, not saved variables, so only the
table literals are read: arithmetic like 683 / 1024 is worked out and any
other name standing for a value is taken as nil.

Notes the user writes (boss and trash strategies, a route of their own)
live in dungeon-notes.json beside this program: load_notes / save_notes.
"""
import safefile
import heapq
import json
import os
import re

import errlog
import luasv
import routeorder

FOLDER = "ForeverDungeonJournal"
NOTES_FILE = "dungeon-notes.json"
PICTURES_DIR = "dungeon-maps"        # your own map pictures, beside this program
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".tga", ".blp", ".webp", ".gif", ".bmp")


def picture_slug(name):
    """A file name for an instance's own picture: "Onyxia's Lair" -> "onyxia-s-lair"."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).casefold()).strip("-") or "map"


def own_picture(folder, name):
    """The path of your own map picture for an instance, or None."""
    if not folder:
        return None
    base = os.path.join(folder, PICTURES_DIR, picture_slug(name))
    for ext in PICTURE_TYPES:
        if os.path.isfile(base + ext):
            return base + ext
    return None


def _atlas_dir():
    """data/atlasmaps beside the program (beside the .exe when built)."""
    import sys
    here = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    return os.path.join(here, "data", "atlasmaps")


ATLAS = _atlas_dir()
_ATLAS = {}
_ATLAS_ALIASES = {"stormwindstockades": "stockade", "stratholmeliving": "stratholme",
                  "stratholmeundead": "stratholme"}


def _atlas_name(zone):
    """"Dire Maul (East)", "Dire Maul: East" -> "diremauleast"; "Blackfathom
    DeepsMapA" -> "blackfathomdeeps"; "The Stockade" -> "stockade"."""
    z = re.sub(r"^Blackrock Mountain: ", "", str(zone))
    z = re.sub(r"Map[A-Z]$", "", z)
    z = re.sub(r"[^a-z0-9]+", "", z.casefold())
    z = re.sub(r"^the", "", z)
    return _ATLAS_ALIASES.get(z, z)


# Entrance sheets are shared by wings. Never use these aliases for interiors.
_ENTRANCE_GROUPS = {
    "diremaul": ("diremauleast", "diremaulnorth", "diremaulwest"),
    "scarletmonastery": ("scarletmonasterygraveyard", "scarletmonasterylibrary",
                         "scarletmonasteryarmory", "scarletmonasteryarmoury",
                         "scarletmonasterycathedral"),
    "blackrockmountain": ("blackrockdepths", "lowerblackrockspire", "upperblackrockspire",
                          "blackrockspirelower", "blackrockspireupper", "blackrockspire",
                          "moltencore", "blackwinglair", "brd", "lbrs", "ubrs", "mc", "bwl"),
}
_ENTRANCE_ALIASES = {wing: group for group, wings in _ENTRANCE_GROUPS.items() for wing in wings}
ATLAS_CREDIT = "Atlas Team · GPL-2.0-or-later · via VoidMap (GPL-3.0)"
ENTRANCE_SOURCES = (("outdoor", "Outdoor map"), ("atlas", "Atlas entrance"))


def entrance_source(entry, available):
    """An entrance preference is independent of interior floors and strategies."""
    return "atlas" if available and entry.get("entrance_source") == "atlas" else "outdoor"


def set_entrance_source(entry, source):
    if source == "atlas":
        entry["entrance_source"] = source
    elif source == "outdoor":
        entry.pop("entrance_source", None)
    else:
        raise ValueError("Unknown entrance source")


def atlas_rows(rows):
    """Include unpositioned and lettered legend entries, not just route stops."""
    return [(row.get("label") or "", row["name"]) for row in rows if row.get("name")]


def entrance_sheet(found, width):
    """Load and scale on the map worker. Return None for unreadable art."""
    floor = atlas_floor(*found)
    picture = open_floor(floor)
    if picture is None:
        return None
    from PIL import Image
    picture.thumbnail((width, width), Image.Resampling.LANCZOS)
    return picture, atlas_rows(floor["legend"])


def atlas_legend(folder=None):
    """The bundled Atlas maps' legends, {key: {zone, loc, lv, prev, next, rows}}."""
    folder = folder or ATLAS
    if folder not in _ATLAS:
        try:
            with open(os.path.join(folder, "atlas.json"), encoding="utf-8") as f:
                _ATLAS[folder] = json.load(f)
        except (OSError, ValueError):
            _ATLAS[folder] = {}
    return _ATLAS[folder]


def atlas_maps(name, folder=None, entrance=False):
    """The bundled Atlas maps for an instance, in order: [(key, path, legend)].
    With entrance=True, its entrance map(s) instead."""
    folder = folder or ATLAS
    want = _atlas_name(name)
    if entrance:
        want = _ENTRANCE_ALIASES.get(want, want)
    found = []
    for key, legend in sorted(atlas_legend(folder).items()):
        zone = legend.get("zone") or ""
        if ("(Entrance)" in zone) != entrance:
            continue
        if _atlas_name(zone.replace(" (Entrance)", "")) == want:
            path = os.path.join(folder, key + ".jpg")
            if os.path.isfile(path):
                found.append((key, path, legend))
    return found


def atlas_floor(key, path, legend):
    """A floor (as Journal.floors gives them) for a bundled Atlas map."""
    part = re.search(r"Map([A-Z])$", legend.get("zone") or "")
    return {"file": path, "label": "Atlas map" + (" " + part.group(1) if part else ""),
            "right": 1, "bottom": 1,
            "atlas": key, "legend": legend.get("rows") or []}


def atlas_stops(rows):
    """Suggested stops on an Atlas map: the entrance, then each numbered boss
    (its first spot) in the legend's order. [(x, y, label)] in 0..1."""
    out = []
    for kind in ("e", "b"):
        for row in rows:
            if row.get("kind") == kind and row.get("spots"):
                x, y = row["spots"][0]
                label = row.get("name") or ""
                if kind == "b" and row.get("label"):
                    label = "%s %s" % (row["label"], label)
                out.append((x, y, label))
                if kind == "e":
                    break
    return out


def set_own_picture(folder, name, source):
    """Copy a picture to be an instance's own map (replacing any earlier one),
    or remove it when source is None. Returns the new path or None. Raises
    ValueError for a file Pillow can't read."""
    old = own_picture(folder, name)
    if source is None:
        if old:
            os.remove(old)
        return None
    ext = os.path.splitext(source)[1].casefold()
    if ext not in PICTURE_TYPES:
        raise ValueError("Pick a picture file (%s)." % ", ".join(PICTURE_TYPES))
    try:
        from PIL import Image
        with Image.open(source) as img:
            img.verify()
    except ImportError:
        pass
    except Exception as exc:
        raise ValueError("That picture can't be read: %s" % exc) from exc
    os.makedirs(os.path.join(folder, PICTURES_DIR), exist_ok=True)
    target = os.path.join(folder, PICTURES_DIR, picture_slug(name) + ext)
    import shutil
    if old and os.path.abspath(old) != os.path.abspath(target):
        os.remove(old)
    if os.path.abspath(source) != os.path.abspath(target):
        shutil.copyfile(source, target)
    return target
GRID = 240                     # route-finding grid width (cells across the map)


def find(sv_dir):
    """The addon's folder for SavedVariables `sv_dir`, or None."""
    if not sv_dir:
        return None
    game = os.path.normpath(os.path.join(sv_dir, os.pardir, os.pardir, os.pardir,
                                         os.pardir))
    path = os.path.join(game, "Interface", "AddOns", FOLDER)
    from capabilities import installed
    return path if installed(os.path.dirname(path), FOLDER) else None


# --------------------------------------------------------------------------
# Lua source -> Python
# --------------------------------------------------------------------------
def _blocks(text, head):
    """(match, "{...}") for each assignment matching the regex `head`, which
    must end at (or just before) the table's opening brace."""
    out = []
    for m in re.finditer(head, text, re.M):
        i = text.find("{", m.end() - 1)
        if i < 0:
            continue
        depth, j, n = 0, i, len(text)
        while j < n:
            c = text[j]
            if c in "\"'":
                j += 1
                while j < n and text[j] != c:
                    j += 2 if text[j] == "\\" else 1
            elif text.startswith("--", j):
                j = text.find("\n", j)
                if j < 0:
                    break
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append((m, text[i:j + 1]))
    return out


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


def _levels(text):
    """"13-20" -> (13, 20); "60" -> (60, 60); None when unreadable."""
    nums = [int(n) for n in re.findall(r"\d+", str(text or ""))]
    if not nums:
        return None
    return (nums[0], nums[-1])


# --------------------------------------------------------------------------
# The journal
# --------------------------------------------------------------------------
def open_floor(f):
    """Read just the rectangle used for normalised addon coordinates."""
    if f.get("file"):
        try:
            from PIL import Image
            with Image.open(f["file"]) as src:
                return src.convert("RGB").crop((0, 0, max(1, round(src.width * f["right"])),
                                                max(1, round(src.height * f["bottom"]))))
        except (ImportError, OSError, ValueError, SyntaxError):  # no Pillow, or a damaged picture
            errlog.note()
    return None


class Journal:
    def __init__(self, path):
        self.path = path
        self.dungeons = {}
        self.order = []
        self.maps = {}
        self.game_requests = set()
        self.game_floors = {}     # complete sets prepared by the map worker
        self._images = {}
        self._grids = {}
        self._routes = {}
        self.problems = []           # dungeons whose data could not be read
        self._load()
        self.chains = {}
        self.step_details = {}
        for filename in ("QuestChains.lua", "QuestUpdates.lua"):
            source = _read(os.path.join(path, "Data", filename))
            for field, target in (("QUEST_PREREQ_CHAINS", self.chains),
                                  ("QUEST_PREREQ_DETAILS", self.step_details)):
                self._read_assignments(source, field, target)
        self.path_notes = self.literal("Systems/MapPath.lua", r"^local PATH_NOTES = \{")
        self.floor_paths = self.literal("Systems/MapPath.lua", r"^for name, floors in pairs\(\{")
        self.displays = {}
        self._read_assignments(_read(os.path.join(path, "Data", "Bosses.lua")),
                               "STATIC_DISPLAY_IDS", self.displays)

    def literal(self, filename, head):
        tables = _blocks(_read(os.path.join(self.path, filename)), head)
        if not tables:
            return {}
        try:
            data = _table(tables[0][1])
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError, IndexError, ZeroDivisionError):
            self.problems.append("Unsupported table in " + filename)
            return {}

    def itinerary(self, name):
        """Follow floor transfers, resuming each floor after its last visited leg."""
        floors = self.floor_paths.get(name) or {}
        positions, itinerary, floor = {}, [], 1
        while floor in floors:
            legs = _list(floors[floor])
            index = positions.get(floor, 0)
            if index >= len(legs):
                break
            leg = legs[index]
            positions[floor] = index + 1
            if not isinstance(leg, dict):
                return []
            pts = _list(leg.get("pts"))
            if (len(pts) < 4 or len(pts) % 2 or
                    any(type(v) not in (int, float) or not 0 <= v <= 1 for v in pts)):
                return []
            note = self.path_notes.get(leg.get("note"), {})
            text = (note.get("enUS") or "").replace("%s", str(note.get("questName") or "the quest"))
            itinerary.append(dict(leg, floor=floor, points=list(zip(pts[::2], pts[1::2])),
                                  instruction=text))
            floor = leg.get("to", floor)
        return itinerary

    def _read_assignments(self, source, field, target):
        # Read table literals only, including individually keyed updates.
        head = rf"^FDJ\.{field}(?:\[(\d+)\])?\s*=\s*\{{"
        for match, body in _blocks(source, head):
            if field == "QUEST_PREREQ_DETAILS" and match[1]:
                # Some details refer to the separately loaded map. Only the
                # literal quest fields are needed by this pane.
                body = re.sub(r"(?m)^[ \t]*map[ \t]*=[ \t]*FDJ\.QUEST_START_MAPS"
                              r"[ \t]+and[ \t]+FDJ\.QUEST_START_MAPS\[\d+\][ \t]*,"
                              r"[ \t]*(?:--[^\n]*)?$", "", body)
            try:
                value = _table(body)
            except (ValueError, IndexError, ZeroDivisionError):
                self.problems.append("%s[%s]: non-literal data" % (field, match[1] or ""))
                continue
            if match[1]:
                target[int(match[1])] = value
            elif isinstance(value, dict):
                target.update(value)

    def lead_in(self, quest_id):
        return [dict(self.step_details.get(step["id"], {}), **step)
                for step in _list(self.chains.get(quest_id))
                if isinstance(step, dict) and type(step.get("id")) is int]

    def portrait_path(self, boss):
        # The numeric filenames identify creature displays, not NPCs.
        custom = (boss.get("customIcon") or "").replace("\\", "/")
        prefix = "Interface/AddOns/ForeverDungeonJournal/Media/"
        if custom.startswith(prefix):
            filename = custom[len(prefix):]
            if re.fullmatch(r"[\w -]+\.tga", filename, re.I):
                path = os.path.join(self.path, "Media", filename)
                if os.path.isfile(path):
                    return path
        display = boss.get("displayID") or self.displays.get(boss.get("portraitNpcID")
                                                              or boss.get("npc"))
        if type(display) is int and display > 0:
            for size in ("128", ""):
                path = os.path.join(self.path, "Media", "Portraits", size, "%d.tga" % display)
                if os.path.isfile(path):
                    return path
        return None

    # ---- reading -----------------------------------------------------------
    def _load(self):
        data = os.path.join(self.path, "Data")
        text = _read(os.path.join(data, "Dungeons.lua"))
        raw = {}
        for m, body in _blocks(text, r'^(?:FDJ\.DB|DB)(\["[^"]+"\])?\s*=\s*\{'):
            try:
                value = _table(body)
            except ValueError as err:
                self.problems.append("%s: %s" % (m.group(1) or "DB", err))
                continue
            if m.group(1):
                raw[m.group(1)[2:-2]] = value
            elif isinstance(value, dict):
                raw.update(value)
        order = []
        for _m, body in _blocks(text, r"^FDJ\.ORDER\s*=\s*\{"):
            try:
                order = _list(_table(body))
            except ValueError:
                pass
        boss_levels = {}
        for _m, body in _blocks(_read(os.path.join(data, "Bosses.lua")),
                                r"^FDJ\.BOSS_LEVELS\s*=\s*\{"):
            try:
                boss_levels = _table(body)
            except ValueError:
                pass
        for _m, body in _blocks(_read(os.path.join(self.path, "Core", "Journal.lua")),
                                r"^FDJ\.DUNGEON_MAPS\s*=\s*\{"):
            try:
                self.maps = {k: self._map(v) for k, v in _table(body).items()
                             if isinstance(v, dict)}
            except ValueError as err:
                self.problems.append("maps: %s" % err)
        for name, d in raw.items():
            if isinstance(d, dict):
                self.dungeons[name] = self._dungeon(name, d, boss_levels.get(name) or {})
        known = [n for n in order if n in self.dungeons]
        rest = sorted((n for n in self.dungeons if n not in known),
                      key=lambda n: (self.dungeons[n]["levels"] or (99, 99), n))
        self.order = sorted(known + rest, key=lambda n: (
            (self.dungeons[n]["levels"] or (99, 99))[0], (known + rest).index(n)))

    def _dungeon(self, name, d, levels):
        bosses = []
        for b in _list(d.get("bosses")):
            if not isinstance(b, dict) or not b.get("name"):
                continue
            loot = []
            for it in _list(b.get("loot")):
                row = _list(it) if isinstance(it, dict) else []
                if not row or not isinstance(row[0], (int, float)):
                    continue
                loot.append({"id": int(row[0]),
                             "name": row[1] if len(row) > 1 else "",
                             "slot": row[2] if len(row) > 2 and isinstance(row[2], str) else "",
                             "quality": row[3] if len(row) > 3 and
                             isinstance(row[3], (int, float)) else None,
                             "all_trash": bool(isinstance(it, dict) and it.get("allTrash"))})
            bosses.append({
                "name": b["name"], "npc": b.get("npcID"),
                "portraitNpcID": b.get("portraitNpcID"), "displayID": b.get("displayID"),
                "customIcon": b.get("customIcon"),
                "level": levels.get(b["name"]),
                "rare": bool(b.get("rare")), "trash": bool(b.get("trash")),
                "optional": bool(b.get("optional")),
                "hidden": bool(b.get("listHidden")),
                "faction": b.get("factionOnly"),
                "description": (b.get("description") or "").strip(),
                "loot": loot})
        quests = []
        for q in _list(d.get("quests")):
            if not isinstance(q, dict) or not q.get("id"):
                continue
            rewards = [{"id": int(_list(r)[0]), "name": _list(r)[1] if len(_list(r)) > 1
                        else ""} for r in _list(q.get("rewardItems"))
                       if _list(r) and isinstance(_list(r)[0], (int, float))]
            quests.append({
                "id": int(q["id"]), "name": q.get("name") or "",
                "level": q.get("level") or 0, "requires": q.get("requires") or 0,
                "faction": q.get("faction") or "Both",
                "classes": [c.title() for c in ([q["classOnly"]] if isinstance(
                    q.get("classOnly"), str) else _list(q.get("classOnly")))] or None,
                "pickup": q.get("pickup") or "", "turnin": q.get("turnin") or "",
                "objective": q.get("objective") or "", "note": q.get("note") or "",
                "warning": q.get("warning") or "",
                "rewards": q.get("rewards") or q.get("rewardSummary") or "",
                "choice": bool(q.get("rewardChoice")), "reward_items": rewards,
                "inside": bool(q.get("startsInDungeon")),
                "hidden": bool(q.get("hideFromMainList")),
                "unavailable": bool(q.get("unavailable"))})
        return {"name": name, "levels": _levels(d.get("level")),
                "location": d.get("location") or "",
                "description": d.get("description") or "",
                "bosses": bosses, "quests": quests}

    def _map(self, m):
        floors = []
        for f in _list(m.get("floors")):
            if not isinstance(f, dict):
                continue
            path, right, bottom = None, f.get("texRight") or 1.0, f.get("texBottom") or 1.0
            if f.get("texture"):
                path = self._media(f["texture"])
            elif f.get("tiles"):
                # The game's own map tiles; the addon carries a copy of most
                # of them as one picture (1002 x 668 of a 1024 square).
                base = re.split(r"[\\/]", f["tiles"])[-1].rstrip("_")
                path = self._media("Media\\Maps\\" + base)
                right, bottom = 1002 / 1024, 668 / 1024
            floors.append({"file": path, "right": float(right), "bottom": float(bottom),
                           "label": f.get("label") or ""})

        def spots(key):
            out = []
            for p in _list(m.get(key)):
                if isinstance(p, dict) and isinstance(p.get("x"), (int, float)) \
                        and isinstance(p.get("y"), (int, float)):
                    q = dict(p)
                    q["floor"] = int(p.get("floor") or 1)
                    out.append(q)
            return out
        entrance = m.get("entrance") if isinstance(m.get("entrance"), dict) else None
        if entrance and isinstance(entrance.get("x"), (int, float)):
            entrance = {"floor": int(entrance.get("floor") or 1),
                        "x": entrance["x"], "y": entrance["y"]}
        else:
            entrance = None
        return {"floors": floors, "entrance": entrance, "bosses": spots("bosses"),
                "transitions": [t for t in spots("transitions") if t.get("to")],
                "turnins": spots("turnins")}

    def _media(self, texture):
        """'Interface\\AddOns\\ForeverDungeonJournal\\Media\\X' -> the file, or None."""
        parts = [p for p in re.split(r"[\\/]", texture) if p]
        if FOLDER in parts:
            parts = parts[parts.index(FOLDER) + 1:]
        base = os.path.join(self.path, *parts)
        extensions = (".tga", ".blp", ".png")
        if base.lower().endswith(extensions) and os.path.isfile(base):
            return base
        for ext in extensions:
            if os.path.isfile(base + ext):
                return base + ext
        return None

    # ---- maps -------------------------------------------------------------
    pictures = None          # folder holding your own map pictures (set by the app)
    atlas = None             # bundled Atlas maps folder (None = data/atlasmaps)

    SOURCES = (("game", "Game"), ("journal", "Dungeon Journal"), ("atlas", "Atlas"),
               ("own", "Your picture"))
    # The GUI sets the complete preference order. Keep standalone readers'
    # historical own-picture fallback when no preferences have been supplied.
    prefer = ("game", "journal", "own", "atlas")
    chosen = None                            # {instance: source} picked by hand (set by the app)

    def source_floors(self, name, source):
        """One map source's floors for an instance ([] when it has none)."""
        if source == "journal":
            return (self.maps.get(name) or {}).get("floors") or []
        if source == "own":
            own = own_picture(self.pictures, name)
            return ([{"file": own, "label": "your picture", "right": 1, "bottom": 1, "own": True}]
                    if own else [])
        if source == "game":
            return getattr(self, "game_floors", {}).get(name, [])
        if source == "atlas":
            return [atlas_floor(*found) for found in atlas_maps(name, self.atlas)]
        return []

    def sources(self, name):
        """The map sources that have a map of this instance: [(source, label)]."""
        # Readers resolve missing files to None. Preserve floor numbers and
        # route ownership even when only part of the artwork is installed.
        return [(key, label) for key, label in self.SOURCES
                if any(f.get("file") for f in self.source_floors(name, key))]

    def source(self, name):
        """The source whose map is shown: the one picked for this instance if
        it still has a map, else the first in the preferred order, or None."""
        have = [key for key, _label in self.sources(name)]
        pick = (self.chosen or {}).get(name)
        if pick in have:
            return pick
        order = list(self.prefer) + [key for key, _label in self.SOURCES]
        return next((key for key in order if key in have), None)

    def wants_game(self, name):
        pick = (self.chosen or {}).get(name)
        return pick == "game" or (not pick and self.prefer[0] == "game")

    def main_source(self, name):
        """The source whose routes live in the instance's own notes (the
        Journal's map, or your picture where the Journal has none, as before
        there was a choice); routes on other sources are kept apart."""
        return "journal" if self.source_floors(name, "journal") else "own"

    def floors(self, name, source=None):
        """The instance's floors from the map source in use (see source())."""
        return self.source_floors(name, source or self.source(name))

    def replace_game_floors(self, name, floors):
        """Publish a new set after a cache rebuild, leaving other sources alone."""
        self.game_floors[name] = floors
        for attr in ("_images", "_grids", "_routes"):
            cache = getattr(self, attr, {})
            for key in list(cache):
                if key[0] == name and key[2] == "game":
                    del cache[key]

    def forget_pictures(self, name):
        """Drop cached pictures, grids and routes after an instance's own picture changes."""
        for cache in (self._images, self._grids, self._routes):
            for key in [k for k in cache if k[0] == name]:
                del cache[key]

    def floor_revision(self, name, floor):
        """What identifies a floor's artwork: its file, bytes and shown part. None without a file."""
        floors = self.floors(name)
        info = floors[floor - 1] if 1 <= floor <= len(floors) else {}
        try:
            stamp = os.stat(info["file"])
        except (KeyError, TypeError, OSError):
            return None
        return str(info["file"]), stamp.st_mtime_ns, stamp.st_size, info.get("right"), info.get("bottom")

    def floor_image(self, name, floor):
        """The floor's map picture as a Pillow RGB image (cropped to the
        part the addon shows), or None. Read again if the file changes, so the
        picture on screen is the one a shared route is checked against."""
        key = (name, floor, self.source(name))
        revisions = self.__dict__.setdefault("_revisions", {})
        revision = self.floor_revision(name, floor)
        if revision and revisions.setdefault(key, revision) != revision:
            revisions[key] = revision
            for cache in (self._images, self._grids, self._routes):
                cache.pop(key, None)
        if key not in self._images:
            floors = self.floors(name)
            self._images[key] = open_floor(floors[floor - 1]) if 1 <= floor <= len(floors) else None
        return self._images[key]

    def markers(self, name, floor):
        """Project only suggested pins. Keep transition direction in Journal
        visit order even when Game numbers its floors differently."""
        source = self.source(name)
        m = self.maps.get(name) or {}
        if source == "journal":
            return m
        floors = self.source_floors(name, "game")
        if source != "game" or not 1 <= floor <= len(floors):
            return {}
        origin = floors[floor - 1].get("journal_floor")
        if not origin:
            return {}
        target = {f["journal_floor"]: i for i, f in enumerate(floors, 1) if f.get("journal_floor")}

        def valid(p):
            return p and all(type(p.get(k)) in (int, float) and 0 <= p[k] <= 1 for k in ("x", "y"))

        frames = floors[floor - 1].get("journal_frames") or ((origin, 1, 0, 0, 0, 1),)

        def placed(pins):
            """The pins on this floor, moved out of a composite Journal picture if need be."""
            for p in filter(valid, pins):
                for home, scale, left, top, low, high in frames:
                    if p.get("floor") == home and low <= p["x"] <= high:
                        yield dict(p, floor=floor, x=(p["x"] - left) / scale, y=(p["y"] - top) / scale)

        return {
            "entrance": next(placed([m.get("entrance")]), None),
            "bosses": list(placed(m.get("bosses", ()))),
            "transitions": [dict(t, to=target[t["to"]], order=t["to"] - origin)
                            for t in placed(m.get("transitions", ())) if t["to"] in target],
        }

    def stops(self, name, floor):
        """The suggested stops on a floor, in order: where you arrive (the
        entrance, or where the way down/up from the floor before comes out),
        the floor's bosses in visiting order (each at its usual spot), then the
        way on or back. [(x, y, label)] in 0..1 map units."""
        source = self.source(name)
        floors = self.floors(name)
        if source == "atlas" and 1 <= floor <= len(floors):
            rows = floors[floor - 1]["legend"]
            stops = atlas_stops(rows)
            split = int(any(r.get("kind") == "e" and r.get("spots") for r in rows))
            return routeorder.visits(name, routeorder.floor_key(source, floor, floors[floor - 1]),
                                     stops[:split], stops[split:])
        m = self.markers(name, floor)
        out = []
        e = m.get("entrance")
        arrive = [t for t in m.get("transitions") or ()
                  if t["floor"] == floor and t.get("order", t["to"] - floor) < 0]
        if e and e["floor"] == floor:
            out.append((e["x"], e["y"], "Entrance"))
        elif arrive:
            t = arrive[0]
            out.append((t["x"], t["y"], "From floor %d" % t["to"]))
        bosses = [(b["x"], b["y"], b.get("name") or "Boss")
                  for b in m.get("bosses") or () if b["floor"] == floor and not b.get("alt")]
        info = floors[floor - 1] if 1 <= floor <= len(floors) else {}
        key = routeorder.floor_key(source, floor, info)
        end = []
        onward = [t for t in m.get("transitions") or ()
                  if t["floor"] == floor and t.get("order", t["to"] - floor) > 0]
        if onward and (source == "game" or floor < len(floors)):
            t = min(onward, key=lambda t: t.get("order", t["to"]))
            end.append((t["x"], t["y"], "To floor %d" % t["to"]))
        return routeorder.visits(name, key, out, bosses, end)

    def _grid(self, name, floor):
        """(width, height, cost per cell or None for a wall) for route finding.
        Corridors on these maps are drawn lighter than what is around them
        and edged with darker lines: a cell darker than its surroundings
        costs more, and a clearly dark edge can't be crossed."""
        key = (name, floor, self.source(name))
        if key not in self._grids:
            img = self.floor_image(name, floor)
            self._grids[key] = build_grid(img) if img else None
        return self._grids[key]

    def route(self, name, floor, stops=None):
        """A walking route through `stops` ([(x, y), ...] in 0..1; the
        suggested stops when None): [(points, found)] per leg, where points
        follow the map's corridors when found is True and are just the two
        ends (a straight line) when no way through could be traced."""
        if stops is None:
            key = (name, floor, self.source(name))
            if key not in self._routes:
                suggested = self.stops(name, floor)
                import recommended
                self._routes[key] = recommended.estimate(self, name, floor, suggested) or self.route(
                    name, floor, [(x, y) for x, y, _label in suggested])
            return self._routes[key]
        legs = trace(self._grid(name, floor), stops)
        apart = self.floors(name)[floor - 1].get("apart", ()) if legs else ()

        def area(spot):
            return next((i for i, (left, top, right, bottom) in enumerate(apart)
                         if left <= spot[0] <= right and top <= spot[1] <= bottom), None)

        return [(points, found) if area(a) == area(b) else ([a, b], False)
                for (points, found), a, b in zip(legs, stops, stops[1:])]


def build_grid(img):
    from PIL import Image, ImageFilter
    w = GRID
    h = max(1, round(w * img.height / img.width))
    grey = img.convert("L").filter(ImageFilter.MinFilter(3)).resize(
        (w, h), Image.BILINEAR)
    around = grey.filter(ImageFilter.BoxBlur(12))
    getter = getattr(grey, "get_flattened_data", None) or grey.getdata
    cells = list(getter())
    means = list((getattr(around, "get_flattened_data", None)
                  or around.getdata)())
    cost = []
    for v, mean in zip(cells, means):
        d = mean - v
        cost.append(None if d > 28 else 1 + max(0, d + 12) ** 2 / 8.0)
    return w, h, cost


def trace(grid, stops, cancelled=None):
    """See Journal.route. `cancelled` is asked between legs: None when it says so."""
    legs = []
    for (ax, ay), (bx, by) in zip(stops, stops[1:]):
        if cancelled is not None and cancelled():
            return None
        path = None
        if grid:
            w, h, cost = grid
            path = _astar(cost, w, h, _cell(ax, ay, w, h), _cell(bx, by, w, h))
        if path and len(path) > 1:
            pts = [((x + 0.5) / grid[0], (y + 0.5) / grid[1])
                   for x, y in _simplify(path, 1.2)]
            pts[0], pts[-1] = (ax, ay), (bx, by)
            legs.append((pts, True))
        else:
            # Two stops in one grid cell are side by side: nothing to trace.
            legs.append(([(ax, ay), (bx, by)], bool(path)))
    return legs


def _cell(x, y, w, h):
    return (min(w - 1, max(0, int(x * w))), min(h - 1, max(0, int(y * h))))


def _astar(cost, w, h, start, goal, limit=400000):
    """Cheapest 8-way path between two cells, or None. The two end cells are
    always walkable (a boss marker sits on a picture of the boss)."""
    if start == goal:
        return [start]

    def step_cost(cell):
        # Near the two ends everything is walkable: markers sit on pictures
        # of the boss or the portal, drawn darker than the floor.
        for end in (start, goal):
            if abs(cell[0] - end[0]) <= 4 and abs(cell[1] - end[1]) <= 4:
                return 1.0
        return cost[cell[1] * w + cell[0]]

    best = {start: 0.0}
    came = {}
    todo = [(0.0, 0.0, start)]
    gx, gy = goal
    seen = 0
    while todo:
        _f, g, cell = heapq.heappop(todo)
        if cell == goal:
            path = [cell]
            while path[-1] != start:
                path.append(came[path[-1]])
            return path[::-1]
        if g > best.get(cell, 1e18):
            continue
        seen += 1
        if seen > limit:
            return None
        x, y = cell
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if not (dx or dy):
                    continue
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                c = step_cost((nx, ny))
                if c is None:
                    continue
                ng = g + c * (1.4142 if dx and dy else 1.0)
                if ng < best.get((nx, ny), 1e18):
                    best[(nx, ny)] = ng
                    came[(nx, ny)] = cell
                    heapq.heappush(todo, (ng + ((gx - nx) ** 2 + (gy - ny) ** 2) ** 0.5,
                                          ng, (nx, ny)))
    return None


def _simplify(points, tolerance):
    """Fewer points along the same line (Ramer-Douglas-Peucker)."""
    if len(points) < 3:
        return list(points)
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    far, at = -1.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / length
        if d > far:
            far, at = d, i
    if far <= tolerance:
        return [points[0], points[-1]]
    return _simplify(points[:at + 1], tolerance)[:-1] + _simplify(points[at:], tolerance)


# --------------------------------------------------------------------------
# Matching the journal's dungeons with AtlasLoot's
# --------------------------------------------------------------------------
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


# --------------------------------------------------------------------------
# The user's own notes
# --------------------------------------------------------------------------
def _read_notes(path):
    with path.open(encoding="utf-8-sig") as f:
        notes = json.load(f)
    if not isinstance(notes, dict) or any(not isinstance(e, dict) for e in notes.values()):
        raise ValueError("Expected a dictionary of instance notes.")
    return notes


class NotSaved(OSError):
    """The notes file could not be written. It and the notes in memory are as they were."""


def load_notes(folder, *, strict=False):
    try:
        return safefile.read_json(os.path.join(folder, NOTES_FILE), _read_notes)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as err:
        if strict:
            raise OSError("Could not read dungeon-notes.json. Check the file before saving.") from err
        return {}


def save_notes(folder, notes):
    """Write the notes, leaving out empty ones."""
    import strategies

    tidy = {}
    for name, entry in notes.items():
        e = {}
        for k, v in (entry or {}).items():
            if "strategies" in entry and k in strategies.FIELDS:
                continue
            if k == "strategies":
                v = strategies.tidy(v)
            elif isinstance(v, dict) and k != "route_variants":
                v = {kk: vv for kk, vv in v.items() if vv}
            if v:
                e[k] = v
        if e:
            tidy[name] = e
    path = os.path.join(folder, NOTES_FILE)
    safefile.replace_json(path, tidy, _read_notes)
    for entry in notes.values():
        if entry and "strategies" in entry:
            for key in strategies.FIELDS:
                entry.pop(key, None)
