"""Build two lists in data/elites, of the quests outside instances. Run from the repository root.

python tools/make_elites.py <_forever_ with Questie or QuestieDB installed>

elites.json: the quests that need an elite. work.json: the creatures to kill and the things to find for each quest.
The program works both out by itself where Questie is installed. These lists are for players without it.
"""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.equipment import gearplan  # noqa: E402
from forever_app.quests import questiedb  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data/elites"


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


def short(number):
    return round(number, 1) if number % 1 else int(number)


def asked(zx):
    """{quest ID: [things, more minutes, [kills, their level, whether they are elites, *creatures that will do], ...]}, as
    questdata.BundledDB.work reads it."""
    rows = {}
    for qid, record in sorted(zx.records.items()):
        work = None if zx.instance_of(record["zone"]) else zx.db.work(qid, "H" if zx.db.other_faction(qid, False) else "A")
        if work:
            foes = ([short(foe.count), short(foe.level), int(foe.elite), *sorted(foe.who)] for foe in work.foes)
            rows[qid] = [short(work.things), short(work.more), *foes]
    return rows


def write(name, source, rows, **more):
    lines = ",\n".join(f'"{qid}": {json.dumps(row, ensure_ascii=False)}' for qid, row in rows.items())
    before = "".join(f'"{key}": {json.dumps(value)},\n' for key, value in more.items())
    (OUT / name).write_text(f'{{"source": "{source}",\n{before}"quests": {{\n{lines}\n}}}}\n', encoding="utf8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path)
    client = parser.parse_args().client
    saved = str(client / "WTF/Account/Synthetic/SavedVariables")
    try:
        zx = gearplan.ZoneXP(saved, questiedb.QuestieDB(saved))
    except FileNotFoundError:
        parser.error("No Questie found there.")
    zx.quests()
    source = f"QuestieDB {version(client)}"
    quests, sides = gather(zx)
    write("elites.json", source, quests, sides=sides)
    print(f"{len(quests)} quests need an elite, {len(sides)} of them for one side only")
    rows = asked(zx)
    write("work.json", source, rows)
    print(f"what {len(rows)} quests ask for, {sum(len(row) > 2 for row in rows.values())} of them kills")


if __name__ == "__main__":
    main()
