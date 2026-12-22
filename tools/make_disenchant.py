"""Read the pinned Classic SQL dump as text only. Never run its statements."""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

DIGEST = "4f92db520868ab4e566726f68b5b2e380ae781209beaf22237b4f7f04600d0c0"
OUT = Path(__file__).resolve().parents[1] / "data/disenchant/classic.json"
QUOTED = re.compile(rb"'(?:[^'\\]|\\.)*'")


def equipment(line, items):
    # Strip names and all other quoted fields before splitting numeric columns.
    for row in re.findall(rb"\(([^()]*)\)", QUOTED.sub(b"''", line)):
        fields = row.split(b",")
        item, kind, quality, level, binding, group = (int(fields[i]) for i in (0, 1, 5, 13, 105, 122))
        if kind in (2, 4) and quality in (2, 3) and binding in (0, 2) and 1 <= group <= 49:
            items[item] = [level, quality, binding, group]


def yields(line, groups):
    for row in re.findall(rb"\(([^()]*)\)", line):
        group, _, chance, _, low, high, _, name = row.decode().split(",")
        if int(group) <= 49:
            groups.setdefault(int(group), []).append([name.strip("'"), float(chance), int(low), int(high)])


def convert(source):
    if hashlib.sha256(source.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected ClassicDB snapshot listed in NOTICE.txt")
    items, groups = {}, {}
    with gzip.open(source) as sql:
        for line in sql:
            if line.startswith(b"INSERT INTO `item_template` "):
                equipment(line, items)
            elif line.startswith(b"INSERT INTO `disenchant_loot_template` "):
                yields(line, groups)
    for results in groups.values():
        remainder = 100 - sum(row[1] for row in results)
        for row in results:
            if not row[1]:
                row[1] = remainder
        if sum(row[1] for row in results) != 100:
            raise ValueError("Incomplete loot group")
    if not items or any(row[3] not in groups for row in items.values()):
        raise ValueError("Missing Classic tables")
    return json.dumps({"groups": groups, "items": items}, sort_keys=True, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = convert(args.source)
    if args.check:
        if OUT.read_text(encoding="utf8") != output:
            raise SystemExit("Classic tables differ")
    else:
        OUT.write_text(output, encoding="utf8", newline="\n")
