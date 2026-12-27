"""Export only personally gathered Forever nodes, without running any Lua."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__" or not __package__:
    sys.path.insert(0, str(ROOT))

from forever_app.saved import luasv  # noqa: E402
from forever_app.maps.outdoor import ZONES  # noqa: E402

FORMAT = "forever-gathers-v1"
KINDS = {"herb": "h", "mining": "m", "skin": "s"}
LIMIT = 32 * 1024 * 1024


def catalogue(snapshot):
    """Only allow names already published for this kind, never free text."""
    names = {(row[0], row[3]) for rows in snapshot["maps"].values() for row in rows}
    names.update((k, name) for k, table in snapshot["requirements"].items() for name in table)
    return {(k, name.casefold()): name for k, name in names if k in KINDS.values()}


def contents(path):
    with path.open("rb") as source:
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Input exceeds 32 MiB")
    return raw.decode("utf-8-sig")


def own(path, names):
    """Coordinates in SavedVariables are fractions. Only c > 0 means gathered."""
    try:
        db = luasv.load(contents(path)).get("VoidGatherDB")
    except (ValueError, TypeError, OverflowError, RecursionError, IndexError):
        # Parser errors can contain private SavedVariables text.
        raise ValueError("Cannot parse VoidGather SavedVariables") from None
    if not isinstance(db, dict) or not isinstance(db.get("nodes"), dict):
        raise ValueError("Expected VoidGatherDB.nodes from the Forever client")
    stats = Counter()
    rows = set()
    for mid, entries in db["nodes"].items():
        if not isinstance(entries, dict):
            stats["bad table"] += 1
            continue
        for node in entries.values():
            if type(mid) is not int or mid not in ZONES:
                stats["unsupported map"] += 1
                continue
            if not isinstance(node, dict) or type(node.get("c")) is not int or node["c"] < 1 or any(
                    key in node for key in ("by", "f", "seed")):
                stats["no personal gather"] += 1
                continue
            k, name = node.get("k"), node.get("n")
            kind = KINDS.get(k) if isinstance(k, str) else None
            canonical = names.get((kind, name.strip().casefold())) if isinstance(name, str) else None
            if not canonical:
                stats["unknown resource"] += 1
                continue
            xy = node.get("x"), node.get("y")
            if not all(type(v) in (int, float) and 0 <= v <= 1 for v in xy):
                stats["bad coordinates"] += 1
                continue
            x, y = (min(9999, round(v * 10000)) for v in xy)
            if not (x or y):
                stats["bad coordinates"] += 1
                continue
            rows.add((mid, kind, x, y, canonical))
    return sorted(rows), stats


def write_new(path, text):
    """Exclusive creation prevents overwriting a game file or previous review."""
    if path.resolve().is_relative_to(ROOT / "data"):
        raise ValueError("Keep exports and review files outside the release data directory")
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def export(path, output):
    snapshot = json.loads(contents(ROOT / "data" / "voidgather" / "nodes.json"))
    rows, stats = own(path, catalogue(snapshot))
    if not rows:
        raise ValueError("No eligible personal gathers. Skipped " + str(dict(stats)))
    text = json.dumps({"format": FORMAT, "spots": rows}, ensure_ascii=False, sort_keys=True) + "\n"
    write_new(output, text)
    print(f"Exported {len(rows)} distinct gathers. Skipped {dict(stats)}")
    print("Inspect the JSON and share only that file if you agree to redistribution.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved", type=Path, help="Your own _forever_ VoidGather.lua SavedVariables")
    parser.add_argument("output", type=Path, help="New JSON file outside the game folder")
    args = parser.parse_args()
    try:
        export(args.saved, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else "Check input and use a new output path")
