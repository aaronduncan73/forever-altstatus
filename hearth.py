"""Pick a place to quest first. Only then compare travel from friendly inns."""
from forever_altstatus.quests import eligibility
from forever_altstatus.quests.groups import hubs
import outdoor
import services
import travel
from forever_altstatus.quests import experience


def richest(zx, row, done, log, finished):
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
    return max(stops, key=lambda h: h["xp"], default=None)


def comparison(current, best):
    if current is None:
        return "Current inn unknown"
    delta = current - best
    if delta <= 180:
        return "Your hearth is fine"
    return f"Move it: saves about {round(delta / 60)} min per trip"


def recommend(hub, journey, fallback):
    if not hub or not journey:
        return None
    om, row, side = journey.om, journey.character, journey.side
    if side not in (1, 2):
        return None
    goal = travel.to_world(outdoor.zone_id(hub["zone"]), hub["x"]/100, hub["y"]/100)
    if not goal:
        return None
    rows = services.candidates(om.travel, side, row["class"], row["level"])
    inns = [(name, spot) for name, _, spot, kinds in rows if "Innkeeper" in kinds]
    if not inns and fallback:
        inns = [(name, spot) for name, _, spot, kinds in services.questie(fallback, side, row["class"])
                if "Innkeeper" in kinds]
    times = []
    # Direction matters: a flight may depart from an unknown node but
    # cannot land at one. Do not reverse a single search from the hub.
    for name, spot in inns:
        mid = travel.zone_at(*spot)
        if not mid:
            continue
        route = travel.plan(om, spot, goal, side, row["level"], known=journey.known, character=dict(row, flier=journey.character.get("flier")))
        if route:
            times.append((route["seconds"], name, spot, mid))
    if not times:
        return None
    best, name, spot, mid = min(times)
    bind = row.get("bind")
    origin = om.find(bind) if bind else None
    current = None
    if origin:
        nearby = [(travel.yards(origin, p), seconds) for seconds, _, p, _ in times if origin[0] == p[0]]
        if nearby and min(nearby)[0] <= 500:
            current = min(nearby)[1]
    x, y = travel.to_zone(mid, *spot)
    # Overlapping map rectangles can put a town in the wrong zone.
    town = om.place_name(spot)
    for sub, candidate, point in om.subzones:
        if sub == town and point[0] == spot[0] and candidate in outdoor.ZONES and travel.yards(point, spot) <= 450:
            u, v = travel.to_zone(candidate, *spot)
            if 0 <= u <= 1 and 0 <= v <= 1:
                mid, x, y = candidate, u, v
                break
    zone = outdoor.ZONES[mid][0]
    if town and town != zone:
        name += " · " + town
    area = "{zone} {x:.0f},{y:.0f}".format(**hub)
    minutes = str(round(best/60)) if best >= 60 else "<1"
    text = (f"Recommended hearth: {name}, {zone} ({minutes} min to {area}, {hub['xp']:,} XP available)"
            f"\n{comparison(current, best)} · open quests within two levels, excluding ready hand-ins")
    return text, zone, (x*100, y*100, None, name, "Innkeeper")
