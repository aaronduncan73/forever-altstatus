"""Where a quest is taken, worked on and handed in, as far as Questie's data says."""
import math

from forever_app.maps import outdoor, travel
from forever_app.program import errlog
from forever_app.quests import questiedb

# The Darkmoon Faire's traders stand in the data all year, but come for a week a month, with a few of each thing.
FAIR = {14822, 14827, 14828, 14829, 14832, 14833, 14841, 14844, 14845, 14846, 14847, 14860}
KINDS = "kill", "object", "item", "rep", "credit"


class QuestPlaces:
    """`zones` is the ZoneXP that knows the zones, with its QuestieDB in `db`."""

    def __init__(self, zones):
        self.zones, self.db = zones, zones.db

    def of(self, qid):
        """{"start", "end", "do"}, as ZoneXP.quest_places says."""
        home = (self.zones.records.get(qid) or {}).get("zone") or 0
        try:
            start = self.person(self.db.starters(qid), home)
            end = self.person(self.db._safe("Quest-%d-3" % qid), home)
            return {"start": start, "end": end, "do": self.work(qid, home, start or end)}
        except questiedb.DAMAGED:
            errlog.note()
            return {"start": None, "end": None, "do": None}

    def points(self, places):
        return [(self.zones.top_zone(zone), x, y) for zone, x, y in places if x is not None and y is not None]

    def people(self, ids, middle=True):
        return [p for n in ids if isinstance(n, int) for p in self.points(self.db.npc_places(n, most=4, middle=middle))]

    def things(self, ids, middle=True):
        return [p for o in ids if isinstance(o, int) for p in self.points(self.db.object_places(o, most=4, middle=middle))]

    def person(self, data, home):
        """The first who gives or takes it with a known place, in the quest's own zone if they are there, and their name."""
        npcs, objects = [*(data if isinstance(data, list) else ()), None, None][:2]
        known = [(self.people, npcs, lambda n: self.db.npc(n).get(1)), (self.things, objects, self.db.object_name)]
        for find, ids, name in known:
            for one in ids or []:
                found = find([one], middle=False)
                if found:
                    return next((p for p in found if p[0] == home), found[0]) + (name(one) or "",)
        return None

    def work(self, qid, home, near):
        """The middle of what the quest asks for, in the quest's own zone where it has some."""
        goals = self.db._safe("Quest-%d-10" % qid) or []
        if isinstance(goals, dict):
            goals = [goals.get(i) for i in range(1, 6)]
        spots = []
        for kind, part in zip(KINDS, goals):
            wanted = [entry[0] for entry in part or [] if isinstance(entry, list) and entry and isinstance(entry[0], int)]
            if kind in ("kill", "credit"):
                spots += self.people(wanted)
            elif kind == "object":
                spots += self.things(wanted)
            elif kind == "item":
                for item in wanted:
                    spots += self.item(item, home, near)
        spots = [p for p in spots if p[0] == home] or spots
        if not spots:
            return None
        zone = spots[0][0]
        spots = [p for p in spots if p[0] == zone]
        return zone, sum(p[1] for p in spots) / len(spots), sum(p[2] for p in spots) / len(spots)

    def item(self, item, home, near):
        """Where to get it: in the quest's own zone if it is there, else from the nearest trader, else at the nearest
        source. What many creatures drop is in no particular place."""
        found = self.db.item_sources(item)
        sold = self.people([n for n in found["vendors"] if n not in FAIR], middle=False)
        loose = self.people(found["drops"]) + self.things(found["objects"])
        for places in (sold, loose):
            if here := [p for p in places if p[0] == home]:
                return here if places is loose else [self.nearest(here, near)]
        one = self.nearest(sold or loose, near)
        return [one] if one else []

    def nearest(self, places, near):
        start = self.spot(near)

        def away(place):
            spot = self.spot(place)
            return travel.yards(start, spot) if start and spot and spot[0] == start[0] else math.inf
        return min(places, key=away, default=None)

    def spot(self, place):
        zone = outdoor.zone_id(self.zones.zone_name(place[0])) if place else None
        return travel.to_world(zone, place[1] / 100, place[2] / 100) if zone else None
