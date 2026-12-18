#!/usr/bin/env python3
"""Gear upgrade finder for the Alt status window (Equipment tab).

For one character, list the quest rewards and dungeon drops at or near their
level that would beat what they are wearing, and which quests and dungeons
are worth doing for gear.

Where everything comes from, and how sure it is:

    AtlasLoot (installed addon)   dungeon loot tables, boss by boss, with each
                                  dungeon's level range, and drop chances.
                                  Interface/AddOns/AtlasLootClassic_DungeonsAndRaids
    QuestieDB (installed addon)   which quests reward which items, each quest's
                                  level, zone, race/class limits; each item's
                                  class (armour/weapon) and required level.
                                  Interface/AddOns/QuestieDB
    Questie (saved variables)     the quests each character has completed, so
                                  those rewards are left out.
    foreverbuilds item database   item stats (slot, armour, stats, weapon DPS,
                                  class limits) and the random-suffix table,
                                  from foreverbuilds.io/sim-engine/<build>/
                                  database.json.gz, built from the WoW Forever
                                  game data by wowsims/forever. Saved as
                                  tools/foreverbuilds-db.json.gz, refreshed
                                  every 14 days. Random suffixes ("of the
                                  Monkey") on worn items are read from the
                                  item links in the saved variables.
    Wowhead tooltips              fallback stats for items the database lacks,
                                  plus whether a quest/drop item rolls a random
                                  suffix. Cached in wowhead-cache.json.

    STAT WEIGHTS                  NOT from any data file. They are rough
                                  vanilla-era (level 60 cap) rules of thumb,
                                  levelling-oriented, written into ROLE_WEIGHTS
                                  below. Change them to taste.
    PROFICIENCIES                 vanilla rules: mail/plate at 40, which
                                  weapons each class can train. Also an
                                  assumption about Forever, in USABLE below.

Not handled: an upgrade that rolls a random suffix scores on its base stats
only (which suffix you get is random); enchants on worn items; quest chains and prerequisites
are not checked, only whether a quest itself is done; "Use:" and "Chance on
hit:" effects score nothing.
"""
import safefile
import base64
import math
import os
import re
import struct
from collections import defaultdict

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
def _cbor(data, pos=0):
    head = data[pos]
    major, info = head >> 5, head & 31
    pos += 1
    if info < 24:
        value = info
    elif info == 24:
        value = data[pos]; pos += 1
    elif info == 25:
        if major == 7:  # Binary16, e.g. Questie's fractional reputation gains.
            return struct.unpack(">e", data[pos:pos + 2])[0], pos + 2
        value = struct.unpack(">H", data[pos:pos + 2])[0]; pos += 2
    elif info == 26:
        if major == 7:
            return struct.unpack(">f", data[pos:pos + 4])[0], pos + 4
        value = struct.unpack(">I", data[pos:pos + 4])[0]; pos += 4
    elif info == 27:
        if major == 7:
            return struct.unpack(">d", data[pos:pos + 8])[0], pos + 8
        value = struct.unpack(">Q", data[pos:pos + 8])[0]; pos += 8
    else:
        raise ValueError("indefinite CBOR not supported")
    if major == 0:
        return value, pos
    if major == 1:
        return -1 - value, pos
    if major in (2, 3):
        raw = data[pos:pos + value]
        return raw.decode("utf-8", "replace"), pos + value
    if major == 4:
        out = []
        for _ in range(value):
            item, pos = _cbor(data, pos)
            out.append(item)
        return out, pos
    if major == 5:
        out = {}
        for _ in range(value):
            key, pos = _cbor(data, pos)
            item, pos = _cbor(data, pos)
            out[key] = item
        return out, pos
    if major == 6:
        return _cbor(data, pos)            # tag: take the tagged value
    if major == 7:
        return {20: False, 21: True, 22: None}.get(value), pos
    raise ValueError("bad CBOR")


def cbor_loads(data):
    return _cbor(data, 0)[0]


# --------------------------------------------------------------------------
# QuestieDB
# --------------------------------------------------------------------------
class QuestieDB:
    """Reads items and quests from QuestieDB's baked .toc metadata."""

    ITEM = {"name": 1, "quest_rewards": 6, "item_level": 9, "req_level": 10,
            "class": 12, "subclass": 13}
    QUEST = {"name": 1, "req_level": 4, "level": 5, "races": 6, "classes": 7,
             "zone": 17}

    def __init__(self, sv_dir):
        self.meta = {}
        self.npc_meta = {}
        self._factions = {}
        self._starters = {}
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
        except Exception:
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

    def _places(self, key, most, middle=False):
        value = self.npc_meta.get(key)
        if value and value.startswith("~"):
            value = "".join(self.npc_meta.get(key + "-%d" % i, "")
                            for i in range(1, int(value.strip("~")) + 1))
        try:
            spawns = cbor_loads(base64.b64decode(value)) if value else None
        except Exception:
            spawns = None
        places = []
        number = (int, float)
        for zone, points in (spawns.items() if isinstance(spawns, dict) else []):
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
        except Exception:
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
            except Exception:
                row = None
            self._factions[npc_id] = row.get(13) if isinstance(row, dict) else None
        return self._factions[npc_id]

    def starters(self, quest_id):
        """[npcIDs, objectIDs, itemIDs] that start the quest, or None."""
        if quest_id not in self._starters:
            try:
                self._starters[quest_id] = self._decode("Quest-%d-2" % quest_id)
            except Exception:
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


# --------------------------------------------------------------------------
# AtlasLoot
# --------------------------------------------------------------------------
DUNGEON_START = re.compile(r'^data\["([^"]+)"\]\s*=\s*\{', re.M)


NICE_NAMES = {"Ragefire": "Ragefire Chasm", "Zul'Farrak": "Zul'Farrak",
              "TheTempleOfAtal'Hakkar": "Sunken Temple (Atal'Hakkar)"}


def _pretty(key):
    if key in NICE_NAMES:
        return NICE_NAMES[key]
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key)
    text = re.sub(r"(?<=[a-z])of ", " of ", text)
    return text.replace("Of", "of").replace(" The ", " the ").strip()


def atlasloot_dungeons(sv_dir):
    """-> list of {key, name, forever, levels (enter, min, max), bosses:
    [{name, npc, items: [itemID]}]}. Raids are left out."""
    from capabilities import reference
    path = reference(addon_file(sv_dir), "AtlasLootClassic")
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    rates = drop_rates(sv_dir)
    starts = [(m.start(), m.group(1)) for m in DUNGEON_START.finditer(text)]
    out = []
    for n, (start, key) in enumerate(starts):
        body = text[start:starts[n + 1][0] if n + 1 < len(starts) else len(text)]
        content = re.search(r"ContentType\s*=\s*(\w+)", body)
        content = content.group(1) if content else ""
        raid = "RAID" in content
        if "DUNGEON" not in content and not raid:
            continue
        levels = re.search(r"^\s*LevelRange\s*=\s*(?:GetForVersion\()?\{\s*(\d+),\s*(\d+),\s*(\d+)",
                           body, re.M)
        if levels:
            levels = tuple(int(x) for x in levels.groups())
        elif raid:
            levels = (58, 60, 60)            # raids give no range: level-60 content
        else:
            continue
        name = re.search(r'^\s*name\s*=\s*"([^"]+)"', body, re.M)
        bosses = []
        # Each boss block: name = ..., optional npcID, then item rows.
        for block in re.split(r"\n\t\t\{", body)[1:]:
            boss = re.search(r'name\s*=\s*(?:AL\["([^"]+)"\]|"([^"]+)")', block)
            npc = re.search(r"npcID\s*=\s*\{?\s*(\d+)", block)
            items = [int(i) for i in re.findall(r"\{\s*\d+\s*,\s*(\d{2,})\s*[,}]", block)]
            if boss and items:
                npc_id = int(npc.group(1)) if npc else None
                bosses.append({"name": boss.group(1) or boss.group(2), "npc": npc_id,
                               "items": items,
                               "rates": rates.get(npc_id, {}) if npc_id else {}})
        out.append({"key": key,
                    "name": name.group(1) if name and not name.group(1).startswith(
                        "Quest Rewards") else _pretty(key),
                    "forever": "FOREVER" in content,
                    "raid": raid,
                    "levels": levels,
                    "bosses": bosses})
    return out


def drop_rates(sv_dir):
    """{npcID: {itemID: percent}} from AtlasLoot's droprate.lua."""
    path = addon_file(sv_dir, "AtlasLootClassic_DungeonsAndRaids", "droprate.lua")
    rates = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return rates
    for npc, body in re.findall(r"\[(\d+)\]\s*=\s*\{([^{}]*)\}", text):
        rates[int(npc)] = {int(i): float(p) for i, p in
                           re.findall(r"\[(\d+)\]\s*=\s*([\d.]+)", body)}
    return rates


# --------------------------------------------------------------------------
# Tooltips -> stats
# --------------------------------------------------------------------------
SLOTS = {"Head": "head", "Neck": "neck", "Shoulder": "shoulder", "Back": "back",
         "Chest": "chest", "Shirt": "shirt", "Tabard": "tabard", "Wrist": "wrist",
         "Hands": "hands", "Waist": "waist", "Legs": "legs", "Feet": "feet",
         "Finger": "finger", "Trinket": "trinket", "Main Hand": "mainhand",
         "One-Hand": "onehand", "Two-Hand": "twohand", "Off Hand": "offhand",
         "Held In Off-hand": "holdable", "Ranged": "ranged", "Thrown": "ranged",
         "Relic": "ranged", "Projectile": None}
ARMOR_TYPES = {"Cloth", "Leather", "Mail", "Plate"}
WEAPON_TYPES = {"Sword", "Axe", "Mace", "Dagger", "Fist Weapon", "Polearm", "Staff",
                "Bow", "Gun", "Crossbow", "Wand", "Thrown", "Shield", "Totem",
                "Idol", "Libram", "Fishing Pole"}
STAT_LINE = re.compile(r"^([+-]\d+) (Strength|Agility|Stamina|Intellect|Spirit)$")
STAT_KEY = {"Strength": "str", "Agility": "agi", "Stamina": "sta",
            "Intellect": "int", "Spirit": "spi"}
EQUIP = [
    (r"damage and healing done by magical spells and effects by up to (\d+)", "sp"),
    (r"healing done by spells and effects by up to (\d+)", "heal"),
    (r"damage done by (Arcane|Fire|Frost|Nature|Shadow|Holy) spells and effects by up to (\d+)", "school"),
    (r"critical strike with spells by (\d+)%", "scrit"),
    (r"hit with spells by (\d+)%", "shit"),
    (r"critical strike by (\d+)%", "crit"),
    (r"chance to hit by (\d+)%", "hit"),
    (r"\+(\d+) ranged Attack Power", "rap"),
    (r"\+(\d+) Attack Power in Cat, Bear", "feral"),
    (r"\+(\d+) Attack Power", "ap"),
    (r"(\d+) mana per 5 sec", "mp5"),
    (r"Increased Defense \+(\d+)", "def"),
    (r"dodge an attack by (\d+)%", "dodge"),
    (r"parry an attack by (\d+)%", "parry"),
    (r"block attacks with a shield by (\d+)%", "block"),
    (r"block value of your shield by (\d+)", "blockval"),
]
EQUIP = [(re.compile(p, re.I), k) for p, k in EQUIP]


def parse_tooltip(lines):
    """Wowhead tooltip lines -> {slot, type, stats{}, dps, classes, req, random, special}."""
    out = {"slot": None, "type": None, "stats": defaultdict(float), "dps": 0.0,
           "speed": 0.0, "classes": None, "req": 0, "random": False, "special": False}
    for raw in lines[1:]:
        line = raw.strip()
        if line in SLOTS and out["slot"] is None:
            out["slot"] = SLOTS[line]
        elif (line in ARMOR_TYPES or line in WEAPON_TYPES) and out["type"] is None:
            out["type"] = line
        elif re.match(r"^\d+ Armor$", line):
            out["stats"]["armor"] += int(line.split()[0])
        elif re.match(r"^\d+ Block$", line):
            out["stats"]["blockval"] += int(line.split()[0])
        elif STAT_LINE.match(line):
            value, stat = STAT_LINE.match(line).groups()
            out["stats"][STAT_KEY[stat]] += int(value)
        elif re.match(r"^Speed \d", line):
            out["speed"] = float(line.split()[1])
        elif line.startswith("(") and "damage per second" in line:
            out["dps"] = float(re.search(r"([\d.]+)", line).group(1))
        elif line.startswith("Classes:"):
            out["classes"] = {c.strip() for c in line[8:].split(",")}
        elif line.startswith("Requires Level"):
            out["req"] = int(re.search(r"(\d+)", line).group(1))
        elif line == "<Random enchantment>":
            out["random"] = True
        elif line.startswith("Equip:"):
            matched = False
            for pattern, key in EQUIP:
                m = pattern.search(line)
                if m:
                    if key == "school":           # and which school, for mages
                        out["stats"]["school"] += int(m.group(2))
                        out["stats"]["sd_" + m.group(1).lower()] += int(m.group(2))
                    else:
                        out["stats"][key] += int(m.group(1))
                    matched = True
                    break
            out["special"] |= not matched
        elif line.startswith("Use:") or line.startswith("Chance on hit:"):
            out["special"] = True
    if out["slot"] == "ranged" and out["type"] in (None,) and "Thrown" in lines:
        out["type"] = "Thrown"
    return out


# --------------------------------------------------------------------------
# foreverbuilds item database -> stats (preferred over Wowhead tooltips)
# --------------------------------------------------------------------------
# foreverbuilds.io publishes the WoW Forever item data its simulator uses
# (built from the game's own tables by the wowsims/forever project) as one
# gzip file. It has every item's stats, armour, weapon damage and the
# random-suffix table, so suffixes in our own saved item links can be worked
# out locally. The numbering below is wowsims' proto/common.proto.
ITEMDB_FILE = "foreverbuilds-db.json.gz"
ITEMDB_SITE = "https://foreverbuilds.io"
ITEMDB_KNOWN_BUILD = "8880d55831501f2a"      # the build seen on 2026-12-04
ITEMDB_MAX_AGE_DAYS = 14

DB_SLOT = {1: "head", 2: "neck", 3: "shoulder", 4: "back", 5: "chest", 6: "wrist",
           7: "hands", 8: "waist", 9: "legs", 10: "feet", 11: "finger", 12: "trinket"}
DB_HAND = {1: "mainhand", 2: "onehand", 3: "offhand", 4: "twohand"}
DB_ARMOR = {1: "Cloth", 2: "Leather", 3: "Mail", 4: "Plate"}
DB_WEAPON = {1: "Axe", 2: "Dagger", 3: "Fist Weapon", 4: "Mace", 6: "Polearm",
             7: "Shield", 8: "Staff", 9: "Sword"}
DB_RANGED = {1: "Bow", 2: "Crossbow", 3: "Gun", 4: "Thrown", 5: "Wand", 6: "Idol",
             7: "Libram", 8: "Totem"}
DB_CLASS = {1: "Warrior", 2: "Paladin", 3: "Hunter", 4: "Rogue", 5: "Priest",
            7: "Shaman", 8: "Mage", 9: "Warlock", 11: "Druid"}
# Stat index -> our stat key. Ratings are turned into % with the values the
# data uses for vanilla's "+1%" items (hit 10, crit 14, dodge 12, parry 15,
# block 10) - read off the data, not documented anywhere.
DB_STAT = {0: "str", 1: "agi", 2: "sta", 3: "int", 13: "spi", 14: "ap",
           16: "feral", 22: "def", 24: "blockval", 27: "armor", 28: "armor",
           31: "mp5"}
SCHOOL_STAT = {6: "arcane", 7: "fire", 8: "frost", 9: "holy", 10: "nature",
               11: "shadow"}
DB_RATING = {17: (("hit", "shit"), 10.0), 18: (("crit", "scrit"), 14.0),
             25: (("dodge",), 12.0), 26: (("parry",), 15.0), 23: (("block",), 10.0)}


def item_db_path(tools_dir):
    return os.path.join(tools_dir, ITEMDB_FILE)


def update_item_db(tools_dir, force=False):
    """Download foreverbuilds' item database if ours is missing or old.
    -> 'fresh' / 'updated' / an error message (the old file is kept)."""
    import gzip
    import json
    import time
    import urllib.request
    path = item_db_path(tools_dir)
    try:
        age = (time.time() - os.path.getmtime(path)) / 86400
    except OSError:
        age = None
    if not force and age is not None and age < ITEMDB_MAX_AGE_DAYS:
        return "fresh"
    headers = {"User-Agent": "Mozilla/5.0 (altstatus offline tool; personal use)"}

    def get(url):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()

    builds = []
    try:                     # the site names its current build in its worker
        page = get(ITEMDB_SITE + "/").decode("utf-8", "replace")
        worker = re.search(r'/simulation-worker\.js\?v=\w+', page)
        if worker:
            js = get(ITEMDB_SITE + worker.group(0)).decode("utf-8", "replace")
            builds += re.findall(r'/sim-engine/(\w+)/manifest\.json', js)
    except Exception:
        pass
    builds.append(ITEMDB_KNOWN_BUILD)
    last = "no build found"
    for build in dict.fromkeys(builds):
        try:
            data = get("%s/sim-engine/%s/database.json.gz" % (ITEMDB_SITE, build))
            json.loads(gzip.decompress(data))          # make sure it is whole
        except Exception as err:
            last = str(err)
            continue
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
        return "updated"
    return "could not download the item database (%s)" % last


def link_bonus_ids(link):
    """Bonus IDs (random suffixes) from an item link, e.g.
    'item:6268::::::::13:1488:::1:12728::::::' -> [12728]."""
    m = re.search(r"item:([-\d:]*)", link or "")
    if not m:
        return []
    f = m.group(1).split(":")
    try:
        count = int(f[12] or 0)
        return [int(x) for x in f[13:13 + count] if x]
    except (IndexError, ValueError):
        return []


class ItemDB:
    """foreverbuilds' database.json.gz, turned into parse_tooltip()-style info."""

    def __init__(self, tools_dir):
        import gzip
        import json
        with open(item_db_path(tools_dir), "rb") as fh:
            raw = fh.read()
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass                                  # already plain JSON
        data = json.loads(raw)
        self.items = {i["id"]: i for i in data.get("items", [])}
        self.suffixes = {s["id"]: s for s in data.get("randomSuffixes", [])}

    def __contains__(self, item_id):
        return item_id in self.items

    def name(self, item_id):
        item = self.items.get(item_id)
        return item and item.get("name")

    def info(self, item_id, bonus_ids=()):
        item = self.items.get(item_id)
        if not item or "type" not in item:
            return None
        kind = item["type"]
        out = {"slot": None, "type": None, "stats": defaultdict(float), "dps": 0.0,
               "speed": float(item.get("weaponSpeed") or 0), "classes": None,
               "req": 0, "random": False, "special": False,
               "suffix": None, "source": "foreverbuilds"}
        if kind in DB_SLOT:
            out["slot"] = DB_SLOT[kind]
            out["type"] = DB_ARMOR.get(item.get("armorType"))
        elif kind == 13:
            weapon = item.get("weaponType")
            out["slot"] = DB_HAND.get(item.get("handType"))
            out["type"] = DB_WEAPON.get(weapon)
            if weapon == 5:                       # held in off-hand
                out["slot"] = "holdable"
        elif kind == 14:
            out["slot"] = "ranged"
            out["type"] = DB_RANGED.get(item.get("rangedWeaponType"))
        if item.get("classAllowlist"):
            out["classes"] = {DB_CLASS[c] for c in item["classAllowlist"] if c in DB_CLASS}
        option = (item.get("scalingOptions") or {}).get("0") or {}
        stats = {int(k): v for k, v in (option.get("stats") or {}).items()}
        rpp = option.get("randPropPoints") or 0
        for bonus in bonus_ids or ():
            suffix = self.suffixes.get(bonus)
            if not suffix:
                continue
            out["suffix"] = suffix.get("name")
            for index, coeff in enumerate(suffix.get("stats") or []):
                if coeff:
                    stats[index] = stats.get(index, 0) + int(rpp * coeff / 10000)
        self._add_stats(out["stats"], stats)
        out["dps"] = float(option.get("unroundedDps") or 0)
        out["special"] = bool(item.get("itemEffects"))
        return out

    @staticmethod
    def _add_stats(into, stats):
        for index, value in stats.items():
            if index in DB_STAT:
                into[DB_STAT[index]] += value
            elif index in DB_RATING:
                keys, per = DB_RATING[index]
                for key in keys:
                    into[key] += value / per
        # Spell damage also heals; "heal" is only the healing on top of it.
        sd, heal = stats.get(5, 0), stats.get(4, 0)
        into["sp"] += sd
        if heal > sd:
            into["heal"] += heal - sd
        school = max([stats.get(i, 0) for i in range(6, 12)] or [0])
        if school:
            into["school"] += school
        # Each school on its own too: a mage's Fire or Frost damage is as
        # good as spell damage for nearly every spell that spec casts.
        for index, name in SCHOOL_STAT.items():
            if stats.get(index):
                into["sd_" + name] += stats[index]
        # Vanilla "+N Attack Power" gives melee and ranged alike; only the
        # ranged-only part counts as rap.
        if stats.get(15, 0) > stats.get(14, 0):
            into["rap"] += stats[15] - stats.get(14, 0)


# --------------------------------------------------------------------------
# Roles and weights - ASSUMPTIONS, vanilla-era rules of thumb for levelling
# --------------------------------------------------------------------------
# Per point of each stat; % stats per 1%. dps_* multiply the weapon's DPS in
# that slot. "school" is single-school spell damage, worth part of "sp".
_CASTER = {"sp": 1.0, "school": 0.4, "int": 0.6, "spi": 0.4, "sta": 0.6,
           "scrit": 10, "shit": 10, "mp5": 1.0, "armor": 0.005, "dps_ranged": 1.5}
_MAGE = {"sp": 1.0, "int": 0.5, "spi": 0.3, "mp5": 0.8, "sta": 0.25, "scrit": 6,
         "shit": 5, "armor": 0.002, "dps_ranged": 1.5}
_HEALER = {"sp": 0.8, "heal": 0.8, "int": 1.0, "spi": 0.5, "mp5": 1.8, "sta": 0.4,
           "scrit": 8, "armor": 0.005, "dps_ranged": 0.5}
ROLE_WEIGHTS = {
    "Warrior": {
        "Damage": {"str": 1.0, "agi": 0.7, "sta": 0.5, "ap": 0.5, "crit": 14, "hit": 12,
                   "armor": 0.01, "def": 0.1, "dps_main": 3.5, "dps_off": 1.5,
                   "dps_two": 3.5, "dps_ranged": 0.3},
        "Tank": {"sta": 1.0, "armor": 0.06, "def": 1.0, "agi": 0.6, "str": 0.5,
                 "dodge": 12, "parry": 10, "block": 6, "blockval": 0.4, "hit": 5,
                 "dps_main": 1.5, "dps_two": 1.0, "dps_ranged": 0.2},
    },
    "Paladin": {
        "Retribution": {"str": 1.0, "agi": 0.5, "sta": 0.5, "int": 0.3, "ap": 0.45,
                        "crit": 12, "hit": 10, "sp": 0.3, "armor": 0.01,
                        "dps_main": 3.0, "dps_two": 3.5},
        "Holy": dict(_HEALER, spi=0.3),
        "Protection": {"sta": 1.0, "def": 1.0, "armor": 0.05, "sp": 0.6, "str": 0.4,
                       "int": 0.3, "block": 6, "blockval": 0.4, "dps_main": 1.0},
    },
    "Shaman": {
        "Enhancement": {"str": 1.0, "agi": 0.7, "int": 0.35, "sta": 0.5, "ap": 0.45,
                        "crit": 12, "hit": 10, "sp": 0.2, "armor": 0.01,
                        "dps_main": 3.0, "dps_two": 3.5},
        "Elemental": dict(_CASTER, mp5=1.2, dps_ranged=0),
        "Restoration": dict(_HEALER, dps_ranged=0),
    },
    "Druid": {
        "Feral": {"agi": 1.0, "str": 1.0, "sta": 0.6, "ap": 0.5, "feral": 0.5,
                  "crit": 12, "hit": 10, "armor": 0.02},
        "Balance": dict(_CASTER, dps_ranged=0),
        "Restoration": dict(_HEALER, dps_ranged=0),
    },
    "Priest": {
        "Shadow": dict(_CASTER, spi=0.6),
        "Holy": dict(_HEALER, spi=0.8),
    },
    # Mage weights follow the WoW Forever guides (Icy Veins, Method,
    # ConquestCapped, Dec 2026): Fire or Frost damage counts like spell
    # damage for its own spec ("value these equally"), crit is worth roughly
    # 6-9 spell damage per 1% (less at levelling spell power), the 4% hit
    # cap for same-level mobs comes mostly from Elemental Precision, Mp5
    # beats Spirit, and Stamina adds no damage (a little kept for survival
    # while levelling).
    "Mage": {
        "Frost": dict(_MAGE, sd_frost=1.0, sd_fire=0.1, sd_arcane=0.1, scrit=6),
        "Fire": dict(_MAGE, sd_fire=0.95, sd_frost=0.1, sd_arcane=0.1, scrit=7),
        "Arcane": dict(_MAGE, sd_arcane=1.0, sd_fire=0.2, sd_frost=0.2, int=0.7),
    },
    "Warlock": {"Damage": dict(_CASTER, sta=0.9)},
    "Hunter": {"Damage": {"agi": 1.0, "rap": 0.45, "int": 0.35, "sta": 0.5, "str": 0.1,
                          "ap": 0.1, "crit": 12, "hit": 12, "armor": 0.01,
                          "dps_ranged": 3.0, "dps_two": 0.5, "dps_main": 0.3}},
    "Rogue": {"Damage": {"agi": 1.0, "str": 0.55, "ap": 0.5, "sta": 0.5, "crit": 14,
                         "hit": 14, "armor": 0.01, "dps_main": 3.0, "dps_off": 2.0,
                         "dps_ranged": 0.3}},
}
DEFAULT_ROLE = {"Warrior": "Damage", "Paladin": "Retribution", "Shaman": "Enhancement",
                "Druid": "Feral", "Priest": "Shadow", "Mage": "Frost",
                "Warlock": "Damage", "Hunter": "Damage", "Rogue": "Damage"}

# The weights as shipped; stat-weights.json beside the scripts holds only
# what you have changed (Equipment tab > Weights...), laid over these.
DEFAULT_WEIGHTS = {cls: {role: dict(w) for role, w in roles.items()}
                   for cls, roles in ROLE_WEIGHTS.items()}
WEIGHTS_FILE = "stat-weights.json"


def load_custom_weights(tools_dir):
    """Lay stat-weights.json over the defaults in ROLE_WEIGHTS.
    -> {class: {role: {stat: weight}}}, the changes as saved."""
    custom = safefile.load(os.path.join(tools_dir, WEIGHTS_FILE))
    apply_weights(custom)
    return custom


def apply_weights(custom):
    for cls, roles in DEFAULT_WEIGHTS.items():
        for role, weights in roles.items():
            merged = dict(weights)
            changes = (custom.get(cls) or {}).get(role) or {}
            if isinstance(changes, dict):
                merged.update({k: float(v) for k, v in changes.items()
                               if isinstance(v, (int, float))})
            ROLE_WEIGHTS[cls][role] = {k: v for k, v in merged.items() if v}


def save_custom_weights(tools_dir, custom):
    """Save just the changes from the defaults, then apply them."""
    tidy = {}
    for cls, roles in custom.items():
        for role, changes in (roles or {}).items():
            base = (DEFAULT_WEIGHTS.get(cls) or {}).get(role) or {}
            diff = {k: v for k, v in changes.items() if base.get(k, 0) != v}
            if diff:
                tidy.setdefault(cls, {})[role] = diff
    path = os.path.join(tools_dir, WEIGHTS_FILE)
    apply_weights(tidy)
    if tidy:
        if not safefile.write_json(path, tidy):
            return False
    else:
        # Explicit reset. A remaining backup would revive the old overrides.
        safefile.backup(path).unlink(missing_ok=True)
        if os.path.exists(path):
            os.remove(path)
    return tidy


# Vanilla proficiencies. (type, minimum level) - an ASSUMPTION about Forever,
# apart from Forever's own changes: rogues use one-handed axes and druids
# polearms (Warcraft Tavern's Forever weapon trainer guide).
USABLE = {
    "Warrior": {"Cloth": 1, "Leather": 1, "Mail": 1, "Plate": 40, "Shield": 1,
                "Sword": 1, "Axe": 1, "Mace": 1, "Dagger": 1, "Fist Weapon": 1,
                "Polearm": 1, "Staff": 1, "Bow": 1, "Gun": 1, "Crossbow": 1, "Thrown": 1},
    "Paladin": {"Cloth": 1, "Leather": 1, "Mail": 1, "Plate": 40, "Shield": 1,
                "Sword": 1, "Axe": 1, "Mace": 1, "Polearm": 1, "Libram": 1},
    "Hunter": {"Cloth": 1, "Leather": 1, "Mail": 40, "Sword": 1, "Axe": 1,
               "Dagger": 1, "Fist Weapon": 1, "Polearm": 1, "Staff": 1, "Bow": 1,
               "Gun": 1, "Crossbow": 1},
    "Rogue": {"Cloth": 1, "Leather": 1, "Sword": 1, "Mace": 1, "Dagger": 1,
              "Fist Weapon": 1, "Axe": 1, "Bow": 1, "Gun": 1, "Crossbow": 1, "Thrown": 1},
    "Priest": {"Cloth": 1, "Mace": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Shaman": {"Cloth": 1, "Leather": 1, "Mail": 40, "Shield": 1, "Axe": 1, "Mace": 1,
               "Dagger": 1, "Fist Weapon": 1, "Staff": 1, "Totem": 1},
    "Mage": {"Cloth": 1, "Sword": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Warlock": {"Cloth": 1, "Sword": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Druid": {"Cloth": 1, "Leather": 1, "Mace": 1, "Dagger": 1, "Fist Weapon": 1,
              "Staff": 1, "Polearm": 1, "Idol": 1},
}
DUAL_WIELD = {"Warrior": 20, "Rogue": 10, "Hunter": 20}   # vanilla trainer levels
CLASS_BIT = {"Warrior": 1, "Paladin": 2, "Hunter": 4, "Rogue": 8, "Priest": 16,
             "Shaman": 64, "Mage": 128, "Warlock": 256, "Druid": 1024}
# QuestieDB's race bits. Skyborne is Forever's own race; bit 32 is what
# QuestieDB puts in every Alliance-wide quest mask (77 + 2^32), so it is read
# as Alliance Skyborne; Horde Skyborne (race 96) have bit 33.
RACE_BIT = {"Human": 1, "Orc": 2, "Dwarf": 4, "Night Elf": 8, "Undead": 16,
            "Tauren": 32, "Gnome": 64, "Troll": 128, "Skyborne": 1 << 32,
            "Skyborne (Horde)": 1 << 33}


# QuestieDB item (class, subclass) -> the tooltip type name, so gear a class
# can never use is skipped before anything is fetched from Wowhead.
SUBCLASS_TYPE = {
    (4, 1): "Cloth", (4, 2): "Leather", (4, 3): "Mail", (4, 4): "Plate",
    (4, 6): "Shield", (4, 7): "Libram", (4, 8): "Idol", (4, 9): "Totem",
    (2, 0): "Axe", (2, 1): "Axe", (2, 2): "Bow", (2, 3): "Gun", (2, 4): "Mace",
    (2, 5): "Mace", (2, 6): "Polearm", (2, 7): "Sword", (2, 8): "Sword",
    (2, 10): "Staff", (2, 13): "Fist Weapon", (2, 15): "Dagger", (2, 16): "Thrown",
    (2, 18): "Crossbow", (2, 19): "Wand", (2, 20): "Fishing Pole",
}


def worth_fetching(cls, level, qinfo):
    """Could this class ever wear it? Judged from QuestieDB alone, before
    the tooltip is known. Unknown subclasses (cloaks, rings, trinkets,
    off-hand items are armour subclass 0) are kept."""
    kind = SUBCLASS_TYPE.get((qinfo.get("class"), qinfo.get("subclass")))
    if kind is None:
        return qinfo.get("class") == 4 or qinfo.get("class") == 2 and qinfo.get("subclass") not in (14, 17, 20)
    need = USABLE.get(cls, {}).get(kind)
    return need is not None and level + 4 >= need


HORDE_RACES = {"Orc", "Undead", "Tauren", "Troll", "Skyborne (Horde)"}
HORDE_ONLY = {"Ragefire"}                 # in Orgrimmar
ALLIANCE_ONLY = {"TheStockade"}           # in Stormwind


def roles_for(cls):
    return list(ROLE_WEIGHTS.get(cls, {"Damage": _CASTER}))


# Two-handed weapon types each class can train (vanilla). Rogues none, casters
# only staves, priests no two-handed maces.
TWO_HANDED = {
    "Warrior": {"Sword", "Axe", "Mace", "Polearm", "Staff"},
    "Paladin": {"Sword", "Axe", "Mace", "Polearm"},
    "Hunter": {"Sword", "Axe", "Polearm", "Staff"},
    "Shaman": {"Axe", "Mace", "Staff"},
    "Druid": {"Mace", "Staff", "Polearm"},
    "Priest": {"Staff"}, "Mage": {"Staff"}, "Warlock": {"Staff"},
    "Rogue": set(),
}


def can_use(cls, level, info):
    if info["classes"] and cls not in info["classes"]:
        return False
    if info["slot"] == "twohand" and info["type"] not in TWO_HANDED.get(cls, set()):
        return False
    if info["type"] == "Staff" and info["slot"] != "twohand":
        return False
    kind = info["type"]
    if kind is None or kind in ("Fishing Pole",):
        return kind is None and info["slot"] not in (None, "shirt", "tabard")
    need = USABLE.get(cls, {}).get(kind)
    if need is None:
        return False
    if kind in ("Totem", "Idol", "Libram") and info["slot"] != "ranged":
        return False
    return level >= need


# Rogue weapon speed. WoW Forever, per the wowsims/forever simulator (built
# from the game's spell data): Sinister Strike, Backstab and Ambush use
# NORMALISED weapon damage, so a slow main hand does not make them hit
# harder - only weapon DPS counts. Poisons proc at a flat chance per landed
# hit (Instant 20%, "measured in game"; Deadly 30%), so a faster weapon
# lands more poison per second. Levelling guides put Instant Poison on both
# hands, so both hands get a speed bonus from level 20 (when poisons train).
# ASSUMPTIONS: vanilla Instant Poison damage per rank (Forever also adds an
# Attack Power share, not counted), 80% of swings landing, and 4 points per
# point of poison DPS (roughly what the weights give white-hit DPS).
INSTANT_POISON = [(60, 130), (52, 105), (44, 76), (36, 50), (28, 34), (20, 22)]
POISON_CHANCE, POISON_LANDED, POISON_POINTS = 0.20, 0.80, 4.0


def poison_points(info, level):
    """Extra points a rogue's melee weapon earns from poison procs."""
    if not info or not info.get("speed") or info.get("slot") == "ranged" or \
            info.get("type") in (None, "Shield", "Staff", "Polearm"):
        return 0.0
    damage = next((d for lvl, d in INSTANT_POISON if level >= lvl), 0)
    return POISON_POINTS * POISON_CHANCE * POISON_LANDED * damage / info["speed"]


def fits_hand(info, sid):
    """Can this weapon go in that hand (16 main, 17 off)? Dual wielding
    is assumed; shields and held-in-off-hand items only go in the off hand."""
    if not info:
        return False
    slot = info.get("slot")
    if sid == 16:
        return slot in ("mainhand", "onehand")
    return slot in ("offhand", "holdable", "onehand")


def hand_scenarios(new, cur, current, sc):
    """Ways a new one-handed weapon could be worn by someone who dual wields,
    with both hands' points: [{key, text, main, off, total, gain}], best
    first. new/cur: item infos (cur = {slotID: info}); current = {slotID:
    points}; sc(info, "main"|"off") scores. Moving the worn weapon to the
    other hand is how a new weapon can replace the stronger one and still
    push out the weaker. None when only one way is possible."""
    if not new or new.get("slot") not in ("mainhand", "onehand", "offhand"):
        return None
    mh, oh = cur.get(16), cur.get(17)
    now = current.get(16, 0) + current.get(17, 0)
    out = []

    def add(key, text, main, off):
        out.append({"key": key, "text": text, "main": main, "off": off,
                    "total": main + off, "gain": main + off - now})

    if fits_hand(new, 16):
        add("main", "In the main hand, off hand kept", sc(new, "main"),
            current.get(17, 0))
        if mh and fits_hand(mh, 17):
            add("main+move", "In the main hand, worn main hand moved to the off hand",
                sc(new, "main"), sc(mh, "off"))
    if fits_hand(new, 17):
        add("off", "In the off hand, main hand kept", current.get(16, 0),
            sc(new, "off"))
        if oh and fits_hand(oh, 16):
            add("off+move", "In the off hand, worn off hand moved to the main hand",
                sc(oh, "main"), sc(new, "off"))
    if len(out) < 2:
        return None
    out.sort(key=lambda o: -o["total"])
    return out


def score(info, weights, slot_key, poison_level=0):
    """Points for one item in one equipment slot under these weights.
    poison_level: a rogue's level, to add the poison-per-hit bonus."""
    if info is None:
        return 0.0
    total = sum(weights.get(k, 0) * v for k, v in info["stats"].items())
    if poison_level and slot_key in ("main", "off") and info.get("dps"):
        total += poison_points(info, poison_level)
    if info["dps"]:
        if slot_key == "ranged":
            total += weights.get("dps_ranged", 0) * info["dps"]
        elif info["slot"] == "twohand":
            total += weights.get("dps_two", weights.get("dps_main", 0)) * info["dps"]
        elif slot_key == "off":
            total += weights.get("dps_off", 0) * info["dps"]
        else:
            total += weights.get("dps_main", 0) * info["dps"]
    return total


# Equipment slot IDs (DataStore) for each tooltip slot
SLOT_IDS = {"head": [1], "neck": [2], "shoulder": [3], "chest": [5], "waist": [6],
            "legs": [7], "feet": [8], "wrist": [9], "hands": [10], "finger": [11, 12],
            "trinket": [13, 14], "back": [15], "ranged": [18]}
SLOT_LABEL = {1: "Head", 2: "Neck", 3: "Shoulder", 5: "Chest", 6: "Waist", 7: "Legs",
              8: "Feet", 9: "Wrist", 10: "Hands", 11: "Finger", 12: "Finger",
              13: "Trinket", 14: "Trinket", 15: "Back", 16: "Main Hand",
              17: "Off Hand", 18: "Ranged"}


# --------------------------------------------------------------------------
# Candidates and upgrades
# --------------------------------------------------------------------------
def _place_key(name):
    """'The Shapers Terrace Forever', "Shaper's Terrace" -> 'shapersterrace'."""
    key = re.sub(r"[^a-z]", "", (name or "").lower().replace("forever", ""))
    return key[3:] if key.startswith("the") else key


# Questie names some instances once where AtlasLoot splits them into wings.
INSTANCE_ZONES = {"blackrockspire", "diremaul", "scarletmonastery", "ahnqiraj",
                  "sunkentemple"}


PREFERENCE_FACTOR = 0.6
ARMOUR_SLOTS = {1, 3, 5, 6, 7, 8, 9, 10}


def heaviest(cls, level):
    return next((kind for kind in ("Plate", "Mail", "Leather", "Cloth")
                 if USABLE.get(cls, {}).get(kind, 999) <= level), None)


def preference_factor(prefs, cls, level, sid, info):
    """Apply one policy to the actual destination, after class and level checks."""
    if not prefs:
        return 1
    group = {16: "main", 17: "off", 18: "ranged"}.get(sid)
    if sid in ARMOUR_SLOTS:
        group = "armour"
    pref = prefs.get(group)
    if not isinstance(pref, dict):
        return 1
    kind = info.get("type")
    choice = pref.get("hand")
    if group == "armour":
        match = choice != "heaviest" or kind == heaviest(cls, level)
    else:
        hand = ("two" if info["slot"] == "twohand" else "one") if sid == 16 else (
            "shield" if kind == "Shield" else "held" if info["slot"] == "holdable" else "weapon")
        match = (not choice or choice == hand) and (
            not pref.get("types") or kind in pref["types"])
    return 1 if match else 0 if pref.get("mode") == "strict" else PREFERENCE_FACTOR


def quest_rules(sv_dir, db):
    """Planner and ZoneXP share the same QuestieDB for one refresh."""
    import raidquests
    import voidquest
    if not isinstance(getattr(db, "_forever_rules", None), tuple):
        db._forever_rules = (voidquest.rules(addon_file(sv_dir, "VoidQuest", "ForeverRules.lua")),
                             raidquests.load(addon_file(sv_dir, "VoidQuest", "ForeverRaidQuests.lua")))
    return db._forever_rules


class Planner:
    """Loads the addon data once; then .candidates() and .upgrades() per character."""

    def __init__(self, sv_dir, completed=None, lockouts=None):
        self.lockouts = lockouts or {}
        self.sv_dir = sv_dir
        self.db = QuestieDB(sv_dir)
        self.raid_rules, self.raid_quests = quest_rules(sv_dir, self.db)
        self.zones = zone_names(sv_dir)
        # AtlasLoot only adds dungeon drops: without it, quests, zones and
        # quest rewards still work.
        self.missing = []
        try:
            self.dungeons = atlasloot_dungeons(sv_dir)
        except (OSError, ValueError):
            self.dungeons = []
            self.missing.append("AtlasLoot")
        # Quests Questie files under an instance are done inside it.
        self.instance_zones = INSTANCE_ZONES | {
            _place_key(d["name"]) for d in self.dungeons
            if d["name"] not in ("World Bosses",) and not d["name"].startswith("Quest Rewards")}
        self.completed = completed_quests(sv_dir) if completed is None else completed
        self._reward_ids = None

    def reward_needs(self, who, quest_id):
        if quest_id not in getattr(self, "raid_quests", {}):
            return ""
        import raidquests
        return raidquests.missing(self.raid_quests, quest_id,
                                  self.completed.get(who, set()), getattr(self, "lockouts", {}).get(who),
                                  getattr(self, "raid_rules", {}))

    def _gear(self, item_id):
        info = self.db.item(item_id)
        return info if info and info.get("class") in (2, 4) else None

    def candidates(self, who, cls, race, level, ahead=4, behind=6):
        """{itemID: [source, ...]} for gear this character could get soon.
        Sources are dicts: kind 'quest' or 'dungeon'."""
        found = defaultdict(list)
        lo, hi = level - behind, level + ahead
        # Dungeons whose recommended range touches [level-2, level+ahead]
        horde = race in HORDE_RACES
        for d in self.dungeons:
            if d["key"] in (ALLIANCE_ONLY if horde else HORDE_ONLY):
                continue                      # inside the other faction's city
            enter, rmin, rmax = d["levels"]
            if enter > level + ahead or rmin > level + ahead or rmax < level - 2:
                continue
            for boss in d["bosses"]:
                for item_id in boss["items"]:
                    info = self._gear(item_id)
                    if not info or not worth_fetching(cls, level, info):
                        continue
                    req = info.get("req_level") or 0
                    if req > hi or (req and req < lo):
                        continue
                    found[item_id].append({
                        "kind": "raid" if d["raid"] else "dungeon",
                        "name": d["name"], "boss": boss["name"],
                        "levels": d["levels"], "forever": d["forever"],
                        "chance": boss["rates"].get(item_id)})
        # Quest rewards
        if self._reward_ids is None:
            self._reward_ids = self.db.reward_items()
        done = self.completed.get(who, set())
        cbit, rbit = CLASS_BIT.get(cls, 0), RACE_BIT.get(race, 0)
        for item_id in self._reward_ids:
            info = self._gear(item_id)
            if not info or not worth_fetching(cls, level, info):
                continue
            req = info.get("req_level") or 0
            if req > hi or (req and req < lo):
                continue
            for quest_id in info["quest_rewards"]:
                q = self.db.quest(quest_id)
                if not q or quest_id in done or self.reward_needs(who, quest_id):
                    continue
                qlevel = q.get("level") or q.get("req_level") or 0
                if qlevel <= 0 or not (level - 3 <= qlevel <= level + ahead):
                    continue
                if (q.get("req_level") or 0) > level + ahead:
                    continue
                if q.get("races") and rbit and not (q["races"] & rbit):
                    continue
                if q.get("classes") and cbit and not (q["classes"] & cbit):
                    continue
                if self.db.other_faction(quest_id, horde):
                    continue
                zone = self.zones.get(q.get("zone") or 0, "")
                found[item_id].append({
                    "kind": "quest", "name": q.get("name") or "quest %d" % quest_id,
                    "id": quest_id, "level": qlevel, "zone": zone,
                    "dungeon": _place_key(zone) in self.instance_zones})
        return found

    def upgrades(self, cls, level, role, equipped, tooltips, found, min_gain=0.5,
                 per_slot=None, ahead=0, itemdb=None, links=None, prefs=None):
        """-> (rows, places, current). rows: one per upgrade, best first.
        equipped: {slotID: itemID}; tooltips: {itemID: [lines]};
        itemdb: an ItemDB or None; links: {slotID: worn item link}."""
        weights = ROLE_WEIGHTS.get(cls, {}).get(role) or _CASTER
        links = links or {}
        parsed = {}

        def info_for(item_id, link=None):
            key = (item_id, link)
            if key not in parsed:
                lines = tooltips.get(item_id)
                tip = parse_tooltip(lines) if lines else None
                info = itemdb.info(item_id, link_bonus_ids(link)) if itemdb else None
                if info is None:
                    info = tip
                elif tip:
                    info["req"] = tip["req"]
                    info["random"] = tip["random"] and not info["suffix"]
                else:
                    q = self.db.item(item_id) or {}
                    info["req"] = q.get("req_level") or 0
                parsed[key] = info
            return parsed[key]

        poison_level = level if cls == "Rogue" and level >= 20 else 0

        def sc(info, slot_key):
            return score(info, weights, slot_key, poison_level)

        cur = {sid: info_for(i, links.get(sid)) for sid, i in equipped.items()}
        # A slot with something in it whose stats we don't have can't be
        # compared: it is not an empty slot, so nothing is scored against it.
        unknown = {sid for sid, info in cur.items() if info is None}
        current = {sid: sc(cur[sid], "ranged" if sid == 18 else
                              "off" if sid == 17 else "main")
                   for sid in cur if sid not in unknown}
        two_hand_now = bool(cur.get(16) and cur[16]["slot"] == "twohand")
        dual = level >= DUAL_WIELD.get(cls, 99)

        # Each slot is judged on its own merits: a weapon worn in one hand is
        # also a candidate for the other, as a swap (the player can always
        # move it). It is only left out of the slot it already fills, and a
        # ring or trinket isn't "moved" to its twin slot.
        found = dict(found)
        for sid in (16, 17):
            worn_id = equipped.get(sid)
            if worn_id and worn_id not in found:
                found[worn_id] = []
        worn_in = defaultdict(set)
        for sid, worn_id in equipped.items():
            worn_in[worn_id].add(sid)

        rows = []
        for item_id, sources in found.items():
            here = worn_in.get(item_id, set())
            if here and not here & {16, 17}:
                continue                      # armour, rings, trinkets: already worn
            if here:
                # A worn weapon: its own slot's link carries its random suffix.
                sources = list(sources) + [{"kind": "worn", "name": "Worn now",
                                            "slot": SLOT_LABEL.get(min(here), "?")}]
            info = info_for(item_id, links.get(min(here)) if here else None)
            if not info or not info["slot"] or (info.get("req") or 0) > level + ahead or \
                    not can_use(cls, max(level, min(info["req"], level + ahead)), info):
                continue                      # not wearable within the look-ahead
            slot = info["slot"]
            options = []                      # (slotID, gain, replaces)
            if slot in SLOT_IDS:
                ids = SLOT_IDS[slot]
                known = [s for s in ids if s not in unknown]
                if not known:
                    continue
                worst = min(known, key=lambda s: current.get(s, 0))
                key = "ranged" if slot == "ranged" else "main"
                options.append((worst, sc(info, key) - current.get(worst, 0),
                                current.get(worst, 0)))
            elif slot == "twohand":
                # A two-hander replaces the main hand and the off hand together.
                now = current.get(16, 0) + (0 if two_hand_now else current.get(17, 0))
                unknown_pair = 17 in unknown and not two_hand_now
                options.append((16, None if unknown_pair else sc(info, "main") - now,
                                now))
            elif slot in ("mainhand", "onehand"):
                options.append((16, sc(info, "main") - current.get(16, 0),
                                current.get(16, 0)))
                if slot == "onehand" and dual and not two_hand_now:
                    options.append((17, sc(info, "off") - current.get(17, 0),
                                    current.get(17, 0)))
            elif slot in ("offhand", "holdable"):
                if info["type"] == "Shield" or slot == "holdable" or dual:
                    gain = sc(info, "off") - current.get(17, 0)
                    if two_hand_now:
                        gain = -1                 # would mean dropping the 2H
                    options.append((17, gain, current.get(17, 0)))
            if not options:
                continue
            # A one-hander that could go in either hand is listed for both, so
            # the Off Hand list shows it too; "best" marks the hand it suits most.
            # An unidentified main hand might be a two-hander, so nothing can
            # be said about the off hand either.
            options = [o for o in options if o[0] not in unknown and o[1] is not None
                       and not (o[0] == 17 and 16 in unknown)]
            if not options:
                continue
            hands = hand_scenarios(info, cur, current, sc) if dual and \
                not two_hand_now and not {16, 17} & unknown and not here else None
            factors = {sid: preference_factor(prefs, cls, level, sid, info)
                       for sid, _, _ in options}
            gains = {sid: delta * factors[sid] for sid, delta, _ in options if factors[sid]}
            if not gains:
                continue
            scenarios = []
            for scenario in hands or ():
                sid = 16 if scenario["key"].startswith("main") else 17
                factor = factors.get(sid, 0)
                if scenario["key"].endswith("+move"):
                    factor = min(factor, preference_factor(prefs, cls, level, 33 - sid, cur[sid]))
                if factor:
                    adjusted = scenario["gain"] * factor
                    scenarios.append(dict(scenario, raw_gain=scenario["gain"], gain=adjusted))
                    gains[sid] = max(gains[sid], adjusted)
            hands = sorted(scenarios, key=lambda s: -s["gain"]) or None
            best_slot = max(gains, key=gains.get)
            for slot_id, direct, base in options:
                if slot_id not in gains:
                    continue
                gain = gains[slot_id]
                if gain < min_gain or slot_id in here:
                    continue
                weighted = direct * factors[slot_id]
                mismatch = factors[slot_id] != 1 or any(
                    h["gain"] == gain and h["gain"] != h["raw_gain"] and
                    h["key"].startswith("main" if slot_id == 16 else "off")
                    for h in scenarios if gain > weighted)
                replaces = equipped.get(slot_id)
                rows.append({"item": item_id, "slot_id": slot_id,
                             "slot": SLOT_LABEL.get(slot_id, "?"), "gain": gain,
                             "direct_gain": weighted, "raw_gain": direct, "not_preferred": mismatch,
                             "pct": (gain / base * 100) if base >= 3 and gain == weighted else None,
                             "info": info, "replaces": replaces,
                             "base": base, "replaces_info": cur.get(slot_id),
                             "replaces_random": bool(cur.get(slot_id) and
                                                     cur[slot_id]["random"]),
                             "best": slot_id == best_slot,
                             "swap_from": SLOT_LABEL.get(min(here)) if here else None,
                             "hands": hands,
                             "sources": sources})
        rows.sort(key=lambda r: -r["gain"])

        # Where to go: per source, the best gain per slot (one item per slot).
        places = {}
        for r in rows:
            if not r["best"]:
                continue                  # one item can't fill both hands
            for s in r["sources"]:
                if s["kind"] == "worn":
                    continue              # nowhere to go: already owned
                key = (s["kind"], s["name"])
                p = places.setdefault(key, {"kind": s["kind"], "name": s["name"],
                                            "detail": s, "slots": {}})
                p["slots"][r["slot_id"]] = max(p["slots"].get(r["slot_id"], 0), r["gain"])
        for p in places.values():
            p["total"] = sum(p["slots"].values())
            p["count"] = len(p["slots"])
        ranked = sorted(places.values(), key=lambda p: -p["total"])
        # Keep the list readable: the best few per slot.
        kept, per = [], defaultdict(int)
        for r in rows:
            per[r["slot_id"]] += 1
            if per_slot is None or per[r["slot_id"]] <= per_slot:
                kept.append(r)
        self.unknown_slots = sorted(unknown)
        return kept, ranked, current


# Crafted gear and the skill each recipe needs, from the LibPeriodicTable
# copy inside Skillet ("Tradeskill.Crafted.Tailoring" = "itemID:skill,...").
# It covers the classic recipes; Forever's own new recipes are only known
# once one of your characters has learned them (AltsForever's list).
CRAFT_PROFESSIONS = {"Tailoring", "Leatherworking", "Blacksmithing", "Engineering",
                     "Enchanting", "Jewelcrafting"}


def crafted_catalog(sv_dir):
    """{itemID: [(profession, skill needed)]} - empty if Skillet isn't installed."""
    path = addon_file(sv_dir, "Skillet", "Libs", "LibPeriodicTable-3.1",
                      "LibPeriodicTable-3.1-Tradeskill",
                      "LibPeriodicTable-3.1-Tradeskill.lua")
    out = defaultdict(list)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return out
    for key, body in re.findall(r'\["Tradeskill\.Crafted\.([^"]+)"\]="([^"]*)"', text):
        prof = key.split(".")[0]
        if prof not in CRAFT_PROFESSIONS:
            continue
        for pair in body.split(","):
            item, _, skill = pair.partition(":")
            if item.isdigit() and skill.isdigit():
                out[int(item)].append((prof, int(skill)))
    return out


# --------------------------------------------------------------------------
# Best zones: quest XP left per zone, the way the Zone Finder addon counts it
# (same XP formula as Questie's QuestieXP.lua, Forever's 50% floor).
# --------------------------------------------------------------------------
XP_TO_LEVEL = [400, 900, 1400, 2100, 2800, 3600, 4500, 5400, 6500, 7600,
               8800, 10100, 11400, 12900, 14400, 16000, 17700, 19400, 21300, 23200,
               25200, 27300, 29400, 31700, 34000, 36400, 38900, 41400, 44300, 47400,
               50800, 54500, 58600, 62800, 67100, 71600, 76100, 80800, 85700, 90700,
               95800, 101000, 106300, 111800, 117500, 123200, 129100, 135100, 141200,
               147500, 153900, 160400, 167100, 173900, 180800, 187900, 195000, 202300,
               209800]
MAX_LEVEL = 60
QF_DAILY, QF_WEEKLY, QF_MONTHLY = 4096, 32768, 65536


def _server_round(xp):
    if xp <= 100:
        return 5 * int((xp + 2) // 5)
    if xp <= 500:
        return 10 * int((xp + 5) // 10)
    if xp <= 1000:
        return 25 * int((xp + 12) // 25)
    return 50 * int((xp + 25) // 50)


def quest_xp(base_xp, quest_level, char_level):
    """XP for one quest at char_level: 100% down to 50% for low quests."""
    if not base_xp or char_level >= MAX_LEVEL:
        return 0
    mult = max(5, min(10, 2 * (quest_level - char_level) + 20))
    return _server_round(base_xp * mult / 10)


def levels_worth(level, into, xp):
    """How many levels `xp` buys from `level` with `into` XP already earned."""
    levels = 0.0
    while xp > 0 and level < MAX_LEVEL:
        need = max(1, XP_TO_LEVEL[level - 1] - into)
        if xp >= need:
            xp -= need
            levels += 1
            level += 1
            into = 0
        else:
            levels += xp / need
            xp = 0
    return levels


def _has(mask, bit):
    return bool(mask) and (mask // bit) % 2 == 1


def _lua_pairs(path, pattern):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return re.findall(pattern, fh.read())
    except OSError:
        return []


class ZoneXP:
    """Quest XP still available per zone for one character."""

    def __init__(self, sv_dir, db=None, zones=None, notes=None):
        if notes is None:
            import questnotes
            notes = questnotes.Book()
        self.notes = notes
        self.db = db or QuestieDB(sv_dir)
        self.zones = zones if zones is not None else zone_names(sv_dir)
        support = addon_file(sv_dir, "QuestieDB", "support", "Forever")
        self.rules, self.raid_quests = quest_rules(sv_dir, self.db)
        self.base_xp = {}
        for name in ("xpDB-classic.lua", "xpDB-traces.lua"):     # traces win
            for qid, lvl, xp in _lua_pairs(os.path.join(support, "QuestXP", name),
                                           r"\[(\d+)\]\s*=\s*\{(\d+),\s*(\d+)\}"):
                self.base_xp[int(qid)] = (int(lvl), int(xp))
        self.parent = {int(a): int(b) for a, b in _lua_pairs(
            os.path.join(support, "Zones", "subZoneToParentZone.lua"),
            r"\[(\d+)\]\s*=\s*(\d+)")}
        self.instances = set()
        # dungeons.lua: [area] = {"Name", {alternative areas} or nil, parent,
        # {{zone, x, y}, ...} entrances}
        self.instance_names = {}          # areaID (and its alternatives) -> name
        self.entrances = {}               # dungeon name key -> [(zone, x, y)]
        for area, name, alts, doors in _lua_pairs(
                os.path.join(support, "Zones", "dungeons.lua"),
                r'\[(\d+)\]\s*=\s*\{"([^"]*)",(?:\{([\d,]*)\}|nil),\d+,\{(.*)\}\},'):
            ids = [int(area)] + [int(a) for a in (alts or "").split(",") if a]
            self.instances.update(ids)
            for i in ids:
                self.instance_names[i] = name
            self.entrances[_place_key(name)] = [
                (int(z), float(x), float(y)) for z, x, y in
                re.findall(r"\{(\d+),\s*([\d.]+),\s*([\d.]+)\}", doors or "")]
        self._quests = None
        self._all = {}
        self._followers = None

    def _field(self, qid, index):
        return self.db._decode("Quest-%d-%d" % (qid, index))

    def top_zone(self, zone):
        """A sub-zone's zone (the one with a map and a name)."""
        guard = 0
        while zone not in self.zones and zone in self.parent and guard < 5:
            zone = self.parent[zone]
            guard += 1
        return zone

    def instance_of(self, zone):
        """The instance a zone (or its parent zones) belongs to, or None."""
        guard = 0
        while zone and guard < 6:
            if zone in self.instances:
                return zone
            if zone not in self.parent:
                return None
            zone = self.parent[zone]
            guard += 1
        return None

    def quest_places(self, qid):
        """Where a quest happens, each None or (zoneID, x, y), with the NPC's
        or object's name added for "start" (who or what gives it) and "end"
        (who takes it back); "do" is the
        middle of the monsters, objects and drops it asks for, in the
        quest's own zone where it has some)."""
        notes = getattr(self, "notes", None)
        guesses = self._questie_places(qid)
        return notes.places(qid, guesses, self.zones) if notes else guesses

    def _questie_places(self, qid):
        cache = self.__dict__.setdefault("_place_cache", {})
        if qid in cache:
            return cache[qid]
        q = self._all.get(qid) or {}
        home = q.get("zone") or 0
        db = self.db

        def points(places):
            return [(self.top_zone(z), x, y) for z, x, y in places
                    if x is not None and y is not None]

        def first(npcs, objects):
            for n in npcs or []:
                p = points(db.npc_places(n, most=4)) if isinstance(n, int) else []
                if p:
                    t = next((t for t in p if t[0] == home), p[0])
                    return t + (db.npc(n).get(1) or "",)
            for o in objects or []:
                p = points(db.object_places(o, most=4)) if isinstance(o, int) else []
                if p:
                    t = next((t for t in p if t[0] == home), p[0])
                    return t + (db.object_name(o) or "",)
            return None

        def givers(data):
            if not isinstance(data, list):
                return None
            return first(data[0] if len(data) > 0 else None,
                         data[1] if len(data) > 1 else None)

        try:
            start = givers(db.starters(qid))
            end = givers(db._safe("Quest-%d-3" % qid))
            spots = []
            obj = db._safe("Quest-%d-10" % qid)
            if isinstance(obj, dict):
                obj = [obj.get(i) for i in range(1, 6)]
            for kind, part in zip(("kill", "object", "item", "rep", "credit"), obj or []):
                for entry in part or []:
                    x = entry[0] if isinstance(entry, list) and entry else None
                    if not isinstance(x, int):
                        continue
                    if kind in ("kill", "credit"):
                        spots += points(db.npc_places(x, most=4, middle=True))
                    elif kind == "object":
                        spots += points(db.object_places(x, most=4, middle=True))
                    elif kind == "item":
                        found = db.item_sources(x)
                        for n in found["drops"][:4]:
                            spots += points(db.npc_places(n, most=4, middle=True))
                        for o in found["objects"][:3]:
                            spots += points(db.object_places(o, most=4, middle=True))
            near = [p for p in spots if p[0] == home] or spots
            if near:
                zone = near[0][0]
                near = [p for p in near if p[0] == zone]
                do = (zone, sum(p[1] for p in near) / len(near),
                      sum(p[2] for p in near) / len(near))
            else:
                do = None
        except Exception:
            start = end = do = None
        cache[qid] = {"start": start, "end": end, "do": do}
        return cache[qid]

    def needed_by(self):
        """{questID: [quests that need it first]}."""
        if getattr(self, "_needed_by", None) is None:
            out = defaultdict(list)
            for qid, q in self._all.items():
                for pre in set(list(q["pre_all"] or []) + list(q["pre_any"] or [])
                               + [q["parent"], q["start_with"]]):
                    if pre:
                        out[pre].append(qid)
            self._needed_by = out
        return self._needed_by

    def plan_route(self, cls, race, level, done, in_log, pace=None, where=None,
                   rewards=None, above=3, stops=5, budget=240, finished=None,
                   journey=None, skills=None, reputations=None, spells=None, factions=None, first=None,
                   tasks=None, lockouts=None):
        """What to do next, as a route of stops: each stop is a cluster of
        quests close together in one zone, picked for the most XP per hour
        (your own quest times from `pace`, travel to it from where the last
        stop ended, a few minutes at each stop for hand-ins), with credit
        for quests that lead on to more and for rewards that beat your gear
        (rewards: {questID: best gain}). `where` is (zoneID, x, y) or None.

        -> {"stops": [stop], "others": [stop]} ("others" are the next-best
        first stops). stop = {"zone", "zone_id", "x", "y", "quests": [entry],
        "minutes", "travel", "xp", "rate", "unlocks": [(questID, name)]};
        entry = {"id", "name", "level", "xp", "minutes", "how", "status"
        ("log" or "take"), "upgrade", "hard", "where" (x, y) or None,
        "from" and "to" (who gives it and takes it back, or "")}.
        "dungeon" lists quests in the log whose own zone is an instance, as
        (questID, name, instance name): they are done inside it, so they stay
        out of the outdoor route. `finished` is the log quests whose objectives
        are done (companion addon): those go to their hand-in, dungeon or not,
        and their entries carry "ready": True. `journey(pos, hub)` may
        return a travel plan, legacy minutes or None. Only an actual plan
        is attached to the hub as "journey" for directions."""
        if tasks is not None:
            # A preparation trip must cover all open steps, including zero-XP
            # attunements at the level cap. Do not simulate completing pickups.
            pending = self._hubs(tasks)
            route = []
            while pending:
                for hub in pending:
                    hub["zone"] = self.zone_name(hub["zone_id"])
                    hub["travel"] = self._travel(where, hub, journey)
                best = min(pending, key=lambda h: (h["travel"], h["zone_id"], h["x"], h["y"]))
                pending.remove(best)
                best.update(xp=sum(e["xp"] for e in best["quests"]),
                            minutes=sum(e["minutes"] for e in best["quests"]), unlocks=[])
                route.append(best)
                if hasattr(journey, "accept"):
                    journey.accept(best)
                where = (best["zone_id"], best["x"], best["y"])
            return {"stops": route, "others": []}
        self.quests()
        import raidquests
        gates = getattr(self, "raid_quests", {})
        rewards = {i: gain for i, gain in (rewards or {}).items()
                   if not raidquests.missing(gates, i, done, lockouts, getattr(self, "rules", {}))}
        if getattr(self, "rules", None):
            self = self.route_view(in_log, skills, reputations, spells, factions)
        todo, counted = self._open_quests(cls, race, level, done, above)
        blocked = self.blocked(todo, level, done, in_log, rewards, where, cls, race)
        done = set(done)
        in_log = {q for q in in_log if q not in done and q in self._all}
        follow = self.needed_by()
        used = set()
        route, others, elapsed = [], [], 0.0
        chosen = False
        if isinstance(first, dict):
            first = first.get("key")
        pos = where
        # Quests done inside an instance (their own zone is one) aren't
        # outdoor stops, even where the giver or a drop sits outside.
        finished = set(finished or ()) & in_log
        inside = {qid for qid in in_log | counted
                  if qid not in finished and self.instance_of(self._all[qid]["zone"])}
        dungeon = sorted(
            ((qid, self._all[qid]["name"],
              self.instance_names.get(self.instance_of(self._all[qid]["zone"]), ""))
             for qid in inside & in_log), key=lambda t: (t[2], t[1]))
        used |= inside
        for turn in range(stops):
            entries = []
            for qid in sorted(in_log | counted):
                if qid in used:
                    continue
                q = self._all.get(qid)
                if qid in in_log:
                    status = "log"
                else:
                    if q["req"] > level or not self.ready(q, done):
                        continue
                    status = "take"
                places = self.quest_places(qid)
                if qid in finished:
                    spot = places["end"] or places["do"]
                elif status == "log":
                    spot = places["do"] or places["end"]
                else:
                    spot = places["start"] or places["do"]
                zone = spot[0] if spot else self.top_zone(q["zone"])
                if not zone or zone <= 0 or zone in self.instances:
                    continue
                xp = self.xp_at(qid, level)
                mins, how = quest_minutes(pace, qid, self.zone_name(zone))
                hard = q["level"] > level + 2 and qid not in finished
                if qid in finished:         # only the hand-in is left
                    mins, how = 1.0, "hand in"
                entries.append({
                    "id": qid, "name": q["name"], "level": q["level"], "xp": xp,
                    "minutes": (mins or 5.0) * (1.5 if hard else 1.0), "how": how,
                    "status": status, "ready": qid in finished,
                    "upgrade": rewards.get(qid) or 0, "hard": hard,
                    "zone_id": zone, "where": (spot[1], spot[2]) if spot else None,
                    "from": (places["start"] or (0, 0, 0, ""))[3],
                    "to": (places["end"] or (0, 0, 0, ""))[3]})
            hubs = self._hubs(entries)
            scored = []
            for hub in hubs:
                # A town that hands out a whole zone's quests is one stop of
                # an hour or so: the quests already in the log, then the
                # best XP for the time; the rest wait for a later stop.
                hub["quests"].sort(key=lambda e: (e["status"] != "log",
                                                  -e["xp"] / e["minutes"]))
                kept, total = [], 0.0
                for e in hub["quests"]:
                    if e["status"] != "log" and any(
                            self.conflict(e["id"], other["id"]) for other in kept):
                        continue
                    if e["status"] == "log" or total + e["minutes"] <= self.STOP_MINUTES:
                        kept.append(e)
                        total += e["minutes"]
                hub["quests"] = kept
                ids = {e["id"] for e in hub["quests"]}
                after = done | ids
                unlocks = sorted({f for i in ids for f in follow.get(i, ())
                                  if f in counted and f not in used and f not in ids
                                  and f not in done and self._all[f]["req"] <= level + 1
                                  and self.ready(self._all[f], after)})
                extra = sum(self.xp_at(f, level) for f in unlocks
                            if self.top_zone(self._all[f]["zone"]) == hub["zone_id"])
                travel = self._travel(pos, hub, journey)
                # Handing in only takes a moment: no stop overhead.
                hand_in_only = all(e.get("ready") for e in hub["quests"])
                minutes = sum(e["minutes"] for e in hub["quests"]) \
                    + (1 if hand_in_only else 5)
                xp = sum(e["xp"] for e in hub["quests"])
                if not xp:
                    continue
                ups = sum(1 for e in hub["quests"] if e["upgrade"])
                score = (xp + extra / 2.0) / ((minutes + travel) / 60.0) \
                    * min(1.45, 1 + 0.15 * ups)
                hub.update({"zone": self.zone_name(hub["zone_id"]), "minutes": minutes,
                            "travel": travel, "xp": xp, "score": score,
                            "rate": xp / ((minutes + travel) / 60.0),
                            "unlocks": [(f, self._all[f]["name"]) for f in unlocks]})
                scored.append(hub)
            if not scored:
                break
            # Finished quests whose giver is a few minutes away go first,
            # nearest first, whatever the XP rate of richer stops.
            scored.sort(key=lambda h: (
                (0, h["travel"]) if h["travel"] <= self.NEAR_HAND_IN
                and any(e.get("ready") for e in h["quests"]) else (1, -h["score"])))
            best = scored[0]
            if turn == 0:
                for hub in scored:
                    # Ranking and centroids can change after a refresh.
                    hub["key"] = (hub["zone_id"], tuple(sorted(q["id"] for q in hub["quests"])))
                selected = next((h for h in scored if h["key"] == first), None)
                if selected:
                    best, chosen = selected, True
                others = [h for h in scored if h is not best][:10]
            best["quests"].sort(key=lambda e: (e["status"] != "log", -e["xp"]))
            route.append(best)
            if hasattr(journey, "accept"):
                journey.accept(best)
            ids = {e["id"] for e in best["quests"]}
            used |= ids
            done |= ids
            in_log -= ids
            pos = (best["zone_id"], best["x"], best["y"])
            best["start"] = elapsed
            elapsed += best["minutes"] + best["travel"]
            if elapsed >= budget:
                break
        return {"stops": route, "others": others, "chosen": chosen,
                "dungeon": dungeon, "blocked": blocked}

    STOP_MINUTES = 45        # most quest time in one stop (besides the log)
    HUB_RADIUS = 15          # map percent: quests this close are one stop
    TRAVEL_PER_UNIT = 0.06   # minutes per map percent (about 6 across a zone)
    ZONE_CHANGE = 15         # minutes to get to another zone
    NEAR_HAND_IN = 5         # minutes: ready hand-ins this close go first

    def _hubs(self, entries):
        """Group quests into stops: per zone, each within HUB_RADIUS of the
        middle of its stop. Quests with no known place join their zone's
        biggest stop."""
        hubs, loose = [], []
        for e in sorted(entries, key=lambda e: -e["xp"]):
            if e["where"] is None:
                loose.append(e)
                continue
            x, y = e["where"]
            near = None
            for h in hubs:
                if h["zone_id"] == e["zone_id"] and \
                        math.hypot(h["x"] - x, h["y"] - y) <= self.HUB_RADIUS:
                    near = h
                    break
            if near is None:
                hubs.append({"zone_id": e["zone_id"], "x": x, "y": y, "quests": [e]})
            else:
                near["quests"].append(e)
                n = len(near["quests"])
                near["x"] += (x - near["x"]) / n
                near["y"] += (y - near["y"]) / n
        for e in loose:
            same = [h for h in hubs if h["zone_id"] == e["zone_id"]]
            if same:
                max(same, key=lambda h: len(h["quests"]))["quests"].append(e)
            else:
                hubs.append({"zone_id": e["zone_id"], "x": 50.0, "y": 50.0,
                             "quests": [e]})
        return hubs

    def _travel(self, pos, hub, journey=None):
        hub.pop("journey", None)
        if not pos:
            return self.ZONE_CHANGE / 2.0
        if None in pos[1:3]:
            return self.ZONE_CHANGE
        if pos[0] != hub["zone_id"]:
            # Do not retain a panel's cache on the long-lived ZoneXP reader.
            planner = journey or getattr(self, "_journey", None)
            if planner:
                try:
                    result = planner(pos, hub)
                    if isinstance(result, dict):
                        minutes = result["seconds"] / 60.0
                        if result.get("legs"):
                            hub["journey"] = result
                        return minutes
                    if result is not None:
                        return float(result)
                except Exception:
                    pass  # optional map data unavailable
            return self.ZONE_CHANGE
        return math.hypot(pos[1] - hub["x"], pos[2] - hub["y"]) * self.TRAVEL_PER_UNIT

    def quests(self):
        """Every quest with what eligibility needs, read once."""
        if self._quests is None:
            out = {}
            for key in self.db.meta:
                m = re.match(r"Quest-(\d+)-S$", key)
                if not m:
                    continue
                qid = int(m.group(1))
                row = self.db._decode(key)
                if not isinstance(row, dict):
                    continue
                present = row.get("p") or 0
                has = lambda i: _has(present, 2 ** (i - 1))      # noqa: E731
                zone = row.get(17) or 0
                # Categories, dungeons and raids are kept only in _all, for
                # quest chains; the zone tally leaves them out.
                in_zone = zone > 0 and zone not in self.instances
                guard = 0
                while in_zone and zone not in self.zones and zone in self.parent \
                        and guard < 5:
                    zone = self.parent[zone]
                    guard += 1
                if zone in self.instances:
                    in_zone = False
                flags, special = row.get(23) or 0, row.get(24) or 0
                starters = self._field(qid, 2) if has(2) else None
                entry = {
                    "name": row.get(1) or "quest %d" % qid,
                    "req": row.get(4) or 1,
                    "level": row.get(5) if (row.get(5) or 0) > 0 else (row.get(4) or 1),
                    "races": row.get(6) or 0, "classes": row.get(7) or 0,
                    "zone": zone,
                    "pre_all": self._field(qid, 12) if has(12) else None,
                    "pre_any": self._field(qid, 13) if has(13) else None,
                    "exclusive": self._field(qid, 16) if has(16) else None,
                    "next": row.get(22) or 0, "parent": row.get(25) or 0,
                    "breadcrumb_for": row.get(27) or 0, "max_level": row.get(32) or 0,
                    "until": row.get(33) or 0, "start_with": row.get(34) or 0,
                    "special": has(18) or has(19) or has(35) or bool(row.get(30))
                    or bool(row.get(31)),
                    "repeatable": _has(special, 1) or _has(flags, QF_DAILY)
                    or _has(flags, QF_WEEKLY) or _has(flags, QF_MONTHLY),
                    "starter": bool(starters and any(starters)),
                    "zone_ok": in_zone,
                }
                self._all[qid] = entry
                if in_zone:
                    out[qid] = entry
            self._quests = out
        return self._quests

    def chain(self, quest_id, cls=None, race=None, limit=30):
        """The quest chain `quest_id` belongs to, in order: [(questID, step)]
        (see chain_line, which also says which steps are a choice)."""
        return [(qid, step) for qid, step, _kind in
                self.chain_line(quest_id, cls, race, limit)]

    def _fits(self, cls, race):
        allq = self._all
        cbit, rbit = CLASS_BIT.get(cls, 0), RACE_BIT.get(race, 0)
        horde = race in HORDE_RACES if race else None

        def fits(qid):
            q = allq.get(qid)
            if not q:
                return False
            if q["races"] and rbit and not _has(q["races"], rbit):
                return False
            if q["classes"] and cbit and not _has(q["classes"], cbit):
                return False
            if horde is not None and self.db.other_faction(qid, horde):
                return False
            return True
        return fits

    def _follower_index(self):
        if self._followers is None:
            followers = defaultdict(set)
            for qid, q in self._all.items():
                for x in list(q["pre_all"] or []) + list(q["pre_any"] or []):
                    if x in self._all:
                        followers[x].add(qid)
                if q["next"] and q["next"] in self._all:
                    followers[qid].add(q["next"])
            self._followers = followers
        return self._followers

    def chain_line(self, quest_id, cls=None, race=None, limit=30):
        """The line of quests leading to `quest_id` and on from it:
        [(questID, step, kind)] in order. kind is "" for a step of the line,
        "any" for one of several quests that each open the next step (do one
        of them; Questie's "any one of" prerequisites, often the same start
        in different zones), "all" for one of several that are all needed,
        and "lead" for an optional quest that only sends you on to the step
        after it (a breadcrumb; it carries that step's number). Back from the quest it follows the prerequisites until
        they branch; on from it, "next in chain". Other lines that share a
        start are left out (see other_endings). Quests the character's race,
        class or faction can't take are left out."""
        self.quests()
        allq = self._all
        if quest_id not in allq:
            return []
        fits = self._fits(cls, race)
        followers = self._follower_index()
        line = [[quest_id]]                          # steps, first to last
        kinds = {quest_id: ""}
        cur, guard = quest_id, 0
        while guard < limit:                          # back to the start
            guard += 1
            q = allq[cur]
            need = [x for x in q["pre_all"] or [] if fits(x) and x not in kinds]
            either = [x for x in q["pre_any"] or [] if fits(x) and x not in kinds]
            group, kind = (need, "all") if need else (either, "any")
            if not group:
                break
            if len(group) > 1:
                line.insert(0, sorted(group, key=lambda x: (allq[x]["level"], x)))
                kinds.update((x, kind) for x in group)
                break
            line.insert(0, group)
            kinds[group[0]] = ""
            cur = group[0]
        cur, guard = quest_id, 0
        while guard < limit:                          # and on to the end
            guard += 1
            nxt = allq[cur]["next"]
            if not nxt or nxt not in allq:
                after = [x for x in followers.get(cur, ()) if fits(x) and x not in kinds]
                nxt = after[0] if len(after) == 1 else None
            if not nxt or nxt in kinds or not fits(nxt):
                break
            line.append([nxt])
            kinds[nxt] = ""
            cur = nxt
        # Optional quests that only send you on to a step (breadcrumbs):
        # Questie points them at the step with "next" or "breadcrumb for".
        leads = defaultdict(list)
        where = {qid: n for n, group in enumerate(line) for qid in group}
        for qid, q in allq.items():
            if qid in kinds or not fits(qid):
                continue
            target = q["breadcrumb_for"] if q["breadcrumb_for"] in where else \
                q["next"] if q["next"] in where else None
            if target is not None and len(leads[where[target]]) < 3:
                leads[where[target]].append(qid)
        if sum(len(group) for group in line) + sum(map(len, leads.values())) < 2:
            return []
        out = []
        for n, group in enumerate(line):
            out += [(qid, n + 1, "lead") for qid in
                    sorted(leads.get(n, ()), key=lambda x: (allq[x]["level"], x))]
            out += [(qid, n + 1, kinds[qid]) for qid in group]
        return out

    def other_endings(self, quest_id, cls=None, race=None):
        """The last quests of other lines that start from the same "one of"
        quests as `quest_id`'s line (the same chain in other zones):
        [questID]."""
        steps = self.chain_line(quest_id, cls, race)
        if not steps:
            return []
        mine = {qid for qid, _s, _k in steps}
        starts = [qid for qid, _s, kind in steps if kind in ("any", "all")]
        if not starts:
            return []
        fits = self._fits(cls, race)
        followers = self._follower_index()
        ends = []
        for start in starts:
            for after in sorted(followers.get(start, ())):
                if after in mine or not fits(after):
                    continue
                cur, guard = after, 0
                while self._all[cur]["next"] in self._all and guard < 30 \
                        and fits(self._all[cur]["next"]):
                    cur = self._all[cur]["next"]
                    guard += 1
                if cur not in mine and cur not in ends:
                    ends.append(cur)
        return ends

    def entrance(self, dungeon, also=None):
        """Where the dungeon called `dungeon` (or AtlasLoot key `also`) is
        entered: [(zone, x, y)]."""
        for here, doors in self.entrances.items():
            if same_dungeon(here, dungeon, also):
                return doors
        return []

    def dungeon_quests(self, dungeon, cls, race, level, done, also=None):
        """Quests Questie files under the dungeon called `dungeon` (an
        AtlasLoot name) that this character could do: [(questID, state)],
        state "ready" (can take it now), "level" (too low) or "earlier"
        (needs an earlier quest first). Done, repeatable and other-faction,
        -race or -class quests are left out."""
        self.quests()
        fits = self._fits(cls, race)
        out = []
        for qid, q in self._all.items():
            zone = q["zone"]
            if zone <= 0 or zone not in self.instances or qid in done:
                continue
            here = _place_key(self.instance_names.get(zone) or self.zones.get(zone, ""))
            if not same_dungeon(here, dungeon, also):
                continue
            if q["repeatable"] or not q["starter"] or not fits(qid):
                continue
            if q["max_level"] and level > q["max_level"]:
                continue
            if any(x in done for x in (q["exclusive"] or ())):
                continue
            state = "earlier" if not self.ready(q, done) else \
                "level" if q["req"] > level else "ready"
            out.append((qid, state))
        order = {"ready": 0, "level": 1, "earlier": 2}
        out.sort(key=lambda t: (order[t[1]], self._all[t[0]]["level"], t[0]))
        return out

    def info(self, quest_id):
        self.quests()
        return self._all.get(quest_id)

    def zone_name(self, zone):
        return self.zones.get(zone) or "Zone %d" % zone

    def pace(self, journeys):
        """quest_pace() with this quest data: zones by name, quest
        categories (zone 0 or below) left out."""
        def zone_of(qid):
            q = self.info(qid)
            return self.zone_name(q["zone"]) if q and q["zone"] and q["zone"] > 0 else None
        return quest_pace(journeys, zone_of)

    def for_character(self, cls, race, level, into, done, above=3):
        """-> list of zones, most XP first: {zone, xp, levels, quests: [
        (questID, name, level, xp)], lo, hi}. Quests up to level+above count,
        including ones whose prerequisites are themselves counted."""
        todo, counted = self._open_quests(cls, race, level, done, above)
        zones = {}
        for qid in counted:
            q = todo[qid]
            xp = self.xp_at(qid, level)
            z = zones.setdefault(q["zone"], {"zone": self.zone_name(q["zone"]),
                                             "xp": 0, "quests": []})
            z["xp"] += xp
            z["quests"].append((qid, q["name"], q["level"], xp))
        out = []
        for z in zones.values():
            if not z["xp"]:
                continue
            z["quests"].sort(key=lambda r: (r[2], r[1]))
            z["lo"] = min(r[2] for r in z["quests"])
            z["hi"] = max(r[2] for r in z["quests"])
            z["levels"] = levels_worth(level, into, z["xp"])
            out.append(z)
        out.sort(key=lambda z: (-z["xp"], z["zone"]))
        return out

    def xp_at(self, qid, level):
        """XP the quest gives a character of `level`."""
        q = self._all.get(qid) or self.quests().get(qid)
        if not q:
            return 0
        xp_level, base = self.base_xp.get(qid, (q["level"], 0))
        return quest_xp(base, xp_level or q["level"], max(level, q["req"]))

    def route_view(self, active, skills=None, reps=None, spells=None, names=None):
        """Keep the character's snapshot out of shared zone and dungeon caches."""
        from copy import copy
        import voidquest
        self.quests()
        view = copy(self)
        view._all = self._all.copy()
        view._needed_by = view._followers = None
        view._active = set(active)
        for qid, rule in self.rules.items():
            if qid in self._all:
                entry = voidquest.merge_rule(self._all[qid], rule)
                entry["gate"] = voidquest.requirements(
                    rule, skills or {}, reps or {}, spells or (), names or {})
                view._all[qid] = entry
        view._quests = {qid: view._all[qid] for qid in self._quests}
        return view

    def conflict(self, a, b):
        def excludes(i, j):
            q = self._all[i]
            return j in (q.get("exclusive") or ()) or j == q.get("breadcrumb_for")
        return excludes(a, b) or excludes(b, a)

    def blocked(self, todo, level, done, active, rewards, where, cls, race):
        """A few useful future stops. Each reason is (label, optional quest ID)."""
        if not todo:
            return []
        fits = self._fits(cls, race)
        rows = []
        for qid, q in todo.items():
            if qid in active or (q["req"] <= level and self.ready(q, done)):
                continue
            reasons = []
            if q["req"] > level:
                reasons.append((f"level {q['req']}", None))
            if q.get("gate"):
                reasons.append((q["gate"], None))
            required = [*(q["pre_all"] or ()), q["parent"], q["start_with"]]
            alternatives = q["pre_any"] or ()
            if alternatives and not any(i in done for i in alternatives):
                choices = [i for i in alternatives if i in active or fits(i) or i not in self._all]
                if not choices:
                    continue
                required.append(min(choices, key=lambda i: i not in active))
            for pre in dict.fromkeys(required):
                if pre and pre not in done:
                    reasons.append((self._all.get(pre, {}).get("name") or f"quest {pre}", pre))
            if not reasons:
                continue
            local = bool(where and self.top_zone(q["zone"]) == where[0])
            score = (not local, -rewards.get(qid, 0), abs(q["level"] - level), len(reasons), qid)
            rows.append((score, (qid, q["name"], reasons)))
        return [row for _, row in sorted(rows)[:3]]

    def ready(self, q, done):
        """True when a quest's prerequisites are all handed in."""
        if q.get("gate") or q.get("until") in done or q.get("breadcrumb_for") in done:
            return False
        if any(x in done for x in q.get("exclusive") or ()):
            return False
        if q["pre_all"] and not all(x in done for x in q["pre_all"]):
            return False
        if q["pre_any"] and not any(x in done for x in q["pre_any"]):
            return False
        if q["parent"] and q["parent"] not in done:
            return False
        if q["start_with"] and q["start_with"] not in done:
            return False
        return True

    def _open_quests(self, cls, race, level, done, above=3):
        """-> ({questID: quest} a character could ever take up to
        level+above, {questIDs} of those reachable: takeable now, or after
        quests that are themselves reachable)."""
        cbit, rbit = CLASS_BIT.get(cls, 0), RACE_BIT.get(race, 0)
        horde = race in HORDE_RACES
        cap = level + above
        todo = {}
        for qid, q in self.quests().items():
            if qid in done or q["repeatable"] or q["special"] or not q["starter"]:
                continue
            if q["level"] > cap or q["req"] > cap:
                continue
            if q["races"] and rbit and not _has(q["races"], rbit):
                continue
            if q["classes"] and cbit and not _has(q["classes"], cbit):
                continue
            if q["max_level"] and level > q["max_level"]:
                continue
            if self.db.other_faction(qid, horde):
                continue
            active = getattr(self, "_active", ())
            if q.get("gate") is False or q["breadcrumb_for"] in active:
                continue
            if any(x in done or x in active for x in (q["exclusive"] or ())):
                continue
            if any(x and x in done for x in (q["next"], q["until"], q["breadcrumb_for"])):
                continue
            todo[qid] = q
        counted = set()
        reach = set(done)
        changed = True
        while changed:                      # chains: count follow-ups too
            changed = False
            for qid, q in todo.items():
                if qid in counted:
                    continue
                if q.get("gate"):
                    continue
                if q["pre_all"] and not all(x in reach for x in q["pre_all"]):
                    continue
                if q["pre_any"] and not any(x in reach for x in q["pre_any"]):
                    continue
                if q["parent"] and q["parent"] not in reach:
                    continue
                if q["start_with"] and q["start_with"] not in reach:
                    continue
                counted.add(qid)
                reach.add(qid)
                changed = True
        return todo, counted


PACE_GAP = 20 * 60          # no quest event for this long = a break


def quest_pace(journeys, quest_zone, gap=PACE_GAP):
    """How long quests really took, from Questie's journeys.

    journeys: {character: [event]} (altdata.collect_journeys).
    quest_zone(questID) -> zone, or None to leave the quest out.

    Play time is the time between journey events, except gaps longer than
    `gap` (logged off, AFK, doing something else). Each stretch is shared
    between the quests in the log for the zone of the next quest event
    (or every quest in the log, or the quest about to be taken, travelling
    to it). A quest's time is its share from taking it to handing it in.

    -> {"zones": {zone: {"secs", "quests"}}, "quests": {questID: [secs]},
        "secs", "count"} (the last two over every zone)."""
    zones, quests = {}, {}
    for events in journeys.values():
        active = {}                      # questID -> zone, in the log
        share = {}                       # questID -> seconds so far
        prev = None
        for e in events:
            t = e.get("Timestamp") or 0
            qid = e.get("Quest") if e.get("Event") == "Quest" else None
            zone = quest_zone(qid) if qid else None
            if prev is not None and 0 < t - prev <= gap:
                pool = [q for q, z in active.items() if zone is not None and z == zone]
                pool = pool or list(active) or ([qid] if qid else [])
                for q in pool:
                    share[q] = share.get(q, 0.0) + (t - prev) / len(pool)
            prev = t
            if not qid:
                continue
            kind = e.get("SubType")
            if kind == "Accept":
                active[qid] = zone
                continue
            took = qid in active
            active.pop(qid, None)
            secs = share.pop(qid, 0.0)
            if zone is None or not took:
                continue                 # taken before the journey began
            z = zones.setdefault(zone, {"secs": 0.0, "quests": 0})
            z["secs"] += secs            # abandoned quests cost time too
            if kind == "Complete":
                z["quests"] += 1
                quests.setdefault(qid, []).append(secs)
    return {"zones": zones, "quests": quests,
            "secs": sum(z["secs"] for z in zones.values()),
            "count": sum(z["quests"] for z in zones.values())}


def quest_minutes(pace, qid, zone):
    """-> (minutes, how): how long a quest is likely to take. how is
    "timed" (median of your own times for it), "zone" (your average for
    quests in that zone) or "overall" (your average for any quest); None
    when nothing has been timed at all."""
    times = pace["quests"].get(qid) if pace else None
    if times:
        times = sorted(times)
        mid = len(times) // 2
        median = times[mid] if len(times) % 2 else (times[mid - 1] + times[mid]) / 2
        return max(0.5, median / 60.0), "timed"
    z = pace["zones"].get(zone) if pace else None
    if z and z["quests"] >= 5:
        return max(0.5, z["secs"] / z["quests"] / 60.0), "zone"
    if pace and pace["count"] >= 5:
        return max(0.5, pace["secs"] / pace["count"] / 60.0), "overall"
    return None, None


def completed_quests(sv_dir):
    """Standalone planners use the same history as the desktop snapshot."""
    import altstatus

    def saved(name):
        try:
            return altstatus._sv_table(sv_dir, name)
        except (OSError, ValueError):
            return {}

    companion = saved("ForeverAltStatus.lua").get("ForeverAltStatusDB")
    if not isinstance(companion, dict):
        companion = {}
    return altstatus.completion_history(saved("Questie.lua"), companion)[0]


# --------------------------------------------------------------------------
# Where to learn a profession's next rank: the nearest trainer, or for the
# secondary skills' Expert and Artisan ranks the book's vendors or the quest.
# Vanilla's rules, checked against Questie's WoW Forever data (Dec 2026).
# --------------------------------------------------------------------------
TRAINER_WORDS = {
    "Alchemy": ("Alchemist", "Alchemy"), "Blacksmithing": ("Blacksmith",),
    "Enchanting": ("Enchanter", "Enchanting"), "Engineering": ("Engineer",),
    "Herbalism": ("Herbalis",), "Leatherworking": ("Leatherworker", "Leatherworking"),
    "Mining": ("Miner", "Mining"), "Skinning": ("Skinner", "Skinning"),
    "Tailoring": ("Tailor",), "Cooking": ("Cook",),
    "First Aid": ("First Aid", "Physician", "Trauma"),
    "Fishing": ("Fisherman", "Fishing"),
}
# A trainer titled "Journeyman Tailor" teaches up to Journeyman, "Expert" up
# to Expert, and so on; plain titles ("Mining Trainer", "Cook") teach every
# rank. "Junior" trainers are the starting-zone ones that stop at Journeyman.
RANK_STEP = {"Apprentice": 0, "Journeyman": 1, "Expert": 2, "Artisan": 3}
TRAINER_CAP = {"Junior": 1, "Journeyman": 1, "Expert": 2, "Artisan": 3, "Master": 3}
RANK_BOOKS = {("Cooking", "Expert"): 16072, ("First Aid", "Expert"): 16084,
              ("Fishing", "Expert"): 16083}
RANK_QUESTS = {("Cooking", "Artisan"): {"A": 6612, "H": 6611},
               ("First Aid", "Artisan"): {"A": 6625, "H": 6623},
               ("Fishing", "Artisan"): {"A": 6607, "H": 6607}}
CAPITALS = {"A": (1519, 1537, 1657), "H": (1637, 1638, 1497)}
EASTERN_KINGDOMS = {1, 3, 4, 8, 10, 11, 12, 28, 33, 36, 38, 40, 41, 44, 45, 46, 47,
                    51, 85, 130, 139, 267, 1497, 1519, 1537}
KALIMDOR = {14, 15, 16, 17, 141, 148, 215, 331, 357, 361, 400, 405, 406, 440, 490,
            493, 618, 1377, 1637, 1638, 1657}


def continent(zone):
    if zone in EASTERN_KINGDOMS:
        return "EK"
    if zone in KALIMDOR:
        return "K"
    return None


def _skill_trainers(db):
    """[(npcID, row)] of every NPC that trains something, read once."""
    if getattr(db, "_trainer_rows", None) is None:
        rows = []
        for key in db.npc_meta:
            if key.startswith("Npc-") and key.endswith("-S"):
                row = db._small(key)
                flags = row.get(15)
                if isinstance(flags, int) and flags & 16 and isinstance(row.get(14), str):
                    rows.append((int(key[4:-2]), row))
        db._trainer_rows = rows
    return db._trainer_rows


def nearest_places(db, npc_ids, where, faction, most=2):
    """The NPCs among npc_ids that `faction` ("A" or "H") can deal with, as
    [{"id", "name", "title", "zone", "x", "y", "near"}], nearest first:
    in the same zone (by distance when `where` has a spot), then capital
    cities and other zones on the same continent, then the rest. `where` is
    (zoneID, x, y) with x and y possibly None, or None."""
    here = where[0] if where else None
    found = []
    for npc_id in npc_ids:
        row = db.npc(npc_id)
        friendly = row.get(13)
        if friendly and faction and faction not in friendly:
            continue
        for zone, x, y in db.npc_places(npc_id, most=3):
            if here and zone == here:
                if where[1] is not None and x is not None:
                    rank, near = (0, math.hypot(where[1] - x, where[2] - y)), "here"
                else:
                    rank, near = (0, 0), "here"
            elif here and continent(zone) and continent(zone) == continent(here):
                rank = (1 if zone in CAPITALS.get(faction, ()) else 2, 0)
                near = "same continent"
            else:
                rank = (3 if zone in CAPITALS.get(faction, ()) else 4, 0)
                near = "far"
            found.append((rank, {"id": npc_id, "name": row.get(1) or "NPC %d" % npc_id,
                                 "title": row.get(14) or "", "zone": zone, "x": x,
                                 "y": y, "near": near}))
    found.sort(key=lambda t: t[0])
    out, seen = [], set()
    for _rank, place in found:
        if place["id"] not in seen:
            seen.add(place["id"])
            out.append(place)
    return out[:most]


def rank_help(db, profession, rank_name, faction, where):
    """How to learn `rank_name` of `profession`: {"kind": "trainer" | "book"
    | "quest", "places": [...] (nearest_places), "item": itemID (book),
    "quest": questID (quest)} or None when nothing is known."""
    key = (profession, rank_name)
    if key in RANK_BOOKS:
        item = RANK_BOOKS[key]
        vendors = db.item_sources(item)["vendors"]
        return {"kind": "book", "item": item,
                "places": nearest_places(db, vendors, where, faction, most=3)}
    if key in RANK_QUESTS:
        quest = RANK_QUESTS[key].get(faction) or next(iter(RANK_QUESTS[key].values()))
        start = db.starters(quest)
        npcs = start[0] if isinstance(start, list) and start and start[0] else []
        return {"kind": "quest", "quest": quest,
                "places": nearest_places(db, npcs, where, faction, most=1)}
    words = TRAINER_WORDS.get(profession)
    if not words:
        return None
    need = RANK_STEP.get(rank_name, 1)
    ids = []
    for npc_id, row in _skill_trainers(db):
        title = row[14]
        if not any(w in title for w in words):
            continue
        cap = TRAINER_CAP.get(title.split(" ")[0], 3)
        if cap >= need:
            ids.append(npc_id)
    return {"kind": "trainer", "places": nearest_places(db, ids, where, faction)}


# Weapon masters and the weapon skills each teaches (skill line IDs, as in
# altdata.SKILL_NAMES). Questie knows who and where they are, not what they
# teach; this is from Warcraft Tavern's WoW Forever weapon trainer guide
# (warcrafttavern.com/forever/guides/weapon-trainers/), the same as Classic.
WEAPON_MASTERS = {
    11867: {43, 55, 229, 136, 226, 173},          # Woo Ping, Stormwind
    13084: {226, 173, 176},                       # Bixi Wobblebonk, Ironforge
    11865: {473, 46, 44, 172, 54, 160},           # Buliwyf Stonehand, Ironforge
    11866: {45, 173, 473, 136, 176},              # Ilyenia Moonfire, Darnassus
    11868: {45, 173, 473, 44, 136, 176, 172},     # Sayoc, Orgrimmar
    2704: {45, 44, 136, 176, 172},                # Hanashi, Orgrimmar
    11869: {46, 54, 136, 160},                    # Ansekhwa, Thunder Bluff
    11870: {226, 173, 43, 55, 229},               # Archibald, Undercity
}
WEAPON_SKILL_LEVEL = {229: 20}                    # Polearms from level 20
WEAPON_SKILL_COST = {229: 10000}                  # copper; the rest 10 silver
# gearplan weapon type -> (one-handed skill, two-handed skill)
WEAPON_TYPE_SKILLS = {"Sword": (43, 55), "Axe": (44, 172), "Mace": (54, 160),
                      "Dagger": (173, None), "Fist Weapon": (473, None),
                      "Staff": (None, 136), "Polearm": (None, 229), "Bow": (45, None),
                      "Gun": (46, None), "Crossbow": (226, None), "Thrown": (176, None),
                      "Wand": (228, None)}


def class_weapon_skills(cls):
    """The weapon skill lines a class can train (vanilla rules, as USABLE
    and TWO_HANDED); Wands come with the class, not from a trainer."""
    out = set()
    usable, two = USABLE.get(cls, {}), TWO_HANDED.get(cls, set())
    for kind, (one, both) in WEAPON_TYPE_SKILLS.items():
        if kind not in usable:
            continue
        if one and kind not in ("Staff", "Polearm"):
            out.add(one)
        if both and kind in two:
            out.add(both)
    return out


def weapon_trainers(db, skill, faction, where, most=2):
    """The nearest weapon masters `faction` can use who teach `skill`
    (nearest_places rows)."""
    ids = [npc for npc, taught in WEAPON_MASTERS.items() if skill in taught]
    return nearest_places(db, ids, where, faction, most) if ids else []


def dungeon_source(source, dungeon):
    """True when an upgrade source comes from the dungeon called `dungeon`:
    one of its bosses, or a quest Questie files under it."""
    if source.get("kind") in ("dungeon", "raid"):
        return source.get("name") == dungeon
    if source.get("kind") == "quest" and source.get("dungeon"):
        return same_dungeon(_place_key(source.get("zone")), dungeon)
    return False


def same_dungeon(here, dungeon, also=None):
    """True when Questie's place key `here` is the AtlasLoot dungeon called
    `dungeon` (or with AtlasLoot key `also`); Questie names some instances
    once where AtlasLoot splits them into wings."""
    if not here:
        return False
    for name in (dungeon, also):
        key = _place_key(name)
        if key and (here == key or here in INSTANCE_ZONES and here in key):
            return True
    return False


HEAL_ROLES = {"Holy", "Restoration"}
TANK_ROLES = {"Tank", "Protection", "Feral"}


def group_role(role):
    """A role as a dungeon group needs it: "Tank", "Healer" or "Damage"
    (Feral counts as a tank: druids tank in bear form)."""
    return "Healer" if role in HEAL_ROLES else "Tank" if role in TANK_ROLES else "Damage"


def in_range(levels, level):
    """Where a character stands for a dungeon's (enter, min, max) levels:
    "in range" (within the recommended levels), "can enter" (at or above the
    entry level but below the recommended ones), "above" or None (below the
    entry level)."""
    enter, low, high = levels
    if level > high:
        return "above"
    if level >= low:
        return "in range"
    if level >= min(enter, low):
        return "can enter"
    return None
