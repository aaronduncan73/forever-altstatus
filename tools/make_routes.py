"""Export one named walk without copying player or strategy metadata."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.dungeons import dungeonshare as share, journal, recommended as rec
from forever_app.saved import addonsource


def export(reader, notes, name, route, credit):
    source = reader.source(name)
    entry = notes[name]
    if source != reader.main_source(name):
        entry = entry["maps"][source]
    if not source or route not in share.variants(entry):
        raise ValueError("Select a named route on the original map")
    local = {"routes": share.variants(entry)[route], "active_route": "Recommended"}
    share.set_smooth(local, share.smooth(entry, route))
    doc = share.pack_route(name, local, reader.floors(name))
    doc["header"] = dict(version=1, source=source, author=credit, floors=rec.signature(reader, name))
    return rec.validate(doc)


def check(folder):
    paths = sorted(folder.glob("*.json"))
    if not paths:
        raise ValueError("No packaged routes")
    for path in paths:
        doc = share.read(path, rec.validate)
        if path.stem != addonsource.picture_slug(doc["dungeon"]):
            raise ValueError("Wrong dungeon filename")
    print(len(paths), "packaged route(s) checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=rec.ROOT)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--dungeon")
    parser.add_argument("--route")
    parser.add_argument("--credit", default="Community walk")
    args = parser.parse_args()
    try:
        if args.check:
            check(args.out)
            return
        if not all((args.journal, args.notes, args.dungeon, args.route)):
            parser.error("Supply --journal, --notes, --dungeon and --route")
        reader = journal.Journal(str(args.journal))
        reader.chosen = {args.dungeon: "journal"}
        notes = json.loads(args.notes.read_text(encoding="utf-8-sig"))
        doc = export(reader, notes, args.dungeon, args.route, args.credit)
        args.out.mkdir(exist_ok=True, parents=True)
        share.write(args.out / (addonsource.picture_slug(args.dungeon) + ".json"), doc, rec.validate)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        parser.error(f"Cannot verify dungeon route ({type(exc).__name__}). Check the map, name and route data.")


if __name__ == "__main__":
    main()
