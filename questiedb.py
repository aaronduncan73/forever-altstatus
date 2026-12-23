"""Quest definitions, givers and places: from an installed QuestieDB when there is one."""
import base64
import math
import os
import re
import struct
from collections import defaultdict
from typing import NamedTuple

import errlog

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
def game_dir(sv_dir):
    """_forever_ from ..._forever_/WTF/Account/<account>/SavedVariables."""
    return os.path.normpath(os.path.join(sv_dir, os.pardir, os.pardir, os.pardir, os.pardir))


def addon_file(sv_dir, *parts):
    return os.path.join(game_dir(sv_dir), "Interface", "AddOns", *parts)


# --------------------------------------------------------------------------
# A small CBOR reader: QuestieDB stores its rows as base64 CBOR in its .toc,
# and the standard library has no CBOR. Only the parts QuestieDB uses.
# --------------------------------------------------------------------------
INTEGERS = {24: ">B", 25: ">H", 26: ">I", 27: ">Q"}
FLOATS = {25: ">e", 26: ">f", 27: ">d"}         # binary16 holds Questie's fractional reputation gains
SIMPLE = {20: False, 21: True, 22: None}


def _cbor(data, pos=0):
    head = data[pos]
    major, info = head >> 5, head & 31
    pos += 1
    value = info
    if info >= 24:
        form = (FLOATS if major == 7 else INTEGERS).get(info)
        if form is None:
            raise ValueError("indefinite CBOR not supported")
        value, = struct.unpack_from(form, data, pos)
        pos += struct.calcsize(form)
    if major == 7:
        return (SIMPLE.get(info) if info < 24 else value), pos
    if major == 0:
        return value, pos
    if major == 1:
        return -1 - value, pos
    if major in (2, 3):
        return data[pos:pos + value].decode("utf-8", "replace"), pos + value
    if major == 6:
        return _cbor(data, pos)            # tag: take the tagged value
    return _cbor_items(data, pos, value, major == 5)


def _cbor_items(data, pos, count, pairs):
    out = []
    for _ in range(count * 2 if pairs else count):
        item, pos = _cbor(data, pos)
        out.append(item)
    return (dict(zip(out[::2], out[1::2])) if pairs else out), pos


def cbor_loads(data):
    return _cbor(data, 0)[0]


# A row that is cut short, or isn't what its key promises. Anything else is a fault here.
DAMAGED = (ValueError, TypeError, KeyError, IndexError, struct.error, RecursionError)


# --------------------------------------------------------------------------
# QuestieDB
# --------------------------------------------------------------------------
class QuestieDB:
    """Reads items and quests from QuestieDB's baked .toc metadata."""

    ITEM = {"name": 1, "quest_rewards": 6, "item_level": 9, "req_level": 10,
            "class": 12, "subclass": 13}
    bundled = False
    QUEST = {"name": 1, "req_level": 4, "level": 5, "races": 6, "classes": 7,
             "zone": 17}

    def __init__(self, sv_dir):
        self.meta = {}
        self.npc_meta = {}
        self._factions = {}
        self._starters = {}
        self.sv_dir = sv_dir
        from capabilities import reference
        path = reference(addon_file(sv_dir), "QuestieDB")
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("## X-Item-") or line.startswith("## X-Quest-"):
                    key, _, value = line[5:].rstrip("\r\n").partition(": ")
                    self.meta[key] = value
                elif line.startswith("## X-Object-"):
                    key, _, value = line[5:].rstrip("\r\n").partition(": ")
                    if "-S" in key or "-4" in key:
                        self.npc_meta[key] = value       # names and spawns of objects
                elif line.startswith("## X-Npc-"):
                    # Each NPC's scalar row (name, zone, which faction it is
                    # friendly to) and its spawns (where it stands).
                    key, _, value = line[5:].rstrip("\r\n").partition(": ")
                    if "-S" in key or "-7" in key:
                        self.npc_meta[key] = value
        self._items, self._quests = {}, {}

    def _get(self, key):
        value = self.meta.get(key)
        if value and value.startswith("~"):
            parts = int(value.strip("~"))
            value = "".join(self.meta[key + "-%d" % i] for i in range(1, parts + 1))
        return value

    def _decode(self, key):
        value = self._get(key)
        return cbor_loads(base64.b64decode(value)) if value else None

    def _small(self, key):
        value = self.npc_meta.get(key)
        if value and value.startswith("~"):          # split over several keys
            value = "".join(self.npc_meta.get(key + "-%d" % i, "")
                            for i in range(1, int(value.strip("~")) + 1))
        try:
            row = cbor_loads(base64.b64decode(value)) if value else None
        except DAMAGED:
            errlog.note()
            row = None
        return row if isinstance(row, dict) else {}

    def npc(self, npc_id):
        """{1: name, 9: zoneID, 13: faction, ...} or {}."""
        return self._small("Npc-%d-S" % npc_id)

    def npc_places(self, npc_id, most=2, middle=False):
        """[(zoneID, x, y)] where the NPC stands (x and y in map percent),
        one per zone, up to `most`. middle=True gives the middle of all its
        spawns in each zone instead of the first (for monsters)."""
        return self._places("Npc-%d-7" % npc_id, most, middle)

    def object_places(self, object_id, most=2, middle=False):
        """Like npc_places, for a quest object (a chest, a plant, a sign)."""
        return self._places("Object-%d-4" % object_id, most, middle)

    def npc_spawns(self, npc_id):
        """[(zoneID, x, y)] for every place the NPC stands with a known position."""
        return [(zone, p[0], p[1]) for zone, points in self._small("Npc-%d-7" % npc_id).items()
                for p in (points if isinstance(points, list) else ())
                if isinstance(p, list) and len(p) >= 2 and all(type(v) in (int, float) for v in p[:2]) and p[0] >= 0]

    def _places(self, key, most, middle=False):
        places = []
        number = (int, float)
        for zone, points in self._small(key).items():
            point = points[0] if isinstance(points, list) and points else None
            if middle and isinstance(points, list):
                xy = [p for p in points if isinstance(p, list) and len(p) >= 2
                      and isinstance(p[0], number) and isinstance(p[1], number)
                      and p[0] >= 0]
                if xy:
                    point = [sum(p[0] for p in xy) / len(xy), sum(p[1] for p in xy) / len(xy)]
            if isinstance(point, list) and len(point) >= 2 and isinstance(point[0], number) \
                    and isinstance(point[1], number) and point[0] >= 0:
                places.append((zone, point[0], point[1]))
            elif isinstance(zone, int):
                places.append((zone, None, None))
        return places[:most]

    def item_sources(self, item_id):
        """How an item is found, from QuestieDB: {"vendors": [npcID],
        "drops": [npcID], "objects": [objectID], "quests": [questID]}
        (each list may be empty)."""
        out = {}
        for name, index in (("drops", 2), ("objects", 3), ("quests", 6), ("vendors", 14)):
            ids = self._safe("Item-%d-%d" % (item_id, index))
            out[name] = [x for x in ids if isinstance(x, int)] if isinstance(ids, list) else []
        return out

    def object_name(self, object_id):
        return self._small("Object-%d-S" % object_id).get(1)

    def _safe(self, key):
        try:
            return self._decode(key)
        except DAMAGED:
            errlog.note()
            return None

    def rewards_of(self, quest_id):
        """Item IDs the quest gives (choices and fixed rewards together)."""
        if getattr(self, "_rewards", None) is None:
            index = defaultdict(list)
            for item_id in self.reward_items():
                for q in self._safe("Item-%d-6" % item_id) or []:
                    index[q].append(item_id)
            self._rewards = index
        return self._rewards.get(quest_id, [])

    def quest_details(self, quest_id, zones=None):
        """What a quest window shows: name, levels, zone, who starts and
        ends it, objectives, rewards, reputation and chain neighbours."""
        row = self._safe("Quest-%d-S" % quest_id)
        if not isinstance(row, dict):
            return None
        zones = zones or {}

        def givers(index):
            out = []
            data = self._safe("Quest-%d-%d" % (quest_id, index))
            if not isinstance(data, list):
                return out
            for kind, ids in zip(("npc", "object", "item"), data):
                for x in ids or []:
                    if kind == "npc":
                        n = self.npc(x)
                        out.append(("npc", x, n.get(1) or "NPC %d" % x,
                                    zones.get(n.get(9) or 0, "")))
                    elif kind == "object":
                        out.append(("object", x, self.object_name(x) or "object %d" % x, ""))
                    else:
                        out.append(("item", x, (self.item(x) or {}).get("name")
                                    or "item %d" % x, ""))
            return out

        targets = []
        obj = self._safe("Quest-%d-10" % quest_id)
        if isinstance(obj, dict):
            obj = [obj.get(i) for i in range(1, 6)]
        for kind, part in zip(("kill", "object", "item", "rep", "credit"), obj or []):
            for entry in part or []:
                if not isinstance(entry, list) or not entry:
                    continue
                x, text = entry[0], entry[1] if len(entry) > 1 else None
                if kind in ("kill", "credit") and isinstance(x, int):
                    name = text or self.npc(x).get(1) or "NPC %d" % x
                elif kind == "object" and isinstance(x, int):
                    name = text or self.object_name(x) or "object %d" % x
                elif kind == "item" and isinstance(x, int):
                    name = text or (self.item(x) or {}).get("name") or "item %d" % x
                else:
                    continue
                targets.append((kind, x, name))

        def names(ids):
            return [(q, (self.quest(q) or {}).get("name") or "quest %d" % q)
                    for q in ids or [] if isinstance(q, int) and q > 0]

        nxt = row.get(22) or 0
        zone = row.get(17) or 0
        return {
            "id": quest_id, "name": row.get(1) or "quest %d" % quest_id,
            "level": row.get(5) if (row.get(5) or 0) > 0 else row.get(4) or 0,
            "req": row.get(4) or 0,
            "zone": zones.get(zone, "") if zone > 0 else "",
            "starts": givers(2), "ends": givers(3),
            "text": [t for t in (self._safe("Quest-%d-8" % quest_id) or [])
                     if isinstance(t, str) and t],
            "targets": targets,
            "rewards": self.rewards_of(quest_id),
            "rep": [tuple(x) for x in (self._safe("Quest-%d-26" % quest_id) or [])
                    if isinstance(x, list) and len(x) == 2 and type(x[0]) is int
                    and type(x[1]) in (int, float) and math.isfinite(x[1])],
            "pre": names((self._safe("Quest-%d-12" % quest_id) or []) +
                         (self._safe("Quest-%d-13" % quest_id) or [])),
            "next": names([nxt]),
        }

    def npc_faction(self, npc_id):
        """'A', 'H', 'AH' or None: who the NPC is friendly to."""
        if npc_id not in self._factions:
            key = "Npc-%d-S" % npc_id
            value = self.npc_meta.get(key)
            if value and value.startswith("~"):          # split over several keys
                value = "".join(self.npc_meta.get(key + "-%d" % i, "")
                                for i in range(1, int(value.strip("~")) + 1))
            try:
                row = cbor_loads(base64.b64decode(value)) if value else None
            except DAMAGED:
                errlog.note()
                row = None
            self._factions[npc_id] = row.get(13) if isinstance(row, dict) else None
        return self._factions[npc_id]

    def starters(self, quest_id):
        """[npcIDs, objectIDs, itemIDs] that start the quest, or None."""
        if quest_id not in self._starters:
            try:
                self._starters[quest_id] = self._decode("Quest-%d-2" % quest_id)
            except DAMAGED:
                errlog.note()
                self._starters[quest_id] = None
        return self._starters[quest_id]

    def other_faction(self, quest_id, horde):
        """True when only the other faction's NPCs give this quest (a Horde
        quest in Durotar for an Alliance character, say). Quests started by
        an object or an item, or with no starter data, are kept."""
        start = self.starters(quest_id)
        if not isinstance(start, list) or not start:
            return False
        npcs = start[0] if isinstance(start[0], list) else []
        rest = [x for part in start[1:] if isinstance(part, list) for x in part]
        if not npcs or rest:
            return False
        mine = "H" if horde else "A"
        factions = [self.npc_faction(n) for n in npcs]
        known = [f for f in factions if f]
        return bool(known) and len(known) == len(factions) and \
            not any(mine in f for f in known)

    def item(self, item_id):
        if item_id not in self._items:
            row = self._decode("Item-%d-S" % item_id)
            info = None
            if isinstance(row, dict):
                info = {k: row.get(i) for k, i in self.ITEM.items() if i != 6}
                info["quest_rewards"] = self._decode("Item-%d-6" % item_id) or []
            self._items[item_id] = info
        return self._items[item_id]

    def quest(self, quest_id):
        if quest_id not in self._quests:
            row = self._decode("Quest-%d-S" % quest_id)
            self._quests[quest_id] = {k: row.get(i) for k, i in self.QUEST.items()} \
                if isinstance(row, dict) else None
        return self._quests[quest_id]

    def reward_items(self):
        """Every item ID some quest rewards."""
        return [int(m.group(1)) for k in self.meta
                for m in [re.match(r"Item-(\d+)-6$", k)] if m]

    def zone_names(self):
        return zone_names(self.sv_dir)

    def geography(self):
        return geography(self.sv_dir)


def zone_names(sv_dir):
    """{areaID: "Zone Name"} from QuestieDB's zone enum (NAME_IN_CAPS = id)."""
    path = addon_file(sv_dir, "QuestieDB", "src", "corrections", "enum", "zones.lua")
    names = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for name, number in re.findall(r"^\s*([A-Z][A-Z0-9_]+)\s*=\s*(\d+)", fh.read(), re.M):
                names.setdefault(int(number), name.replace("_", " ").title()
                                 .replace("'S", "'s").replace(" Of ", " of ")
                                 .replace(" The ", " the "))
    except OSError:
        pass
    return names


class Geography(NamedTuple):
    """What the zone totals need besides the quests themselves."""
    base_xp: dict        # questID -> (quest level, XP at that level)
    parent: dict         # sub-zone -> its zone
    instances: dict      # area number -> dungeon, raid or battleground name
    entrances: dict      # instance name -> [(zone, x, y)]


def _lua_pairs(path, pattern):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return re.findall(pattern, fh.read())
    except OSError:
        return []


def geography(sv_dir):
    support = addon_file(sv_dir, "QuestieDB", "support", "Forever")
    base_xp = {}
    for name in ("xpDB-classic.lua", "xpDB-traces.lua"):     # traces win
        for qid, lvl, xp in _lua_pairs(os.path.join(support, "QuestXP", name),
                                       r"\[(\d+)\]\s*=\s*\{(\d+),\s*(\d+)\}"):
            base_xp[int(qid)] = (int(lvl), int(xp))
    parent = {int(a): int(b) for a, b in _lua_pairs(
        os.path.join(support, "Zones", "subZoneToParentZone.lua"), r"\[(\d+)\]\s*=\s*(\d+)")}
    # dungeons.lua: [area] = {"Name", {alternative areas} or nil, parent, {{zone, x, y}, ...} entrances}
    instances, entrances = {}, {}
    for area, name, alts, doors in _lua_pairs(
            os.path.join(support, "Zones", "dungeons.lua"),
            r'\[(\d+)\]\s*=\s*\{"([^"]*)",(?:\{([\d,]*)\}|nil),\d+,\{(.*)\}\},'):
        instances.update((i, name) for i in [int(area)] + [int(a) for a in (alts or "").split(",") if a])
        entrances[name] = [(int(z), float(x), float(y)) for z, x, y in
                           re.findall(r"\{(\d+),\s*([\d.]+),\s*([\d.]+)\}", doors or "")]
    return Geography(base_xp, parent, instances, entrances)


def bundled(db):
    """Whether this reader is the program's own quest data, which knows less about items and NPCs."""
    return getattr(db, "bundled", False) is True


def source(db):
    """The name to show beside a fact."""
    return "VoidQuest" if bundled(db) else "Questie"


def quest_reader(sv_dir):
    """The installed QuestieDB, else the quest data that comes with the program."""
    try:
        return QuestieDB(sv_dir)
    except FileNotFoundError:
        import questdata
        return questdata.BundledDB()
