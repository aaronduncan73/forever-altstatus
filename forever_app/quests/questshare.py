"""Quest times that players swap: how long each quest took your characters, and what everyone's times add up to.

A quest is shared as its number, the level and the seconds of each time that it was done, and the month of the last. See
swaps.py. In the program your own times come first, then those of other players, then what the quest asks for (effort.py).
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import median

from forever_app.program import errlog
from forever_app.quests import bundledtimes
from forever_app.saved import swaps
from forever_altstatus.quests.effort import Others
from forever_altstatus.quests.experience import MAX_LEVEL

TIMES = 50          # of one quest
LONGEST = 6 * 3600  # seconds. A break of 20 minutes ends the count, so the longest of 815 real ones was 32 minutes
USUAL = 20 * 60     # so many are never too long
LONG, SHORT = 8, 30     # times what a quest's work should take, and that part of it: some 2 in 100 real ones are further off
ENOUGH, ROUGHLY = 3, 2  # players who have to be within a factor of 2 of the middle one, before their time comes with the program
ODD, UNKNOWN, TOO_LOW = "Unusual time", "No such quest", "Too low a level for it"


@dataclass(frozen=True)
class Record:
    """How long one quest took one player's characters."""
    quest: int
    times: tuple        # (the character's level, seconds) each time, quickest first
    month: str          # of the last one, such as 2026-12
    sender: str = ""
    by: str = ""
    reuse: bool = False

    @property
    def key(self):
        return self.sender, self.quest

    @property
    def count(self):
        return len(self.times)

    @property
    def seconds(self):
        return median(seconds for _, seconds in self.times)


def mine(pace):
    """Your own times that can be shared. `pace` is experience.quest_pace's."""
    out = []
    for quest, took in sorted(pace["quests"].items()):
        known = [t for t in took if type(t.level) is int and 1 <= t.level <= MAX_LEVEL and t.secs <= LONGEST][-TIMES:]
        if known:
            times = sorted(((t.level, max(1, round(t.secs))) for t in known), key=lambda t: t[::-1])
            out.append(Record(quest, tuple(times), date.fromtimestamp(max(t.when for t in known)).strftime("%Y-%m")))
    return out


# ---- a text or a file for someone else, and what others sent

def _row(record):
    return {"quest": record.quest, "times": [list(t) for t in record.times], "month": record.month}


def _record(raw, sender, by, reuse):
    if not isinstance(raw, dict) or set(raw) != {"quest", "times", "month"}:
        raise ValueError("Unexpected quest in the file.")
    quest, times = raw["quest"], raw["times"]
    if not (type(quest) is int and 1 <= quest <= 10**6 and isinstance(times, list) and 1 <= len(times) <= TIMES
            and all(isinstance(t, list) and len(t) == 2 and all(type(n) is int for n in t)
                    and 1 <= t[0] <= MAX_LEVEL and 1 <= t[1] <= LONGEST for t in times) and swaps.is_month(raw["month"])):
        raise ValueError("Invalid quest in the file.")
    return Record(quest, tuple(sorted((tuple(t) for t in times), key=lambda t: t[::-1])), raw["month"], sender, by, reuse)


SWAP = swaps.Swap("quest times", "quests", _row, _record, UNKNOWN, kept=20_000)


def against(zones, record, pace=None):
    """What speaks against a quest time, or nothing. `zones` is the quest data, and `pace` has your own times."""
    quest = zones.info(record.quest)
    if quest is None:
        return UNKNOWN
    own = {(t.level, max(1, round(t.secs))) for t in pace["quests"].get(record.quest, ())} if pace else set()
    if own.issuperset(record.times):
        return swaps.SAME               # another copy of the program that reads the same characters
    if record.times and min(level for level, _ in record.times) < quest["req"]:
        return TOO_LOW
    return "" if usual(zones.db, record) else ODD


def usual(db, record):
    work = db.work(record.quest, "H" if db.other_faction(record.quest, False) else "A")
    asked = work.minutes * 60 if work else 0
    return (asked / SHORT if asked > 600 else 0) <= record.seconds <= max(USUAL, asked * LONG)


# ---- what they add up to

def players(records):
    """The records of one quest, one for each player. The same times from two copies of the program are one player's."""
    found = []
    for record in sorted(records, key=lambda r: (-r.count, r.sender)):
        if not any(set(record.times) <= set(other.times) for other in found):
            found.append(record)
    return found


def by_quest(records):
    quests = defaultdict(list)
    for record in records:
        quests[record.quest].append(record)
    return quests


def together(records):
    """{quest: Others}: the middle one of the players, and each counts with the middle one of their own times."""
    out = {}
    for quest, found in by_quest(records).items():
        found = players(found)
        out[quest] = Others(median(r.seconds for r in found), len(found))
    return out


def agreed(records):
    """The same for what may come with the program: only where three players agree roughly, and more than half of them."""
    out = {}
    for quest, found in by_quest(records).items():
        found = players(found)
        middle = median(r.seconds for r in found)
        near = sum(middle / ROUGHLY <= r.seconds <= middle * ROUGHLY for r in found)
        if near >= ENOUGH and near * 2 > len(found):
            out[quest] = Others(middle, len(found))
    return out


def others():
    """{quest: Others} for the program: what was sent to you, or what comes with the program where that rests on more players."""
    try:
        sent = together(SWAP.load()[1])
    except (OSError, ValueError, RecursionError):
        errlog.note()
        sent = {}
    shipped = bundledtimes.load().quests
    return {**sent, **{quest: time for quest, time in shipped.items() if quest not in sent or time.players > sent[quest].players}}
