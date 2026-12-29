"""The bundled quest data (VoidQuest, GPL-3), read when QuestieDB isn't installed.

BundledDB answers in the same rows as an installed QuestieDB, so nothing that asks about quests
needs to know which one it has. tools/make_questdata.py writes data/voidquest/quests.json.

It has no vendors' stock, no NPC titles, services or levels, no quest text, and it doesn't say
what kind of item a reward is. Quest givers known only by name have numbers below zero.
Which quests need an elite, and what each asks for, comes from data/elites, which tools/make_elites.py writes.
"""
import json

from forever_app.program import errlog
from forever_app.quests import voidquest
from forever_app.quests.questiedb import Geography, QuestieDB
from forever_altstatus.quests.kills import Foes, Work

CREDIT = voidquest.CREDIT
MAPPED = {"level": 5, "req": 4, "races": 6, "classes": 7, "zone": 17, "next": 22}
LISTS = {"all": 12, "any": 13, "not": 16}
ENDS = {"start": 2, "end": 3}
TOP = 60
DOORS = {"Uldaman": 1418, "Ruins of Lordaeron": 1420}       # on a border, and above the city
KINDS = ("npc", "object", "item")
GOALS = ("kill", "object", "item", "rep", "credit")


def _listed(name):
    """One of the lists in data/elites."""
    try:
        return json.loads((voidquest.DATA.parent / "elites" / name).read_text(encoding="utf8"))
    except (OSError, ValueError):
        errlog.note()
        return {"sides": {}, "quests": {}}


def _spawns(places):
    return {int(zone): points for zone, points in places.items()}


class BundledDB(QuestieDB):
    bundled = True

    def __init__(self):
        self.sv_dir = None
        self.meta, self.npc_meta = {}, {}
        self._factions, self._starters, self._items, self._quests = {}, {}, {}, {}
        data = voidquest.load("quests")
        if not data:
            raise FileNotFoundError("The bundled quest data is missing")
        self.data, self.listed, self.asked = data, _listed("elites.json"), _listed("work.json")["quests"]
        self.sides = {int(q): row.get("side", "") for q, row in data["quests"].items()}
        for number, (name, faction, places) in data["npcs"].items():
            self.npc_meta[f"Npc-{number}-S"] = {1: name, 13: faction or None,
                                                9: next(map(int, places), 0)}
            self.npc_meta[f"Npc-{number}-7"] = _spawns(places)
        for number, (name, places) in data["objects"].items():
            self.npc_meta[f"Object-{number}-S"] = {1: name}
            self.npc_meta[f"Object-{number}-4"] = _spawns(places)
        for number, (name, _, level, req, mobs, objects) in data["items"].items():
            self.meta[f"Item-{number}-S"] = {1: name or None, 9: level, 10: req}
            self.meta[f"Item-{number}-2"], self.meta[f"Item-{number}-3"] = mobs, objects
        for number, row in data["quests"].items():
            self._quest(int(number), row)

    def _quest(self, qid, row):
        key = f"Quest-{qid}-"
        small = {index: row.get(name, 0) for name, index in MAPPED.items()}
        small[1] = row["name"]
        small[24] = int(row.get("again", False))
        fields = {index: row[name] for name, index in LISTS.items() if name in row}
        for name, index in ENDS.items():
            if name in row:
                kind, number = row[name]
                fields[index] = [[number] if kind == k else [] for k in KINDS]
        goals = row.get("goals", {})
        fields[10] = [[[number] for number in goals.get(kind, ())] for kind in GOALS]
        fields[21] = [*row.get("given", ()), *goals.get("needs", ())]
        fields[26] = row.get("rep", [])
        # Without a level its XP can't be worked out, so it is never offered as a new quest.
        small["p"] = sum(2 ** (index - 1) for index in fields if index != 2 or row.get("level"))
        self.meta[key + "S"] = small
        self.meta.update((key + str(index), value) for index, value in fields.items())
        for item in row.get("rewards", ()):
            self.meta.setdefault(f"Item-{item}-6", []).append(qid)

    # The rows are ready to use: nothing to unpack.
    def _decode(self, key):
        return self.meta.get(key)

    def _small(self, key):
        return self.npc_meta.get(key) or {}

    def delivery(self, quest_id):
        return False            # nearly half the quests with objectives have none in this data

    def elites(self, quest_id, friends):
        if self.listed["sides"].get(str(quest_id), friends) != friends:
            return []
        return [(name, level) for name, level in self.listed["quests"].get(str(quest_id), ())]

    def work(self, quest_id, friends):
        if str(quest_id) not in self.asked:
            return None
        things, more, *foes = self.asked[str(quest_id)]
        return Work(tuple(Foes(count, level, bool(elite), frozenset(who)) for count, level, elite, *who in foes), things, more)

    def npc_faction(self, npc_id):
        return self.npc(npc_id).get(13)

    def other_faction(self, quest_id, horde):
        side = self.sides.get(quest_id)
        return bool(side) and side != ("H" if horde else "A")

    def zone_names(self):
        return {int(area): name for area, name in self.data["zones"].items()}

    def geography(self):
        # A level 60 quest is listed with what a level 60 earns: a ninth of what it gives below that.
        quests = {int(q): (row["level"], row["xp"] * (9 if row["level"] >= TOP else 1)) for q, row in self.data["quests"].items()
                  if row.get("level") and row.get("xp")}
        return Geography(quests, {int(a): b for a, b in self.data["parent"].items()},
                         {int(a): name for a, name in self.data["instances"].items()}, self._doors())

    def _doors(self):
        """Dungeon entrances, from the bundled world map."""
        from forever_app.maps import outdoor, travel, zoneborders
        areas = {name: area for area, name in self.zone_names().items()}
        doors = {}
        for name, spot, *_ in travel.OpenMap(None).instances:
            mid = DOORS.get(name) or zoneborders.zone_of(spot)
            if mid in outdoor.ZONES and outdoor.ZONES[mid][0] in areas:
                x, y = travel.to_zone(mid, *spot)
                doors.setdefault(name, []).append((areas[outdoor.ZONES[mid][0]], x * 100, y * 100))
        return doors


def quest_reader(sv_dir):
    """The installed QuestieDB, else the quest data that comes with the program."""
    try:
        return QuestieDB(sv_dir)
    except FileNotFoundError:
        return BundledDB()
