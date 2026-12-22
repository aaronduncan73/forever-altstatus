"""Read AtlasLoot Classic instance and raid blocks independently of quest metadata."""
import re

DUNGEON_START = re.compile(r'^data\["([^"]+)"\]\s*=\s*\{', re.M)


NICE_NAMES = {"Ragefire": "Ragefire Chasm", "Zul'Farrak": "Zul'Farrak",
              "TheTempleOfAtal'Hakkar": "Sunken Temple (Atal'Hakkar)"}


def _pretty(key):
    if key in NICE_NAMES:
        return NICE_NAMES[key]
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
            boss = re.search(r'name\s*=\s*(?:AL\["([^"]+)"\]|"([^"]+)")', block)
            npc = re.search(r"npcID\s*=\s*\{?\s*(\d+)", block)
            items = [int(i) for i in re.findall(r"\{\s*\d+\s*,\s*(\d{2,})\s*[,}]", block)]
            if boss and items:
                npc_id = int(npc.group(1)) if npc else None
                bosses.append({"name": boss.group(1) or boss.group(2), "npc": npc_id,
                               "items": items,
                               "rates": rates.get(npc_id, {}) if npc_id else {}})
        out.append({"key": key,
                    "name": name.group(1) if name and not name.group(1).startswith(
                        "Quest Rewards") else _pretty(key),
                    "forever": "FOREVER" in content,
                    "raid": raid,
                    "levels": levels,
                    "bosses": bosses})
    return out
