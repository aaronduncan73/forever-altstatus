"""Which inn to set a hearthstone to: the one nearest to where most quest XP is waiting, if moving is worth it."""
from typing import NamedTuple

from forever_altstatus.maps import towns
from forever_altstatus.quests import eligibility, zoneworth
from forever_altstatus.quests.groups import hubs
from forever_app.maps import outdoor, travel
from forever_altstatus.quests import experience
from forever_app.maps import whoserves

NEAR_ENOUGH = 180               # seconds: an inn that saves less on each trip isn't worth moving for
AROUND = 500                    # yards from an inn to the place its hearthstones are named after


class Inn(NamedTuple):
    seconds: float              # from there to the quests
    name: str
    spot: tuple
    zone: int


class Advice(NamedTuple):
    text: str
    zone: str                   # the zone of the inn that the text names, and its pin there
    pin: tuple


def richest(zx, row, done, log, finished, home=None):
    """Where the most quest XP is waiting. As in the list of zones, the places where other races start come last."""
    level = row["level"]
    if level >= experience.MAX_LEVEL:
        return None
    todo, _ = zx.open_quests(row["class"], row["race"], level, done, above=2)
    entries = []
    for i in sorted((todo.keys() | set(log)) - set(done) - set(finished)):
        q = zx.records.get(i)
        if not q or abs(q["level"] - level) > 2 or zx.instance_of(q["zone"]):
            continue
        if eligibility.status(i, q, level, done, log) not in ("open", "log"):
            continue
        xp = zx.xp_at(i, level)
        if xp <= 0:
            continue
        places = zx.quest_places(i)
        spot = places["do"] or (places["end"] if i in log else places["start"])
        if spot and not zx.instance_of(spot[0]) and outdoor.zone_id(zx.zone_name(spot[0])):
            entries.append(dict(id=i, xp=xp, zone_id=spot[0], where=spot[1:3]))
    stops = hubs(entries, zx.HUB_RADIUS)
    for h in stops:
        h["xp"] = sum(e["xp"] for e in h["quests"])
        h["zone"] = zx.zone_name(h["zone_id"])
    return max(stops, key=lambda h: (h["zone"] == home or not zoneworth.foreign(h["zone"], row["race"]), h["xp"]), default=None)


def without_casts(om, row) -> dict:
    """The hearthstone they have now would take them from any inn to where it is set, and then all inns are as near."""
    return dict(row, used={cast[0] for cast in om.travel.get("teleports", ())} | {8690})


def inns(goal, journey, plan):
    """Every inn of theirs that the quests can be reached from."""
    om, row, side = journey.om, without_casts(journey.om, journey.character), journey.side
    found = []
    # Direction matters: a flight may depart from an unknown node but
    # cannot land at one. Do not reverse a single search from the hub.
    for keeper in whoserves.everyone(om.travel, side, row["class"], row["level"], plan):
        if "Innkeeper" not in keeper.kinds or not keeper.zone:
            continue
        route = travel.plan(om, keeper.spot, goal, side, row["level"], known=journey.known, character=dict(row, flier=row.get("flier")))
        if route:
            found.append(Inn(route["seconds"], keeper.name, keeper.spot, keeper.zone))
    return found


def theirs(found, origin):
    """The inn a hearthstone set at `origin` goes to, or None."""
    near = [(travel.yards(origin, inn.spot), inn) for inn in found if origin and origin[0] == inn.spot[0]]
    away, inn = min(near, default=(AROUND + 1, None))
    return inn if away <= AROUND else None


def minutes(seconds):
    return "%d min" % round(seconds / 60) if seconds >= 60 else "under a minute"


def recommend(hub, journey, plan):
    if not hub or not journey or journey.side not in (1, 2):
        return None
    om = journey.om
    goal = travel.to_world(outdoor.zone_id(hub["zone"]), hub["x"] / 100, hub["y"] / 100)
    found = inns(goal, journey, plan) if goal else []
    if not found:
        return None
    best, bind = min(found), journey.character.get("bind")
    now = theirs(found, om.find(bind) if bind else None)
    inn = now if now and now.seconds - best.seconds <= NEAR_ENOUGH else best
    town, zone = om.place_name(inn.spot) or "", outdoor.ZONES[inn.zone][0]
    town = "" if town in zone else town                         # "Stormwind" says no more than "Stormwind City"
    called = "%s in %s" % (inn.name, ", ".join(filter(None, (town, zone))))
    away = "%s from the most quest XP (%s at %s %.0f, %.0f)" % (
        minutes(inn.seconds), format(hub["xp"], ","), towns.named(hub["zone"], hub["x"], hub["y"]), hub["x"], hub["y"])
    if inn is now:
        text = "Your hearthstone is well placed: %s is %s." % (called, away)
    elif now:
        text = "Set your hearthstone at %s: %s, and %s nearer than your inn now." % (called, away, minutes(now.seconds - best.seconds))
    else:
        text = "The best inn for your hearthstone is %s: %s." % (called, away)
    x, y = travel.to_zone(inn.zone, *inn.spot)
    return Advice(text, zone, (x * 100, y * 100, None, " · ".join(filter(None, (inn.name, town))), "Innkeeper"))
