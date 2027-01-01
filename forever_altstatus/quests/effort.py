"""How long a quest should take: what it asks for, evened out with how long it took your own characters and other players."""
from statistics import median
from typing import NamedTuple

from . import kills

COUNTED = 2     # what was expected of a quest weighs as much as doing it twice
NOTHING = kills.Work()


class Others(NamedTuple):
    """How long a quest took other players: the middle one of their times."""
    seconds: float
    players: int


def _evened(seconds, times, expected):
    """Minutes: what was measured, evened out with what was expected. The more often it was measured, the more that weighs."""
    minutes = max(0.5, seconds / 60.0)
    return minutes if expected is None else (minutes * times + expected * COUNTED) / (times + COUNTED)


def quest_minutes(pace, qid, zone, counted=None):
    """-> (minutes, how): how long a quest is likely to take. how is
    "timed" (median of your own times for it), "players" (nobody here has
    done it yet, so other players' times), "counted" (nobody at all, so what
    its work should take), "zone" (your average for quests in that zone) or
    "overall" (your average for any quest); None when nothing has been timed
    at all.

    `counted` is what the kills and the rest of its work should take. It
    evens out other players' times, and those your own: a quest's time is
    a share of the minutes of a whole log, and one character may have had a
    bad evening. The more often a quest was done, the more its times weigh.
    `pace` is experience.quest_pace's, with the "others" (qid -> Others)."""
    pace = pace or {"quests": {}, "zones": {}, "secs": 0, "count": 0}
    observations = sorted(t.secs for t in pace.get("measured", {}).get(qid, ()))
    if observations:
        sample = observations[:len(observations)//2] if len(observations) >= 4 else observations
        expected = counted if len(observations) <= 2 else None
        return max(0.5, _evened(median(sample), len(observations), expected)), "timed"
    expected, how = counted, "counted"
    others, own = pace.get("others", {}).get(qid), pace["quests"].get(qid)
    if others:
        expected, how = _evened(others.seconds, others.players, expected), "players"
    if own:
        expected, how = _evened(median(took.secs for took in own), len(own), expected), "timed"
    if expected is not None:
        return expected, how
    z = pace["zones"].get(zone)
    if z and z["quests"] >= 5:
        return max(0.5, z["secs"] / z["quests"] / 60.0), "zone"
    if pace["count"] >= 5:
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
