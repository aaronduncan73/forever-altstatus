"""What an item gives: read from a Wowhead tooltip or the foreverbuilds item database."""
from collections import defaultdict
from contextlib import contextmanager
import os
import re

from forever_app.program import errlog, safefile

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


def _equip_line(line, stats):
    """Add what an "Equip:" line gives. -> False when it isn't a plain stat."""
    for pattern, key in EQUIP:
        m = pattern.search(line)
        if m:
            if key == "school":           # and which school, for mages
                stats["school"] += int(m.group(2))
                stats["sd_" + m.group(1).lower()] += int(m.group(2))
            else:
                stats[key] += int(m.group(1))
            return True
    return False


def _numbers_line(line, out):
    """Armour, block, stats, speed, damage and level. -> False for any other line."""
    if re.match(r"^\d+ Armor$", line):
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
    elif line.startswith("Requires Level"):
        out["req"] = int(re.search(r"(\d+)", line).group(1))
    else:
        return False
    return True


def teaches(lines):
    """Whether this is a recipe or a book, whose tooltip goes on with the item that it teaches how to make."""
    return any(line.strip().startswith("Use: Teaches you") for line in lines)


def described(item, cache, itemdb=None):
    """What an item is, from its saved tooltip or else the item database. Empty when neither has it."""
    lines = ((cache or {}).get(str(item)) or {}).get("lines")
    return parse_tooltip(lines) if lines else (itemdb.info(item) if itemdb else None) or {}


def parse_tooltip(lines):
    """Wowhead tooltip lines -> {slot, type, stats{}, dps, classes, req, random, special}."""
    out = {"slot": None, "type": None, "stats": defaultdict(float), "dps": 0.0,
           "speed": 0.0, "classes": None, "req": 0, "random": False, "special": False}
    if teaches(lines):                      # the rest describes what the recipe makes
        return dict(out, special=True)
    for raw in lines[1:]:
        line = raw.strip()
        if line in SLOTS and out["slot"] is None:
            out["slot"] = SLOTS[line]
        elif line in ARMOR_TYPES | WEAPON_TYPES and out["type"] is None:
            out["type"] = line
        elif _numbers_line(line, out):
            continue
        elif line.startswith("Classes:"):
            out["classes"] = {c.strip() for c in line[8:].split(",")}
        elif line == "<Random enchantment>":
            out["random"] = True
        elif line.startswith("Equip:"):
            out["special"] |= not _equip_line(line, out["stats"])
        elif line.startswith(("Use:", "Chance on hit:")):
            out["special"] = True
    if out["slot"] == "ranged" and out["type"] is None and "Thrown" in lines:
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
ITEMDB_LEAST = 1000                          # items with stats, of some 11,000. With fewer, the site changed its layout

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
    """Download foreverbuilds' item database if ours is missing or old. `force`: even when it is new, as when it can't be read.
    -> 'fresh' / 'updated' / an error message (the old file is kept)."""
    from http.client import HTTPException
    from forever_app.program import network
    import time
    path = item_db_path(tools_dir)
    try:
        age = (time.time() - os.path.getmtime(path)) / 86400
    except OSError:
        age = None
    if not force and age is not None and age < ITEMDB_MAX_AGE_DAYS:
        return "fresh"
    headers = {"User-Agent": "Mozilla/5.0 (altstatus offline tool; personal use)"}

    def get(url):
        return network.read("items", url, headers)

    builds = []
    try:                     # the site names its current build in its worker
        page = get(ITEMDB_SITE + "/").decode("utf-8", "replace")
        worker = re.search(r'/simulation-worker\.js\?v=\w+', page)
        if worker:
            js = get(ITEMDB_SITE + worker.group(0)).decode("utf-8", "replace")
            builds += re.findall(r'/sim-engine/(\w+)/manifest\.json', js)
    except (OSError, HTTPException):
        errlog.note()                                  # the build known here still works
    builds.append(ITEMDB_KNOWN_BUILD)
    last = "no build found"
    for build in dict.fromkeys(builds):
        try:
            data = get("%s/sim-engine/%s/database.json.gz" % (ITEMDB_SITE, build))
            check_item_db(data)
        except (OSError, ValueError, HTTPException) as err:
            last = str(err)
            continue
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        safefile.put(tmp, path)
        return "updated"
    return "could not download the item database (%s)" % last


@contextmanager
def readable():
    """Whatever is wrong with the item database, cut short, damaged or laid out in another way: a ValueError."""
    import zlib
    try:
        yield
    except (OSError, EOFError, zlib.error, LookupError, TypeError, AttributeError, RecursionError) as err:
        raise ValueError("the item database can't be read: %r" % err) from err


def check_item_db(data):
    """Raise ValueError unless this download is whole and still laid out as below: it takes the place of one that works."""
    with readable():
        db = ItemDB.of(data)
        described = sum(1 for item in db.items if (db.info(item) or {}).get("stats"))
    if described < ITEMDB_LEAST:
        raise ValueError("only %d of its %d items have stats" % (described, len(db.items)))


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
    """foreverbuilds' database.json.gz, turned into parse_tooltip()-style info.
    OSError without the file, and ValueError for one that is damaged or laid out in another way."""

    def __init__(self, tools_dir):
        with open(item_db_path(tools_dir), "rb") as fh:
            raw = fh.read()
        with readable():
            self._take(raw)

    @classmethod
    def of(cls, raw):
        db = cls.__new__(cls)
        db._take(raw)
        return db

    def _take(self, raw):
        import gzip
        import json
        if raw[:2] == b"\x1f\x8b":                # it can be plain JSON as well
            raw = gzip.decompress(raw)
        data = json.loads(raw)
        self.items = {i["id"]: i for i in data["items"]}
        self.suffixes = {s["id"]: s for s in data["randomSuffixes"]}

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
