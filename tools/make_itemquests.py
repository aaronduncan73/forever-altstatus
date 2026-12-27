"""Regenerate from a pinned VoidQuest checkout or check the shipped bytes."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forever_app.quests.itemquests import convert  # noqa: E402

DIGEST = "47f60c652207cecde3ea9d85199e6359149018e6e454fc5b42d36eadf333f6c5"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "data/voidquest/itemquests.json")
    args = parser.parse_args()
    if not (args.check or args.source):
        parser.error("Supply a VoidQuest directory")
    if args.source:
        body = json.dumps(convert(args.source), sort_keys=True, separators=(",", ":")) + "\n"
        if not args.check:
            args.out.write_text(body, encoding="utf8", newline="\n")
            print(hashlib.sha256(body.encode()).hexdigest())
            return
    actual = args.out.read_text(encoding="utf8")
    if hashlib.sha256(actual.encode()).hexdigest() != DIGEST or (args.source and actual != body):
        raise SystemExit("VoidQuest item data differ from the pinned conversion")


if __name__ == "__main__":
    main()
