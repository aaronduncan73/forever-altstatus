"""Who sells, gives or drops an item, as lines whose names can become links."""
from forever_app.quests import questiedb
from forever_altstatus.maps import towns

FACTION_WORD = {"A": "Alliance", "H": "Horde"}
MOST_VENDORS, MOST_QUESTS, MOST_NAMES = 4, 3, 3


def text(line):
    return "".join(piece[0] for piece in line)


class Sources:
    """One item's lines. Each is a list of (text, None or (kind, ID, name))."""

    def __init__(self, db, zones, side):
        self.db, self.zones, self.side = db, zones, side

    def find(self, item_id):
        """-> (kind, lines): kind is the best way to get it, "vendor", "quest", "drop", "object" or None."""
        found = self.db.item_sources(item_id)
        ways = [(kind, make(found[key])) for kind, key, make in (
            ("vendor", "vendors", self.vendors), ("quest", "quests", self.quests),
            ("drop", "drops", self.drops), ("object", "objects", self.objects)) if found.get(key)]
        return (ways[0][0] if ways else None), [line for _kind, lines in ways for line in lines]

    def place(self, npc_id):
        spots = []
        for zone, x, y in self.db.npc_places(npc_id):
            name = self.zones.get(zone, "")
            if name:
                spots.append(towns.named(name, x, y) + (" %.1f, %.1f" % (x, y) if x is not None else ""))
        return "; ".join(spots)

    def person(self, npc_id, where=True):
        npc = self.db.npc(npc_id)
        name = npc.get(1) or "NPC %d" % npc_id
        side = FACTION_WORD.get(npc.get(13))
        spot = self.place(npc_id) if where else ""
        after = (" (%s)" % side if side else "") + (", " + spot if spot else "")
        return [(name, ("npc", npc_id, name)), (after, None)]

    def vendors(self, ids):
        # Vendors your characters' side can use come first.
        ids = sorted(ids, key=lambda n: self.side not in (self.db.npc(n).get(13) or self.side))
        lines = [[("Sold by ", None), *self.person(n)] for n in ids[:MOST_VENDORS]]
        if len(ids) > MOST_VENDORS:
            lines.append([("  and %d more vendors" % (len(ids) - MOST_VENDORS), None)])
        return lines

    def quests(self, ids):
        lines = []
        for quest_id in ids[:MOST_QUESTS]:
            quest = self.db.quest(quest_id) or {}
            name = str(quest.get("name") or quest_id)
            line = [("Reward from the quest ", None), (name, ("quest", quest_id, name))]
            if quest.get("level"):
                line.append((" (level %d)" % quest["level"], None))
            start = self.db.starters(quest_id)
            givers = start[0] if isinstance(start, list) and start and isinstance(start[0], list) else []
            if givers:
                line += [(", from ", None), *self.person(givers[0])]
            lines.append(line)
        return lines

    def drops(self, ids):
        if len(ids) == 1:
            return [[("Drops from ", None), *self.person(ids[0])]]
        return [self.few("Drops from ", [self.person(n, False) for n in ids])]

    def objects(self, ids):
        named = [(o, self.db.object_name(o) or questiedb.UNNAMED) for o in ids]
        return [self.few("Found in ", [[(name, ("object", o, name))] for o, name in named])]

    @staticmethod
    def few(start, people):
        people = list({text(p): p for p in reversed(people)}.items())[::-1]
        line = [(start, None)]
        for n, (_words, pieces) in enumerate(people[:MOST_NAMES]):
            line += [(", ", None)] * bool(n) + pieces
        if len(people) > MOST_NAMES:
            line.append((" and %d more" % (len(people) - MOST_NAMES), None))
        return line
