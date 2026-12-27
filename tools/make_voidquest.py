"""Regenerate the offline VoidQuest snapshot. Never execute addon code."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forever_app.saved import luasv  # noqa: E402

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


def gearsets(path):
    from forever_app.equipment.gearsets import source
    text = path.read_text(encoding="utf-8-sig")
    match = re.search(r"(?ms)^VoidQuest\.ForeverGearSets\s*=\s*(\{.*?^\})", text)
    if not match:
        raise ValueError("Expected ForeverGearSets")
    sets = []
    for item in array(luasv.load("data = " + match[1])["data"]):
        row = array(item)
        if len(row) != 7 or type(row[0]) is not int:
            raise ValueError("Invalid gear set")
        row[6] = [array(piece) for piece in array(row[6])]
        for piece in row[6]:
            if len(piece) < 4 or type(piece[0]) is not int or type(piece[3]) is not int:
                raise ValueError("Invalid piece")
            for code in piece[4:]:
                source(code)
        sets.append(row)
    return {"sets": sets}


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
    # Validate all literals first. Avoid dirtying an unchanged Windows checkout
    # just because Git materialised its text files with CRLF.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp)
        _build(source, staged)
        output.mkdir(parents=True, exist_ok=True)
        for path in staged.iterdir():
            dest = output / path.name
            data = path.read_bytes().replace(b"\r\n", b"\n")
            if not dest.exists() or dest.read_bytes().replace(b"\r\n", b"\n") != data:
                dest.write_bytes(data)


def _build(source, output):
    datasets = {"reputation": reputation(source), "trainers": trainers(source)}
    rules = source / "ForeverRules.lua"
    if rules.exists():
        from forever_app.quests.voidquest import rule_table
        datasets["rules"] = rule_table(rules.read_text(encoding="utf-8-sig"))
    output.mkdir(parents=True, exist_ok=True)
    sets = source / "ForeverGearSets.lua"
    if sets.exists():
        datasets["gearsets"] = gearsets(sets)
    for name, data in datasets.items():
        (output / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8", newline="\n")
    for filename in ("LICENSE", "NOTICE.txt"):
        if filename == "NOTICE.txt" and sets.exists():
            header = (b"ForeverGearSets.lua converted from aaronduncan73/voidquest 2990f8c "
                      b"(GPL-3.0). VoidDev membership, VoidDB, VoidHonor, VoidQuest and VoidProf.\n\n")
            (output / filename).write_bytes(header + (source / filename).read_bytes())
            continue
        shutil.copyfile(source / filename, output / filename)
    if rules.exists():
        with (output / "NOTICE.txt").open("ab") as notice:
            notice.write(b"\nForeverRules.lua converted from aaronduncan73/voidquest 2990f8c "
                         b"(GPL-3.0). Rules generated from VoidDB by vq-rules.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    convert(parser.parse_args().source)
