"""Validate notes and regenerate the tiny main-branch delivery descriptor."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.quests import questnotes as q  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    book = q.read(q.BUNDLE)
    previous = q.metadata(q.DELIVERY.read_bytes())
    info = dict(previous, version=book["version"], sha256=hashlib.sha256(q.encode(book)).hexdigest())
    if info["version"] < previous["version"] or (info != previous and info["version"] == previous["version"]):
        parser.error("Raise the published version when changing notes.")
    if args.check and info != previous:
        parser.error("Run tools/make_questnotes.py before committing.")
    if not args.check:
        data = (json.dumps(info, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        q.metadata(data)
        q.atomic_write(q.DELIVERY, data)
    print(f"Quest notes v{info['version']} - {len(book['notes'])} entries")


if __name__ == "__main__":
    main()
