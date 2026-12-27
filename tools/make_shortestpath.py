"""Regenerate the travel snapshot offline from the pinned inputs in NOTICE.txt.

python tools/make_shortestpath.py SPF_CHECKOUT ClassicDB_1_12_1_z2815.sql.gz InFlight-LICENSE
"""
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forever_app.maps import shortestpath

REV = "87483628454e6b4dc31281e8f9478b8019ee2064"
BUILD = "1.60.1.71346"
DB = "22b51464f1625f6ef6275771de1f5466c6f5d19e"
FLIGHT = "38c6a71a612f9dc0b0fa756f985bc518f21d36e4"
DIGEST = "4f92db520868ab4e566726f68b5b2e380ae781209beaf22237b4f7f04600d0c0"

# Reviewed classic-db creature_template.Faction groups. Omit unknown,
# hostile and reputation-gated groups rather than treating them as neutral.
ALLIANCE = {11, 12, 55, 64, 80, 694, 875, 894, 1076, 1217}
HORDE = {29, 68, 104, 126, 876, 1215, 1494}
BOTH = {35, 69, 120, 474, 855, 994, 794, 814}


def rows(path):
    # Pinned classic-db mysqldump. Read only these fixed-layout rows, never execute SQL.
    tables = {"creature_template": 87, "npc_vendor": 7, "npc_vendor_template": 7, "creature": 12,
              "game_event_creature": 2}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("INSERT INTO `"):
                continue
            table = line.split("`", 2)[1]
            if table not in tables:
                continue
            data = line.rstrip().split(" VALUES (", 1)[1][:-2]
            for row in csv.reader(data.split("),("), quotechar="'", escapechar=chr(92)):
                if len(row) != tables[table]:
                    raise ValueError(f"Unexpected {table} layout at {row[0]}")
                yield table, row


def locations(database, data):
    if hashlib.sha256(database.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected classic-db snapshot")
    spawns, templates = defaultdict(list), {}
    events = set()
    goods = defaultdict(set)
    consumables = set(data["food"] + data["drink"])
    for table, r in rows(database):
        if table == "game_event_creature":
            if int(r[1]) > 0:
                events.add(int(r[0]))
        elif table == "creature":
            if r[2] in ("0", "1"):
                spawns[int(r[1])].append((int(r[0]), [int(r[2]), float(r[4]), float(r[5])]))
        elif table == "creature_template":
            templates[int(r[0])] = r
        elif int(r[1]) in consumables and r[5] == "0":
            goods[table, int(r[0])].add(int(r[1]))
    out = []
    for npc, spots in sorted(spawns.items()):
        row = templates.get(npc)
        if not row:
            continue
        faction, flags = int(row[9]), int(row[16])
        side = 1 if faction in ALLIANCE else 2 if faction in HORDE else 3 if faction in BOTH else 0
        if not side or "Test " in row[1] or row[1].startswith("Orphan Matron"):
            continue
        stock = goods["npc_vendor", npc] | goods["npc_vendor_template", int(row[76])]
        if not (flags & (8 | 16 | 128 | 256 | 4096) or stock):
            continue
        for guid, spot in sorted(spots):
            if guid in events:
                continue
            out.append([npc, row[1], row[2] if row[2] != "NULL" else "", side, spot, flags, sorted(stock)])
    return out


def main(source, database, mit):
    dest = ROOT / "data/shortestpath"
    dest.mkdir(exist_ok=True)
    for name in shortestpath.FILES:
        if BUILD not in (source / "Data" / (name + ".lua")).read_text(encoding="utf-8")[:900]:
            raise ValueError("Check build and update pins before regenerating")
    data = shortestpath.convert(source / "Data")
    data.update(format=1, build=BUILD, revision=REV, services=locations(database, data))
    print({k: len(v) for k, v in data.items() if isinstance(v, list)})
    lines = ["{"]
    for key, values in sorted(data.items()):
        text = json.dumps(values, ensure_ascii=False)
        if isinstance(values, list):
            text = "[\n" + ",\n".join(json.dumps(v, ensure_ascii=False) for v in values) + "\n]"
        lines.append(f'"{key}": {text},')
    lines[-1] = lines[-1][:-1]
    (dest / "travel.json").write_text("\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    (dest / "LICENSE").write_bytes((source / "LICENSE").read_bytes())
    credits = (source / "THIRD_PARTY.md").read_text(encoding="utf-8").splitlines()
    inputs = "\n".join(line for line in credits if line.startswith(
        ("| WoW: Forever", "| [CMaNGOS ", "| [InFlight]")))
    notice = f"""Shortest Path Forever v1.59.4 by cjber, GPL-3.0-or-later (see LICENSE).
https://github.com/cjber/shortest-path-forever/tree/{REV}
Forever build {BUILD}. Converted and reduced to JSON for Forever Alt Status.
Data/Taxi.lua, Routes.lua (raw stops only), Transports.lua (tram only),
Portals.lua, Teleports.lua, TravelSpeeds.lua and Services.lua.
No walking graph, walk points, terrain, Polestar or navigation bake included.

Services.lua supplies trainer IDs and consumable types, not NPC positions.
Names, flags, reviewed factions, positions and vendor stock joined from
https://github.com/cmangos/classic-db/blob/{DB}/Full_DB/ClassicDB_1_12_1_z2815.sql.gz
Flight input and MIT licence:
https://github.com/LudiusMaximus/InFlight/tree/{FLIGHT}
Rebuild using tools/make_shortestpath.py with the checkout, SQL gzip and InFlight LICENSE.

From upstream THIRD_PARTY.md (Input | Used for | Pin | Licence):
{inputs}

{mit.read_text(encoding="utf-8").strip()}
"""
    (dest / "NOTICE.txt").write_text(notice, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
