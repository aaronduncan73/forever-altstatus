"""Regenerate the offline VoidQuest snapshot. Never execute addon code."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import luasv  # noqa: E402

OUTPUT = ROOT / "data" / "voidquest"


def tables(path):
    source = path.read_text(encoding="utf-8-sig")
    # Skip the game's build guard. Only literal assignments are accepted.
    literal, count = re.subn(r"^VoidQuest\.(\w+)\s*=", r"\1 =", source, flags=re.M)
    if not count:
        raise ValueError(f"No VoidQuest tables in {path}")
    start = re.search(r"^\w+ =", literal, re.M)
    return luasv.load(literal[start.start():])


def array(table):
    if not isinstance(table, dict) or set(table) != set(range(1, len(table) + 1)):
        raise ValueError("Expected a dense Lua array")
    return [table[i] for i in range(1, len(table) + 1)]


def reputation(source):
    data = tables(source / "ForeverRep.lua")
    factions = {}
    for name, table in data["ForeverRep"].items():
        values = array(table)
        ranks = {}
        if len(values) % 2:
            raise ValueError(f"Unpaired item in {name}")
        for item, rank in zip(values[::2], values[1::2]):
            if type(item) is not int or item <= 0 or type(rank) is not int or rank not in range(5, 9):
                raise ValueError(f"Invalid unlock in {name}")
            ranks.setdefault(str(rank), []).append(item)
        factions[name] = ranks
    return {"scanned": data["ForeverRepScanned"], "factions": factions}


def trainers(source):
    data = tables(source / "ForeverTrainer.lua")
    result = {}
    for key in ("TrainerSpells", "Trainers"):
        result[key] = {}
        for cls, table in data[key].items():
            rows = [array(row) for row in array(table)]
            for row in rows:
                if key == "TrainerSpells":
                    spell, level, previous, mask = row
                    valid = (all(type(n) is int for n in row)
                             and spell > 0 and level > 0 and previous >= 0)
                else:
                    name, mid, x, y, faction = row
                    valid = (isinstance(name, str) and name and type(mid) is int and mid > 0
                             and 0 <= x <= 1 and 0 <= y <= 1 and faction in ("A", "H", "AH"))
                if not valid:
                    raise ValueError(f"Invalid {key} entry in {cls}: {row}")
            result[key][cls] = rows
    if result["Trainers"].keys() != result["TrainerSpells"].keys():
        raise ValueError("Mismatched trainer and spell classes")
    return result


def convert(source, output=OUTPUT):
    datasets = {"reputation": reputation(source), "trainers": trainers(source)}
    output.mkdir(parents=True, exist_ok=True)
    for name, data in datasets.items():
        (output / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8")
    for filename in ("LICENSE", "NOTICE.txt"):
        shutil.copyfile(source / filename, output / filename)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    convert(parser.parse_args().source)
