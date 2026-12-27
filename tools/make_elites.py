"""Build data/elites/elites.json: the quests outside instances that need an elite. Run from the repository root.

python tools/make_elites.py <_forever_ with Questie or QuestieDB installed>

The program works this out by itself where Questie is installed. This list is for players without it.
"""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.equipment import gearplan  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data/elites/elites.json"


def version(client):
    """'1.1.16' from the addon's own title."""
    toc = client / "Interface/AddOns/QuestieDB/QuestieDB_Forever.toc"
    with toc.open(encoding="utf8", errors="replace") as fh:
        title = next(line for line in fh if line.startswith("## Title:"))
    return re.search(r"v([\d.]+)", title)[1]


def gather(zx):
    """({quest ID: [(name, level or None)]}, {quest ID: the only side it needs an elite from})."""
    quests, sides = {}, {}
    for qid, record in sorted(zx.records.items()):
        if zx.instance_of(record["zone"]):
            continue
        found = {side: zx.db.elites(qid, side) for side, horde in (("A", False), ("H", True))
                 if not zx.db.other_faction(qid, horde)}
        needed = {side: elites for side, elites in found.items() if elites}
        if needed:
            quests[qid] = next(iter(needed.values()))
            if len(needed) < len(found):
                sides[qid] = next(iter(needed))
    return quests, sides


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path)
    client = parser.parse_args().client
    zx = gearplan.ZoneXP(str(client / "WTF/Account/Synthetic/SavedVariables"))
    if getattr(zx.db, "bundled", False):
        parser.error("No Questie found there.")
    zx.quests()
    quests, sides = gather(zx)
    rows = ",\n".join(f'"{qid}": {json.dumps(elites, ensure_ascii=False)}' for qid, elites in quests.items())
    text = f'{{"source": "QuestieDB {version(client)}",\n"sides": {json.dumps(sides)},\n"quests": {{\n{rows}\n}}}}\n'
    OUT.write_text(text, encoding="utf8", newline="\n")
    print(f"{len(quests)} quests need an elite, {len(sides)} of them for one side only")


if __name__ == "__main__":
    main()
