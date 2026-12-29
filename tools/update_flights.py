"""Compare the flight times in use with an installed InFlight addon, and store the better ones.

    python tools/update_flights.py ADDONS            show what would change
    python tools/update_flights.py ADDONS --update   store it in flight-times.json beside the program
    python tools/update_flights.py --validate        check the stored file
    python tools/update_flights.py --undo            go back to the file before the last update
    python tools/update_flights.py ADDONS --latest   also ask GitHub for the newest InFlight

--saved names InFlight.lua in SavedVariables, for your own measured flights. The stored file is
private to this computer and is never part of a release.
"""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.maps import flightshare, flighttimes, travel

TAGS = "https://api.github.com/repos/LudiusMaximus/InFlight/tags?per_page=1"


def latest():
    with urlopen(Request(TAGS, headers={"User-Agent": "flight-times"}), timeout=15) as answer:
        return json.loads(answer.read(100_000))[0]["name"]


def show(report, choices, om):
    print(f"InFlight {report.version}  sha256 {report.digest[:16]}")
    print(f"{report.agree} agree with a measured time. {report.longer} cross several flight points and are not used. "
          f"{report.unknown} use unknown flight points. {report.rejected} were rejected.")
    for row in report.rows:
        used = choices.get(row.key, row.advice == flighttimes.USE)
        a, b = (om.nodes[n][0] for n in (row.start, row.end))
        print(f"  {'use ' if used else 'keep'} {row.key:>12}  {a} -> {b}: {row.current:.0f} s -> {row.seconds:.0f} s"
              f"  ({row.source}. {row.reason})")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("addons", nargs="?", type=Path)
    parser.add_argument("--saved", type=Path)
    for flag in ("--update", "--validate", "--undo", "--latest"):
        parser.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.undo:
        flighttimes.undo()
        print("Went back to the previous flight times.")
    if args.validate:
        print(len(flighttimes.valid(flighttimes.PATH)["times"]), "stored times are valid.")
    if not args.addons:
        return None if args.undo or args.validate else parser.error("Give the AddOns folder.")
    om = travel.OpenMap(args.addons)
    report = flighttimes.check(om, args.addons / "InFlight", args.saved,
                               others=flightshare.together(flightshare.SWAP.load()[1]))
    choices = flighttimes.stored()["choices"]
    show(report, choices, om)
    if args.latest:
        print("Newest InFlight:", latest())
    if args.update:
        print("Stored." if flighttimes.save(report, choices) else "Already up to date.")


if __name__ == "__main__":
    main()
