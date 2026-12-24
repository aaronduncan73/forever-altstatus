"""Nearest reachable service stops, using one search for all categories."""
from forever_altstatus.professions.addons import SKILLUP_PROFESSIONS
import charread
import outdoor
import questiedb
from forever_altstatus.professions import trainers
import travel
from forever_altstatus.professions import training

PROFESSIONS = {**SKILLUP_PROFESSIONS, 182: "Herbalism", 393: "Skinning", 356: "Fishing"}
COMMON = ("Innkeeper", "Banker", "Auctioneer", "Flight master", "Food", "Drink")


def place_words(place):
    """One line for a place that Access.visit or nearest gave."""
    seconds = (place["journey"] or {}).get("seconds")
    away = "" if seconds is None else "  ·  %d min away" % max(1, round(seconds / 60))
    return "%s, %s%s" % (place["name"], place["zone"], away)


def roles(flags, title, name):
    # Several mount merchants also carry the innkeeper flag in classic-db.
    if flags & 128 and "Innkeeper" in (title + name):
        yield "Innkeeper"
    if flags & 256:
        yield "Banker"
    if flags & 4096:
        yield "Auctioneer"
    if flags & 8:
        yield "Flight master"


def candidates(data, side, cls, level):
    trainers = {n: (charread.CLASSES.get(c), cap) for n, c, cap in data.get("trainers", ())}
    professions = dict(data.get("professions", ()))
    food, drink = set(data.get("food", ())), set(data.get("drink", ()))
    for npc, name, title, faction, spot, flags, stock in data.get("services", ()):
        if faction & side != side:
            continue
        kinds = list(roles(flags, title, name))
        if food.intersection(stock):
            kinds.append("Food")
        if drink.intersection(stock):
            kinds.append("Drink")
        trained, cap = trainers.get(npc, (None, 0))
        if cls and trained == cls and (not cap or cap >= level):
            kinds.append(cls)
        if professions.get(npc) in PROFESSIONS:
            kinds.append(PROFESSIONS[professions[npc]])
        if kinds:
            yield name, title, tuple(spot), kinds


def questie(plan, side, cls):
    """Conservative fallback where only Questie NPC flags and titles are available."""
    db = plan.db
    faction = "H" if side == 2 else "A"
    for key in db.npc_meta:
        if not key.startswith("Npc-") or not key.endswith("-S"):
            continue
        npc = int(key[4:-2])
        row = db.npc(npc)
        if faction not in (row.get(13) or ""):
            continue
        name, title, flags = row.get(1) or "", row.get(14) or "", row.get(15) or 0
        kinds = list(roles(flags, title, name))
        if flags & 4:
            kinds.extend(k for k in ("Food", "Drink") if k in title)
        if flags & 16:
            if cls and cls + " Trainer" in title:
                kinds.append(cls)
            kinds.extend(p for p, words in trainers.TRAINER_WORDS.items() if any(w in title for w in words))
        if kinds:
            for zone, x, y in db.npc_places(npc, most=3):
                if None not in (x, y):
                    mid = outdoor.zone_id(plan.zones.get(zone, ""))
                    spot = travel.to_world(mid, x / 100, y / 100)
                    if spot:
                        yield name, title, spot, kinds


def nearest(om, start, side, character, known=None, fallback=None):
    """Same network and final walking estimate as What next. Only expand winning routes."""
    if not om or not start or side not in (1, 2):
        return {}
    cls, level = character.get("class"), character.get("level") or 1
    params = dict(side=side, level=level, character=character, known=known)
    reach = {}
    travel.plan(om, start, start, reach=reach, **params)
    speed = travel.ground_speed(om, character, level)
    best = {}

    def consider(rows, source):
        for name, title, spot, kinds in rows:
            mid = travel.zone_at(*spot)
            if not mid or spot[0] not in reach:
                continue
            cost = min(t + travel.yards(p, spot) * travel.DETOUR / speed for p, t in reach[spot[0]])
            ranks = []
            for skill in kinds:
                if skill not in trainers.TRAINER_WORDS:
                    continue
                for rank in trainers.RANK_STEP:
                    key = skill, rank
                    if trainers.teaches_rank(title, name, rank) and key not in training.RANK_BOOKS and key not in training.RANK_QUESTS:
                        ranks.append(key)
            for kind in kinds + ranks:
                if kind not in best or cost < best[kind][0]:
                    best[kind] = cost, name, title, mid, spot, source

    consider(candidates(om.travel, side, cls, level), "Shortest Path Forever + classic-db")
    if not best and fallback:
        consider(questie(fallback, side, cls), questiedb.source(fallback.db))
    found, trips = {}, {}
    for kind, (_, name, title, mid, spot, source) in best.items():
        if spot not in trips:
            trips[spot] = travel.plan(om, start, spot, **params)
        if trips[spot]:
            x, y = travel.to_zone(mid, *spot)
            found[kind] = dict(name=name, title=title, zone=outdoor.ZONES[mid][0], mid=mid,
                               x=x, y=y, journey=trips[spot], source=source)
    return found


def unlisted(db, profession, roster):
    """{npc: (name, title, None)} of Dalaran's trainers, whom Shortest Path doesn't list."""
    return {npc: (row[1], row[14], None) for npc, row in training.skill_trainers(db)
            if npc not in roster and row.get(1) in trainers.DALARAN and trainers.teaches(profession, row[14])}


class Access:
    """One reach search per character. Expand paths only for displayed destinations."""

    def __init__(self, om, start, side, character, known=None):
        self.om, self.start, self.side = om, start, side
        self.params = dict(side=side, character=character, level=character.get("level") or 1, known=known)
        self.reach, self.trips = {}, {}
        if start:
            travel.plan(om, start, start, reach=self.reach, **self.params)
            self.speed = travel.ground_speed(om, character, self.params["level"])

    def ranked(self, locations):
        found = []
        for npc, name, title, mid, spot, source in locations:
            if not mid or not spot or (self.start and spot[0] not in self.reach):
                continue
            cost = min((t + travel.yards(p, spot) * travel.DETOUR / self.speed
                        for p, t in self.reach.get(spot[0], ())), default=float("inf"))
            x, y = travel.to_zone(mid, *spot)
            if 0 <= x <= 1 and 0 <= y <= 1:
                found.append(dict(npc=npc, name=name, title=title, zone=outdoor.ZONES[mid][0], mid=mid,
                                  x=x, y=y, source=source, spot=spot, estimate=cost))
        return sorted(found, key=lambda p: (p["estimate"], p["name"], p["spot"]))

    def serving(self, kind):
        """Everyone who offers this: a class for its trainers, or one of COMMON."""
        cls = kind if kind not in COMMON else None
        return self.ranked((None, name, title, travel.zone_at(*spot), spot, "Shortest Path Forever + classic-db")
                           for name, title, spot, kinds in candidates(self.om.travel, self.side, cls, self.params["level"])
                           if kind in kinds)

    def seconds(self, start, spots):
        """{spot: seconds to get there from `start`}, for those that can be reached."""
        reach = {}
        travel.plan(self.om, start, start, reach=reach, **self.params)  # pyright: ignore[reportArgumentType]
        return {spot: min(t + travel.yards(p, spot) * travel.DETOUR / self.speed for p, t in reach[spot[0]])
                for spot in spots if reach.get(spot[0])}

    def visit(self, place):
        spot = place["spot"]
        if spot not in self.trips:
            self.trips[spot] = travel.plan(self.om, self.start, spot, **self.params) if self.start else None
        return dict(place, journey=self.trips[spot])

    def vendors(self, db, zones, npc_ids):
        def locations():
            faction = {1: "A", 2: "H"}.get(self.side)
            for npc in npc_ids:
                if not faction or faction not in (db.npc_faction(npc) or ""):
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
        roles = dict(self.om.travel.get("professions", ()))
        candidates = {}
        roster = set()
        for npc, name, title, mask, spot, _, _ in self.om.travel.get("services", ()):
            roster.add(npc)
            if not mask & self.side:
                continue
            if PROFESSIONS.get(roles.get(npc)) != profession and npc not in teachers:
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
                            yield npc, name, title, travel.zone_at(*spot), spot, "Trainer · Shortest Path"
                elif spot:
                    yield npc, name, title, travel.zone_at(*spot), spot, "Trainer · Shortest Path"
        return self.ranked(locations())

