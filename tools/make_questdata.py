"""Build the bundled quest reader's data from a pinned VoidQuest checkout.

    python tools/make_questdata.py path/to/voidquest [--check]

Everything here is read from VoidQuest's own literal tables. Nothing comes from an
installed Questie or QuestieDB. Never execute addon code.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from forever_app.maps import outdoor  # noqa: E402
from make_voidquest import array, tables  # noqa: E402

OUTPUT = ROOT / "data" / "voidquest" / "quests.json"
FILES = ("ForeverQuests", "ForeverSeed", "ForeverMobs", "ForeverRewardInfo", "ForeverFaction",
         "ForeverHow", "ForeverItemQuests", "ForeverAreas")
# The game's own area numbers, which the planner's lists of continents and capitals use.
AREAS = {1411: 14, 1412: 215, 1413: 17, 1416: 36, 1417: 45, 1418: 3, 1419: 4, 1420: 85, 1421: 130,
         1422: 28, 1423: 139, 1424: 267, 1425: 47, 1426: 1, 1427: 51, 1428: 46, 1429: 12, 1430: 41,
         1431: 10, 1432: 38, 1433: 44, 1434: 33, 1435: 8, 1436: 40, 1437: 11, 1438: 141, 1439: 148,
         1440: 331, 1441: 400, 1442: 406, 1443: 405, 1444: 357, 1445: 15, 1446: 440, 1447: 16,
         1448: 361, 1449: 490, 1450: 493, 1451: 1377, 1452: 618, 1453: 1519, 1454: 1637, 1455: 1537,
         1456: 1638, 1457: 1657, 1458: 1497}
# Places without a number of their own here start from this, clear of every real area.
OWN = 100000
INSTANCES = {
    "Ahn'Qiraj", "Alterac Valley", "Arathi Basin", "Blackfathom Deeps", "Blackrock Depths",
    "Blackrock Spire", "Blackwing Lair", "City of Dalaran", "Dire Maul", "Excavation Site: Wetlands",
    "Gnomeregan", "Hyjal Summit", "Karazhan Crypts", "Krol'dok Stronghold", "Maraudon", "Molten Core",
    "Naxxramas", "Onyxia's Lair", "Ragefire Chasm", "Razorfen Downs", "Razorfen Kraul",
    "Ruins of Ahn'Qiraj", "Ruins of Lordaeron", "Scarlet Enclave", "Scarlet Monastery", "Scholomance",
    "Shadowfang Keep", "Stratholme", "Sunken Temple", "The Barrow Deeps", "The Deadmines",
    "The Drowned City", "The Hall of Thanes", "The Shaper's Terrace", "The Stockade",
    "The Temple of Atal'Hakkar", "Uldaman", "Wailing Caverns", "Warsong Gulch", "Zul'Farrak",
    "Zul'Gurub", "Alcaz Prison", "Blackmaw Hold"}
# Headings that are not places.
CATEGORIES = {"Crafting"}
# Where quest givers can't tell: islands with no map of their own, and a hold between two zones.
APART = {"Darkspear Islands"}
INSIDE = {"Timbermaw Hold": 1448}
CLASSES = {"WARRIOR": 1, "PALADIN": 2, "HUNTER": 4, "ROGUE": 8, "PRIEST": 16, "SHAMAN": 64,
           "MAGE": 128, "WARLOCK": 256, "DRUID": 1024}
RACES = {"Human": 1, "Orc": 2, "Dwarf": 4, "Night Elf": 8, "Undead": 16, "Tauren": 32, "Gnome": 64,
         "Troll": 128, "High Order Skyborne": 1 << 32, "Windshaper Skyborne": 1 << 33}


def mask(text, bits):
    return sum(bits[word] for word in text.split(",") if word)


def names_of(text, ids):
    """Reward names in the order of their IDs, or nothing when the two lists disagree."""
    text = str(text)
    if text.startswith("unsplit:"):
        names = text[8:].strip().split(" / ")
    else:
        given, _, choice = text.partition("choose: ")
        names = [n for n in given.strip("; ").split(", ") if n] + [n for n in choice.split(" / ") if n]
    return dict(zip(ids, names)) if len(names) == len(ids) else {}


class Builder:
    def __init__(self, source):
        self.t = {}
        for name in FILES[:-1]:
            self.t.update(tables(source / (name + ".lua")))
        text = (source / "ForeverAreas.lua").read_text(encoding="utf-8-sig")
        self.subzones = {}
        for mid, body in re.findall(r"^\[(\d+)\]=\{(.*)\},$", text, re.M):
            for name in re.findall(r'\{"((?:[^"\\]|\\.)*)",', body):
                self.subzones.setdefault(name, int(mid))
        self.rules = {int(k): v for k, v in json.loads(
            (OUTPUT.parent / "rules.json").read_text(encoding="utf-8")).items()}
        hidden = {q for q, side in self.t["ForeverFaction"].items() if side == "X"}
        self.rows = {q: r for q, r in self.t["ForeverQuests"].items() if q not in hidden}
        self.place_names = self.t["ForeverNames"]
        self.places()
        self.characters()

    # Places -------------------------------------------------------------
    def places(self):
        self.zones, self.parent, self.instances, self.area = {}, {}, {}, {}
        for mid, (name, _) in outdoor.ZONES.items():
            self.area[name] = AREAS.get(mid, OWN + mid)
            self.zones[self.area[name]] = name
        votes = defaultdict(Counter)
        for q, row in self.rows.items():
            seed = self.t["ForeverSeed"].get(q, {})
            for mid in {seed.get("m"), seed.get("tm")} & set(outdoor.ZONES):
                votes[row[2]][mid] += 1
        used = {row[2] for row in self.rows.values()} - {0}
        for index in sorted(used):
            name = self.place_names[index]
            if name in self.area or name in CATEGORIES:
                continue
            self.area[name] = number = OWN + index
            if name in INSTANCES:
                self.instances[number] = name
                continue
            mid = INSIDE.get(name) or self.subzones.get(name) or next(
                (m for m, _ in votes[index].most_common(1)), None)
            if mid in outdoor.ZONES and name not in APART:
                self.parent[number] = self.zone(mid)
            else:
                self.zones[number] = name

    def zone(self, mid):
        return self.area[outdoor.ZONES[mid][0]] if mid in outdoor.ZONES else None

    # Who and what -------------------------------------------------------
    def characters(self):
        """Numbered monsters and objects. Quest givers VoidQuest only names get numbers below zero."""
        self.npcs, self.objects = {}, {}
        named = defaultdict(set)
        for key, name in self.t["ForeverMobNames"].items():
            places = {}
            for mid, points in self.t["ForeverSpawns"].get(key, {}).items():
                if self.zone(mid) and points:
                    places[self.zone(mid)] = [[int(points[i:i + 3]) / 10, int(points[i + 3:i + 6]) / 10]
                                              for i in range(0, len(points), 6)]
            kind, number = key[0], int(key[1:])
            if kind == "e":           # a spot to reach, not a creature
                kind, number = "n", -number
            (self.npcs if kind == "n" else self.objects)[number] = [name, places]
            named[kind, name].add(number)
        self.known = {key: next(iter(ids)) for key, ids in named.items() if len(ids) == 1}
        self.next_id = -OWN
        self.sides = defaultdict(set)

    def person(self, name, how, mid, x, y, side):
        kind = "o" if how == "object" else "n"
        table = self.objects if kind == "o" else self.npcs
        number = self.known.get((kind, name))
        if number is None:
            number = self.known[kind, name] = self.next_id
            self.next_id -= 1
            table[number] = [name, {}]
        zone, places = self.zone(mid), table[number][1]
        if zone:
            spot = [round(x * 100, 2), round(y * 100, 2)]
            if number <= -OWN:
                if spot not in places.setdefault(zone, []):
                    places[zone].append(spot)
            else:
                places.setdefault(zone, [spot])
        if kind == "n":
            self.sides[number].add(side)
        return number

    def side(self, q):
        return self.t["ForeverFaction"].get(q) or self.rows[q][3] or ""

    # Quests -------------------------------------------------------------
    def goals(self, q):
        goals = defaultdict(list)
        for kind, who, item in map(array, array(self.t["ForeverMobs"].get(q, {}))):
            number = int(who[1:])
            thing = "object" if who[0] == "o" else "credit" if kind in "cux" else "kill"
            if who[0] == "e":
                number = -number
            if kind in "dr":
                source = self.sources[item]["mobs" if who[0] == "n" else "objects"]
                if number not in source:
                    source.append(number)
                thing, number = "item" if kind == "d" else "needs", item
            if number not in goals[thing]:
                goals[thing].append(number)
        self.item_names(q, goals["item"] + goals["needs"])
        return {k: v for k, v in goals.items() if v}

    def item_names(self, q, items):
        """"Garrick's Head: Garrick Padfoot" names an item when only one item has that source."""
        how = re.sub(r" \(inside [^)]*\)", "", self.t["ForeverHow"].get(q, {}).get("f") or "")
        for part in how.split("; "):
            name, colon, source = part.rpartition(": ")
            if not colon:
                continue
            owners = set(source.split(" or "))
            fits = [i for i in items if owners & {
                self.npcs[n][0] for n in self.sources[i]["mobs"]} | owners & {
                self.objects[n][0] for n in self.sources[i]["objects"]}]
            if len(fits) == 1:
                self.names.setdefault(fits[0], name)

    def following(self, q):
        after = self.t["ForeverHow"].get(q, {}).get("n")
        chain = self.t["ForeverChains"].get(q, {})
        if not after and len(chain) == 1:
            after = next(iter(chain))
        return after if after in self.rows else 0

    def quest(self, q):
        row, seed = self.rows[q], self.t["ForeverSeed"].get(q, {})
        rule, side = self.rules.get(q, {}), self.side(q)
        rewards = [int(i) for i in str(row[11]).split(",") if i]
        for item, name in names_of(row[10], rewards).items():
            self.names[item] = name
        out = {
            "name": row[1], "level": rule.get("lv", 0), "req": rule.get("ml", 0), "xp": row[4],
            "zone": self.area.get(self.place_names.get(row[2]), 0), "side": side,
            "races": rule.get("r", 0) | mask(row[8], RACES) if rule.get("r") or row[8] else 0,
            "classes": rule.get("c", 0) or mask(row[7], CLASSES),
            "all": rule.get("pa"), "any": rule.get("py"), "not": rule.get("ex"),
            "next": self.following(q), "rewards": rewards,
            "rep": [[int(n) for n in pair.split(":")] for pair in row[12].split(",") if pair],
            "again": q in self.repeatable or any(f in row[6] for f in "rdw"),
            "given": self.given.get(q),
            "goals": self.goals(q),
        }
        if seed.get("giver"):
            out["start"] = ["object" if seed.get("how") == "object" else "npc", self.person(
                seed["giver"], seed.get("how"), seed.get("m"), seed.get("x"), seed.get("y"), side)]
        if seed.get("turnin"):
            how = "object" if ("o", seed["turnin"]) in self.known \
                and ("n", seed["turnin"]) not in self.known else "npc"
            out["end"] = [how, self.person(seed["turnin"], how, seed.get("tm"),
                                           seed.get("tx"), seed.get("ty"), side)]
        return {k: v for k, v in out.items() if v}

    def build(self):
        self.names, self.sources = {}, defaultdict(lambda: {"mobs": [], "objects": []})
        self.repeatable = set(self.t["ForeverRepeatable"])
        self.given = defaultdict(list)
        for item, quests in self.t["ForeverItemGiven"].items():
            for q in array(quests):
                self.given[q].append(item)
        quests = {q: self.quest(q) for q in sorted(self.rows)}
        items = {}
        rewards = {item for q in quests.values() for item in q.get("rewards", ())}
        for item in sorted(rewards | set(self.names) | set(self.sources) | set(self.t["ForeverRewardInfo"])):
            quality, level, req = (int(n) for n in self.t["ForeverRewardInfo"].get(item, "-1,0,0").split(","))
            source = self.sources.get(item) or {"mobs": [], "objects": []}
            items[item] = [self.names.get(item, ""), quality, level, req, source["mobs"], source["objects"]]
        # A giver both sides use, or one whose side is unknown, is left open.
        faction = {n: "".join(sorted(s)) for n, s in self.sides.items() if "" not in s}
        npcs = {n: [name, faction.get(n, ""), places] for n, (name, places) in self.npcs.items()}
        return {"zones": self.zones, "parent": self.parent, "instances": self.instances,
                "npcs": npcs, "objects": self.objects, "items": items, "quests": quests}


def render(source):
    data = Builder(source).build()
    parts = [json.dumps(name) + ":" + (
        "{\n" + ",\n".join(json.dumps(str(k)) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                           for k, v in sorted(rows.items())) + "\n}") for name, rows in data.items()]
    return "{" + ",\n".join(parts) + "}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true", help="compare with the bundled file, write nothing")
    args = parser.parse_args()
    body = render(args.source)
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != body:
            raise SystemExit(f"{OUTPUT.name} differs from this VoidQuest checkout")
        return
    OUTPUT.write_text(body, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
