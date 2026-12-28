"""What each dungeon and raid drops: an installed AtlasLoot's tables, or the list that comes with the program."""
import json
from pathlib import Path
import re

from forever_app.program import folders

BUNDLED = Path(folders.PROGRAM) / "data/atlasloot/loot.json"
DUNGEON_START = re.compile(r'^data\["([^"]+)"\]\s*=\s*\{', re.M)

# As the rest of the program calls them, wing by wing.
NAMES = {"Ragefire": "Ragefire Chasm", "Zul'Farrak": "Zul'Farrak", "TheTempleOfAtal'Hakkar": "Sunken Temple",
         **{place.replace(" ", "") + wing: "%s: %s" % (place, wing) for place, wings in (
             ("Scarlet Monastery", ("Graveyard", "Library", "Armory", "Cathedral")), ("Dire Maul", ("East", "West", "North"))) for wing in wings}}
# What they were called before, so that notes from then are found.
EARLIER = {"Sunken Temple": "Sunken Temple (Atal'Hakkar)", "Stratholme: Living": "Stratholme",
           **{name: name.replace(":", "") for name in NAMES.values() if ":" in name}}
# AtlasLoot has Stratholme's two sides in one list.
UNDEAD = {"Magistrate Barthilas", "Stonespine", "Baroness Anastari", "Black Guard Swordsmith", "Nerub'enkan", "Maleki the Pallid",
          "Ramstein the Gorger", "Baron Rivendare"}
BOTH_SIDES = {"Trash", "Plans"}
INVASION = '"scourgeInvasion"'      # Bosses of the Scourge Invasion, which isn't on: nobody can meet them


def bundled():
    """What comes with the program: the same, without the old game's drop rates."""
    listed = json.loads(BUNDLED.read_text(encoding="utf-8"))["instances"]
    return [dict(place, levels=tuple(place["levels"]), bosses=[dict(name=name, npc=npc, items=items, rates={}) for name, npc, items in place["bosses"]])
            for place in listed]


def _sides(place):
    """Stratholme as the two dungeons that it is."""
    if place["key"] != "Stratholme":
        return [place]
    undead = [b for b in place["bosses"] if b["name"] in UNDEAD | BOTH_SIDES]
    living = [b for b in place["bosses"] if b["name"] not in UNDEAD]
    return [dict(place, name="Stratholme: Living", bosses=living),
            dict(place, name="Stratholme: Undead", key="StratholmeUndead", bosses=undead)]


def _pretty(key):
    if key in NAMES:
        return NAMES[key]
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key)
    text = re.sub(r"(?<=[a-z])of ", " of ", text)
    return text.replace("Of", "of").replace(" The ", " the ").strip()


def instances(text, rates):
    starts = [(m.start(), m.group(1)) for m in DUNGEON_START.finditer(text)]
    out = []
    for n, (start, key) in enumerate(starts):
        body = text[start:starts[n + 1][0] if n + 1 < len(starts) else len(text)]
        content = re.search(r"ContentType\s*=\s*(\w+)", body)
        content = content.group(1) if content else ""
        raid = "RAID" in content
        if "DUNGEON" not in content and not raid:
            continue
        levels = re.search(r"^\s*LevelRange\s*=\s*(?:GetForVersion\()?\{\s*(\d+),\s*(\d+),\s*(\d+)",
                           body, re.M)
        if levels:
            levels = tuple(int(x) for x in levels.groups())
        elif raid:
            levels = (58, 60, 60)            # raids give no range: level-60 content
        else:
            continue
        name = re.search(r'^\s*name\s*=\s*"([^"]+)"', body, re.M)
        bosses = []
        # Each boss block: name = ..., optional npcID, then item rows.
        for block in re.split(r"\n\t\t\{", body)[1:]:
            if INVASION in block:
                continue
            boss = re.search(r'name\s*=\s*(?:AL\["([^"]+)"\]|"([^"]+)")', block)
            npc = re.search(r"npcID\s*=\s*\{?\s*(\d+)", block)
            items = [int(i) for i in re.findall(r"\{\s*\d+\s*,\s*(\d{2,})\s*[,}]", block)]
            if boss and items:
                npc_id = int(npc.group(1)) if npc else None
                called = (boss.group(1) or boss.group(2)).strip()
                bosses.append({"name": "Trash" if called == "Trash Mobs" else called, "npc": npc_id,
                               "items": items,
                               "rates": rates.get(npc_id, {}) if npc_id else {}})
        out += _sides({"key": key,
                       "name": name.group(1) if name and not name.group(1).startswith(
                           "Quest Rewards") else _pretty(key),
                       "forever": "FOREVER" in content,
                       "raid": raid,
                       "levels": levels,
                       "bosses": bosses})
    return out
