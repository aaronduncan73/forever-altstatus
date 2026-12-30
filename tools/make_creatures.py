"""Build data/creatures: where hostile creatures notice a character, by the character's level. Run from the repository root.

python tools/make_creatures.py <_forever_ with QuestieDB installed>

A pixel is about 17 yards of ground. Its four values belong to the four steps of forever_altstatus/journeys/creatures.py: each
is the highest character level that a creature notices there and that is so much weaker. 0.png and 1.png hold the creatures
that are hostile to everybody on each continent, the pictures with A and H those that only the Alliance or the Horde can pass.
"""
import argparse
from collections import defaultdict
from itertools import product
import math
from pathlib import Path
import re
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.maps import creatures, outdoor, travel  # noqa: E402
from forever_app.quests import questiedb  # noqa: E402
from forever_altstatus.journeys.creatures import FARTHEST, STEPS, noticed  # noqa: E402
from forever_altstatus.quests.danger import ELITE, UNKNOWN  # noqa: E402

FOREVER = 243000    # creatures that came with Forever have numbers from here on
PLACES, ZONES = 12, 4
TOWN = 100          # yards around a flight master where the guards see to it


def hostile(number, npc, spots):
    """Whether one whose side nobody knows is hostile. Below FOREVER its places come from another version of the game. Seen in a
    few places it is somebody in a town, in many zones the companion of a player, and with a task it talks."""
    return number >= FOREVER and not npc.get(15) and len(spots) <= ZONES and sum(map(len, spots.values())) >= PLACES


def standing(db, om):
    """(who may pass, level, elite?, spot) for every place where a creature stands that somebody has to fear."""
    names, points = db.zone_names(), {side: [where for _, _, where, _ in om.flight_points(side)] for side in (1, 2)}
    towns = {"H": points[1], "A": points[2], "": points[1] + points[2]}         # of those who fear it
    for number in sorted(int(m[1]) for key in db.npc_meta if (m := re.match(r"Npc-(\d+)-S$", key))):
        npc, spots = db.npc(number), defaultdict(list)
        level, friends = npc.get(5) or 0, npc.get(13) or ""
        if not 0 < level < UNKNOWN or friends == "AH":
            continue
        for zone, x, y in db.npc_spawns(number):
            mid = outdoor.zone_id(names.get(zone))
            if mid:
                spots[mid].append(travel.to_world(mid, x / 100, y / 100))
        if npc.get(12) is None and not friends and not hostile(number, npc, spots):
            continue
        for spot in {spot for found in spots.values() for spot in found}:
            if all(math.dist(spot[1:], town[1:]) > TOWN for town in towns[friends] if town[0] == spot[0]):
                yield friends, level, npc.get(6) in ELITE, spot


def around(row, height, reach):
    """The pixels of one line that lie within reach of a spot."""
    return range(max(0, int(row) - reach), min(height, int(row) + reach + 1))


def painted(continent, found):
    """The picture of one continent and one side."""
    width, height = creatures.size(continent)
    layers = [bytearray(width * height) for _ in STEPS]
    reach = math.ceil(FARTHEST / creatures.CELL)
    for level, elite, spot in found:
        column, row = creatures.cell(continent, *spot[1:])
        for y, x in product(around(row, height, reach), around(column, width, reach)):
            away, pixel = math.hypot(x + .5 - column, y + .5 - row) * creatures.CELL, y * width + x
            for layer, value in zip(layers, noticed(level, elite, away)):
                layer[pixel] = max(layer[pixel], value)
    return Image.merge("RGBA", [Image.frombytes("L", (width, height), bytes(layer)) for layer in layers])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path)
    client = parser.parse_args().client
    try:
        db = questiedb.QuestieDB(str(client / "WTF/Account/Synthetic/SavedVariables"))
    except FileNotFoundError:
        parser.error("No QuestieDB found there.")
    groups = defaultdict(list)
    for friends, level, elite, spot in standing(db, travel.OpenMap(client / "Interface/AddOns")):
        groups[spot[0], friends].append((level, elite, spot))
    for (continent, friends), found in sorted(groups.items()):
        if continent in (0, 1):
            path = creatures.ROOT / f"{continent}{friends}.png"
            painted(continent, found).save(path, optimize=True)
            print(f"{path.name}: {len(found)} places, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
