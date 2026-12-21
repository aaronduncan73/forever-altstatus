"""Convert the pinned VoidQuest FastLevelData.lua literal routes to offline JSON."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forever_altstatus.quests.paths import parse

REVISION = "2990f8caa7ff40ef63df23dcef992b9be804341b"
OUTPUT = ROOT / "data/voidquest/fastlevel.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = args.source.read_text(encoding="utf-8-sig")
    if hashlib.sha256(source.encode()).hexdigest() != "c152114822db07087f84201a5fb16b45f4bc1eda3a78e6740fe6c85331782fce":
        parser.error("FastLevelData.lua does not match " + REVISION)
    doc = parse(source)
    if len(doc["routes"]) != 56 or doc["version"] != "2026-11-26":
        parser.error("Expected the 56 routes dated 2026-11-26")
    doc["revision"] = REVISION
    result = (json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if args.check:
        # A Windows checkout or git am may expand the final newline.
        if not args.out.is_file() or args.out.read_bytes().replace(b"\r\n", b"\n") != result:
            parser.error("Bundled Fast level data differs")
    else:
        args.out.write_bytes(result)
    print(len(doc["routes"]), "routes,", sum(map(len, doc["routes"].values())), "steps")


if __name__ == "__main__":
    main()
