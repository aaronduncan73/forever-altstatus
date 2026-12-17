"""Build the Forever-only snapshot from a pinned local VoidGather checkout."""
import argparse
import json
from pathlib import Path
import re
import subprocess

COMMIT = "aa9ef99c03576f1f2a147f7001ee63cee24a6798"
SOURCE = "https://github.com/bughatti/voidgather"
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


def generate(source, output=OUTPUT):
    def read(name):
        return subprocess.check_output(["git", "-C", str(source), "show", COMMIT + ":" + name]).decode("utf-8")

    data = parse(read("Seed.lua"), read("Skill.lua"))
    if len(data["maps"]) != 24 or sum(map(len, data["maps"].values())) != 1147:
        raise ValueError("Unexpected Forever coverage")
    output.mkdir(parents=True, exist_ok=True)
    for name, content in {
        "nodes.json": json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        "LICENSE": read("LICENSE"),
        "NOTICE.txt": f"""VoidGather v0.4.43 by Vede (MIT, see LICENSE)
{SOURCE}/tree/{COMMIT}
Forever Seed.lua and Skill.lua tables converted to JSON by tools/make_voidgather.py.
Coordinates are integers in ten-thousandths. No player identities are included.
""",
    }.items():
        (output / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="VoidGather Git checkout containing " + COMMIT)
    generate(parser.parse_args().source)
