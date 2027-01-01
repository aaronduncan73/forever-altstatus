"""Quest XP, and how long quests really took.

The same XP formula as Questie's QuestieXP.lua, with Forever's 50% floor.
"""
from typing import NamedTuple

XP_TO_LEVEL = [400, 900, 1400, 2100, 2800, 3600, 4500, 5400, 6500, 7600,
               8800, 10100, 11400, 12900, 14400, 16000, 17700, 19400, 21300, 23200,
               25200, 27300, 29400, 31700, 34000, 36400, 38900, 41400, 44300, 47400,
               50800, 54500, 58600, 62800, 67100, 71600, 76100, 80800, 85700, 90700,
               95800, 101000, 106300, 111800, 117500, 123200, 129100, 135100, 141200,
               147500, 153900, 160400, 167100, 173900, 180800, 187900, 195000, 202300,
               209800]
MAX_LEVEL = 60


def _server_round(xp):
    if xp <= 100:
        return 5 * int((xp + 2) // 5)
    if xp <= 500:
        return 10 * int((xp + 5) // 10)
    if xp <= 1000:
        return 25 * int((xp + 12) // 25)
    return 50 * int((xp + 25) // 50)


def quest_xp(base_xp, quest_level, char_level):
    """XP for one quest at char_level: 100% down to 50% for low quests."""
    if not base_xp or char_level >= MAX_LEVEL:
        return 0
    mult = max(5, min(10, 2 * (quest_level - char_level) + 20))
    return _server_round(base_xp * mult / 10)


def far_below(quest_level, char_level):
    """Low enough to give half its XP, the least a quest can. Nothing is at the level cap, where no quest gives XP."""
    return char_level < MAX_LEVEL and quest_level <= char_level - 8


def after(level, into, xp):
    """-> (level, XP into it) once `xp` more is earned."""
    into += xp
    while level < MAX_LEVEL and into >= XP_TO_LEVEL[level - 1]:
        into -= XP_TO_LEVEL[level - 1]
        level += 1
    return level, into


def levels_worth(level, into, xp):
    """How many levels `xp` buys from `level` with `into` XP already earned. The rest of a level is a part of one."""
    levels = 0.0
    while xp > 0 and level < MAX_LEVEL:
        whole = XP_TO_LEVEL[level - 1]
        here = min(xp, max(1, whole - into))
        levels += here / whole
        xp -= here
        level += 1
        into = 0
    return levels

PACE_GAP = 20 * 60          # no quest event for this long = a break


class Took(NamedTuple):
    """One time that a character did a quest."""
    secs: float
    level: int | None = None        # theirs, as they handed it in
    when: float = 0


def quest_pace(journeys, quest_zone, gap=PACE_GAP, *, recordings=None):
    """How long quests really took, from Questie's journeys.

    journeys: {character: [event]} (altdata.collect_journeys).
    quest_zone(questID) -> zone, or None to leave the quest out.

    Play time is the time between journey events, except gaps longer than
    `gap` (logged off, AFK, doing something else). Each stretch is shared
    between the quests in the log for the zone of the next quest event
    (or every quest in the log, or the quest about to be taken, travelling
    to it). A quest's time is its share from taking it to handing it in.

    -> {"zones": {zone: {"secs", "quests"}}, "quests": {questID: [Took]},
        "secs", "count"} (the last two over every zone)."""
    zones, quests = {}, {}
    for events in journeys.values():
        active = {}                      # questID -> zone, in the log
        share = {}                       # questID -> seconds so far
        prev = None
        for e in events:
            t = e.get("Timestamp") or 0
            qid = e.get("Quest") if e.get("Event") == "Quest" else None
            zone = quest_zone(qid) if qid else None
            if prev is not None and 0 < t - prev <= gap:
                pool = [q for q, z in active.items() if zone is not None and z == zone]
                pool = pool or list(active) or ([qid] if qid else [])
                for q in pool:
                    share[q] = share.get(q, 0.0) + (t - prev) / len(pool)
            prev = t
            if not qid:
                continue
            kind = e.get("SubType")
            if kind == "Accept":
                active[qid] = zone
                continue
            took = qid in active
            active.pop(qid, None)
            secs = share.pop(qid, 0.0)
            if zone is None or not took:
                continue                 # taken before the journey began
            z = zones.setdefault(zone, {"secs": 0.0, "quests": 0})
            z["secs"] += secs            # abandoned quests cost time too
            if kind == "Complete":
                z["quests"] += 1
                quests.setdefault(qid, []).append(Took(secs, e.get("Level"), t))
    measured = recorded_times(recordings or {})
    quests.update(measured)
    return {"zones": zones, "quests": quests, "measured": measured,
            "secs": sum(z["secs"] for z in zones.values()),
            "count": sum(z["quests"] for z in zones.values())}


def recorded_times(recordings):
    """Only verified acceptance-to-hand-in timings can override Questie or be shared."""
    times = {}
    for ledger in recordings.values():
        for q in ledger["quests"]:
            if q.get("complete") is True and q["seconds"] > 0:
                times.setdefault(q["id"], []).append(Took(q["seconds"], q["level"], q["at"]))
    return {qid: sorted(values, key=lambda t: t.when) for qid, values in times.items()}
