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
    Auctionator.lua            prices                           (Auctionator CBOR)
"""
import os
import re
import sys
import time
from collections import Counter, defaultdict, deque
from functools import lru_cache

import altstatus
import errlog
import inventory                                # noqa: E402
import luasv
from forever_altstatus.saved.reader import ChangedInput, FolderReader, revision
from forever_altstatus.market import auctionator, prices
from forever_altstatus.market.profit import above_vendor as above_vendor, crafting_profit as crafting_profit
# Public collector API retained for report callers.
from forever_altstatus.market.prices import (
    below_vendor as below_vendor, cheaper_than_vendor as cheaper_than_vendor,
    price_basis as price_basis, price_change as price_change, turnover as turnover,
    usual_price as usual_price, vendor_sell_prices as vendor_sell_prices,
)
from forever_altstatus.saved.reader import array_values as _as_list, values as _vals
from forever_altstatus.professions import catalogue, recipes as recipe_rules
import theme

_colour_at = recipe_rules.colour_at  # compatibility for callers using the original helper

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
    return recipe_rules.ranks(_companion_chars(fas, label=label), af,
                              _datastore_professions(sv_dir, label=label),
                              _skillet_professions(sv_dir, label=label), label, SECONDARY)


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
    return prices.vendor_quotes(vendor, find(skillet, "MissingVendorItems") or {},
                                find(skillet, "NotVendorItems") or {}, _vendor_log(sv_dir))


def _vendor_log(sv_dir):
    logged = dict((_load(sv_dir, "VendorPrices.lua").get("VendorPricesDB") or {}).get("items") or {})
    logged.update(load_companion(sv_dir).get("vendor") or {})
    return logged


def collect_recipes(sv_dir, af=None, fas=None, professions=None, *, label=short, links=None):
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
    names = dict(VENDOR_REAGENTS)
    names.update(recipe_rules.crafted_names(af))
    names.update(skillet_vendor_names(sv_dir))
    names.update(wowhead_names())
    names.update(syndicator_names(sv_dir) if links is None else links)
    for item_id, record in (fas.get("vendor") or {}).items():
        if isinstance(record, dict) and record.get("name"):
            names.setdefault(int(item_id), record["name"])
    if professions is None:
        professions = collect_professions(sv_dir, af, fas, label=label)[1]

    stock = _datastore_stock(sv_dir, label=label)
    out = recipe_rules.learned(af, fas, _companion_chars(fas, label=label), professions, names, stock, label)
    crafts = _load(sv_dir, "DataStore_Crafts.lua")
    records = _datastore_records(sv_dir, "DataStore_Crafts.lua", "DataStore_Crafts_Characters", label=label)
    db = _skillet_recipe_db(sv_dir)
    extra = recipe_rules.from_datastore(records, professions, out,
                                        crafts.get("DataStore_Crafts_RecipeCategories") or {}, db, stock)
    for who, entries in extra.items():
        out.setdefault(who, {}).update(entries)
    if extra:
        for info in db.values():
            if info["item"] and info["name"]:
                names.setdefault(info["item"], info["name"])
    return out, names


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


@lru_cache(maxsize=4)
def _market_scan(path, stamp, realm):
    """Bounded, read-only by convention. Never retain the raw CBOR or a torn scan."""
    messages = []
    realms = auctionator.decode(path, messages.append)
    market = prices.scan(*prices.select(realms, realm)) if realms else {}
    if revision(path) != stamp:
        raise ChangedInput(f"Saved file changed during refresh: {path}")
    return market, tuple(messages)


def collect_market(sv_dir, realm=None, *, warnings=None):
    """Select the largest realm by default. A missing file has no current quotes."""
    path = os.path.normcase(os.path.abspath(os.path.join(sv_dir, "Auctionator.lua")))
    stamp = revision(path)
    if stamp is None:
        return {}
    try:
        market, messages = _market_scan(path, stamp, realm)
        if warnings is not None:
            warnings.extend(messages)
        else:
            for message in messages:
                print(message, file=sys.stderr)
        return market
    except ChangedInput:
        raise
    except Exception:
        errlog.note()
        return {}


def vendor_places(sv_dir):
    """{itemID: (vendor name, zone)} for items the Forever Alt Status addon
    (or the older VendorPrices) saw on a vendor."""
    out = {}
    for item_id, record in _vendor_log(sv_dir).items():
        if isinstance(record, dict) and record.get("vendor"):
            try:
                out[int(item_id)] = (record.get("vendor"), record.get("zone") or "")
            except (TypeError, ValueError):
                pass
    return out


ATLAS_SPELL = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(nil|\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,"
                         r"\s*(\d+)\s*,\s*(\d+)\s*,\s*\{([\d,\s]*)\}\s*,\s*\{([\d,\s]*)\}"
                         r"\s*(?:,\s*(\d+))?", re.M)
ATLAS_RECIPE = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}"
                          r"\s*,?\s*(?:--\s*(.*))?$", re.M)
PT_RECIPE = re.compile(r'\["Tradeskill\.Recipe\.[^".]+\.(Vendor|Drop|Quest|Crafted|Other)"\]'
                       r'\s*=\s*"([\d:,]*)"')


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


def recipe_catalog(sv_dir, catalogues=None):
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
    shared = {} if catalogues is None else catalogues
    root = os.path.normcase(os.path.abspath(_game_dir(sv_dir)))
    if root not in shared:
        shared[root] = _static_catalogue(sv_dir)
    sv = _load(sv_dir, "SkillUpForever.lua").get("SkillUpForeverDB")
    observed = sv.get("trainer") if isinstance(sv, dict) else None
    return shared[root].for_account(observed or {}, load_companion(sv_dir).get("trainers") or {})


def _static_catalogue(sv_dir):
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
            listings = PT_RECIPE.findall(fh.read())
    except OSError:
        listings = []
    for kind, body in listings:
        for pair in body.split(","):
            item = pair.partition(":")[0]
            if item.isdigit():
                sources.setdefault(int(item), kind)
    return catalogue.build(ATLAS_RECIPE.findall(recipes_text), ATLAS_SPELL.findall(spells_text),
                           sources, skillup_data(sv_dir))


def collect_prices(sv_dir):
    """{itemID: lowest buyout} from Auctionator's last scan, or {} if none."""
    return prices.asks(collect_market(sv_dir))


def _containers(sv_dir):
    data = _load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    return {key: (c, inventory.containers(c)) for key, c in (data.get("Characters") or {}).items()
            if isinstance(c, dict)}


def collect_bags(sv_dir, label=short, *, observed=None):
    """{short name: {bags: [bag], bank: [bag] or None, bag_slots: [[slot]],
    bank_slots: [[slot]] or None, mail_slots: [slot] or None (optional)}}.
    bag: {name, slots, free, bound, quality, item_id, kind} where kind is
    "backpack", "bag", "empty" (no bag in that slot) or "bank" (the bank's
    own tab). slot: None (empty) or {id, count, quality, name, bound}.
    Syndicator keeps every bag slot by slot, empty ones included, so a bag's
    size is its slot count. Forever's bank is tabbed: tab 1 is the bank
    itself and each further tab is a bag placed in the bank."""
    out = _datastore_bags(sv_dir, label)
    if observed is None:
        observed = _containers(sv_dir)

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

    for key, (c, found) in observed.items():
        info = c.get("containerInfo") or {}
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


def collect_items(sv_dir, *, bags=None, prices=None, label=short, observed=None, links=None, mail=None):
    """-> list of {item, id, character, where, count, bound, unknown, unit,
    value, source}, one per item, holder and place, priced if possible.
    bound: how many of the count are confirmed soulbound; unknown: how many
    have no binding recorded (all of them in Altoholic's copy, where bound is
    None). Bank quantities come from the same selected tabs as Bags. A
    mixed-source row retains the binding counts from each contributing tab."""
    names = wowhead_names()
    names.update(syndicator_names(sv_dir) if links is None else links)
    if prices is None:
        prices = collect_prices(sv_dir)
    if observed is None:
        observed = _containers(sv_dir)
    if bags is None:
        bags = collect_bags(sv_dir, label, observed=observed)
    if mail is None:
        mail = collect_mail(sv_dir, label)
    rows, covered = [], {}
    for who, (_, slots) in sorted(observed.items()):
        inventory.slot_names(slots, names)
        places = inventory.observed_places(slots)
        covered[label(who)] = set(places)
        for bucket in ("bags", "mail"):
            if bucket in places:
                rows.extend(inventory.stock_rows(label(who), bucket, places[bucket], "Baganator", names))
    for who, entry in bags.items():
        counts, sources = inventory.bank_counts(entry, names)
        rows.extend(inventory.stock_rows(who, "bank", counts, sources, names))
    rows.extend(_fallback_stock(_datastore_containers(sv_dir, label), covered, mail, names))
    for row in rows:
        if row["item"].startswith("item ") and names.get(row["id"]):
            row["item"] = names[row["id"]]
        unit = row["unit"] = prices.get(row["id"])
        row["value"] = unit * row["count"] if unit is not None else None
    return rows


def _bag_counts(containers, names):
    counts = Counter()
    for n in DS_BAGS:
        bag = containers.get(n) or {}
        for index in (bag.get("items") or {}):
            slot = _ds_slot(bag, index)
            if slot:
                counts[slot["id"], None] += slot["count"]
                names.setdefault(slot["id"], slot["name"])
    return counts


def _fallback_stock(containers_by, covered, mail, names):
    """Only use Altoholic where Syndicator did not observe a place."""
    for who in sorted(set(containers_by) | set(covered) | set(mail)):
        have = covered.get(who, set())
        containers = containers_by.get(who) or {}
        if "bags" not in have and containers:
            counts = _bag_counts(containers, names)
            yield from inventory.stock_rows(who, "bags", counts, "Altoholic", names)
        if "mail" in have:
            continue
        counts = Counter()
        for letter in mail.get(who, []):
            if letter["item_id"]:
                counts[int(letter["item_id"]), None] += int(letter["count"] or 1)
                names.setdefault(int(letter["item_id"]), letter["name"])
        yield from inventory.stock_rows(who, "mail", counts, "Altoholic", names)


def holdings_stock(folder):
    """Use the same item rows as the window, with the caller providing prices."""
    sv_dir = FolderReader(folder, luasv.load)
    sv_dir.observe("Syndicator.lua")
    data = _load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    names = list(data.get("Characters") or {})
    names.extend(_datastore_names(sv_dir, label=str).values())
    # DataStore can contain a bare first name for a character whose
    # Syndicator entry gives the surname. Only distinct full names prove a collision.
    shared = altstatus.shared_first_names(n for n in names if " " in n.split("-")[0])
    rows = collect_items(sv_dir, prices={}, label=lambda n: altstatus.label(n, shared))
    sv_dir.manifest.verify()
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


def load_all(sv_dir, *, manifests=None, catalogues=None):
    """Tables expire here. Only revision stamps survive until the last account."""
    reader = FolderReader(sv_dir, luasv.load)
    data = _load_all(reader, catalogues)
    reader.manifest.verify()
    if manifests is not None:
        manifests.append(reader.manifest)
    return data


def _load_all(sv_dir, catalogues):
    import gathering
    characters, label = altstatus.read_folder(sv_dir, with_spells=True)
    # Also cover non-table reads, including absences and Auctionator's cache.
    sv_dir.observe("Syndicator.lua")
    sv_dir.observe("Auctionator.lua")
    af = load_altsforever(sv_dir)
    fas = load_companion(sv_dir)
    prof_names, prof_rows, from_skillet = collect_professions(sv_dir, af, fas, label=label)
    links = syndicator_names(sv_dir)
    recipes, item_names = collect_recipes(sv_dir, af, fas, prof_rows, label=label, links=links)
    questie = sv_dir.table("Questie.lua")
    observed = _containers(sv_dir)
    bags = collect_bags(sv_dir, label=label, observed=observed)
    mail = collect_mail(sv_dir, label=label)
    warnings = []
    market = collect_market(sv_dir, warnings=warnings)
    asks = prices.asks(market)
    completed, sources = altstatus.completion_history(questie, fas, label=label)
    data = {
        "characters": characters,
        "equipment": collect_equipment(sv_dir, label=label),
        "prof_names": prof_names,
        "prof_rows": prof_rows,
        "prof_from_skillet": from_skillet,
        "recipes": recipes,
        "item_names": item_names,
        "vendor": collect_vendor(sv_dir),
        "vendor_seen": vendor_places(sv_dir),
        "market": market,
        "catalog": recipe_catalog(sv_dir, catalogues),
        "items": collect_items(sv_dir, bags=bags, label=label, observed=observed, links=links,
                               mail=mail, prices=asks),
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
        "mail": mail,
    }
    if warnings:
        data["market_warnings"] = warnings
    return data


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
