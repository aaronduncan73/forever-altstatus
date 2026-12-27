"""Review shared walks, and build the ones that come with the program.

    make_journeys.py add FILE.maproutes.json ...    put a player's file up for review
    make_journeys.py list
    make_journeys.py approve ID --confirm-redistribution
    make_journeys.py reject ID | recheck ID         leave it out; `recheck` when it may have changed
    make_journeys.py --check                        the built file matches the approvals

Only what is approved here reaches the program, whatever else is on this computer. An approval
is for one revision: a changed record waits beside the approved one until it is approved too.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forever_app.maps import bundledjourneys  # noqa: E402
from forever_app.maps import journeyshare  # noqa: E402
from forever_app.program import safefile  # noqa: E402
from forever_app.maps import travel  # noqa: E402
from forever_altstatus.journeys import exchange  # noqa: E402

FORMAT = "forever-altstatus.journey-review"
LEDGER = Path(__file__).with_name("journeys_review.json")
OUTPUT = ROOT / "data/journeys/journeys.json"
DRAFT, TESTED, APPROVED, RECHECK, REJECTED = STATES = (
    "Draft", "Field-tested", "Approved for release", "Needs recheck", "Rejected")


def document(records):
    """An exchange document of [(kind, plain record with its zone)], or None when there are none."""
    if not records:
        return None
    doc = dict(format=exchange.FORMAT, version=2, units=exchange.UNITS, licence=exchange.LICENCE,
               hazards=[], journeys=[r for k, r in records if k == exchange.JOURNEYS])
    paths = [r for k, r in records if k == exchange.PATHS]
    return {**doc, "paths": paths} if paths else doc


def valid(path):
    data = safefile.read_object(Path(path))
    if set(data) != {"format", "records"} or data["format"] != FORMAT or not isinstance(data["records"], list):
        raise ValueError("Unknown review file")
    seen = set()
    for row in data["records"]:
        if not isinstance(row, dict) or set(row) - {"waiting"} != {"kind", "state", "record"} or row["state"] not in STATES:
            raise ValueError("Unknown review record")
        for record in filter(None, (row["record"], row.get("waiting"))):
            bundledjourneys.check(document([(row["kind"], record)]))
        key = row["kind"], row["record"]["id"]
        if key in seen:
            raise ValueError("Repeated record " + key[1])
        seen.add(key)
    return data


def load(ledger):
    return valid(ledger)["records"] if ledger.exists() else []


def store(ledger, rows):
    rows = sorted(rows, key=lambda r: (r["kind"], r["record"]["id"]))
    fresh = ledger.with_suffix(".new")
    try:
        fresh.write_text(json.dumps({"format": FORMAT, "records": rows}, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8", newline="\n")
        valid(fresh)
        fresh.replace(ledger)
    finally:
        fresh.unlink(missing_ok=True)


def first_state(kind, record):
    """A path is always a recorded walk. A journey says so itself."""
    return TESTED if kind == exchange.PATHS or record.get("walked") else DRAFT


def add(ledger, paths):
    """Put every record of the files up for review. All or nothing. -> what happened to each."""
    rows, said = load(ledger), []
    for path in paths:
        doc = json.loads(journeyshare.encode(exchange_doc(path)))
        for kind in (exchange.JOURNEYS, exchange.PATHS):
            for record in doc.get(kind, ()):
                said.append(f"{record['id']}  {record['name']}: {offer(rows, kind, record)}")
    store(ledger, rows)
    return said


def exchange_doc(path):
    """The checked records of a player's file. Hazards are someone's opinion, so they stay out."""
    found = journeyshare.read(path)
    records = [(kind, {"zone": exchange.zone(item, travel.zone_at), **exchange.plain(item)})
               for kind in (exchange.JOURNEYS, exchange.PATHS) for item in getattr(found, kind)]
    doc = document(records)
    if doc is None:
        raise ValueError(f"{Path(path).name} has no journeys or paths")
    bundledjourneys.check(doc)          # credited and free to pass on
    return doc


def offer(rows, kind, record):
    row = next((r for r in rows if (r["kind"], r["record"]["id"]) == (kind, record["id"])), None)
    if row is None:
        rows.append(dict(kind=kind, state=first_state(kind, record), record=record))
        return rows[-1]["state"]
    if record == row["record"]:
        return "already here, " + row["state"]
    if row["state"] == APPROVED:
        row["waiting"] = record
        return "changed since it was approved. The approved one stays until you approve this"
    row.update(record=record, state=first_state(kind, record))
    return "replaced, " + row["state"]


def decide(ledger, id, state, confirmed=False):
    rows = load(ledger)
    row = next((r for r in rows if r["record"]["id"] == id), None)
    if row is None:
        raise ValueError("No record " + id)
    if state == APPROVED:
        record = row.get("waiting") or row["record"]
        if first_state(row["kind"], record) != TESTED:
            raise ValueError("Nobody has walked this one yet. Only a recorded walk can be approved")
        if not confirmed:
            raise ValueError("Add --confirm-redistribution once you have checked the record, its credit and permission")
        row["record"] = record
        row.pop("waiting", None)
    elif state == REJECTED and row.pop("waiting", None):
        state = row["state"]            # turns down the change, not the approved one
    row["state"] = state
    store(ledger, rows)


def built(ledger):
    """The bytes of the file that ships, or None when nothing is approved."""
    doc = document([(r["kind"], r["record"]) for r in load(ledger) if r["state"] == APPROVED])
    if doc is None:
        return None
    bundledjourneys.check(doc)
    return journeyshare.encode(doc)


def build(ledger, output):
    data = built(ledger)
    if data is None:
        output.unlink(missing_ok=True)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)


def check(ledger, output):
    if (output.read_bytes().replace(b"\r\n", b"\n") if output.exists() else None) != built(ledger):
        raise ValueError("The built journeys differ from the approvals. Run an approve or reject again")


def main(argv=None, ledger=LEDGER, output=OUTPUT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=("add", "list", "approve", "reject", "recheck"))
    parser.add_argument("items", nargs="*")
    parser.add_argument("--confirm-redistribution", action="store_true", dest="confirm")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.check:
            check(ledger, output)
            print(sum(r["state"] == APPROVED for r in load(ledger)), "approved journeys and paths checked")
        elif args.action == "add":
            print("\n".join(add(ledger, args.items)))
        elif args.action == "list":
            for r in load(ledger):
                print(r["record"]["id"], r["state"] + (" (a change is waiting)" if "waiting" in r else ""), r["record"]["name"])
        elif args.action and args.items:
            for id in args.items:
                decide(ledger, id, dict(approve=APPROVED, reject=REJECTED, recheck=RECHECK)[args.action], args.confirm)
            build(ledger, output)
        else:
            parser.error("Nothing to do")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
