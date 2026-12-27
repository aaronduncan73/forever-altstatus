"""Character observations shared by the narrow command line and full account reads."""
import math
import time


# DataStore_Characters packs these into one integer, BaseInfo:
#   bits 0-6 level, 7-10 classID, 11-17 raceID, 18-19 gender,
#   bit 20 XP disabled, bit 21 was resting at logout
CLASSES = {1: "Warrior", 2: "Paladin", 3: "Hunter", 4: "Rogue", 5: "Priest",
           6: "Death Knight", 7: "Shaman", 8: "Mage", 9: "Warlock", 10: "Monk",
           11: "Druid", 12: "Demon Hunter", 13: "Evoker"}
RACES = {1: "Human", 2: "Orc", 3: "Dwarf", 4: "Night Elf", 5: "Undead", 6: "Tauren",
         7: "Gnome", 8: "Troll", 9: "Goblin", 10: "Blood Elf", 11: "Draenei",
         22: "Worgen", 95: "Skyborne", 96: "Skyborne (Horde)"}
# Forever's Skyborne can be either faction: race 95 is the Alliance one, 96
# the Horde one (QuestieDB's race enum; quest race bits 2^32 and 2^33).

# Forever's rules. REST_CAP confirmed in game 2026-12-02; a stored rest above it
# (flagged "over cap") is DataStore recording too much, not a different cap.
MAX_LEVEL = 60
REST_CAP = 1.5                 # 150% of the current level
REST_PER_8H = 0.05             # 5% of a level per 8 hours while rested
EIGHT_HOURS = 8 * 3600

# DataStore sets lastLogoutTimestamp to this (5 billion) while a character is
# logged in. A /reload or a crash writes it to disk, so treat it as "online".
ONLINE_TIMESTAMP = 5000000000


def bits(value, start, count):
    return (value >> start) & ((1 << count) - 1)


def parked(subzone, zone):
    """'Razor Hill, Durotar', or whichever half exists."""
    parts = [p for p in (subzone, zone) if p]
    if len(parts) == 2 and parts[0] == parts[1]:
        parts = parts[:1]
    return ", ".join(parts)


def pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else None


def companion_played(table, label):
    """{first name: seconds played} from the Forever Alt Status addon, which
    also adds the time since /played when you log out (DataStore keeps the
    figure from the last /played, so it lags by that session)."""
    try:
        db = table("ForeverAltStatus.lua").get("ForeverAltStatusDB") or {}
    except (OSError, ValueError):
        return {}
    out = {}
    chars = db.get("chars")
    for name, c in chars.items() if isinstance(chars, dict) else ():
        if isinstance(c, dict) and _amount(c.get("played")):
            out[label(name)] = c["played"]
    return out


def guids(table):
    """{DataStore character number: player GUID}. DataStore numbers every
    character the same way in all its files (DataStore_CharacterIDs.Set maps
    names to numbers); DataStore_CharacterGUIDs is indexed by that number."""
    try:
        raw = table("DataStore.lua").get("DataStore_CharacterGUIDs")
    except (OSError, ValueError):
        return {}
    if isinstance(raw, list):
        raw = dict(enumerate(raw, 1))
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, str) and v.startswith("Player-")}


def spellbooks(table):
    """DataStore character number -> learned spell IDs, absent if unobserved."""
    try:
        raw = table("DataStore_Spells.lua").get("DataStore_Spells_Characters")
    except (OSError, ValueError):
        return {}
    if isinstance(raw, list):
        raw = dict(enumerate(raw, 1))
    books = {}
    for number, record in (raw.items() if isinstance(raw, dict) else ()):
        tabs = record.get("Spells") if isinstance(record, dict) else None
        if not isinstance(tabs, dict) or not tabs.keys() - {"General"}:
            continue
        known = set()
        for tab, entries in tabs.items():
            if isinstance(entries, dict):
                entries = entries.values()
            elif not isinstance(entries, list):
                break
            # DataStore_Spells saves spellID << 8, with the required level
            # in the low byte for spells not learned yet. Reject mixed formats.
            if any(type(p) is not int or p < 256 for p in entries):
                break
            if tab != "General":
                known.update(p >> 8 for p in entries if not (p & 255))
        else:
            if known:
                general = tabs.get("General", {})
                values = general.values() if isinstance(general, dict) else general
                known.update(p >> 8 for p in values if not (p & 255))
                books[number] = frozenset(known)
    return books


AMOUNTS = ("XP", "maxXP", "restXP", "lastLogoutTimestamp", "lastUpdate", "money", "played")
TEXTS = ("zone", "subZone", "bindLocation")


def _amount(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def sound(row):
    """-> (the record without the fields that aren't what they should be, the names of those)."""
    wrong = [k for k in AMOUNTS if row.get(k) is not None and not _amount(row[k])]
    wrong += [k for k in TEXTS if row.get(k) is not None and not isinstance(row[k], str)]
    if row.get("BaseInfo") is not None and (type(row["BaseInfo"]) is not int or row["BaseInfo"] < 0):
        wrong.append("BaseInfo")
    return ({k: v for k, v in row.items() if k not in wrong} if wrong else row), wrong


def records(info, missed):
    """-> (DataStore numbers, records). One damaged record costs only itself: what had to be
    left out goes in `missed`, in words that fit "The ... couldn't be read"."""
    if isinstance(info, dict):
        keys = sorted(info, key=str)
        rows = [info[k] for k in keys]
    elif isinstance(info, list):
        keys, rows = range(1, len(info) + 1), info
    else:
        raise ValueError("Invalid DataStore character table")
    kept = []
    for number, row in zip(keys, rows):
        if not (isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"].strip()):
            missed.append("saved record of one character")
            continue
        row, wrong = sound(row)
        if wrong:
            missed.append(f"{', '.join(wrong)} saved for {row['name']}")
        kept.append((number, row))
    if not kept:
        raise ValueError("Invalid DataStore character records")
    return [number for number, _ in kept], [row for _, row in kept]


def observation(c, *, level, cls, race, resting, guid, now):
    """One character's row, from a record with DataStore's names for its parts."""
    xp = c.get("XP") or 0
    max_xp = c.get("maxXP") or 0
    rest = c.get("restXP") or 0
    logout = c.get("lastLogoutTimestamp") or c.get("lastUpdate") or 0
    online = logout >= ONLINE_TIMESTAMP
    if online:
        logout = now                 # sorts as the most recent
    offline = max(0.0, now - logout) if logout else 0.0
    cap = max_xp * REST_CAP
    rate = 0.0
    full_in = None                   # seconds until capped; None = not applicable

    if level >= MAX_LEVEL or max_xp == 0:
        est = rest
    else:
        rate = max_xp * REST_PER_8H / EIGHT_HOURS     # xp per second, rested
        if not resting:
            rate /= 4.0
        # Clamp to the cap even if the stored figure is above it: DataStore
        # has been seen recording more than the cap (770 at level 1) while
        # the game itself reported exactly 150% (600). Below the cap this
        # is never less than the stored value.
        est = min(rest + rate * offline, cap)
        full_in = max(0, int((cap - est) / rate))

    return {
        "name": c.get("name", "?"),
        "guid": guid,
        "level": level,
        "class": cls,
        "race": race,
        "xp": xp,
        "max_xp": max_xp,
        "xp_pct": pct(xp, max_xp),
        "rest_xp": rest,
        "rest_pct": pct(rest, max_xp),              # % of the level; cap is 150
        "rest_xp_est": int(est),
        "rest_pct_est": pct(est, max_xp),
        "rest_over_cap": bool(max_xp) and rest > cap,
        "rest_full_seconds": full_in,
        "rested_logout": resting,
        "copper": c.get("money") or 0,
        "zone": c.get("subZone") or c.get("zone") or "",     # the GUI's Parked
        "parent_zone": c.get("zone") or "",
        "subzone": c.get("subZone") or "",
        "zone_at": c.get("lastUpdate") or 0 if online else int(logout),
        "parked": parked(c.get("subZone"), c.get("zone")),
        "bind": c.get("bindLocation") or "",
        "played": c.get("played") or 0,
        "online": online,
        "logout": int(logout),
        "offline_seconds": int(offline),
    }


def observations(table, records, label, with_spells):
    """A row for everybody in DataStore's files."""
    keys, rows = records
    ids = guids(table)
    books = spellbooks(table) if with_spells else None
    played = companion_played(table, label)
    now = time.time()
    out = []
    for number, c in zip(keys, rows):
        base = c.get("BaseInfo") or 0
        out.append(observation(
            dict(c, played=max(c.get("played") or 0, played.get(label(c.get("name", "")), 0))), level=bits(base, 0, 7), cls=CLASSES.get(bits(base, 7, 4), "class %d" % bits(base, 7, 4)),
            race=RACES.get(bits(base, 11, 7), "race %d" % bits(base, 11, 7)), resting=bool(bits(base, 21, 1)),
            guid=ids.get(number), now=now))
        if books is not None:
            out[-1]["known_spells"] = books.get(number)
    return out
