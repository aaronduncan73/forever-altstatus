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

from forever_altstatus.saved import characters, roster
from forever_altstatus.saved.reader import FolderReader, Unusable

CLASSES, RACES, REST_CAP = characters.CLASSES, characters.RACES, characters.REST_CAP
bits, parked, pct = characters.bits, characters.parked, characters.pct
MAX_LEVEL, ONLINE_TIMESTAMP = characters.MAX_LEVEL, characters.ONLINE_TIMESTAMP
REST_PER_8H, EIGHT_HOURS = characters.REST_PER_8H, characters.EIGHT_HOURS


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


shared_first_names = roster.shared_first_names


def set_roster(full_names):
    """Note which first names more than one character has."""
    local = _LOCAL_FIRST.get()
    roster = _SHARED_FIRST if local is None else local
    roster.clear()
    roster.update(shared_first_names(full_names))


def label(name, shared=None):
    """Use the full name where two characters share a first name."""
    if shared is None:
        shared = _LOCAL_FIRST.get()
    return roster.label(name, _SHARED_FIRST if shared is None else shared)


def quest_completions(data, *, label=label):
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


def completion_history(questie, companion, *, label=label):
    """Per-character union and source counts. Missing means no evidence."""
    done = quest_completions(questie, label=label)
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


def _sv_table(sv_dir, filename):
    return FolderReader(sv_dir, luasv.load).table(filename)


def _companion_played(sv_dir):
    return characters.companion_played(lambda name: _sv_table(sv_dir, name), label)


def _guids(sv_dir):
    return characters.guids(lambda name: _sv_table(sv_dir, name))


def _spellbooks(sv_dir):
    return characters.spellbooks(lambda name: _sv_table(sv_dir, name))


def read_folder(reader, *, with_spells=False):
    filename = "DataStore_Characters.lua"
    path = os.path.join(reader, filename)
    if reader.observe(filename) is None:
        raise Unusable("Not found: %s\nPass --sv with your SavedVariables folder." % path)
    info = reader.table(filename).get("DataStore_Characters_Info")
    if not info:
        raise Unusable("No DataStore_Characters_Info in %s - is Altoholic installed?" % path)
    records = characters.records(info)
    local = roster.for_names(c["name"] for c in records[1])
    return characters.observations(reader.table, records, local, with_spells), local


def read(sv_dir, *, with_spells=False):
    reader = FolderReader(sv_dir, luasv.load)
    result, _ = read_folder(reader, with_spells=with_spells)
    reader.manifest.verify()
    set_roster(row["name"] for row in result)
    return result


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

    try:
        rows = read(args.sv)
    except Unusable as problem:
        raise SystemExit(str(problem)) from problem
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
