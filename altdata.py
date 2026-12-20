#!/usr/bin/env python3
"""The data side of the Forever Alt Status window: every collect_* reader.

Each one reads one addon's saved file (with luasv) and hands back plain
dicts and lists, with no tkinter anywhere, so they can be tested without a
display (see tests/) and reused from the console.

Sources:
    DataStore.lua              which array index belongs to which character
    DataStore_Characters.lua   levels, XP, rest, gold, played   (via altstatus)
    DataStore_Inventory.lua    equipped items, average item level
    DataStore_Quests.lua       quest logs (with Questie's journey)
    DataStore_Mails.lua        what's in each mailbox and when it runs out
    ForeverAltStatus.lua       weapon skills, professions, recipes with
                               reagents, vendor prices (the companion addon
                               in this repository's addon folder)
    AltsForever.lua            current professions, ranks, caps and recipes
    Skillet.lua                profession ranks, only for a character
                               AltsForever has never seen
    Syndicator.lua             bag/bank/mail contents and item names
    VendorPrices.lua           what vendors charge (the older addon that
                               ForeverAltStatus replaced; still read)
    Skillet's LibPeriodicTable which reagents vendors sell (read from the
                               addon folder, Interface/AddOns/Skillet)
    Auctionator.lua            prices                           (via ahprice)
"""
import os
import re
import time
from collections import Counter, defaultdict, deque

import altstatus
import errlog
import inventory                                # noqa: E402
import luasv
from forever_altstatus.saved.reader import FolderReader, revision
import theme

try:
    import wowhead                                      # icon + tooltip cache
except ImportError:
    wowhead = None

ITEM_LINK = re.compile(r"Hitem:(\d+)[^|]*\|h\[([^\]]+)\]")
ITEM_ID = re.compile(r"Hitem:(\d+)")
EQUIPPED = re.compile(r"\|cnIQ(\d)[^|]*\|Hitem:(\d+):(\d*):[^|]*\|h\[([^\]]+)\]")
BUCKETS = ("bags", "bank", "mail")
SECONDARY = ("Cooking", "First Aid", "Fishing", "Poisons")

# AltsForever's recipe colours: the game's Enum.TradeskillRelativeDifficulty.
DIFFICULTY = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}
DIFFICULTY_FG = theme.DIFFICULTY

# Colours all come from theme.py; these names are kept for the code below.
QUALITY = theme.QUALITY
DOLL_BG = theme.PANEL
DOLL_DIM = theme.DIM

# Inventory slot IDs, and the armory's arrangement of them.
SLOT_NAMES = {1: "Head", 2: "Neck", 3: "Shoulder", 4: "Shirt", 5: "Chest",
              6: "Waist", 7: "Legs", 8: "Feet", 9: "Wrist", 10: "Hands",
              11: "Finger 1", 12: "Finger 2", 13: "Trinket 1", 14: "Trinket 2",
              15: "Back", 16: "Main Hand", 17: "Off Hand", 18: "Ranged",
              19: "Tabard"}
LEFT_SLOTS = (1, 2, 3, 15, 5, 4, 19, 9)
RIGHT_SLOTS = (10, 6, 7, 8, 11, 12, 13, 14)
BOTTOM_SLOTS = (16, 17, 18)

# Enchant IDs are not names anywhere in the saved files, so anything missing
# here is shown as its number. Add a line whenever you identify one.
ENCHANTS = {
    66: "Stamina +3",
    783: "Armor +10",
    8481: "Stamina +2 and Armor +16",
}


# Vendor-bought reagents. Nobody has to carry one for it to appear in a
# recipe, so its name may be in none of the saved files. This is only the
# offline fallback: Skillet's vendor list, the Wowhead cache and Syndicator's
# links all win over it, and the window looks up anything still unnamed on
# Wowhead by itself. Add a line if an "item 1234" ever shows up offline.
VENDOR_REAGENTS = {
    # Tailoring: thread, dye, bleach
    2320: "Coarse Thread", 2321: "Fine Thread", 4291: "Silken Thread",
    8343: "Heavy Silken Thread", 14341: "Rune Thread",
    2324: "Bleach", 2325: "Black Dye", 2604: "Red Dye", 2605: "Green Dye",
    4340: "Gray Dye", 4341: "Yellow Dye", 4342: "Purple Dye",
    6260: "Blue Dye", 6261: "Orange Dye", 10290: "Pink Dye",
    # Cooking
    159: "Refreshing Spring Water", 1179: "Ice Cold Milk",
    2596: "Skin of Dwarven Stout", 2665: "Stormwind Seasoning Herbs",
    2678: "Mild Spices", 2692: "Hot Spices", 2894: "Rhapsody Malt",
    3713: "Soothing Spices", 30817: "Simple Flour",
    # Alchemy, Leatherworking, Blacksmithing, Engineering, Enchanting
    3371: "Empty Vial", 3372: "Leaded Vial", 8925: "Crystal Vial",
    18256: "Imbued Vial", 4289: "Salt", 2880: "Weak Flux", 3466: "Strong Flux",
    3857: "Coal", 4399: "Wooden Stock", 4400: "Heavy Stock",
    6217: "Copper Rod", 4470: "Simple Wood",
    # Poisons
    2928: "Dust of Decay", 2930: "Essence of Pain", 3777: "Lethargy Root",
    5173: "Deathweed", 8924: "Dust of Deterioration",
}


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def short(name):
    """'Name Surname-Realm' -> 'Name' (the full name when another character
    shares the first name: altstatus.label)."""
    return altstatus.label(name)


def _load(sv_dir, filename):
    """Collectors accept a shared folder reader or a one-off folder path."""
    reader = sv_dir if isinstance(sv_dir, FolderReader) else FolderReader(sv_dir, luasv.load)
    return reader.table(filename)


def collect_characters(sv_dir):
    """The altstatus table, already computed - reuse it rather than re-derive."""
    return altstatus.read(sv_dir, with_spells=True)


def collect_equipment(sv_dir, *, label=short):
    """-> {character: {"slots": {id: item}, "ail": float, "guild": str|None}}.

    DataStore stores one record per character in a plain array, so the index
    has to be mapped back through DataStore_CharacterIDs: the keys there look
    like "Default..Name Surname".
    """
    index = _load(sv_dir, "DataStore.lua")
    ids = (index.get("DataStore_CharacterIDs") or {}).get("Set") or {}
    names = {number: key.split("..", 1)[-1] for key, number in ids.items()}

    guild_list = (index.get("DataStore_GuildIDs") or {}).get("List") or []
    char_guild = index.get("DataStore_CharacterGuilds") or {}

    records = _load(sv_dir, "DataStore_Inventory.lua").get(
        "DataStore_Inventory_Characters") or {}

    out = {}
    for number, record in records.items():
        who = names.get(number)
        if not who or not isinstance(record, dict):
            continue
        slots = {}
        for slot_id, link in (record.get("Inventory") or {}).items():
            if not isinstance(link, str):
                continue
            match = EQUIPPED.search(link)
            if not match:
                continue
            enchant = int(match.group(3)) if match.group(3) else 0
            slots[slot_id] = {
                "quality": int(match.group(1)),
                "item_id": int(match.group(2)),
                "enchant": enchant,
                "enchant_name": ENCHANTS.get(enchant),
                "name": match.group(4),
                "link": link,
            }

        # luasv hands back Lua arrays as dicts keyed from 1, so index by the
        # guild number directly rather than subtracting one.
        guild_number = char_guild.get(number)
        raw_guild = None
        if guild_number:
            if isinstance(guild_list, dict):
                raw_guild = guild_list.get(guild_number)
            elif 0 < guild_number <= len(guild_list):
                raw_guild = guild_list[guild_number - 1]
        guild = raw_guild.split("..", 1)[-1] if isinstance(raw_guild, str) else None

        out[label(who)] = {
            "full": who,                  # "First Surname", for the armory
            "slots": slots,
            "ail": record.get("averageItemLvl") or 0,
            "overall_ail": record.get("overallAIL") or 0,
            "updated": record.get("lastUpdate") or 0,
            "guild": guild,
        }
    return out


def load_companion(sv_dir):
    """The Forever Alt Status addon's saved table, or {} without it."""
    data = _load(sv_dir, "ForeverAltStatus.lua").get("ForeverAltStatusDB")
    return data if isinstance(data, dict) else {}


def _companion_chars(fas, *, label=short):
    """{short name: record} from the companion addon."""
    return {label(k): c for k, c in (fas.get("chars") or {}).items() if isinstance(c, dict)}


def collect_quest_progress(fas, *, label=short):
    """-> {character: {questID: 1 objectives done, 0 not yet, -1 failed}}
    from the companion addon (1.4.0 on), read whenever the quest log changes."""
    out = {}
    for who, c in _companion_chars(fas, label=label).items():
        quests = c.get("quests")
        if isinstance(quests, list):
            quests = dict(enumerate(quests, 1))
        if not isinstance(quests, dict):
            continue
        out[who] = {int(k): v for k, v in quests.items()
                    if isinstance(v, int) and str(k).lstrip("-").isdigit()}
    return out


def collect_lockouts(fas, *, label=short):
    """Only recorded raid names and future reset timestamps. No raid IDs."""
    out = {}
    now = time.time()
    for who, c in _companion_chars(fas, label=label).items():
        rows = c.get("raidLockouts")
        if isinstance(rows, dict):
            current = {name: reset for name, reset in rows.items()
                       if isinstance(name, str) and type(reset) in (int, float)
                       and now < reset <= now + 31 * 86400}
            if current:
                out[who] = current
    return out


def partial_quest_logs(fas, *, label=short):
    """A clean scan clears the marker, including after same-second retries."""
    result = {}
    for who, record in _companion_chars(fas, label=label).items():
        stamp, clean = record.get("questsPartial"), record.get("questsAt")
        if type(stamp) is int and stamp > 0 and (type(clean) is not int or stamp >= clean):
            result[who] = stamp
    return result


def collect_quest_spots(fas):
    """Return bounded outdoor observations in percent, with no owner metadata."""
    out, count = {}, 0
    groups = fas.get("questSpots")
    if not isinstance(groups, dict):
        return out
    for qid, rows in groups.items():
        if type(qid) is not int or not 0 < qid <= 2147483647:
            continue
        if isinstance(rows, dict):
            rows = [rows.get(i) for i in range(1, 21)]
        if not isinstance(rows, list):
            continue
        for row in rows[:20]:
            if not isinstance(row, dict) or row.get("kind") not in ("start", "end", "object"):
                continue
            mid, stamp, item = row.get("map"), row.get("at"), row.get("item")
            if type(mid) is not int or mid <= 0 or type(stamp) is not int or not 0 < stamp < 10**11:
                continue
            if item is not None and (type(item) is not int or item <= 0 or row["kind"] != "object"):
                continue
            if not all(type(row.get(k)) in (int, float) and 0 <= row[k] <= 1 for k in ("x", "y")):
                continue
            if not (row["x"] or row["y"]):
                continue
            s = dict(kind=row["kind"], zone=mid, x=round(row["x"] * 100, 3), y=round(row["y"] * 100, 3))
            out.setdefault(qid, []).append((s, item))
            count += 1
            if count >= 2000:
                return out
    return out


def collect_levels(fas, *, label=short):
    """Keep partial level-ups, without inventing elapsed or total play time."""
    def seconds(v):
        if type(v) in (int, float) and 0 <= v < 10**10:
            return int(v)

    result = {}
    for who, c in _companion_chars(fas, label=label).items():
        levels = c.get("levels")
        if not isinstance(levels, dict):
            continue
        rows = {n: {key: seconds(row.get(key)) for key in ("at", "played", "took")}
                for n, row in levels.items() if type(n) is int and 1 <= n <= 60
                and isinstance(row, dict) and any(seconds(row.get(k)) is not None
                                                  for k in ("at", "played", "took"))}
        if rows:
            result[who] = dict(rows=rows, level=c.get("level"), elapsed=seconds(c.get("playedLevel")))
    return result


def collect_positions(fas, *, label=short):
    """Read independent inside/outside observations, keyed like the taxi reader."""
    import math

    def valid(pos):
        if not isinstance(pos, dict):
            return False
        stamp = pos.get("at")
        if type(stamp) not in (int, float) or not 0 < stamp < 10**11:
            return False
        if isinstance(pos.get("instance"), str) and pos["instance"].strip():
            return True
        return (not pos.get("instance") and type(pos.get("map")) is int and pos["map"] > 0
                and all(type(pos.get(k)) in (int, float) and 0 <= pos[k] <= 1
                        and math.isfinite(pos[k]) for k in ("x", "y"))
                and bool(pos["x"] or pos["y"]))

    out = {}
    for who, c in _companion_chars(fas, label=label).items():
        if valid(c.get("pos")):
            pos = dict(c["pos"])
            outside = c.get("posOutside")
            if pos.get("instance") and valid(outside) and not outside.get("instance"):
                pos["outside"] = outside
            out[who] = pos
    return out


def last_quest_time(events):
    # collect_journeys sorts observations oldest first.
    return next((e["Timestamp"] for e in reversed(events) if e.get("Event") == "Quest"), 0)


def estimated_origin(pos, events, zone, spot):
    """A newer known quest beats a stale logout zone. Keep pre-1.9 guesses otherwise."""
    if spot and (spot[0] == zone or (pos and last_quest_time(events) > pos["at"])):
        return spot[:3]
    if zone:
        return zone, None, None
    return spot[:3] if spot else None


def saved_origin(pos, events, zones, zx):
    """Return ((AreaTable ID, percent x, percent y), display name) or None."""
    if not pos:
        return None
    import outdoor
    last = last_quest_time(events)
    if pos["at"] <= last:
        return None

    def point(record):
        mid = record["map"]
        if mid not in outdoor.ZONES:
            return None
        label = outdoor.ZONES[mid][0]
        # Prefer the actual parent over a sub-zone sharing its map.
        zone = zones.get(label)
        if not zone:
            zone = next((z for name, z in zones.items() if outdoor.zone_id(name) == mid), None)
        if zone:
            return (zone, record["x"] * 100, record["y"] * 100), label
        return None

    if not pos.get("instance"):
        return point(pos)
    doors = zx.entrance(pos["instance"]) if zx else []
    outside = pos.get("outside")
    old = point(outside) if outside else None
    if doors:
        door = doors[0]
        if old:
            z, x, y = old[0]
            door = min(doors, key=lambda p: (p[0] != z, (p[1]-x)**2 + (p[2]-y)**2 if p[0] == z else 0))
        return door, pos["instance"] + " entrance"
    # An old outdoor fix isn't evidence of the current instance entrance.
    return None


def collect_taxi(fas, *, label=short):
    """-> {character: ({flight point name: node ID or True}, when read)} from
    the companion addon (1.5.0 on), read when a flight master's map opens."""
    out = {}
    for who, c in _companion_chars(fas, label=label).items():
        taxi = c.get("taxi")
        if isinstance(taxi, dict) and taxi:
            # "zz..." names are retired nodes the client still lists.
            out[who] = ({str(k): v for k, v in taxi.items() if isinstance(v, (int, bool))
                         and not str(k).startswith("zz")},
                        c.get("taxiAt"))
    return out


def load_altsforever(sv_dir):
    """AltsForever's whole saved table, or {} if the addon isn't installed."""
    return _load(sv_dir, "AltsForever.lua").get("AltsForeverDB") or {}


# The questing zones that feed each dungeon (where its quests are picked up
# and its prerequisite chains run) - classic geography, both factions.
DUNGEON_HUBS = {
    "The Deadmines": ["Westfall"],
    "Wailing Caverns": ["The Barrens"],
    "Shadowfang Keep": ["Silverpine Forest"],
    "Blackfathom Deeps": ["Ashenvale", "Darkshore"],
    "The Stockade": ["Stormwind City", "Elwynn Forest", "Redridge Mountains"],
    "Ragefire Chasm": ["Orgrimmar"],
    "Gnomeregan": ["Dun Morogh"],
    "Razorfen Kraul": ["The Barrens"],
    "Razorfen Downs": ["The Barrens", "Thousand Needles"],
    "Scarlet Monastery": ["Tirisfal Glades"],
    "Uldaman": ["Badlands", "Loch Modan"],
    "Zul'Farrak": ["Tanaris"],
    "Maraudon": ["Desolace"],
    "Sunken Temple": ["Swamp of Sorrows"],
}

# Reputation standings (classic): the lowest value of each, from Hated up.
STANDINGS = [(42000, "Exalted"), (21000, "Revered"), (9000, "Honored"),
             (3000, "Friendly"), (0, "Neutral"), (-3000, "Unfriendly"),
             (-6000, "Hostile"), (-42000, "Hated")]
# The game's reputation bar colours, drawn on the dark doll background.
STANDING_COLOUR = {"Hated": "#cc2222", "Hostile": "#ff3333", "Unfriendly": "#ee6622",
                   "Neutral": "#ffff00", "Friendly": "#00ff00", "Honored": "#00ff88",
                   "Revered": "#00ffcc", "Exalted": "#00ffff"}
STANDING_TOP = {"Exalted": 43000, "Revered": 42000, "Honored": 21000,
                "Friendly": 9000, "Neutral": 3000, "Unfriendly": 0,
                "Hostile": -3000, "Hated": -6000}

# Weapon and armour skill lines (C_SkillInfo IDs), as AltsForever records them.
SKILL_NAMES = {43: "Swords", 55: "2H Swords", 44: "Axes", 172: "2H Axes",
               54: "Maces", 160: "2H Maces", 173: "Daggers", 473: "Fist Weapons",
               136: "Staves", 229: "Polearms", 162: "Unarmed", 45: "Bows",
               46: "Guns", 226: "Crossbows", 176: "Thrown", 228: "Wands",
               95: "Defense"}
SKILL_ORDER = [43, 55, 44, 172, 54, 160, 173, 473, 136, 229, 162, 45, 46, 226, 176,
               228, 95]
# gearplan's weapon type (and whether two-handed) -> skill line
WEAPON_SKILL = {("Sword", False): 43, ("Sword", True): 55, ("Axe", False): 44,
                ("Axe", True): 172, ("Mace", False): 54, ("Mace", True): 160,
                ("Dagger", False): 173, ("Fist Weapon", False): 473,
                ("Staff", True): 136, ("Polearm", True): 229, ("Bow", False): 45,
                ("Gun", False): 46, ("Crossbow", False): 226, ("Thrown", False): 176,
                ("Wand", False): 228}


def standing(value):
    """Reputation value -> (standing name, into it, size of it)."""
    for low, name in STANDINGS:
        if value >= low:
            return name, value - low, STANDING_TOP[name] - low
    return "Hated", value + 42000, 36000


# Faction names and the heading each sits under, for when AltsForever (which
# saves them as it meets them) isn't installed: DataStore saves only the IDs.
# 0 = no heading ("Other"). AltsForever's own names win where it has them.
FACTIONS = {
    469: "Alliance", 67: "Horde", 169: "Steamwheedle Cartel", 0: "Other",
    72: "Stormwind", 47: "Ironforge", 54: "Gnomeregan Exiles", 69: "Darnassus",
    76: "Orgrimmar", 68: "Undercity", 81: "Thunder Bluff", 530: "Darkspear Trolls",
    21: "Booty Bay", 369: "Gadgetzan", 470: "Ratchet", 577: "Everlook",
    529: "Argent Dawn", 609: "Cenarion Circle", 59: "Thorium Brotherhood",
    576: "Timbermaw Hold", 909: "Darkmoon Faire", 270: "Zandalar Tribe",
    749: "Hydraxian Waterlords", 349: "Ravenholdt", 87: "Bloodsail Buccaneers",
    92: "Gelkis Clan Centaur", 93: "Magram Clan Centaur", 589: "Wintersaber Trainers",
    471: "Wildhammer Clan", 70: "Syndicate", 910: "Brood of Nozdormu",
    809: "Shen'dralar", 730: "Stormpike Guard", 729: "Frostwolf Clan",
    890: "Silverwing Sentinels", 889: "Warsong Outriders",
    509: "The League of Arathor", 510: "The Defilers",
    2586: "Azeroth Commerce Authority", 2740: "Kirin Tor", 2779: "High Order",
    2758: "Nightclaw Druids",
}
FACTION_GROUPS = {
    72: 469, 47: 469, 54: 469, 69: 469, 76: 67, 68: 67, 81: 67, 530: 67,
    21: 169, 369: 169, 470: 169, 577: 169,
}


def _datastore_names(sv_dir, label=short, suffix=""):
    """{DataStore character number: short name}."""
    ids = (_load(sv_dir, "DataStore.lua" + suffix).get("DataStore_CharacterIDs") or {}).get("Set") or {}
    return {number: label(key.split("..", 1)[-1]) for key, number in ids.items()}


def _datastore_records(sv_dir, filename, table, label=short, suffix=""):
    """[(short name, record)] from one of DataStore's per-character arrays."""
    names = _datastore_names(sv_dir, label, suffix)
    records = _load(sv_dir, filename + suffix).get(table) or {}
    if not isinstance(records, dict):
        records = dict(enumerate(_as_list(records), 1))
    return [(names[n], r) for n, r in records.items()
            if n in names and isinstance(r, dict)]


def collect_reputation(sv_dir, af=None, *, label=short):
    """-> (factions, reps, headings). factions: {id: name};
    reps: {short name: {factionID: value}}; headings: {factionID: heading name}.
    AltsForever keeps names and values; DataStore_Reputations (value * 256 +
    flags, read only for characters AltsForever has none for) is the fallback."""
    af = af if af is not None else load_altsforever(sv_dir)
    names = dict(FACTIONS)
    names.update(af.get("factions") or {})
    groups = dict(FACTION_GROUPS)
    groups.update(af.get("factionGroups") or {})
    reps = {}
    for key, c in (af.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("reps"), dict) and c["reps"]:
            reps[label(key)] = {int(f): int(v) for f, v in c["reps"].items()}
    index = _load(sv_dir, "DataStore.lua")
    ids = (index.get("DataStore_CharacterIDs") or {}).get("Set") or {}
    who_by_number = {n: label(k.split("..", 1)[-1]) for k, n in ids.items()}
    records = _load(sv_dir, "DataStore_Reputations.lua").get(
        "DataStore_Reputations_Characters") or {}
    if isinstance(records, list):
        records = dict(enumerate(records, 1))
    for number, record in records.items():
        who = who_by_number.get(number)
        if not who or who in reps or not isinstance(record, dict):
            continue
        factions = record.get("Factions") or {}
        reps[who] = {int(f): int(v) >> 8 for f, v in factions.items()
                     if int(f) not in groups.values() or int(f) in groups}
    headings = {}
    for faction, heading in groups.items():
        headings[int(faction)] = names.get(heading) or ""
    # Headings themselves (Alliance, Steamwheedle Cartel) are not factions to show.
    heading_ids = {h for h in groups.values() if h}
    for who in reps:
        for h in heading_ids:
            if h not in groups:
                reps[who].pop(h, None)
    return names, reps, headings


def collect_skills(af, fas=None, *, label=short):
    """{short name: {skillID: (rank, max)}}: the companion addon's
    {rank, max} records first, then AltsForever's (rank*1000 + max)."""
    out = {}
    for who, c in _companion_chars(fas or {}, label=label).items():
        skills = c.get("skills")
        if isinstance(skills, dict) and skills:
            out[who] = {int(k): (int(v.get("rank") or 0), int(v.get("max") or 0))
                        for k, v in skills.items() if isinstance(v, dict)}
    for key, c in (af.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("skills"), dict) and label(key) not in out:
            out[label(key)] = {int(k): (int(v) // 1000, int(v) % 1000)
                               for k, v in c["skills"].items()}
    return out


def _skillet_professions(sv_dir, suffix="", *, label=short):
    """{character: {profession: (rank, max)}} from Skillet. Skillet keeps the
    ranks of professions a character has since unlearned, so this is only a
    fallback for characters AltsForever has no record of."""
    data = _load(sv_dir, "Skillet.lua" + suffix)

    def find(node):
        if isinstance(node, dict):
            if "tradeSkills" in node:
                return node["tradeSkills"]
            for value in node.values():
                found = find(value)
                if found is not None:
                    return found
        return None

    by_char = {}
    for who, rows in (find(data) or {}).items():
        entry = {}
        for record in (rows or {}).values():
            if isinstance(record, dict) and record.get("name"):
                entry[record["name"]] = (record.get("rank") or 0, record.get("maxRank") or 0)
        by_char[label(who)] = entry
    return by_char


def _datastore_professions(sv_dir, suffix="", *, label=short):
    """{character: {profession: (rank, max)}} from Altoholic's DataStore_Crafts.
    Each profession's rank is packed as max * 65536 + rank."""
    out = {}
    for who, record in _datastore_records(sv_dir, "DataStore_Crafts.lua",
                                          "DataStore_Crafts_Characters", suffix=suffix, label=label):
        professions = record.get("Professions") or {}
        ranks = record.get("Ranks") or {}
        if not isinstance(professions, dict):
            professions = dict(enumerate(_as_list(professions), 1))
        if not isinstance(ranks, dict):
            ranks = dict(enumerate(_as_list(ranks), 1))
        entry = {}
        for i, prof in professions.items():
            packed = int(ranks.get(i) or 0)
            # 0 means DataStore never read the rank (often a secondary skill).
            if isinstance(prof, dict) and prof.get("Name") and packed:
                entry[prof["Name"]] = (packed & 0xFFFF, packed >> 16)
        if entry:
            out[who] = entry
    return out


def collect_professions(sv_dir, af=None, fas=None, *, label=short):
    """-> (ordered profession names, {character: {profession: (rank, max)}},
    names of characters that came from Skillet instead of AltsForever).

    AltsForever re-reads the professions at every login and whenever skills
    change, dropping any that were unlearned, so it is the source of truth.
    Altoholic (DataStore_Crafts) covers everyone else, then Skillet. The
    companion addon, which reads them the same way, comes before all; from
    addon 1.3.0 its empty list (with professionsAt) means none are left."""
    if af is None:
        af = load_altsforever(sv_dir)
    if fas is None:
        fas = load_companion(sv_dir)
    by_char = {}
    for who, c in _companion_chars(fas, label=label).items():
        profs = c.get("professions")
        if not profs and c.get("professionsAt"):
            # Addon 1.3.0 stamps a complete read, so an empty list means the
            # character really has no professions (all unlearned).
            by_char[who] = {}
            continue
        if isinstance(profs, dict) and profs:
            by_char[who] = {name: (int(p.get("rank") or 0), int(p.get("max") or 0))
                            for name, p in profs.items() if isinstance(p, dict)}
    for who, c in (af.get("chars") or {}).items():
        if not isinstance(c, dict) or label(who) in by_char:
            continue
        maxes = c.get("profMax") or {}
        by_char[label(who)] = {name: (rank or 0, maxes.get(name) or 0)
                               for name, rank in (c.get("profs") or {}).items()}

    # Altoholic next: everyone who has it, whether or not AltsForever is there.
    for who, entry in _datastore_professions(sv_dir, label=label).items():
        if who not in by_char:
            by_char[who] = entry

    from_skillet = []
    for who, entry in _skillet_professions(sv_dir, label=label).items():
        if who not in by_char:
            by_char[who] = entry
            from_skillet.append(who)

    names = {n for entry in by_char.values() for n in entry}
    ordered = sorted(n for n in names if n not in SECONDARY)
    ordered += [n for n in SECONDARY if n in names]
    return ordered, by_char, sorted(from_skillet)


def syndicator_names(sv_dir):
    """{itemID: name} from every item link Syndicator has saved."""
    path = os.path.join(sv_dir, "Syndicator.lua")
    names = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for match in ITEM_LINK.finditer(fh.read()):
                names.setdefault(int(match.group(1)), match.group(2))
    return names


def skillet_vendor_names(sv_dir):
    """{itemID: name} from Skillet's MissingVendorItems: vendor reagents Skillet
    has seen on a merchant, which nobody may ever have carried in their bags."""
    data = _load(sv_dir, "Skillet.lua")
    names = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "MissingVendorItems" and isinstance(value, dict):
                    for item_id, record in value.items():
                        name = record.get("name") if isinstance(record, dict) else record
                        if isinstance(name, str) and name:
                            try:
                                names.setdefault(int(item_id), name)
                            except (TypeError, ValueError):
                                pass
                else:
                    walk(value)
    walk(data)
    return names


def wowhead_names():
    """{itemID: name} from the Wowhead cache, or {} without wowhead.py."""
    names = {}
    if wowhead:
        try:
            for key, entry in wowhead.load_cache().items():
                if isinstance(entry, dict) and entry.get("name"):
                    names[int(key)] = entry["name"]
        except Exception:
            errlog.note()
            pass
    return names


SKILLET_VENDOR_LIST = os.path.join(
    "Interface", "AddOns", "Skillet", "Libs", "LibPeriodicTable-3.1",
    "LibPeriodicTable-3.1-Tradeskill", "LibPeriodicTable-3.1-Tradeskill.lua")
PT_VENDOR = re.compile(r'\["Tradeskill\.Mat\.BySource\.Vendor"\]\s*=\s*"([\d,]*)"')


def _game_dir(sv_dir):
    """_forever_ from ..._forever_/WTF/Account/<account>/SavedVariables."""
    return os.path.normpath(os.path.join(sv_dir, os.pardir, os.pardir, os.pardir, os.pardir))


def collect_vendor(sv_dir):
    """-> ({itemID} sold by vendors, {itemID: copper per item}).

    Which reagents vendors sell is Skillet's own rule: its LibPeriodicTable
    vendor list, plus what Skillet has seen on merchants (MissingVendorItems),
    minus its NotVendorItems. The VENDOR_REAGENTS table and anything the
    companion addon (or the older VendorPrices) has seen on a merchant count too.
    Prices come only from what a vendor actually charged in game: the
    companion addon and VendorPrices first, then the few Skillet records that
    carry one."""
    vendor = set(VENDOR_REAGENTS)
    prices = {}
    path = os.path.join(_game_dir(sv_dir), SKILLET_VENDOR_LIST)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            match = PT_VENDOR.search(fh.read())
        if match:
            vendor.update(int(i) for i in match.group(1).split(",") if i)
    except OSError:
        pass

    def find(node, key):
        if isinstance(node, dict):
            for k, value in node.items():
                if k == key and isinstance(value, dict):
                    return value
                found = find(value, key)
                if found is not None:
                    return found
        return None

    skillet = _load(sv_dir, "Skillet.lua")
    for item_id, record in (find(skillet, "MissingVendorItems") or {}).items():
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            continue
        vendor.add(item_id)
        if isinstance(record, dict) and record.get("price") and \
                not record.get("hasExtendedCost"):
            prices[item_id] = record["price"] / (record.get("stackCount") or 1)
    for item_id in (find(skillet, "NotVendorItems") or {}):
        try:
            vendor.discard(int(item_id))
        except (TypeError, ValueError):
            pass

    logged = dict((_load(sv_dir, "VendorPrices.lua").get("VendorPricesDB") or {}).get("items") or {})
    logged.update(load_companion(sv_dir).get("vendor") or {})
    for item_id, record in logged.items():
        if isinstance(record, dict) and record.get("price"):
            try:
                item_id = int(item_id)
            except (TypeError, ValueError):
                continue
            vendor.add(item_id)
            prices[item_id] = record["price"] / (record.get("stack") or 1)
    return vendor, prices


def _parse_info(value):
    """AltsForever's recipeInfo value, "grey;Name;,id:qty,...;recipeID;
    categoryID;icon;made" (the last four optional), as a dict."""
    if not isinstance(value, str):
        return {}
    parts = value.split(";")
    def num(i):
        try:
            return int(parts[i]) if len(parts) > i and parts[i] else None
        except ValueError:
            return None
    reagents = [(int(a), int(b)) for a, b in re.findall(r",(\d+):(\d+)",
                                                       parts[2] if len(parts) > 2 else "")]
    return {"grey": num(0), "name": parts[1] if len(parts) > 1 else None,
            "reagents": reagents, "recipe_id": num(3), "category": num(4),
            "made": num(6)}


def collect_recipes(sv_dir, af=None, fas=None, professions=None, *, label=short):
    """-> {character: {profession: {...}}} for each profession the character
    knows now and has opened at least once (AltsForever only learns recipes
    from the open profession window). Each profession:
        skill, max, read_at   current skill, cap, skill when last opened
        recipes               list of {name, category, category_order,
                              colour (0-3 or None), grey, item, made,
                              reagents [(itemID, qty, have)], can_make}
    and the second value is {itemID: name} for showing reagents."""
    if af is None:
        af = load_altsforever(sv_dir)
    if fas is None:
        fas = load_companion(sv_dir)
    info_all = af.get("recipeInfo") or {}
    categories = {}
    for cat_id, text in (af.get("recipeCategories") or {}).items():
        order, _, name = str(text).partition(";")
        try:
            categories[int(cat_id)] = (int(order), name)
        except ValueError:
            categories[int(cat_id)] = (0, name or str(text))

    # Item names, best last: the VENDOR_REAGENTS table, whatever a recipe that
    # makes the item calls it, Skillet's list of vendor reagents, the Wowhead
    # cache, Syndicator's links.
    # A reagent nobody has ever carried (a vendor spice, say) is in none of
    # the saved files; the window fetches those from Wowhead on its own.
    names = dict(VENDOR_REAGENTS)
    crafted = {}
    for c in (af.get("chars") or {}).values():
        for prof, made in ((c or {}).get("crafts") or {}).items():
            for item_id, lname in (made or {}).items():
                if isinstance(lname, str):
                    shown = _parse_info((info_all.get(prof) or {}).get(lname)).get("name")
                    if item_id not in crafted:
                        crafted[item_id] = names[item_id] = shown or lname.title()
    names.update(skillet_vendor_names(sv_dir))
    names.update(wowhead_names())
    names.update(syndicator_names(sv_dir))
    for item_id, record in (fas.get("vendor") or {}).items():
        if isinstance(record, dict) and record.get("name"):
            names.setdefault(int(item_id), record["name"])
    if professions is None:
        professions = collect_professions(sv_dir, af, fas, label=label)[1]

    out = _companion_recipes(sv_dir, af, fas, professions, names, label=label)
    for who, c in (af.get("chars") or {}).items():
        if not isinstance(c, dict):
            continue
        profs, maxes = c.get("profs") or {}, c.get("profMax") or {}
        if label(who) in professions:
            # The current professions (an empty set when the companion addon
            # saw them all unlearned) decide, not AltsForever's older list.
            current = professions[label(who)]
            profs = {p: current[p][0] for p in profs if p in current}
            maxes = {p: current[p][1] for p in profs}
        stock = defaultdict(int)
        for bucket in ("bags", "bank"):
            for item_id, count in (c.get(bucket) or {}).items():
                if isinstance(count, (int, float)):
                    stock[item_id] += int(count)
        entry = {}
        for prof, known in (c.get("recipes") or {}).items():
            if prof in out.get(label(who), {}) or prof not in profs or not isinstance(known, dict):
                continue                      # unlearned since: never show it
            info = info_all.get(prof) or {}
            makes = {lname: item_id for item_id, lname
                     in ((c.get("crafts") or {}).get(prof) or {}).items()
                     if isinstance(lname, str)}
            recipes = []
            for lname, value in known.items():
                facts = _parse_info(info.get(lname))
                grey = facts.get("grey")
                colour = value if isinstance(value, int) and 0 <= value <= 3 else None
                if grey and profs[prof] >= grey:
                    colour = 3                # same rule as AltsForever's window
                order, cat_name = categories.get(facts.get("category"), (9999, ""))
                reagents = [(item_id, qty, stock.get(item_id, 0))
                            for item_id, qty in facts.get("reagents") or []]
                can = min((have // qty for _, qty, have in reagents if qty),
                          default=None) if reagents else None
                recipes.append({
                    "spell": facts.get("recipe_id"), "partial": not reagents,
                    "name": facts.get("name") or lname.title(),
                    "category": cat_name, "category_order": order,
                    "colour": colour, "grey": grey,
                    "item": makes.get(lname), "made": facts.get("made") or 1,
                    "reagents": reagents, "can_make": can,
                })
            entry[prof] = {"skill": profs[prof], "max": maxes.get(prof) or 0,
                           "read_at": (c.get("recipesAt") or {}).get(prof),
                           "recipes": recipes}
        out.setdefault(label(who), {}).update(entry)
    # The source of a recipe list belongs to one profession, not its owner.
    extra = _datastore_recipes(sv_dir, professions, out, label=label)
    for who, entries in extra.items():
        out.setdefault(who, {}).update(entries)
    if extra:
        for info in _skillet_recipe_db(sv_dir).values():
            if info["item"] and info["name"] and info["item"] not in names:
                names[info["item"]] = info["name"]
    return out, names


def _companion_recipes(sv_dir, af, fas, professions, names, *, label=short):
    """collect_recipes' shape from the companion addon, which saves every
    learned recipe with its name, colour, category, item and reagents when a
    profession window is opened. Recipe items' names go into `names`."""
    categories = {}
    for cat_id, cat in (fas.get("categories") or {}).items():
        if isinstance(cat, dict):
            categories[int(cat_id)] = (int(cat.get("order") or 0), cat.get("name") or "")
    chars = _companion_chars(fas, label=label)
    stock = {}
    if any(c.get("recipes") for c in chars.values()):
        # What each character carries: AltsForever's counts, else Altoholic's.
        stock = _datastore_stock(sv_dir, label=label)
        for key, c in (af.get("chars") or {}).items():
            counts = defaultdict(int)
            for bucket in ("bags", "bank"):
                for item_id, count in ((c or {}).get(bucket) or {}).items():
                    if isinstance(count, (int, float)):
                        counts[int(item_id)] += int(count)
            if counts:
                stock[label(key)] = dict(counts)
    out = {}
    for who, c in chars.items():
        mine = stock.get(who, {})
        known = professions.get(who) or {}
        entry = {}
        for prof, record in (c.get("recipes") or {}).items():
            if prof not in known or not isinstance(record, dict):
                continue                      # unlearned since: never show it
            skill, cap = known[prof]
            recipes = []
            for spell, r in (record.get("list") or {}).items():
                if not isinstance(r, dict):
                    continue
                reagents = []
                for pair in _vals(r.get("reagents")):
                    pair = _as_list(pair)
                    if len(pair) == 2:
                        reagents.append((int(pair[0]), int(pair[1]), mine.get(int(pair[0]), 0)))
                can = min((have // qty for _, qty, have in reagents if qty),
                          default=None) if reagents else None
                colour = r.get("colour")
                if record.get("at") is not None and skill > record["at"] and colour is not None:
                    colour = None                 # read at a lower skill: may be out of date
                order, cat_name = categories.get(r.get("category"), (9999, ""))
                item = r.get("item")
                if item and r.get("name"):
                    names.setdefault(int(item), r["name"])
                recipes.append({
                    "spell": spell, "partial": bool(r.get("partial")),
                    "name": r.get("name") or "Recipe %s" % spell,
                    "category": cat_name, "category_order": order,
                    "colour": colour if colour in (0, 1, 2, 3) else None, "grey": None,
                    "item": item, "made": r.get("made") or 1,
                    "reagents": reagents, "can_make": can,
                })
            entry[prof] = {"skill": skill, "max": cap, "read_at": record.get("at"),
                           "recipes": recipes}
        if entry:
            out[who] = entry
    return out


def _skillet_recipe_db(sv_dir):
    """Skillet's shared recipe database: {spellID: {name, item, made,
    reagents [(itemID, qty)], levels (orange, yellow, green, grey) or None}}."""
    shared = ((_load(sv_dir, "Skillet.lua").get("SkilletDB") or {}).get("global")) or {}
    names = shared.get("recipeNameDB") or {}
    levels = shared.get("SkillLineAbility") or {}
    out = {}
    for spell, text in (shared.get("recipeDB") or {}).items():
        try:
            parts = str(text).split(" ")
            made_item, _, made = parts[1].partition(":")
            numbers = [int(x) for x in parts[2].split(":")] if len(parts) > 2 and \
                parts[2] not in ("", "nil") else []
            steps = [int(x) for x in str(levels.get(spell) or "").split("/") if x.isdigit()]
            out[int(spell)] = {
                "trade": int(parts[0]),
                "name": names.get(spell) or "Recipe %s" % spell,
                "item": int(made_item) or None, "made": int(made or 1),
                "reagents": list(zip(numbers[0::2], numbers[1::2])),
                "levels": steps if len(steps) == 4 else None}
        except (ValueError, IndexError):
            continue
    return out


# Each profession's own spell, as Skillet files its recipes under it.
TRADE_SPELLS = {"Alchemy": 2259, "Blacksmithing": 2018, "Cooking": 2550, "Enchanting": 7411,
                "Engineering": 4036, "First Aid": 3273, "Fishing": 7620, "Herbalism": 2366,
                "Leatherworking": 2108, "Mining": 2575, "Skinning": 8613, "Tailoring": 3908}


def _colour_at(levels, skill):
    """Recipe colour from its (orange, yellow, green, grey) levels: 0-3."""
    if not levels:
        return None
    _, yellow, green, grey = levels
    return 3 if skill >= grey else 2 if skill >= green else 1 if skill >= yellow else 0


def _datastore_recipes(sv_dir, professions, skip, *, label=short):
    """collect_recipes' shape for characters AltsForever doesn't cover, from
    Altoholic's DataStore_Crafts (which recipes are learned) and Skillet's
    recipe database (names, reagents, colour levels). Each saved recipe packs
    colour (bits 0-1), learned (bit 2) and the recipe's spell ID (bits 7+)."""
    crafts = _load(sv_dir, "DataStore_Crafts.lua")
    category_names = crafts.get("DataStore_Crafts_RecipeCategories") or {}
    db = _skillet_recipe_db(sv_dir)
    stock = _datastore_stock(sv_dir, label=label)
    out = {}
    for who, record in _datastore_records(sv_dir, "DataStore_Crafts.lua",
                                          "DataStore_Crafts_Characters", label=label):
        mine = stock.get(who, {})
        entry = {}
        for prof in (record.get("Professions") or {}).values():
            if not isinstance(prof, dict) or not prof.get("Crafts"):
                continue
            name = prof.get("Name")
            if name in skip.get(who, {}) or name not in (professions.get(who) or {}):
                continue
            skill, cap = professions[who][name]
            order = [c for group in _vals(prof.get("Categories")) for c in _vals(group)]
            recipes = []
            for cat, packed_list in prof["Crafts"].items():
                for packed in _vals(packed_list):
                    packed = int(packed)
                    if not (packed >> 2) & 1:
                        continue                  # listed, but not learned
                    spell = packed >> 7
                    info = db.get(spell) or {"name": "Recipe %d" % spell, "item": None,
                                             "made": 1, "reagents": [], "levels": None}
                    if info.get("trade") and TRADE_SPELLS.get(name, info["trade"]) != info["trade"]:
                        continue                  # left over from an unlearned profession
                    colour = _colour_at(info["levels"], skill)
                    reagents = [(i, q, mine.get(i, 0)) for i, q in info["reagents"]]
                    can = min((have // qty for _, qty, have in reagents if qty),
                              default=None) if reagents else None
                    recipes.append({
                        "spell": spell, "partial": not reagents,
                        "name": info["name"],
                        "category": category_names.get(cat) or "",
                        "category_order": order.index(cat) if cat in order else 9999,
                        "colour": packed & 3 if colour is None else colour,
                        "grey": info["levels"][3] if info["levels"] else None,
                        "item": info["item"], "made": info["made"],
                        "reagents": reagents, "can_make": can,
                    })
            if recipes:
                entry[name] = {"skill": skill, "max": cap, "read_at": None,
                               "recipes": recipes}
        if entry:
            out[who] = entry
    return out


def _datastore_containers(sv_dir, label=short):
    """{character: {bagID: bag record}} from Altoholic's DataStore_Containers."""
    return {who: record.get("Containers") or {} for who, record in _datastore_records(
        sv_dir, "DataStore_Containers.lua", "DataStore_Containers_Characters", label)}


def _ds_slot(bag, index):
    """One slot of a DataStore bag: None or {id, count, quality, name, bound}.
    Each slot packs count (bits 0-15) and item ID (bits 16+)."""
    packed = (bag.get("items") or {}).get(index)
    if not packed:
        return None
    packed = int(packed)
    link = (bag.get("links") or {}).get(index) or ""
    found = ITEM_LINK.search(link)
    quality = re.search(r"\|cnIQ(\d)", link)
    return {"id": packed >> 16, "count": packed & 0xFFFF or 1,
            "quality": int(quality.group(1)) if quality else 1,
            "name": found.group(2) if found else "item %d" % (packed >> 16),
            "bound": None}                   # Altoholic doesn't record it: unknown


def _ds_bag(bag, kind):
    """(bag summary, slots) for one DataStore bag. bag.info packs rarity
    (bits 0-2), size (bits 3-9) and free slots (bits 10-16)."""
    info = int(bag.get("info") or 0)
    occupied = (i for i in (bag.get("items") or {}) if type(i) is int and 1 <= i <= 127)
    size = max((info >> 3) & 127, max(occupied, default=0))
    slots = [_ds_slot(bag, i) for i in range(1, size + 1)]
    link = bag.get("link") if isinstance(bag.get("link"), str) else ""
    found = ITEM_LINK.search(link)
    summary = {"name": found.group(2) if found else None, "slots": size,
               "free": sum(1 for x in slots if x is None), "bound": None,
               "quality": info & 7 if found else None,
               "item_id": int(found.group(1)) if found else None,
               "kind": kind if found or kind in ("backpack", "bank") else "empty"}
    return summary, slots


# DataStore's bag numbers: 0 the backpack, 1-4 the bags, 6-11 Forever's bank
# tabs (6 being the bank itself).
DS_BAGS, DS_BANK = (0, 1, 2, 3, 4), (6, 7, 8, 9, 10, 11)


def _datastore_bags(sv_dir, label=short):
    """collect_bags' shape from DataStore_Containers."""
    out = {}
    for who, containers in _datastore_containers(sv_dir, label).items():
        bags, bag_slots = [], []
        for n in DS_BAGS:
            summary, slots = _ds_bag(containers.get(n) or {}, "backpack" if n == 0 else "bag")
            if n == 0:
                summary["name"] = "Backpack"
            bags.append(summary)
            bag_slots.append(slots)
        bank, bank_slots = [], []
        for tab_id, n in enumerate(DS_BANK, 1):
            summary, slots = _ds_bag(containers.get(n) or {}, "bank" if tab_id == 1 else "bag")
            if not slots:
                continue
            summary.update(tab_id=tab_id, source="Altoholic",
                           kind="bank" if tab_id == 1 else "bag")
            summary["name"] = summary["name"] or ("Bank" if tab_id == 1 else "Tab %d" % tab_id)
            bank.append(summary)
            bank_slots.append(slots)
        out[who] = {"bags": bags, "bank": bank or None, "bag_slots": bag_slots,
                    "bank_slots": bank_slots or None}
    return out


def _datastore_stock(sv_dir, *, label=short):
    """{character: {itemID: count in bags and bank}} from DataStore_Containers."""
    out = {}
    for who, containers in _datastore_containers(sv_dir, label=label).items():
        counts = defaultdict(int)
        for n in DS_BAGS + DS_BANK:
            for packed in ((containers.get(n) or {}).get("items") or {}).values():
                if packed:
                    counts[int(packed) >> 16] += int(packed) & 0xFFFF or 1
        out[who] = dict(counts)
    return out


_MARKET_CACHE = {}


def collect_market(sv_dir):
    """{itemID: {"m": lowest buyout at the last scan, "days": [(date, low,
    high, listed)] oldest first}} from Auctionator's price database (the realm
    with the most items). Each day's low and high are the lowest and highest
    "cheapest listing" Auctionator saw that day; listed is the most it saw on
    sale. Gear with random suffixes ("gr:" keys) is left out. Read once per
    change of Auctionator.lua."""
    path = os.path.join(sv_dir, "Auctionator.lua")
    stamp = (path, revision(path))
    if stamp[1] is None:
        return {}
    cached = _MARKET_CACHE.get("result")
    if cached and cached[0] == stamp:
        return cached[1]
    try:
        import ahprice
        realms = ahprice.load(sv_dir)
    except Exception:
        errlog.note()
        return {}
    market = {}
    if realms:
        best = max(realms, key=lambda r: len(realms[r]))
        for key, record in realms[best].items():
            try:
                item_id = int(key)
            except (TypeError, ValueError):
                continue
            if isinstance(record, dict) and record.get("m") is not None:
                market[item_id] = {"m": record["m"], "days": _market_days(record)}
        # Prices are judged against the newest scan of the whole auction
        # house, not the item's own last appearance: an item last seen weeks
        # ago has no usual price "now".
        newest = max((r["days"][-1][0] for r in market.values() if r["days"]), default=None)
        for r in market.values():
            r["today"] = newest
            r["realm"] = best
    if revision(path) == stamp:
        _MARKET_CACHE["result"] = (stamp, market)
    return market


def _market_days(record):
    """One Auctionator record's history as [(date, low, high, listed)]."""
    import ahprice

    def as_dict(node):
        return {int(k): v for k, v in node.items()} if isinstance(node, dict) else {}
    highs, lows, listed = as_dict(record.get("h")), as_dict(record.get("l")), \
        as_dict(record.get("a"))
    return [(ahprice.day_to_date(day), lows.get(day, high), high, listed.get(day))
            for day, high in sorted(highs.items())]


def price_basis(record, span=7):
    """How an item's usual price was worked out: {"price", "days" (scan days
    used), "first", "last" (their dates), "seen" (the item's last scan date),
    "ask" (Auctionator's last cheapest listing), "low" (the lowest seen that
    last day), "stale" (not seen in the last `span` days of the auction
    house's scans)}.

    The usual price is the median, over the scan days in the last `span`
    days, of the lowest "cheapest listing" Auctionator saw each day: what
    you'd have to undercut, or pay. One scan can catch an odd price (a single
    cheap or dear listing, or a partial scan), so it goes by this rather than
    the last scan alone. Not seen lately: its last day's cheapest listing."""
    days = record.get("days") or []
    if not days:
        return {"price": record.get("m"), "days": 0, "first": None, "last": None,
                "seen": None, "ask": record.get("m"), "stale": False}
    today = record.get("today") or days[-1][0]
    recent = [d for d in days if (today - d[0]).days < span]
    stale = not recent
    if stale:
        recent = days[-1:]
    lows = sorted(d[1] for d in recent)
    middle = len(lows) // 2
    price = lows[middle] if len(lows) % 2 else (lows[middle - 1] + lows[middle]) / 2
    return {"price": price, "days": len(recent), "first": recent[0][0],
            "last": recent[-1][0], "seen": days[-1][0],
            "ask": record["m"] if record.get("m") is not None else days[-1][1], "low": days[-1][1],
            "stale": stale}


def usual_price(record, span=7):
    """An item's usual price (see price_basis)."""
    return price_basis(record, span)["price"]


def turnover(days, span=7):
    """A rough guess at whether an item sells, from Auctionator's daily scans
    (it records listings, never sales): ("yes" | "slowly" | "no sign" |
    None, how many scans were compared).

    "no sign": the cheapest price is exactly the same in every scan, so the
    same listing is still sitting at the front (an overpriced listing nobody
    buys looks like this). "yes": the cheapest price changes in most scans
    and the count listed drops at least once, so listings come and go.
    "slowly": in between. None with fewer than three scans in the last
    `span` days. Counts also move when a scan is partial or someone reposts,
    so this is a hint, and better with more scans."""
    if not days:
        return None, 0
    newest = days[-1][0]
    recent = [d for d in days if (newest - d[0]).days < span]
    if len(recent) < 3:
        return None, len(recent)
    steps = list(zip(recent, recent[1:]))
    changed = sum(1 for a, b in steps if b[1] != a[1])
    drops = sum(1 for a, b in steps
                if a[3] is not None and b[3] is not None and b[3] < a[3])
    if changed == 0:
        return "no sign", len(recent)
    if changed * 2 > len(steps) and drops:
        return "yes", len(recent)
    return "slowly", len(recent)


def price_change(days, span=7):
    """How the price moved: the newest day's price against the median of the
    days before it within `span` days, as a fraction (0.1 = 10% dearer), or
    None without enough history."""
    if len(days) < 2:
        return None
    newest = days[-1]
    earlier = sorted(d[2] for d in days[:-1] if (newest[0] - d[0]).days <= span)
    if not earlier:
        return None
    middle = earlier[len(earlier) // 2]
    return (newest[2] - middle) / middle if middle else None


_SELL_PRICE = re.compile(r"Sell Price:\s*(\d+(?:\s+\d+)*)")


def vendor_sell_prices(cache):
    """{itemID: copper} a vendor pays for one, from the "Sell Price" line of
    the Wowhead tooltips in wowhead-cache.json (Forever's own prices; only
    items whose tooltip has been fetched). The line's numbers are gold,
    silver and copper with the coin pictures left out, so "1 64" is 1s 64c."""
    out = {}
    for key, entry in (cache or {}).items():
        if not isinstance(entry, dict):
            continue
        for line in entry.get("lines") or ():
            match = _SELL_PRICE.search(line) if isinstance(line, str) else None
            if match:
                coins = [int(x) for x in match.group(1).split()][-3:]
                copper = 0
                for value in coins:
                    copper = copper * 100 + value
                try:
                    out[int(key)] = copper
                except ValueError:
                    pass
                break
    return out


def below_vendor(market, sell_prices):
    """Items listed on the auction house for less than a vendor pays for them
    (buy them and sell them to any vendor): [{"item", "ah", "pays", "gain"}],
    biggest gain first. Goes by the last scan's lowest buyout, which may be a
    single listing. (Items cheaper than a vendor charges aren't listed: that
    only says the auction house is the cheaper place to buy.)"""
    out = []
    for item_id, record in market.items():
        ah, pays = record.get("m"), sell_prices.get(item_id)
        if ah is not None and pays and ah < pays:
            out.append({"item": item_id, "ah": ah, "pays": pays, "gain": pays - ah})
    out.sort(key=lambda r: -r["gain"])
    return out


def cheaper_than_vendor(market, vendor_prices):
    """Items a vendor sells that are listed on the auction house for less
    than the vendor charges (if you need one, buy it there): [{"item", "ah",
    "charges", "saving"}], biggest saving first, by the last scan's lowest
    buyout."""
    out = []
    for item_id, charges in vendor_prices.items():
        ah = (market.get(item_id) or {}).get("m")
        if ah is not None and charges and ah < charges:
            out.append({"item": item_id, "ah": ah, "charges": charges,
                        "saving": charges - ah})
    out.sort(key=lambda r: -r["saving"])
    return out


def above_vendor(market, vendor_prices, markup=1.0, min_profit=1000):
    """Items a vendor sells that usually sell on the auction house for well
    over the vendor's price (buy from the vendor, sell at the auction house):
    [{"item", "charges", "sells", "profit", "markup"}], biggest profit first.
    sells is the usual price (see usual_price); profit is what's left after
    the auction house's 5% cut (the deposit, returned on a sale, isn't
    counted). A row needs both: a markup of at least `markup` (1.0 = the
    auction price is double the vendor's) and a profit of at least
    `min_profit` copper each, so cheap items with a big ratio but a tiny gain
    (2c thread selling for 20c) stay out."""
    out = []
    for item_id, charges in vendor_prices.items():
        record = market.get(item_id)
        if not charges or not record:
            continue
        sells = usual_price(record)
        if not sells:
            continue
        profit = sells * (1 - AH_CUT) - charges
        ratio = sells / charges - 1
        if ratio >= markup and profit >= min_profit:
            out.append({"item": item_id, "charges": charges, "sells": sells,
                        "profit": profit, "markup": ratio})
    out.sort(key=lambda r: -r["profit"])
    return out


def vendor_places(sv_dir):
    """{itemID: (vendor name, zone)} for items the Forever Alt Status addon
    (or the older VendorPrices) saw on a vendor."""
    logged = dict((_load(sv_dir, "VendorPrices.lua").get("VendorPricesDB") or {}).get("items") or {})
    logged.update(load_companion(sv_dir).get("vendor") or {})
    out = {}
    for item_id, record in logged.items():
        if isinstance(record, dict) and record.get("vendor"):
            try:
                out[int(item_id)] = (record.get("vendor"), record.get("zone") or "")
            except (TypeError, ValueError):
                pass
    return out

AH_CUT = 0.05      # the auction house keeps 5% of every sale


def crafting_profit(recipes, market, vendor_ids, vendor_prices, catalog=None,
                    professions=None):
    """One row per distinct recipe definition with an auction price:
    {item, recipe, profession, makers [(who, colour)], made, sells (copper for
    one craft at the usual price, after the AH cut), cost (copper, None if a reagent has no
    price), reagents [(itemID, qty, each, "vendor"|"ah"|None)], profit}.
    A reagent a vendor sells costs the vendor price, anything else its usual
    auction price (usual_price), which is also what the item sells for.

    With a recipe_catalog and {character: {profession: (rank, max)}}, each
    row also has learners [(who, colour)]: characters whose skill is high
    enough to learn it but who haven't (only where their recipes for that
    profession have been read), with source and recipe_item saying how it's
    learned; a row only they could make has no makers."""

    def costing(made, reagent_list, price):
        reagents, cost = [], 0
        for reagent, qty in reagent_list:
            if reagent in vendor_ids and vendor_prices.get(reagent) is not None:
                each, source = vendor_prices[reagent], "vendor"
            elif reagent in market and usual_price(market[reagent]) is not None:
                each, source = usual_price(market[reagent]), "ah"
            else:
                each, source = None, None
            reagents.append((reagent, qty, each, source))
            cost = None if cost is None or each is None else cost + each * qty
        if not reagents:
            cost = None
        sells = price * made * (1 - AH_CUT)
        return {"made": made, "sells": sells, "cost": cost, "reagents": reagents,
                "profit": None if cost is None else sells - cost}

    def signature(item, prof, recipe):
        sums = defaultdict(int)
        for i, qty, *_ in recipe.get("reagents") or ():
            sums[i] += qty
        return item, prof, recipe.get("made") or 1, tuple(sorted(sums.items()))

    # Select definitions before assigning makers. An incomplete scan cannot
    # replace known costs or be arbitrarily assigned to a conflicting variant.
    definitions = defaultdict(set)
    spells = defaultdict(set)
    candidates = []
    for who, known_profs in sorted(recipes.items()):
        for prof, entry in sorted(known_profs.items()):
            for recipe in entry.get("recipes") or ():
                item = recipe.get("item")
                if item not in market or usual_price(market[item]) is None:
                    continue
                key = signature(item, prof, recipe)
                complete = bool(key[-1]) and not recipe.get("partial")
                if complete:
                    definitions[item, prof].add(key)
                    if recipe.get("spell"):
                        spells[item, prof, recipe["spell"]].add(key)
                candidates.append((who, recipe, key, complete))
    rows = {}
    for who, recipe, key, complete in candidates:
        item, prof, made, ingredients = key
        if not complete:
            choices = spells.get((item, prof, recipe.get("spell"))) or definitions[item, prof]
            if len(choices) == 1:
                key, = choices
            else:
                key = item, prof, made, ()
        if key not in rows:
            rows[key] = dict(costing(key[2], key[3], usual_price(market[item])),
                             item=item, recipe=recipe["name"], profession=prof,
                             makers=[], learners=[], source=None, recipe_item=None)
        row = rows[key]
        if complete:
            row["recipe"] = recipe["name"]
        if not any(name == who for name, _ in row["makers"]):
            row["makers"].append((who, recipe.get("colour")))
    # Recipes a character could learn now.
    read = {(who, prof) for who, profs in recipes.items() for prof in profs}
    for info in (catalog or {}).values():
        item, prof = info["item"], info["profession"]
        if item not in market:
            continue
        key = signature(item, prof, info)
        row = rows.get(key)
        knows = {who for who, _ in row["makers"]} if row else set()
        for who, profs in sorted((professions or {}).items()):
            rank = (profs.get(prof) or (0, 0))[0]
            if who in knows or (who, prof) not in read or rank < info["skill"]:
                continue
            if row is None:
                name = re.sub(r"^\w+:\s*", "", info["recipe_name"]) or None
                row = rows[key] = dict(
                    costing(info["made"], info["reagents"], usual_price(market[item])),
                    item=item, recipe=name, profession=prof, makers=[], learners=[],
                    source=None, recipe_item=None)
            if not any(w == who for w, _ in row["learners"]):
                row["learners"].append((who, _colour_at(info["levels"], rank)))
                row["source"], row["recipe_item"] = info["source"], info["recipe_item"]
                row["fee"] = info.get("fee")
    variants = defaultdict(list)
    for key in sorted(rows):
        variants[key[:2]].append(key)
    for keys in variants.values():
        if len(keys) > 1:
            for i, key in enumerate(keys, 1):
                rows[key]["variant"] = "Variant %d" % i if key[3] else "Definition unknown"
    return [rows[k] for k in sorted(rows, key=lambda k: (
        rows[k]["profit"] is None, -(rows[k]["profit"] or 0), k))]


# AtlasLoot's profession numbers.
ATLAS_PROFESSIONS = {1: "First Aid", 2: "Blacksmithing", 3: "Leatherworking", 4: "Alchemy",
                     6: "Cooking", 7: "Mining", 8: "Tailoring", 9: "Engineering",
                     10: "Enchanting"}
ATLAS_SPELL = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(nil|\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,"
                         r"\s*(\d+)\s*,\s*(\d+)\s*,\s*\{([\d,\s]*)\}\s*,\s*\{([\d,\s]*)\}"
                         r"\s*(?:,\s*(\d+))?", re.M)
ATLAS_RECIPE = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}"
                          r"\s*,?\s*(?:--\s*(.*))?$", re.M)
PT_RECIPE = re.compile(r'\["Tradeskill\.Recipe\.[^".]+\.(Vendor|Drop|Quest|Crafted|Other)"\]'
                       r'\s*=\s*"([\d:,]*)"')
RECIPE_SOURCE = {"Vendor": "sold by a vendor", "Drop": "drops", "Quest": "quest reward",
                 "Crafted": "crafted", "Other": "found in the world"}


def _classic_block(text, table):
    """The CLASSIC part of an AtlasLoot data table: up to the BCC one."""
    start = text.find(table + ".CLASSIC")
    if start < 0:
        return ""
    end = text.find(table + ".BCC", start)
    return text[start:end if end > 0 else len(text)]


# SkillUp Forever's professions (skill line IDs) by the names used here.
SKILLUP_PROFESSIONS = {129: "First Aid", 164: "Blacksmithing", 165: "Leatherworking",
                       171: "Alchemy", 185: "Cooking", 186: "Mining", 197: "Tailoring",
                       202: "Engineering", 333: "Enchanting"}
SKILLUP_RECIPE = re.compile(r"^\t\[(\d+)\] = \{ skillLine = (\d+), (.*)$", re.M)
SKILLUP_PART = re.compile(r"itemID = (\d+), quantity = ([\d.]+)")
SKILLUP_PAIR = re.compile(r"^\t\[(\d+)\] = \{ (\d+), (\d+) \}", re.M)
SKILLUP_LEVELS = re.compile(r"^\t\[(\d+)\] = \{ (\d+), (\d+), (\d+), (\d+) \}", re.M)


def _lua_table(text, name):
    """The body of `ns.<name> = { ... }` in a SkillUp Forever data file."""
    start = text.find("ns.%s = {" % name)
    if start < 0:
        return ""
    end = text.find("\n}", start)
    return text[start:end if end > 0 else len(text)]


def skillup_data(sv_dir):
    """What SkillUp Forever (GPL-3, read from the user's own copy) knows about
    Forever's recipes, from this Forever build's game data:
    {"recipes": {spell: (profession, made item or None, made, [(id, qty)])},
     "trainer": {spell: (fee in copper, skill to learn)},
     "scrolls": {spell: (recipe item, skill to use it)},
     "levels": {spell: (orange, yellow, green, grey)}}, or {} without it.
    Orange is 1 where the game data has no real value."""
    data = os.path.join(_game_dir(sv_dir), "Interface", "AddOns", "SkillUpForever", "Data")

    def read(name):
        try:
            with open(os.path.join(data, name), encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    recipes_text = read("Recipes.lua")
    if not recipes_text:
        return {}
    recipes = {}
    for spell, line, rest in SKILLUP_RECIPE.findall(_lua_table(recipes_text, "RecipeData")):
        prof = SKILLUP_PROFESSIONS.get(int(line))
        if not prof:
            continue
        reagents_part, _, output = rest.partition("output =")
        made_item, made = None, 1
        out = SKILLUP_PART.search(output)
        if out:
            made_item, made = int(out.group(1)), float(out.group(2))
            made = int(made) if made.is_integer() else made
        recipes[int(spell)] = (prof, made_item, made,
                               [(int(i), int(float(q)))
                                for i, q in SKILLUP_PART.findall(reagents_part)])
    pairs = lambda text: {int(a): (int(b), int(c)) for a, b, c in SKILLUP_PAIR.findall(text)}
    return {
        "recipes": recipes,
        "trainer": pairs(_lua_table(read("Trainer.lua"), "TrainerFees")),
        "scrolls": pairs(_lua_table(recipes_text, "RecipeScrolls")),
        "levels": {int(s): tuple(int(x) for x in rest) for s, *rest in
                   SKILLUP_LEVELS.findall(_lua_table(read("Thresholds.lua"), "Thresholds"))},
    }


def recipe_catalog(sv_dir):
    """Every recipe AtlasLoot or SkillUp Forever knows for the classic game
    (Forever's own additions included): {spellID: {item, profession, skill
    (to learn it), levels (orange, yellow, green, grey) or None, made,
    reagents [(itemID, qty)], recipe_item, recipe_name, source, fee}}.
    source is "trainer" (fee is the trainer's base fee in copper, or None)
    unless a recipe item teaches it, then how that item is found (from
    Skillet's LibPeriodicTable) where known, else "a recipe item"; "unknown"
    for Forever's own recipes neither addon says how to learn.
    SkillUp Forever's learn levels and skill-up colours are this Forever
    build's, so they win over AtlasLoot's (Classic's). {} with neither."""
    data = os.path.join(_game_dir(sv_dir), "Interface", "AddOns", "AtlasLootClassic", "Data")
    try:
        with open(os.path.join(data, "Profession.lua"), encoding="utf-8",
                  errors="replace") as fh:
            spells_text = _classic_block(fh.read(), "PROFESSION_DATA")
        with open(os.path.join(data, "Recipe.lua"), encoding="utf-8",
                  errors="replace") as fh:
            recipes_text = _classic_block(fh.read(), "RECIPE_DATA")
    except OSError:
        spells_text = recipes_text = ""
    sources = {}
    try:
        with open(os.path.join(_game_dir(sv_dir), SKILLET_VENDOR_LIST), encoding="utf-8",
                  errors="replace") as fh:
            for kind, body in PT_RECIPE.findall(fh.read()):
                for pair in body.split(","):
                    item = pair.partition(":")[0]
                    if item.isdigit():
                        sources.setdefault(int(item), kind)
    except OSError:
        pass
    taught_by = {}
    for item, _, _, spell, comment in ATLAS_RECIPE.findall(recipes_text):
        taught_by.setdefault(int(spell), (int(item), (comment or "").strip()))
    catalog = {}
    for spell, made_item, prof, skill, low, high, reagents, counts, made in \
            ATLAS_SPELL.findall(spells_text):
        name = ATLAS_PROFESSIONS.get(int(prof))
        if not name or made_item == "nil":
            continue
        ids = [int(x) for x in reagents.replace(" ", "").split(",") if x]
        qty = [int(x) for x in counts.replace(" ", "").split(",") if x]
        catalog[int(spell)] = {
            "item": int(made_item), "profession": name, "skill": int(skill),
            # AtlasLoot shows these as orange, yellow, green (halfway), grey.
            "levels": (int(skill), int(low), (int(low) + int(high)) // 2, int(high))
            if int(high) else None,
            "made": int(made or 1), "reagents": list(zip(ids, qty))}
    skillup = skillup_data(sv_dir)
    for spell, (prof, made_item, made, reagents) in skillup.get("recipes", {}).items():
        if spell not in catalog and made_item:
            catalog[spell] = {"item": made_item, "profession": prof, "skill": 1,
                              "levels": None, "made": made, "reagents": reagents}
    trainer, scrolls = dict(skillup.get("trainer", {})), skillup.get("scrolls", {})
    levels = skillup.get("levels", {})
    # What trainers were seen teaching in game wins over the bundled lists:
    # SkillUp Forever notes what it saw (by spell), and so does the companion
    # addon (by profession and the item the recipe makes).
    sv = _load(sv_dir, "SkillUpForever.lua").get("SkillUpForeverDB")
    for recipes_seen in ((sv.get("trainer") if isinstance(sv, dict) else None) or {}).values():
        for spell, seen in (recipes_seen.items() if isinstance(recipes_seen, dict) else []):
            if isinstance(seen, dict) and isinstance(spell, int):
                fee, skill = seen.get(1), seen.get(3) or seen.get(2)
                old = trainer.get(spell, (None, 0))
                trainer[spell] = (fee if fee is not None else old[0], skill or old[1])
    taught = {}
    for prof, services in (load_companion(sv_dir).get("trainers") or {}).items():
        for service in (services.values() if isinstance(services, dict) else []):
            if isinstance(service, dict) and service.get("item"):
                taught[(prof, service["item"])] = (service.get("cost"), service.get("skill"))
    for spell, info in catalog.items():
        seen = taught.get((info["profession"], info["item"]))
        if seen:
            old = trainer.get(spell, (None, 0))
            trainer[spell] = (seen[0] if seen[0] is not None else old[0], seen[1] or old[1])
    for spell, info in catalog.items():
        recipe_item, recipe_name = taught_by.get(spell, (None, ""))
        fee = None
        # SkillUp Forever asks the same way: a trainer first, then a recipe item.
        if spell in trainer:
            fee, skill = trainer[spell]
            info["skill"] = skill or info["skill"]
            recipe_item, recipe_name = None, ""
            source = "trainer"
        elif recipe_item or spell in scrolls:
            if spell in scrolls:
                recipe_item = recipe_item or scrolls[spell][0]
                info["skill"] = scrolls[spell][1]
            source = RECIPE_SOURCE.get(sources.get(recipe_item), "a recipe item")
        else:
            # Forever's own recipes (spell IDs in the millions) don't say
            # how they're learned unless something above does.
            source = "unknown" if spell >= 1000000 else "trainer"
            if spell in levels and levels[spell][0] > 1:
                info["skill"] = levels[spell][0]
            elif spell in levels and info["skill"] <= 1:
                # The game data's placeholder 1: going by yellow claims
                # nobody can learn it before they really can.
                info["skill"] = levels[spell][1]
        if spell in levels:
            _, yellow, green, grey = levels[spell]
            info["levels"] = (min(info["skill"], yellow), yellow, green, grey)
        info.update(recipe_item=recipe_item, recipe_name=recipe_name, source=source, fee=fee)
    return catalog


def collect_prices(sv_dir):
    """{itemID: lowest buyout} from Auctionator's last scan, or {} if none."""
    return {item_id: record["m"] for item_id, record in collect_market(sv_dir).items()}


def _vals(node):
    """Lua arrays come back as dicts keyed from 1 or as lists: values in order."""
    if isinstance(node, dict):
        return [node[k] for k in sorted(node, key=lambda k: (not isinstance(k, int), k))]
    return list(node or [])


def collect_bags(sv_dir, label=short):
    """{short name: {bags: [bag], bank: [bag] or None, bag_slots: [[slot]],
    bank_slots: [[slot]] or None, mail_slots: [slot] or None (optional)}}.
    bag: {name, slots, free, bound, quality, item_id, kind} where kind is
    "backpack", "bag", "empty" (no bag in that slot) or "bank" (the bank's
    own tab). slot: None (empty) or {id, count, quality, name, bound}.
    Syndicator keeps every bag slot by slot, empty ones included, so a bag's
    size is its slot count. Forever's bank is tabbed: tab 1 is the bank
    itself and each further tab is a bag placed in the bank."""
    path = os.path.join(sv_dir, "Syndicator.lua")
    out = _datastore_bags(sv_dir, label)
    if not os.path.exists(path):
        return out
    data = _load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}

    def slot_of(st):
        if st is None:
            return None
        return {"id": st.item_id, "count": st.count, "quality": st.quality,
                "name": st.name, "bound": st.bound}

    def bag_of(entry, slots, kind):
        item = slot_of(inventory.stack(entry))
        return {"name": item["name"] if item else None, "slots": len(slots),
                "free": sum(1 for s in slots if s is None),
                "bound": item["bound"] if item else None,
                "quality": item["quality"] if item else None,
                "item_id": item["id"] if item else None,
                "kind": kind if item or kind in ("backpack", "bank") else "empty"}

    for key, c in (data.get("Characters") or {}).items():
        if not isinstance(c, dict):
            continue
        info = c.get("containerInfo") or {}
        found = inventory.containers(c)
        contents = [[slot_of(x) for x in bag] for bag in found["bags"]]
        while len(contents) < 5:
            contents.append([])
        bag_slots = contents[:5]
        bags = [bag_of(None, bag_slots[0], "backpack")]
        bags[0]["name"] = "Backpack"
        holders = _vals(info.get("bags"))
        for i in range(4):
            bags.append(bag_of(holders[i] if i < len(holders) else None,
                               bag_slots[i + 1], "bag"))
        who = label(key)
        fallback = out.get(who, {})
        tabs = {holder["tab_id"]: (holder, slots)
                for holder, slots in zip(fallback.get("bank") or (), fallback.get("bank_slots") or ())}
        if found["bank_layout"] == "legacy":
            tabs.clear()  # Older bank containers have no reliable cross-addon tab mapping.
        holders = dict(inventory.indexed(info.get("characterBank") or info.get("bank")))
        metadata = dict(inventory.indexed(c.get("bankTabs")))
        for tab_id, raw in zip(found["bank_ids"], found["bank"] or ()):
            slots = [slot_of(x) for x in raw]
            kind = "bank" if tab_id == 1 else "bag"
            b = bag_of(holders.get(tab_id), slots, kind)
            tab = metadata.get(tab_id)
            name = tab.get("name") if isinstance(tab, dict) else None
            b.update(tab_id=tab_id, source="Baganator", kind=kind)
            b["name"] = "Bank" if tab_id == 1 else b["name"] or name or "Tab %d" % tab_id
            tabs[tab_id] = b, slots
        ordered = [tabs[i] for i in sorted(tabs)]
        out[who] = {"bags": bags, "bank": [b for b, _ in ordered] or None,
                    "bag_slots": bag_slots, "bank_slots": [s for _, s in ordered] or None}
        if found["mail"] is not None:
            out[who]["mail_slots"] = [slot_of(s) for s in found["mail"]]
    return out


def collect_items(sv_dir, *, bags=None, prices=None, label=short):
    """-> list of {item, id, character, where, count, bound, unknown, unit,
    value, source}, one per item, holder and place, priced if possible.
    bound: how many of the count are confirmed soulbound; unknown: how many
    have no binding recorded (all of them in Altoholic's copy, where bound is
    None). Bank quantities come from the same selected tabs as Bags. A
    mixed-source row retains the binding counts from each contributing tab."""
    path = os.path.join(sv_dir, "Syndicator.lua")
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()

    names = wowhead_names()
    found = {}
    for match in ITEM_LINK.finditer(text):
        found.setdefault(int(match.group(1)), match.group(2))
    names.update(found)
    if prices is None:
        prices = collect_prices(sv_dir)
    if bags is None:
        bags = collect_bags(sv_dir, label)
    characters = ((_load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {})
                  .get("Characters") or {}) if text else {}
    rows = []

    def add(who, bucket, counts, source):
        """counts: Counter((item_id, bound) -> n), bound True/False/None."""
        per = defaultdict(lambda: [0, 0, 0])            # count, bound, unknown
        for (item_id, bound), n in counts.items():
            entry = per[item_id]
            entry[0] += n
            if bound is True:
                entry[1] += n
            elif bound is None:
                entry[2] += n
        for item_id, (count, bound, unknown) in per.items():
            origin = source[item_id] if isinstance(source, dict) else source
            unit = prices.get(item_id)
            rows.append({
                "item": names.get(item_id) or "item %d" % item_id,
                "character": who, "where": bucket, "id": item_id, "count": count,
                "bound": None if origin == "Altoholic" else bound,
                "unknown": unknown, "unit": unit,
                "value": unit * count if unit is not None else None, "source": origin,
            })

    covered = {}
    for who, char in sorted(characters.items()):
        if not isinstance(char, dict):
            continue
        inventory.names(char, names)
        observed = inventory.places(char)
        covered[label(who)] = set(observed)
        for bucket in ("bags", "mail"):
            if bucket in observed:
                add(label(who), bucket, observed[bucket], "Baganator")

    for who, entry in bags.items():
        counts = Counter()
        sources = defaultdict(set)
        for holder, slots in zip(entry["bank"] or (), entry["bank_slots"] or ()):
            for slot in slots:
                if slot:
                    iid = slot["id"]
                    counts[iid, slot["bound"]] += slot["count"]
                    sources[iid].add(holder["source"])
                    if names.get(iid) in (None, "item %d" % iid):
                        names[iid] = slot["name"]
        add(who, "bank", counts, {iid: " + ".join(sorted(src)) for iid, src in sources.items()})

    # Fill unobserved bags and mail from Altoholic.
    mail = collect_mail(sv_dir, label)
    containers_by = _datastore_containers(sv_dir, label)
    for who in sorted(set(containers_by) | set(covered) | set(mail)):
        have = covered.get(who, set())
        containers = containers_by.get(who) or {}
        if "bags" not in have and containers:
            counts = Counter()
            for n in DS_BAGS:
                bag = containers.get(n) or {}
                for index in (bag.get("items") or {}):
                    slot = _ds_slot(bag, index)
                    if slot:
                        counts[slot["id"], None] += slot["count"]
                        names.setdefault(slot["id"], slot["name"])
            add(who, "bags", counts, "Altoholic")
        if "mail" in have:
            continue
        counts = Counter()
        for letter in mail.get(who, []):
            if letter["item_id"]:
                counts[int(letter["item_id"]), None] += int(letter["count"] or 1)
                names.setdefault(int(letter["item_id"]), letter["name"])
        add(who, "mail", counts, "Altoholic")
    for r in rows:                         # names found after the row was made
        if r["item"].startswith("item ") and names.get(r["id"]):
            r["item"] = names[r["id"]]
    return rows


def price_text(value):
    return "no price" if value is None else theme.money(value)


def coverage(rows):
    """Count filtered stacks before combining characters or locations."""
    priced = [r["value"] for r in rows if r["value"] is not None]
    if not rows:
        return "No matching stacks"
    if not priced:
        return "No auction prices · %d stack%s unpriced" % (len(rows), "" if len(rows) == 1 else "s")
    return "Priced subtotal %s · %d of %d stacks priced" % (
        price_text(sum(priced)), len(priced), len(rows))


def money(copper):
    return theme.money(copper) if copper else "-"


def coin(copper):
    """Short price for reagents: 10c, 1s 25c, 2g 5s. Under 1c shows <1c."""
    copper = int(round(copper))
    if copper < 1:
        return "<1c"
    g, rem = divmod(copper, 10000)
    sv, c = divmod(rem, 100)
    bits = [("%dg" % g) if g else "", ("%ds" % sv) if sv else "", ("%dc" % c) if c else ""]
    return " ".join(b for b in bits if b)


def recipe_capacity(count):
    """Display and numeric sort key. Missing reagents give no estimate."""
    return ("—", None) if count is None else (count, count)


def recipe_vendor_cost(total, complete):
    """Same price notation in the recipe list and its details."""
    if complete:
        return coin(total) if total else "0c"
    return coin(total) + " + ?" if total else "?"


def legacy_snapshot(sv_dir, fas, af, *, label=short):
    """Keep historical evidence out of the live profession and recipe readers."""
    state = fas.get("legacy")
    if not isinstance(state, dict):
        return {}
    result = dict(state)
    result["ranks"] = _legacy_ranks(sv_dir, fas, af, label=label)
    result["allocations"] = {
        who: {k: c[k] for k in ("legacySpent", "legacySpentAt", "legacyNodes", "legacyPoints") if k in c}
        for who, c in _companion_chars(fas, label=label).items() if isinstance(c.get("legacySpent"), dict)}
    return result


def _legacy_ranks(sv_dir, fas, af, suffix="", *, label=short):
    high = {}

    def keep(who, prof, rank):
        if isinstance(prof, str) and type(rank) is int and rank > 0:
            values = high.setdefault(label(who), {})
            values[prof] = max(values.get(prof, 0), rank)

    def pairs(value):
        return value.items() if isinstance(value, dict) else ()

    for who, c in pairs(fas.get("chars")):
        if not isinstance(c, dict):
            continue
        for prof, data in pairs(c.get("professions")):
            if isinstance(data, dict):
                keep(who, prof, data.get("rank"))
        for prof, rank in pairs(c.get("professionHigh")):
            keep(who, prof, rank)
    for who, c in pairs(af.get("chars")):
        if isinstance(c, dict):
            for prof, rank in pairs(c.get("profs")):
                keep(who, prof, rank)
    for reader in (_skillet_professions, _datastore_professions):
        try:
            for who, values in reader(sv_dir, suffix, label=label).items():
                for prof, (rank, _) in values.items():
                    keep(who, prof, rank)
        except (ValueError, TypeError, AttributeError, OSError, IndexError):
            continue  # A damaged optional backup must not hide the other evidence.
    return high


def legacy_backups(sv_dir, *, label=short):
    """Read standard WoW backups only when Legacy is opened. Match DataStore IDs by snapshot."""
    def backup(file, key):
        try:
            data = _load(sv_dir, file + ".lua.bak").get(key)
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError, AttributeError, OSError, IndexError):
            return {}

    return _legacy_ranks(sv_dir, backup("ForeverAltStatus", "ForeverAltStatusDB"),
                         backup("AltsForever", "AltsForeverDB"), ".bak", label=label)


def load_all(sv_dir, *, manifests=None):
    """Tables expire here. Only revision stamps survive until the last account."""
    reader = FolderReader(sv_dir, luasv.load)
    data = _load_all(reader)
    reader.manifest.verify()
    if manifests is not None:
        manifests.append(reader.manifest)
    return data


def _load_all(sv_dir):
    import gathering
    characters, label = altstatus.read_folder(sv_dir, with_spells=True)
    # Also cover non-table reads, including absences and Auctionator's cache.
    sv_dir.observe("Syndicator.lua")
    sv_dir.observe("Auctionator.lua")
    af = load_altsforever(sv_dir)
    fas = load_companion(sv_dir)
    prof_names, prof_rows, from_skillet = collect_professions(sv_dir, af, fas, label=label)
    recipes, item_names = collect_recipes(sv_dir, af, fas, prof_rows, label=label)
    questie = sv_dir.table("Questie.lua")
    bags = collect_bags(sv_dir, label=label)
    completed, sources = altstatus.completion_history(questie, fas, label=label)
    return {
        "characters": characters,
        "equipment": collect_equipment(sv_dir, label=label),
        "prof_names": prof_names,
        "prof_rows": prof_rows,
        "prof_from_skillet": from_skillet,
        "recipes": recipes,
        "item_names": item_names,
        "vendor": collect_vendor(sv_dir),
        "vendor_seen": vendor_places(sv_dir),
        "market": collect_market(sv_dir),
        "catalog": recipe_catalog(sv_dir),
        "items": collect_items(sv_dir, bags=bags, label=label),
        "reputation": collect_reputation(sv_dir, af, label=label),
        "skills": collect_skills(af, fas, label=label),
        "bags": bags,
        "completed": completed,
        "completion_sources": sources,
        "quest_logs": collect_quest_logs(sv_dir, questie, label=label),
        "quest_progress": collect_quest_progress(fas, label=label),
        "quest_partial": partial_quest_logs(fas, label=label),
        "lockouts": collect_lockouts(fas, label=label),
        "quest_spots": collect_quest_spots(fas),
        "gathering": gathering.observations(sv_dir.table("VoidGather.lua").get("VoidGatherDB")),
        "levels": collect_levels(fas, label=label),
        "positions": collect_positions(fas, label=label),
        "taxi": collect_taxi(fas, label=label),
        "legacy": legacy_snapshot(sv_dir, fas, af, label=label),
        "journeys": collect_journeys(sv_dir, questie, label=label),
        "mail": collect_mail(sv_dir, label=label),
    }


def _as_list(value):
    """luasv hands Lua arrays back as dicts keyed from 1."""
    if isinstance(value, dict):
        return [value[k] for k in sorted(value) if isinstance(k, int)]
    return list(value or [])


def collect_journeys(sv_dir, questie=None, *, label=short):
    """-> {character: [event]}: Questie's journey for each character, oldest
    first. Events are {"Event": "Quest", "SubType": "Accept" | "Complete" |
    "Abandon", "Quest": id, "Level": character level, "Timestamp": seconds}
    or {"Event": "Level", "NewLevel": n, "Timestamp": seconds}."""
    if questie is None:
        questie = _load(sv_dir, "Questie.lua")
    out = {}
    for key, data in ((questie.get("QuestieConfig") or {}).get("char") or {}).items():
        if not isinstance(data, dict):
            continue
        events = [e for e in _as_list(data.get("journey"))
                  if isinstance(e, dict) and isinstance(e.get("Timestamp"), (int, float))]
        if events:
            events.sort(key=lambda e: e["Timestamp"])
            out[label(key)] = events
    return out


def collect_quest_logs(sv_dir, questie=None, *, label=short):
    """-> {character: {questID}}: the quests in each character's log.

    Two sources, and the newer one wins for each character:
    - DataStore_Quests, a copy of the log taken at logout. Each quest is
      packed in one number: bit 0 is 0, bits 1-5 the header (zone) number,
      bits 6-23 the quest ID; higher bits hold other details.
    - Questie's journey, which notes every quest accepted, completed and
      abandoned as it happens.
    """
    out, when = {}, {}
    index = _load(sv_dir, "DataStore.lua")
    ids = (index.get("DataStore_CharacterIDs") or {}).get("Set") or {}
    names = {number: key.split("..", 1)[-1] for key, number in ids.items()}
    records = _load(sv_dir, "DataStore_Quests.lua").get("DataStore_Quests_Characters") or {}
    if not isinstance(records, dict):
        records = dict(enumerate(_as_list(records), 1))
    for number, record in records.items():
        who = names.get(number)
        if not who or not isinstance(record, dict):
            continue
        log = set()
        for packed in _as_list(record.get("Quests")):
            if isinstance(packed, int) and packed % 2 == 0 and packed >= 64:
                log.add((packed >> 6) & 0x3FFFF)
        out[label(who)] = log
        when[label(who)] = record.get("lastUpdate") or 0

    if questie is None:
        questie = _load(sv_dir, "Questie.lua")
    questie = questie.get("QuestieConfig") or {}
    for key, data in (questie.get("char") or {}).items():
        if not isinstance(data, dict):
            continue
        events = _as_list(data.get("journey"))
        quest_events = [e for e in events if isinstance(e, dict)
                        and e.get("Event") == "Quest" and e.get("Quest")]
        if not quest_events:
            continue
        latest = max(e.get("Timestamp") or 0 for e in quest_events)
        who = label(key)
        if who in out and when.get(who, 0) > latest:
            continue                       # DataStore's copy is newer
        log = set()
        for e in quest_events:
            if e.get("SubType") == "Accept":
                log.add(e["Quest"])
            else:                          # Complete, Abandon
                log.discard(e["Quest"])
        done = data.get("complete") or {}
        out[who] = {q for q in log if not done.get(q)}
    return out


def mail_cells(letters, stacks):
    """One cell per letter/attachment. None means no mailbox observation.

    Syndicator owns quantities when available, including an explicit empty
    list. Pair equal stacks once each. Never guess a deadline from item ID
    alone. Cash and plain letters only exist in DataStore.
    """
    if letters is None and stacks is None:
        return None
    pending = defaultdict(deque)
    cells = []
    for letter in letters or ():
        item = letter["item_id"]
        if item and stacks is not None:
            pending[int(item), letter["count"]].append(letter)
        else:
            cells.append(dict(letter, id=item, quality=letter.get("quality", 1),
                              bound=None))
    for stack in stacks or ():
        if not stack:
            continue
        matches = pending[stack["id"], stack["count"]]
        letter = matches.popleft() if matches else {}
        cell = dict(left=None, returned=False, sender="", money=0)
        cell.update(letter)
        cell.update(stack)
        if letter and stack["quality"] == 1:
            cell["quality"] = letter.get("quality", 1)
        if letter and stack["name"] == "item %d" % stack["id"]:
            cell["name"] = letter["name"]
        cells.append(cell)
    # A mixed item/cash letter can outlive its attachment in the other
    # snapshot. Keep the money even when the item no longer matches.
    for remaining in pending.values():
        for letter in remaining:
            if letter["money"]:
                cells.append(dict(letter, id=None, name="Mail money", quality=1, bound=None))
    return sorted(cells, key=lambda s: float("inf") if s["left"] is None else s["left"])


def mail_time(days):
    """Short enough for a cell. Never round an expiring letter up to a day."""
    if days is None:
        return "Unknown"
    if days <= 0:
        return "Expired?"
    hours = int(days * 24)
    if hours >= 24:
        return "%dd %dh" % divmod(hours, 24)
    return "%dh" % hours if hours else "<1h"


def slots_worth(slot_lists, prices):
    """Last auction price times quantity. Letter money is already cash."""
    return sum((prices.get(s["id"]) or 0) * s["count"]
               for slots in slot_lists or () for s in slots if s and s["id"])


def inventory_worth(entry, cells, prices):
    entry = entry or {}
    return (slots_worth(entry.get("bag_slots"), prices)
            + slots_worth(entry.get("bank_slots"), prices)
            + slots_worth([cells or ()], prices))


def _mail_quality(link):
    # Current clients use named quality tokens, older links use ARGB.
    token = re.search(r"\|cnIQ(\d)", link)
    if token:
        return int(token.group(1))
    rgb = re.search(r"\|cff([0-9a-fA-F]{6})", link)
    if rgb:
        return {"9d9d9d": 0, "1eff00": 2, "0070dd": 3, "a335ee": 4,
                "ff8000": 5, "e6cc80": 6, "00ccff": 7}.get(rgb.group(1).lower(), 1)
    return 1


def collect_mail(sv_dir, label=short):
    """-> {character: [letter]} from DataStore_Mails: what each letter holds
    and how many days it has left, counted on from when the mailbox was
    last opened. A letter with "returned" set is deleted when it runs out,
    not sent back."""
    index = _load(sv_dir, "DataStore.lua")
    ids = (index.get("DataStore_CharacterIDs") or {}).get("Set") or {}
    names = {number: key.split("..", 1)[-1] for key, number in ids.items()}
    records = _load(sv_dir, "DataStore_Mails.lua").get("DataStore_Mails_Characters") or {}
    if not isinstance(records, dict):
        records = dict(enumerate(_as_list(records), 1))
    now = time.time()
    out = {}
    for number, record in records.items():
        who = names.get(number)
        if not who or not isinstance(record, dict):
            continue
        letters = []
        for m in _as_list(record.get("Mails")):
            if not isinstance(m, dict) or m.get("daysLeft") is None:
                continue
            checked = m.get("lastCheck") or record.get("lastUpdate") or now
            left = float(m["daysLeft"]) - max(0, now - checked) / 86400.0
            link = m.get("link") or ""
            match = ITEM_LINK.search(link)
            letters.append({
                "quality": _mail_quality(link),
                "left": left,
                "returned": bool(m.get("returned")),
                "item_id": m.get("itemID"),
                "name": match.group(2) if match else (m.get("subject") or "a letter"),
                "count": m.get("count") or 1,
                "money": m.get("money") or 0,
                "sender": (m.get("sender") or "").split(" ")[0],
            })
        # DataStore lists a letter and each thing attached to it separately;
        # keep the bare letter only when nothing is attached to it.
        attached = {round(l["left"], 3) for l in letters if l["item_id"]}
        letters = [l for l in letters if l["item_id"] or l["money"]
                   or round(l["left"], 3) not in attached]
        out[label(who)] = sorted(letters, key=lambda l: l["left"])
    return out


# Profession ranks: the current cap -> (next rank, skill needed, level needed).
# Vanilla's rules; secondary skills (Cooking, First Aid, Fishing) take a book
# for Expert and a quest for Artisan instead of a trainer.
NEXT_RANK = {75: ("Journeyman", 50, 10), 150: ("Expert", 125, 20),
             225: ("Artisan", 200, 35)}
MAIL_WARN_DAYS = 3
BAGS_WARN_FREE = 3


def next_rank(profession, rank, maximum, level):
    """-> None, or (state, text) where state is "ready" (can train now),
    "level" (skill is there, character is too low) or "soon" (within 10)."""
    step = NEXT_RANK.get(maximum)
    if not step:
        return None
    name, skill, need_level = step
    how = "visit a trainer"
    if profession in SECONDARY and name == "Expert":
        how = "buy the book"
    elif profession in SECONDARY and name == "Artisan":
        how = "do the quest"
    if rank >= skill and level >= need_level:
        return "ready", "%s %d/%d: can learn %s now (%s)" % (
            profession, rank, maximum, name, how)
    if rank >= skill:
        return "level", "%s %d/%d: %s needs level %d" % (
            profession, rank, maximum, name, need_level)
    if rank >= skill - 10:
        return "soon", "%s %d/%d: %s at %d" % (profession, rank, maximum, name, skill)
    return None


def newest_logout(characters):
    """Latest real logout; a character saved while online doesn't count."""
    return max((r["logout"] for r in characters if not r.get("online")), default=0)


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------
