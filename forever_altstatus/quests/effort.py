"""How long a quest should take: what it asks for, evened out with how long it took your own characters."""
from statistics import median

from . import kills

COUNTED = 2     # what the minutes counted from a quest's work weigh, against 1 for each time that somebody did it
NOTHING = kills.Work()


def quest_minutes(pace, qid, zone, counted=None):
    """-> (minutes, how): how long a quest is likely to take. how is
    "timed" (median of your own times for it), "counted" (nobody has done
    it yet, so what its work should take), "zone" (your average for quests
    in that zone) or "overall" (your average for any quest); None when
    nothing has been timed at all.

    `counted` is what the kills and the rest of its work should take. It
    evens out your own times as well: they share the minutes of a whole
    log, and one character may have had a bad evening. The more often a
    quest was done, the more its times weigh."""
    times = pace["quests"].get(qid) if pace else None
    if times:
        own = max(0.5, median(times) / 60.0)
        return own if counted is None else (own * len(times) + counted * COUNTED) / (len(times) + COUNTED), "timed"
    if counted is not None:
        return counted, "counted"
    z = pace["zones"].get(zone) if pace else None
    if z and z["quests"] >= 5:
        return max(0.5, z["secs"] / z["quests"] / 60.0), "zone"
    if pace and pace["count"] >= 5:
        return max(0.5, pace["secs"] / pace["count"] / 60.0), "overall"
    return None, None


def of(source, qid, zone, friends, pace, way):
    """-> (what it asks for, minutes, how). What it asks for is None where the quest data doesn't say, and the minutes are None where
    nothing is known at all. `friends`: the side that isn't fought, "A" or "H". `way(places)`: minutes between the places of the
    quest, as handins.walk counts them."""
    db = getattr(source, "db", None)
    work = db.work(qid, friends) if db else None
    minutes, how = quest_minutes(pace, qid, zone, None if work is None else work.minutes + way(source.quest_places(qid)))
    return work, minutes, how


def share(quests, level):
    """Quests that are done together take less than one by one: a creature counts for all that ask for it. Notes what each still
    "needs", and makes its "kills" and "minutes" less to match. "asks" and "work" are those of the quest by itself."""
    for quest, needs in zip(quests, kills.share([quest["asks"] for quest in quests])):
        quest["needs"] = needs
        if needs != quest["asks"]:
            quest["kills"] = needs.xp(level)
            quest["minutes"] -= quest["work"] * (1 - needs.minutes / quest["asks"].minutes)
