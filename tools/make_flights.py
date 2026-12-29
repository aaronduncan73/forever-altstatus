"""Review flight times that players shared, and build the ones that come with the program.

    make_flights.py add FILE.flights.json ...       put a player's file up for review
    make_flights.py list
    make_flights.py approve KEY --confirm-redistribution
    make_flights.py reject KEY                      leave it out, also after it was approved
    make_flights.py --check                         the built file matches the approvals

Only what is approved here reaches the program, whatever else is on this computer. A file needs a credit
and permission to pass it on. When a player sends a flight again, it waits for a new approval.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forever_app.maps import bundledflights, flightshare, travel  # noqa: E402
from forever_altstatus.journeys import exchange  # noqa: E402

LEDGER = Path(__file__).with_name("flights_review.json")
OUTPUT = bundledflights.PATH
WAITING, APPROVED, REJECTED = STATES = "Waiting", "Approved for release", "Rejected"


def key(record):
    return "%d:%d:%d:%s" % (*record.route, record.sender[:8])


def load(ledger):
    """{key: [state, record]}"""
    if not ledger.exists():
        return {}
    out = {}
    for row in json.loads(ledger.read_text(encoding="utf-8")):
        found, = flightshare.SWAP.unpack(row["file"])
        if row["state"] not in STATES or not found.by or not found.reuse or key(found) in out:
            raise ValueError("Invalid review of " + key(found))
        out[key(found)] = [row["state"], found]
    return out


def store(ledger, rows):
    data = [dict(state=state, file=flightshare.SWAP.pack([r], r.sender, r.by, True)) for _, (state, r) in sorted(rows.items())]
    ledger.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def add(ledger, paths):
    """All or nothing. -> what happened to each flight."""
    rows, said, om = load(ledger), [], travel.OpenMap(None)
    for path in paths:
        for record in flightshare.SWAP.read(path):
            if not record.by or not record.reuse:
                raise ValueError(f"{Path(path).name} has no credit, or no permission to pass it on")
            if flightshare.direct(om, record.route) is None or not flightshare.usual(om, record):
                said.append(key(record) + ": left out, no such flight or an unusual speed")
            elif rows.get(key(record), [None, None])[1] == record:
                said.append(key(record) + ": already here")
            else:
                rows[key(record)] = [WAITING, record]
                said.append(key(record) + ": " + WAITING)
    store(ledger, rows)
    return said


def decide(ledger, name, state, confirmed=False):
    rows = load(ledger)
    if name not in rows:
        raise ValueError("No flight " + name)
    if state == APPROVED and not confirmed:
        raise ValueError("Add --confirm-redistribution once you have checked the flight, its credit and permission")
    rows[name][0] = state
    store(ledger, rows)


def built(ledger):
    """The bytes of the file that ships, or None when nothing is approved."""
    routes = defaultdict(list)
    for state, record in load(ledger).values():
        if state == APPROVED:
            routes[record.route].append(record)
    if not routes:
        return None
    rows = []
    for (side, start, end), found in sorted(routes.items()):
        seconds, _ = flightshare.together(found)[side, start, end]
        rows.append({"side": side, "from": start, "to": end, "seconds": seconds,
                     "flights": sum(len(r.samples) for r in found), "by": sorted({r.by for r in found})})
    doc = dict(format=bundledflights.FORMAT, licence=exchange.LICENCE, flights=rows)
    bundledflights.check(doc)
    return (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def build(ledger, output):
    data = built(ledger)
    if data is None:
        output.unlink(missing_ok=True)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)


def check(ledger, output):
    if (output.read_bytes().replace(b"\r\n", b"\n") if output.exists() else None) != built(ledger):
        raise ValueError("The built flight times differ from the approvals. Run an approve or reject again")


def main(argv=None, ledger=LEDGER, output=OUTPUT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=("add", "list", "approve", "reject"))
    parser.add_argument("items", nargs="*")
    parser.add_argument("--confirm-redistribution", action="store_true", dest="confirm")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.check:
            check(ledger, output)
            print(sum(state == APPROVED for state, _ in load(ledger).values()), "approved flight times checked")
        elif args.action == "list":
            for name, (state, r) in load(ledger).items():
                print(name, state, r.seconds, "s", len(r.samples), "flights", r.month, "by", r.by)
        elif args.action and args.items:
            if args.action == "add":
                print("\n".join(add(ledger, args.items)))
            else:
                for name in args.items:
                    decide(ledger, name, dict(approve=APPROVED, reject=REJECTED)[args.action], args.confirm)
            build(ledger, output)
        else:
            parser.error("Nothing to do")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
