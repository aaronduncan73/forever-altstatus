"""Where the mailboxes stand, from the installed quest data."""
from forever_app.maps import outdoor, travel, whoserves
from forever_app.quests import questiedb

NAME = "Mailbox"
SIDES = {**dict.fromkeys((12, 55, 80), "A"), **dict.fromkeys((29, 68, 104), "H")}      # the factions of the capitals


def quest_data(plan):
    """[(the sides that can use it, zone, spot)] of every box with a known place, read once."""
    db = plan.db
    if getattr(db, "_mailboxes", None) is None:
        db._mailboxes = list(_quest_data(db, plan.zones, whoserves.quest_data(plan)))
    return db._mailboxes


def _quest_data(db, zones, people):
    for key in db.npc_meta:
        if not key.startswith("Object-") or not key.endswith("-S"):
            continue
        number = int(key[7:-2])
        row = db._small(key)
        if row.get(1) != NAME:
            continue
        for zone, x, y in db.object_places(number, most=9):
            mid = outdoor.zone_id(zones.get(zone, ""))
            spot = travel.to_world(mid, x / 100, y / 100) if mid and None not in (x, y) and x >= 0 else None
            if spot:
                yield SIDES.get(row.get(6)) or beside(spot, people), mid, spot


def beside(spot, people):
    """Whose town it is, by the nearest person with something to offer: Forever's own boxes don't say, and some of them
    stand in the other side's cities."""
    near = min(((travel.yards(spot, who.spot), factions) for factions, who in people if who.spot[0] == spot[0]), default=None)
    return near[1] if near else ""


def usable(plan, side):
    """[(zone, spot, source)] for a character of this side (1 or 2)."""
    if not plan or not plan.db:
        return []
    source = "Mailbox · " + questiedb.source(plan.db)
    return [(zone, spot, source) for whose, zone, spot in quest_data(plan) if "?AH"[side] in whose]
