"""Build the Forever-only snapshot from a pinned local VoidGather checkout."""
import argparse
from collections import Counter, defaultdict
import csv
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile

if __package__:
    from . import export_voidgather as vg
else:
    import export_voidgather as vg

COMMIT = "aa9ef99c03576f1f2a147f7001ee63cee24a6798"
SOURCE = "https://github.com/bughatti/voidgather"
LEDGER = Path(__file__).with_name("voidgather_approved.json")
REVIEW = "forever-gather-review-v1"
SOURCES = ("personal", "community")
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "voidgather"


def parse(seed, skill):
    block = re.search(r"if forever then[^\n]*\nVG\.SeedData\s*=\s*\{(.*?)\n\}\s*else", seed, re.S)
    if not block:
        raise ValueError("Forever seed missing")
    maps = {}
    for line in block[1].strip().splitlines():
        match = re.fullmatch(r'\[(\d+)\]="([^"]+)",', line.strip())
        if not match or match[1] in maps:
            raise ValueError("Bad or duplicate map")
        nodes = maps[match[1]] = []
        for record in match[2].split(";"):
            kind, x, y, name = record.split(",", 3)
            if kind not in ("h", "m", "s", "l") or not name or not all(
                    0 <= int(n) <= 9999 for n in (x, y)):
                raise ValueError(record)
            nodes.append([kind, int(x), int(y), name])
    req = re.search(r"if VG\.IS_FOREVER then\s*local REQ\s*=\s*\{(.*?)\n\s*\}\s*local function", skill, re.S)
    if not req:
        raise ValueError("Forever skills missing")
    requirements = {}
    for key, table in (("h", "herb"), ("m", "mining")):
        section = re.search(table + r"\s*=\s*\{([^}]*)\}", req[1])
        if not section:
            raise ValueError(table)
        values = requirements[key] = {}
        for pair in section[1].strip().rstrip(",").split(","):
            match = re.fullmatch(r'\["([^"]+)"\]\s*=\s*(\d+)', pair.strip())
            if not match or match[1] in values:
                raise ValueError(pair)
            values[match[1]] = int(match[2])
    return dict(maps=maps, requirements=requirements)


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def validated(path, names, review=False):
    """Reject the whole submission on unexpected metadata or invalid records."""
    try:
        data = json.loads(vg.contents(path), object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        raise ValueError("Invalid contribution JSON") from None
    fields = SOURCES if review else ("spots",)
    if (not isinstance(data, dict) or set(data) != {"format", *fields}
            or data["format"] != (REVIEW if review else vg.FORMAT)):
        raise ValueError("Expected a review document" if review else "Expected a contributor export")
    clean = {}
    for field in fields:
        rows = data[field]
        if not isinstance(rows, list):
            raise ValueError("Expected a list of spots")
        clean[field] = []
        for i, row in enumerate(rows, 1):
            if not isinstance(row, list) or len(row) != 5:
                raise ValueError(f"Invalid {field} row {i}")
            mid, kind, x, y, name = row
            if not (type(mid) is int and mid in vg.ZONES and isinstance(kind, str)
                    and isinstance(name, str) and names.get((kind, name.casefold())) == name
                    and all(type(v) is int and 0 <= v <= 9999 for v in (x, y)) and (x or y)):
                raise ValueError(f"Invalid map, coordinates or resource in {field} row {i}")
            clean[field].append(tuple(row))
    return clean


def document(groups):
    # One line per spot makes the review editable and source control diffs small.
    lines = ['{', f'  "format": "{REVIEW}",']
    for field in SOURCES:
        lines.append(f'  "{field}": [')
        if groups[field]:
            lines.append(",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in groups[field]))
        lines.append("  ]" + ("," if field != SOURCES[-1] else ""))
    return "\n".join(lines) + "\n}\n"


class Index:
    """World yards, with the same merge radii as VoidGather Core.lua."""
    def __init__(self):
        self.cells = defaultdict(list)

    def add(self, spot, seed=False):
        mid, kind, x, y, name = spot
        if mid not in vg.ZONES:
            return seed  # Preserve the two upstream continent records verbatim.
        _, south, east, north, west = vg.ZONES[mid][1]
        a, b = x * (west-east) / 10000, y * (north-south) / 10000
        radius = 45 if kind == "s" else 12
        u, v = int(a // radius), int(b // radius)
        if not seed:
            for i in range(u-1, u+2):
                for j in range(v-1, v+2):
                    for p, q in self.cells.get((mid, kind, name, i, j), ()):
                        if (a-p)**2 + (b-q)**2 <= radius**2:
                            return False
        self.cells[mid, kind, name, u, v].append((a, b))
        return True


def merge(snapshot, approved, candidates):
    """Preserve seed rows and prior approvals. Resolve new ties independently of input order."""
    index = Index()
    maps = snapshot["maps"]
    for mid, spots in maps.items():
        for row in spots:
            index.add((int(mid), *row), seed=True)
    delta = {key: [] for key in SOURCES}
    additions = defaultdict(list)
    counts = Counter()
    for group in (approved, candidates):
        for key in SOURCES:
            for spot in sorted(set(group[key])):
                if index.add(spot):
                    additions[str(spot[0])].append(list(spot[1:]))
                    counts[key] += 1
                    if group is candidates:
                        delta[key].append(spot)
    # Rebuilding from the ledger alone must reproduce the same bytes across batches.
    for mid, rows in additions.items():
        maps.setdefault(mid, []).extend(sorted(rows))
    return delta, counts


def coverage(snapshot, delta):
    """Per zone and resource, including the difference from the previous release input."""
    totals = Counter((int(mid), k, name) for mid, rows in snapshot["maps"].items()
                     for k, _, _, name in rows)
    added = Counter((mid, k, name, source) for source in SOURCES
                    for mid, k, _, _, name in delta[source])
    result = StringIO()
    writer = csv.writer(result, lineterminator="\n")
    writer.writerow(["UiMap", "Zone", "Kind", "Resource", "Before", "Personal", "Community", "After"])
    for key, total in sorted(totals.items()):
        mid, k, name = key
        own, community = (added[(*key, source)] for source in SOURCES)
        zone = vg.ZONES[mid][0] if mid in vg.ZONES else "Upstream continent"
        writer.writerow([mid, zone, k, name, total-own-community, own, community, total])
    return result.getvalue()


def replace(path, text):
    """Stage in the destination directory so a failed write cannot truncate a live file."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        staged.write_text(text, encoding="utf-8", newline="\n")
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def generate(source, output=OUTPUT, *, personal=(), community=(), review=None,
             approve=None, confirm=False, report=None, ledger=LEDGER, check=False):
    if review and (approve or not (personal or community)):
        raise ValueError("Review needs personal or community input and cannot approve it")
    if (personal or community) and not review:
        raise ValueError("Use --review with new inputs")
    if bool(approve) != confirm:
        raise ValueError("Use --approve and --confirm-redistribution together")
    if check and (review or approve or report):
        raise ValueError("Use --check alone")

    def read(name):
        return subprocess.check_output(["git", "-C", str(source), "show", COMMIT + ":" + name]).decode("utf-8")

    data = parse(read("Seed.lua"), read("Skill.lua"))
    if len(data["maps"]) != 24 or sum(map(len, data["maps"].values())) != 1147:
        raise ValueError("Unexpected Forever coverage")
    names = vg.catalogue(data)
    approved = validated(ledger, names, review=True)
    candidates = {key: [] for key in SOURCES}
    skipped = Counter()
    if review:
        for path in personal:
            rows, stats = vg.own(path, names)
            candidates["personal"].extend(rows)
            skipped.update(stats)
        for path in community:
            candidates["community"].extend(validated(path, names)["spots"])
    elif approve:
        candidates = validated(approve, names, review=True)
    delta, counts = merge(data, approved, candidates)
    total = sum(map(len, data["maps"].values()))
    n = sum(map(len, delta.values()))
    if review or approve:
        duplicates = sum(map(len, candidates.values())) - n
        print(f"New personal {len(delta['personal'])}, community {len(delta['community'])}, "
              f"overlaps {duplicates}, skipped {dict(skipped)}. Proposed total {total}.")
    if report and review and report.resolve() == review.resolve():
        raise ValueError("Choose different files for review and coverage")
    if report:
        vg.write_new(report, coverage(data, delta))
    if review:
        vg.write_new(review, document(delta))
        return

    notice = f"""VoidGather v0.4.43 by Vede (MIT, see LICENSE)
{SOURCE}/tree/{COMMIT}
Forever Seed.lua and Skill.lua tables converted to JSON by tools/make_voidgather.py.
Coordinates are integers in ten-thousandths. No player identities are included.
"""
    if counts:
        notice += (f"Additional approved observations: {counts['personal']} maintainer, "
                   f"{counts['community']} community. See the project LICENSE.\n")
    files = {"nodes.json": json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
             "LICENSE": read("LICENSE"), "NOTICE.txt": notice}
    if check:
        for filename, content in files.items():
            if (output / filename).read_text(encoding="utf-8") != content:
                raise ValueError(f"{filename} differs from the pinned source and approvals")
        print(f"Verified {total} bundled spots.")
        return
    output.mkdir(parents=True, exist_ok=True)
    if approve and n:
        for key in SOURCES:
            approved[key] = sorted(approved[key] + delta[key])
        replace(ledger, document(approved))
    for filename, content in files.items():
        replace(output / filename, content)
    print(f"Generated {total} bundled spots.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="VoidGather Git checkout containing " + COMMIT)
    parser.add_argument("--personal", action="append", type=Path, default=[], help="Own VoidGather.lua (repeatable)")
    parser.add_argument("--community", action="append", type=Path, default=[], help="Sanitised export (repeatable)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", type=Path, help="Write only a new candidate JSON, leaving release data alone")
    mode.add_argument("--approve", type=Path, help="Add reviewed spots to the ledger and regenerate")
    mode.add_argument("--check", action="store_true", help="Compare with the existing snapshot without writing")
    parser.add_argument("--confirm-redistribution", action="store_true", dest="confirm",
                        help="I have reviewed these records and confirmed permission under the project licence")
    parser.add_argument("--coverage", type=Path, dest="report", help="New per-zone and resource CSV")
    try:
        generate(**vars(parser.parse_args()))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else "Check the pinned Git source, ledger and file paths")


if __name__ == "__main__":
    main()
