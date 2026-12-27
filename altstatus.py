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
import argparse
import datetime as dt
import fnmatch
import json
import os
import sys

from forever_altstatus.saved.reader import Unusable
from forever_altstatus.wording import plural
from forever_app.start.gamefolder import DEFAULT_SV, require_sv
from forever_app.saved.charread import REST_CAP, dur, money, read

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
    totals[0] = ("TOTAL (%s)" % plural(len(rows), "character"), None)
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


def options():
    """What can be typed after the program's name."""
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
    mode.add_argument("--example", action="store_true",
                      help="open the window on made-up characters, to look around")
    mode.add_argument("--csv", action="store_true")
    mode.add_argument("--json", action="store_true")
    return ap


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

    args = options().parse_args()
    table = args.table or args.csv or args.json or args.no_color or args.classes or \
        args.name or args.sort is not None or args.min_level is not None
    if args.gui or args.example or not table:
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
