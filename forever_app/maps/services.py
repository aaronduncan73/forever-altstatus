"""Nearest reachable service stops, using one search for all categories."""
from functools import cached_property

from forever_app.maps import outdoor
from forever_app.quests import questiedb
from forever_altstatus.maps import towns
from forever_altstatus.professions import trainers, training
from forever_app.maps import mailboxes, travel, whoserves, zoneborders


def place_words(place):
    """One line for a place that Access.visit or nearest gave."""
    seconds = (place["journey"] or {}).get("seconds")
    away = "" if seconds is None else "  ·  %d min away" % max(1, round(seconds / 60))
    return "%s, %s%s" % (place["name"], place["zone"], away)


def unlisted(db, profession, roster):
    """{npc: (name, title, None)} of the trainers whom Shortest Path doesn't list: Dalaran's, and those of the zones and
    camps that Forever added."""
    return {npc: (row[1], row[14], None) for npc, row in training.skill_trainers(db)
            if npc not in roster and row.get(1) and trainers.teaches(profession, row[14])}


def ranks(title, name, professions):
    """[(profession, rank)] this trainer teaches, without the ranks that come from a book or a quest."""
    return [(skill, rank) for skill in professions if skill in trainers.TRAINER_WORDS for rank in trainers.RANK_STEP
            if trainers.teaches_rank(title, name, rank)
            and (skill, rank) not in training.RANK_BOOKS and (skill, rank) not in training.RANK_QUESTS]


class Access:
    """What one character can get to, and how soon. One reach search per character: paths are only worked out for the
    places that are shown. `plan` holds the quest data, when it has been read, and `opened` the companion addon's mailboxes."""

    def __init__(self, om, start, side, character, known=None, plan=None, opened=()):
        self.om, self.start, self.side, self.plan = om, start, side, plan
        self.opened = opened
        self.cls, self.level = character.get("class"), character.get("level") or 1
        self.params = dict(side=side, character=character, level=self.level, known=known)
        self.reach, self.trips = {}, {}
        if start:
            travel.plan(om, start, start, reach=self.reach, **self.params)
            self.speed = travel.ground_speed(om, character, self.level)

    def ranked(self, locations):
        found = []
        for npc, name, title, mid, spot, source in locations:
            if not mid or not spot or (self.start and spot[0] not in self.reach):
                continue
            x, y = travel.to_zone(mid, *spot)
            if 0 <= x <= 1 and 0 <= y <= 1:
                found.append(dict(npc=npc, name=name, title=title, zone=towns.named(outdoor.ZONES[mid][0], x * 100, y * 100), mid=mid,
                                  x=x, y=y, source=source, spot=spot, estimate=self.soonest(self.reach, spot)))
        return sorted(found, key=lambda p: (p["estimate"], p["name"], p["spot"]))

    def soonest(self, reach, spot):
        """The seconds to a spot from where `reach` was counted. As in the way that is shown for it, a cast is only taken where it
        saves enough."""
        cost, worth = min(((cost + travel.yards(place, spot) * travel.DETOUR / self.speed, worth)
                           for place, cost, worth in reach.get(spot[0], ())), default=(float("inf"), 0))
        return cost - worth

    @cached_property
    def everyone(self):
        """[(what they offer, their place)] of whoever has something for this character, the nearest first."""
        people = {(p.name, p.spot): p for p in whoserves.everyone(self.om.travel, self.side, self.cls, self.level, self.plan)}
        return [(people[place["name"], place["spot"]].kinds, place) for place in self.ranked(
            (None, p.name, p.title, p.zone, p.spot, p.source) for p in people.values())]

    def serving(self, kind):
        """Everyone who offers this, the nearest first: the character's class for its trainers, or one of COMMON."""
        return [place for kinds, place in self.everyone if kind in kinds]

    @cached_property
    def mailboxes(self):
        """Every known mailbox this character can use, the nearest first."""
        return self.ranked((None, mailboxes.NAME, "", zone, spot, source)
                           for zone, spot, source in mailboxes.usable(self.plan, self.side, self.opened))

    def nearest(self):
        """{kind: the first of `serving`, with the way there}, for everything that anyone offers. A profession's ranks are
        kinds of their own, as (profession, rank)."""
        found = {}
        for kinds, place in self.everyone if self.start else ():
            for kind in (*kinds, *ranks(place["title"], place["name"], kinds)):
                if kind not in found and self.visit(place)["journey"]:
                    found[kind] = self.visit(place)
        return found

    def seconds(self, start, spots):
        """{spot: seconds to get there from `start`}, for those that can be reached."""
        reach = {}
        travel.plan(self.om, start, start, reach=reach, **self.params)  # pyright: ignore[reportArgumentType]
        return {spot: self.soonest(reach, spot) for spot in spots if reach.get(spot[0])}

    def visit(self, place):
        spot = place["spot"]
        if spot not in self.trips:
            self.trips[spot] = travel.plan(self.om, self.start, spot, **self.params) if self.start else None
        return dict(place, journey=self.trips[spot])

    def vendors(self, db, zones, npc_ids, trusted=False):
        """Where these people of the quest data stand, the nearest first. Somebody without a side is a foe, unless they
        are `trusted`: the giver of a quest that this side can take."""
        def locations():
            faction = {1: "A", 2: "H"}.get(self.side)
            for npc in npc_ids:
                if not faction or faction not in (db.npc_faction(npc) or (faction if trusted else "")):
                    continue
                info = db.npc(npc)
                for zone, x, y in db.npc_places(npc, most=10):
                    mid = outdoor.zone_id(zones.get(zone))
                    if mid and None not in (x, y) and 0 <= x <= 100 and 0 <= y <= 100:
                        spot = travel.to_world(mid, x / 100, y / 100)
                        yield npc, info.get(1) or f"NPC {npc}", info.get(14) or "", mid, spot, "Vendor · " + questiedb.source(db)
        return self.ranked(locations())

    def trainers(self, profession, db=None, zones=None, *, rank=None, teachers=(), skill=None):
        """Match explicit recipe instructors, or use profession and rank for promotion. With `skill`, leave out those
        who train only from a higher one."""
        if (profession, rank) in training.RANK_BOOKS or (profession, rank) in training.RANK_QUESTS:
            return []
        if self.side not in (1, 2):
            return []
        roles = {npc: whoserves.PROFESSIONS.get(line) for npc, line in self.om.travel.get("professions", ())}
        candidates = {}
        roster = set()
        for npc, name, title, mask, spot, _, _ in self.om.travel.get("services", ()):
            roster.add(npc)
            if not mask & self.side:
                continue
            if roles.get(npc) != profession and npc not in teachers:
                continue
            if teachers and npc not in teachers:
                continue
            candidates[npc] = (name, title, tuple(spot))
        if db:
            if not teachers:
                candidates.update(unlisted(db, profession, roster))
            for npc in teachers:
                if npc not in roster:
                    row = db.npc(npc)
                    if row.get(1):
                        candidates[npc] = row[1], row.get(14) or "", None

        def locations():
            for npc, (name, title, spot) in candidates.items():
                if rank and not trainers.teaches_rank(title, name, rank):
                    continue
                if skill is not None and trainers.trains_from(title) > skill:
                    continue
                # Explicit quest zones avoid city rectangles overlapping neighbouring towns.
                if db:
                    flag = db.npc_faction(npc)
                    if (flag or spot is None) and ("H" if self.side == 2 else "A") not in (flag or ""):
                        continue
                    for zone, x, y in db.npc_places(npc, most=5):
                        mid = outdoor.zone_id((zones or {}).get(zone))
                        if mid and None not in (x, y) and 0 <= x <= 100 and 0 <= y <= 100:
                            yield npc, name, title, mid, travel.to_world(mid, x / 100, y / 100), \
                                "Trainer · " + questiedb.source(db)
                            break
                    else:
                        if spot:
                            yield npc, name, title, zoneborders.zone_of(spot), spot, "Trainer · Shortest Path"
                elif spot:
                    yield npc, name, title, zoneborders.zone_of(spot), spot, "Trainer · Shortest Path"
        return self.ranked(locations())

