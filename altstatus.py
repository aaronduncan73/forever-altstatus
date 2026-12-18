#!/usr/bin/env python3
"""Read DataStore's SavedVariables and report every character's state offline.

DataStore (installed with Altoholic) writes one record per character at logout,
so this needs no running game and no logging in. Fields come from
DataStore_Characters_Info in DataStore_Characters.lua.

    python altstatus.py                  # the window (as the .exe opens it)
    python altstatus.py --table          # table, highest level first
    python altstatus.py --sort rest      # most rested first (any table option
                                         # means the table)
    python altstatus.py --sort logout    # newest logout last
    python altstatus.py price linen      # Auctionator prices (ahprice.py)
    python altstatus.py --csv            # for a spreadsheet
    python altstatus.py --json
    python altstatus.py --sv "D:\\...\\SavedVariables"
    python altstatus.py --min-level 10 --class mage --class rogue
    python altstatus.py --name "thor*"      # wildcards, any case
    python altstatus.py --no-color

Rest XP is a snapshot taken at logout. Rest keeps accruing while a character is
parked, so the "est." column projects it forward from the logout timestamp at
the vanilla rates: 5% of a level per 8 hours when logged out rested (in an inn
or city), a quarter of that otherwise, capped at 150% of the level. It is an
estimate; the stored figure is the only measured one. The cap was confirmed
in game (GetXPExhaustion = 600 at UnitXPMax = 400), so a stored figure above it
is a DataStore quirk and the estimate is clamped to the real cap.

Percentages are of the current level, the way the game counts rested: a full
level of rest is 100%, the cap is 150%.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import safefile
import argparse
import datetime as dt
import fnmatch
import glob
import json
import os
import sys
import time

# Beside the scripts, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)
import luasv                                    # noqa: E402  (same folder)

SV_FILE = os.path.join(HERE, "sv-path.txt")         # optional, one line
SETTINGS_FILE = os.path.join(HERE, "altstatus-settings.json")   # the window's
WOW_FOLDERS = ("World of Warcraft",
               os.path.join("Program Files (x86)", "World of Warcraft"),
               os.path.join("Program Files", "World of Warcraft"),
               os.path.join("Games", "World of Warcraft"),
               os.path.join("Blizzard", "World of Warcraft"))


def _accounts(wow):
    """SavedVariables folders under <wow>\\_forever_ that DataStore has written."""
    return glob.glob(os.path.join(wow, "_forever_", "WTF", "Account", "*",
                                  "SavedVariables", "DataStore_Characters.lua"))


def _registry_wow():
    """The WoW folder Battle.net recorded, or None (Windows only)."""
    try:
        import winreg
    except ImportError:
        return None
    for key in (r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft",
                r"SOFTWARE\Blizzard Entertainment\World of Warcraft"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                path = winreg.QueryValueEx(k, "InstallPath")[0]
        except OSError:
            continue
        # InstallPath points at a flavour folder such as ...\_retail_\
        path = os.path.normpath(path)
        if os.path.basename(path).startswith("_"):
            path = os.path.dirname(path)
        return path
    return None


def account_folders(sv_dir):
    """[(account, SavedVariables folder)] for every account beside sv_dir
    that DataStore has written, sorted by name."""
    if not sv_dir:
        return []
    account_root = os.path.dirname(os.path.dirname(os.path.normpath(sv_dir)))
    hits = glob.glob(os.path.join(account_root, "*", "SavedVariables",
                                  "DataStore_Characters.lua"))
    return sorted(((os.path.basename(os.path.dirname(os.path.dirname(h))),
                    os.path.dirname(h)) for h in hits), key=lambda a: a[0].lower())


def resolve_sv(path):
    r"""Turn any folder someone picks into SavedVariables folders.

    Accepts the WoW folder, _forever_, WTF, WTF\Account, an account folder or
    SavedVariables itself. -> [SavedVariables folders DataStore has written],
    most recently written first (empty if none)."""
    if not path:
        return []
    path = os.path.normpath(path.strip().strip('"'))
    patterns = [
        ("DataStore_Characters.lua",),
        ("SavedVariables", "DataStore_Characters.lua"),
        ("*", "SavedVariables", "DataStore_Characters.lua"),
        ("Account", "*", "SavedVariables", "DataStore_Characters.lua"),
        ("WTF", "Account", "*", "SavedVariables", "DataStore_Characters.lua"),
        ("_forever_", "WTF", "Account", "*", "SavedVariables", "DataStore_Characters.lua"),
    ]
    hits = []
    for parts in patterns:
        hits = glob.glob(os.path.join(glob.escape(path), *parts))
        if hits:
            break
    hits.sort(key=os.path.getmtime, reverse=True)
    return [os.path.dirname(h) for h in hits]


def _saved_choice():
    """The folder picked in the window (Data > Choose WoW folder), or None."""
    try:
        value = safefile.load(SETTINGS_FILE).get("sv_path")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value.strip() else None


def _default_sv():
    r"""Find the SavedVariables folder, so no account name or drive letter is
    baked in. In order:
      1. the ALTSTATUS_SV environment variable
      2. the folder picked in the window (altstatus-settings.json), then
         sv-path.txt beside this script (Get-AltStatus.ps1 -Sv ... -Remember)
      3. a World of Warcraft folder this script sits inside
      4. the install folder Battle.net recorded in the registry
      5. <drive>:\World of Warcraft and the other usual places, every drive
    The WoW folder holds _forever_\WTF\Account\<ACCOUNT>\SavedVariables. With
    several accounts, the one whose DataStore_Characters.lua was written most
    recently wins. Returns None if nothing is found."""
    env = os.environ.get("ALTSTATUS_SV", "").strip().strip('"')
    if env:
        return env
    picked = _saved_choice()
    if picked:
        return picked
    try:
        with open(SV_FILE, encoding="utf-8-sig") as fh:
            saved = fh.readline().strip().strip('"')
        if saved:
            return saved
    except OSError:
        pass

    candidates = []
    folder = HERE
    while True:
        candidates.append(folder)
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    reg = _registry_wow()
    if reg:
        candidates.append(reg)
    if os.name == "nt":
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = letter + ":\\"
            if os.path.exists(drive):
                candidates.extend(os.path.join(drive, f) for f in WOW_FOLDERS)

    for wow in candidates:
        hits = _accounts(wow)
        if hits:
            return os.path.dirname(max(hits, key=os.path.getmtime))
    return None


def require_sv(sv_dir):
    """Stop with directions if the SavedVariables folder can't be used."""
    if not sv_dir:
        raise SystemExit(
            "Couldn't find WoW Forever's SavedVariables folder. Point at it once with\n"
            "  .\\Get-AltStatus.ps1 -Sv '<WoW>\\_forever_\\WTF\\Account\\<ACCOUNT>\\SavedVariables' -Remember\n"
            "(or set ALTSTATUS_SV, or put the path in sv-path.txt beside the scripts).\n"
            "In the Forever Alt Status window, Data > Choose WoW folder... does the same.")
    if not os.path.exists(os.path.join(sv_dir, "DataStore_Characters.lua")):
        raise SystemExit(
            "No DataStore_Characters.lua in %s\n"
            "Is Altoholic (DataStore) installed, and has each character logged out once since?"
            % sv_dir)
    return sv_dir


DEFAULT_SV = _default_sv()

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


# Every sort returns a tuple so ties fall back to the name and the table is
# stable whichever column you pick. A leading minus means "biggest first".
SORTS = {
    "level":   lambda r: (-r["level"], r["name"].lower()),
    "name":    lambda r: (r["name"].lower(),),
    "class":   lambda r: (r["class"], -r["level"], r["name"].lower()),
    "gold":    lambda r: (-r["copper"], r["name"].lower()),
    "rest":    lambda r: (-(r["rest_pct_est"] or 0), r["name"].lower()),
    "xp":      lambda r: (-(r["xp_pct"] or 0), r["name"].lower()),
    "played":  lambda r: (-r["played"], r["name"].lower()),
    "offline": lambda r: (-r["offline_seconds"], r["name"].lower()),
    "logout":  lambda r: (r["logout"], r["name"].lower()),
    # soonest to cap first; max-level characters (nothing to fill) last
    "full":    lambda r: (r["rest_full_seconds"] is None, r["rest_full_seconds"] or 0,
                          r["name"].lower()),
}


def bits(value, start, count):
    return (value >> start) & ((1 << count) - 1)


def money(copper):
    g, rem = divmod(int(copper), 10000)
    s, c = divmod(rem, 100)
    return "%dg %02ds %02dc" % (g, s, c)


def dur(seconds):
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return "%dd %dh" % (d, h)
    if h:
        return "%dh %dm" % (h, m)
    return "%dm" % m


def parked(subzone, zone):
    """'Razor Hill, Durotar', or whichever half exists."""
    parts = [p for p in (subzone, zone) if p]
    if len(parts) == 2 and parts[0] == parts[1]:
        parts = parts[:1]
    return ", ".join(parts)


def pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else None


# Characters are known by their first name, unless two share it: then by
# their full name ("Ada North" and "Ada South"), so neither overwrites the
# other. read() sets which first names are shared.
_SHARED_FIRST = set()
_LOCAL_FIRST = ContextVar("account_roster", default=None)


@contextmanager
def local_roster(names=()):
    """Give a single-account reader private short names, including on the F5 worker."""
    token = _LOCAL_FIRST.set(shared_first_names(names))
    try:
        yield
    finally:
        _LOCAL_FIRST.reset(token)


def shared_first_names(full_names):
    """First names shared by more than one distinct character name."""
    seen = {}
    for name in full_names:
        base = str(name).split("-")[0].strip()
        seen.setdefault(base.split(" ")[0], set()).add(base)
    return {first for first, fulls in seen.items() if len(fulls) > 1}


def set_roster(full_names):
    """Note which first names more than one character has."""
    local = _LOCAL_FIRST.get()
    roster = _SHARED_FIRST if local is None else local
    roster.clear()
    roster.update(shared_first_names(full_names))


def label(name, shared=None):
    """Use the full name where two characters share a first name."""
    base = str(name).split("-")[0].strip()
    first = base.split(" ")[0]
    if shared is None:
        shared = _LOCAL_FIRST.get()
    if shared is None:
        shared = _SHARED_FIRST
    return base if first in shared and " " in base else first


def quest_completions(data):
    """Completed quests in the current reader's character namespace."""
    out = {}
    chars = ((data.get("QuestieConfig") or {}).get("char")) or {}
    for key, c in chars.items():
        if not isinstance(c, dict) or not isinstance(c.get("complete"), dict):
            continue
        who = label(str(key).split(" - ")[0])
        out[who] = {int(q) for q, v in c["complete"].items()
                    if v and str(q).lstrip("-").isdigit()}
    return out


def completion_history(questie, companion):
    """Per-character union and source counts. Missing means no evidence."""
    done = quest_completions(questie)
    counts = {name: {"Questie": len(ids)} for name, ids in done.items()}
    chars = companion.get("chars") or {}
    for key, row in (chars.items() if isinstance(chars, dict) else ()):
        values = row.get("completed") if isinstance(row, dict) else None
        if isinstance(values, dict):  # luasv decodes dense Lua arrays as 1-based maps
            values = [k if v is True else v for k, v in values.items()]
        if not isinstance(values, list):
            continue
        ids = {q for q in values if type(q) is int and 0 < q <= 2147483647}
        if ids:
            who = label(key)
            counts.setdefault(who, {})["Companion"] = len(ids)
            done.setdefault(who, set()).update(ids)
    return done, counts


# altdata points this at its own reader, which parses each file once per
# refresh however many readers ask for it.
LOAD = None


def _sv_table(sv_dir, filename):
    """One saved-variables file as a table ({} if it isn't there)."""
    if LOAD is not None:
        return LOAD(sv_dir, filename)
    path = os.path.join(sv_dir, filename)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        return luasv.load(fh.read())


def _companion_played(sv_dir):
    """{first name: seconds played} from the Forever Alt Status addon, which
    also adds the time since /played when you log out (DataStore keeps the
    figure from the last /played, so it lags by that session)."""
    try:
        db = _sv_table(sv_dir, "ForeverAltStatus.lua").get("ForeverAltStatusDB") or {}
    except Exception:                    # missing, or caught half-written
        return {}
    out = {}
    for name, c in (db.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("played"), (int, float)):
            out[label(name)] = c["played"]
    return out


def _guids(sv_dir):
    """{DataStore character number: player GUID}. DataStore numbers every
    character the same way in all its files (DataStore_CharacterIDs.Set maps
    names to numbers); DataStore_CharacterGUIDs is indexed by that number."""
    try:
        raw = _sv_table(sv_dir, "DataStore.lua").get("DataStore_CharacterGUIDs")
    except (OSError, ValueError):
        return {}
    if isinstance(raw, list):
        raw = dict(enumerate(raw, 1))
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, str) and v.startswith("Player-")}


def _spellbooks(sv_dir):
    """DataStore character number -> learned spell IDs, absent if unobserved."""
    try:
        raw = _sv_table(sv_dir, "DataStore_Spells.lua").get("DataStore_Spells_Characters")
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


def read(sv_dir, *, with_spells=False):
    path = os.path.join(sv_dir, "DataStore_Characters.lua")
    if not os.path.exists(path):
        raise SystemExit("Not found: %s\nPass --sv with your SavedVariables folder." % path)
    data = _sv_table(sv_dir, "DataStore_Characters.lua")
    info = data.get("DataStore_Characters_Info")
    if not info:
        raise SystemExit("No DataStore_Characters_Info in %s - is Altoholic installed?" % path)
    if isinstance(info, dict):
        keys = sorted(info, key=str)
        rows = [info[k] for k in keys]
    else:
        keys = list(range(1, len(info) + 1))
        rows = list(info)
    guids = _guids(sv_dir)
    books = _spellbooks(sv_dir) if with_spells else {}

    set_roster(c.get("name", "?") for c in rows)
    played = _companion_played(sv_dir)
    now = time.time()
    out = []
    for number, c in zip(keys, rows):
        base = c.get("BaseInfo") or 0
        level = bits(base, 0, 7)
        xp = c.get("XP") or 0
        max_xp = c.get("maxXP") or 0
        rest = c.get("restXP") or 0
        logout = c.get("lastLogoutTimestamp") or c.get("lastUpdate") or 0
        online = logout >= ONLINE_TIMESTAMP
        if online:
            logout = now                 # sorts as the most recent
        resting = bool(bits(base, 21, 1))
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

        out.append({
            "name": c.get("name", "?"),
            "guid": guids.get(number),
            "level": level,
            "class": CLASSES.get(bits(base, 7, 4), "class %d" % bits(base, 7, 4)),
            "race": RACES.get(bits(base, 11, 7), "race %d" % bits(base, 11, 7)),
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
            "played": max(c.get("played") or 0,
                          played.get(label(c.get("name", "")), 0)),
            "online": online,
            "logout": int(logout),
            "offline_seconds": int(offline),
        })
        if with_spells:
            out[-1]["known_spells"] = books.get(number)
    return out


GREEN, YELLOW, CYAN, DIM, RESET = "\033[32m", "\033[33m", "\033[36m", "\033[2m", "\033[0m"


def use_color(disabled):
    """Colour only for a real console, and never when NO_COLOR is set."""
    if disabled or os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")          # switches on ANSI handling in the old Windows console
    return True


def full_text(r):
    if r["rest_full_seconds"] is None:
        return "-"
    return "FULL" if r["rest_full_seconds"] == 0 else dur(r["rest_full_seconds"])


def print_table(rows, color=False):
    headers = ("Character", "Lvl", "Class", "XP", "Rested (stored)", "Rested (est.)",
               "Full in", "Gold", "Played", "Offline", "Parked")
    GOLD, PLAYED = 7, 8                       # column indexes used by the totals row

    # Each cell is (text, colour). Colour is added after padding so the ANSI
    # codes don't throw the column widths out.
    lines = []
    for r in rows:
        full = r["rest_full_seconds"] == 0
        if r["max_xp"]:
            xp = "%d/%d %.0f%%" % (r["xp"], r["max_xp"], r["xp_pct"])
            stored = ("%d (%.0f%%)%s" % (r["rest_xp"], r["rest_pct"],
                                         " over cap" if r["rest_over_cap"] else ""),
                      DIM if r["rest_over_cap"] else None)
            est = ("%d (%.0f%%)%s" % (r["rest_xp_est"], r["rest_pct_est"],
                                      "" if r["rested_logout"] else " slow"),
                   None if r["rested_logout"] else YELLOW)
        else:
            xp, stored, est = "-", ("-", None), ("-", None)
        lines.append([
            (r["name"], GREEN if full else None),
            (str(r["level"]), None),
            (r["class"], None),
            (xp, None),
            stored,
            est,
            (full_text(r), GREEN if full else None),
            (money(r["copper"]), None),
            (dur(r["played"]), None),
            ("online", CYAN) if r["online"] else (dur(r["offline_seconds"]), None),
            (r["parked"] or "-", None),
        ])

    totals = [("", None)] * len(headers)
    totals[0] = ("TOTAL (%d characters)" % len(rows), None)
    totals[GOLD] = (money(sum(r["copper"] for r in rows)), None)
    totals[PLAYED] = (dur(sum(r["played"] for r in rows)), None)

    widths = [max(len(h), *(len(l[i][0]) for l in lines + [totals]))
              for i, h in enumerate(headers)]
    # The total label may run past the first columns; that's fine, it is
    # padded to end where the Gold column starts.
    widths[0] = max(len(l[0][0]) for l in lines + [[(headers[0], None)]])

    def render(cells):
        out = []
        for i, (text, colour) in enumerate(cells):
            cell = text if i == len(cells) - 1 else text.ljust(widths[i])
            out.append(colour + cell + RESET if (color and colour) else cell)
        return " ".join(out).rstrip()

    rule = "-" * (sum(widths) + len(widths) - 1)
    print(render([(h, None) for h in headers]))
    print(rule)
    for l in lines:
        print(render(l))
    print(rule)
    gold_col = sum(widths[:GOLD]) + GOLD
    label = totals[0][0].ljust(gold_col - 1) + " "
    rest = render([("", None)] * GOLD + totals[GOLD:])[gold_col:]
    print((label + rest).rstrip())

    print()
    print("Rested is %% of the level; the cap is %d%%. \"slow\" = logged out away from"
          % (REST_CAP * 100))
    print("an inn, so rest accrues at a quarter rate. \"Full in\" = time until capped.")
    if any(r["rest_over_cap"] for r in rows):
        print("\"over cap\" = DataStore recorded more rest than the game allows; the")
        print("character really has the cap (est. column).")
    if any(r["online"] for r in rows):
        print("\"online\" = saved by a /reload or a crash while logged in, so not a logout.")
    offline = [r["logout"] for r in rows if not r["online"]]
    if offline:
        print("Snapshot written at each logout; newest here:  %s"
              % dt.datetime.fromtimestamp(max(offline)).strftime("%a %d %b %Y %H:%M"))


def main():
    # Windows uses the old ANSI code page when output is piped; force UTF-8 so
    # accented character names don't crash --csv/--json or come out garbled.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    # "price ..." is the auction price report (ahprice.py), so the one
    # console program (altstatus-cmdline.exe in the Windows download) does both.
    if sys.argv[1:2] == ["price"]:
        import ahprice
        sys.argv = [sys.argv[0] + " price"] + sys.argv[2:]
        ahprice.main()
        return

    ap = argparse.ArgumentParser(
        description="Every WoW Forever character's state from the addons' saved data. "
                    "With no table options this opens the window; any of --table, --sort, "
                    "--min-level, --class, --name, --no-color, --csv or --json prints a "
                    "table instead.",
        epilog="Auction prices: '%(prog)s price [items] [--top N] [--holdings]' "
               "('%(prog)s price --help' for more).")
    ap.add_argument("--sv", default=DEFAULT_SV,
                    help="SavedVariables folder (default: %(default)s)")
    ap.add_argument("--table", action="store_true",
                    help="print the table (the default sort: level, highest first)")
    ap.add_argument("--sort", choices=sorted(SORTS), default=None,
                    help="column to sort by (default: level, highest first)")
    ap.add_argument("--min-level", type=int, default=None, metavar="N",
                    help="only characters at level N or above")
    ap.add_argument("--class", dest="classes", action="append", metavar="CLASS",
                    help="only this class (any case); repeat for several")
    ap.add_argument("--name", metavar="PATTERN",
                    help="only names matching PATTERN; * and ? wildcards, any case")
    ap.add_argument("--no-color", action="store_true",
                    help="plain text even in a console (NO_COLOR also works)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--gui", action="store_true",
                      help="open the window (what happens without table options)")
    mode.add_argument("--csv", action="store_true")
    mode.add_argument("--json", action="store_true")
    args = ap.parse_args()
    table = args.table or args.csv or args.json or args.no_color or args.classes or \
        args.name or args.sort is not None or args.min_level is not None
    if args.gui or not table:
        import altgui                       # kept separate: it imports tkinter
        # run() asks for the WoW folder when it can't find one.
        altgui.run(args.sv)
        return
    require_sv(args.sv)
    args.sort = args.sort or "level"
    args.min_level = args.min_level or 0

    rows = read(args.sv)
    if not rows:
        raise SystemExit("No characters recorded yet - log each one in and out once.")
    rows = [r for r in rows if r["level"] >= args.min_level]
    if args.classes:
        wanted = {c.lower() for c in args.classes}
        rows = [r for r in rows if r["class"].lower() in wanted]
    if args.name:
        rows = [r for r in rows if fnmatch.fnmatch(r["name"].lower(), args.name.lower())]
    if not rows:
        raise SystemExit("No characters match those filters.")
    rows.sort(key=SORTS[args.sort])

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    elif args.csv:
        import csv
        w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    else:
        print_table(rows, color=use_color(args.no_color))


if __name__ == "__main__":
    main()
