"""python tools/make_raidquests.py path/to/VoidQuest/ForeverRaidQuests.lua"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forever_app.dungeons import raidquests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/voidquest/raidquests.json")
    args = parser.parse_args()
    rows = raidquests.parse(args.source.read_text(encoding="utf-8-sig"))
    args.out.write_bytes((json.dumps(rows, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    print(len(rows), "raid quests")


if __name__ == "__main__":
    main()
