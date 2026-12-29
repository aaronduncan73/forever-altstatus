"""What the work of a quest gives and takes: the XP of the creatures to kill for it, and the minutes.

More than half of a character's XP comes from kills. So a quest that asks for thirty creatures is worth more than its reward, and takes
longer than one with a letter to deliver. The XP of a kill follows from the two levels. The minutes are round numbers: together with
the times of the characters themselves they came within 3% of 48 hours of real play with 528 quests, and within a quarter for one evening.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
import re
from statistics import mean
from typing import Any

from . import danger, headway
from .experience import MAX_LEVEL

KILL = .6               # minutes for one, with the way to the next and the rest after it
THING = .5              # for something to pick up or to use
QUEST = .75             # to take one, find out where it is done, and hand it in
HAND_IN = .2            # when that is all there is to do
UNSAID = 2              # more, when the quest data doesn't say what there is to do: a cave to explore, somebody to walk with
FIND = 1.5              # more, for a creature there is only one of
LOOT = .45              # how many of the creatures looted have what a quest wants
STRONG = 2              # an elite gives twice the XP, and is counted as twice the time
SOME = 5                # of a common creature, when the quest doesn't say how many
MOST = 60               # kills for one thing. Who needs more has most of it already, or buys it
NEAR = 4                # levels from the quest's: of all that drop an item, these are the ones to go for
FIGHT = re.compile(r"\b(?:kill|slay|slain|hunt|cull)", re.IGNORECASE)      # whom a quest wants dead, whatever side it is on
SPANS = (7, 5), (9, 6), (11, 7), (15, 8), (19, 9), (29, 11), (39, 12), (44, 13), (49, 14), (54, 15), (59, 16)


def grey(level):
    """The highest level of a creature that gives a character of `level` nothing any more."""
    return 0 if level <= 5 else level - 5 - level // 10 if level < 40 else level - 1 - level // 5


def kill_xp(level, foe, elite=False):
    """XP for a creature of level `foe`, for somebody alone who isn't rested."""
    if level >= MAX_LEVEL or foe <= grey(level):
        return 0
    if foe >= level:
        xp = (45 + 5 * level) * (1 + .05 * min(4, foe - level))
    else:
        span = next(span for upto, span in SPANS if level <= upto)
        xp = (45 + 5 * foe) * (1 - (level - foe) / span)
    return xp * (STRONG if elite else 1)


@dataclass(frozen=True)
class Foes:
    """So many creatures of about one level. Any of `who` will do."""
    count: float
    level: float
    elite: bool = False
    who: frozenset[int] = frozenset()

    @property
    def minutes(self):
        return KILL * self.count * (STRONG if self.elite else 1)

    def xp(self, level):
        return self.count * kill_xp(level, self.level, self.elite)


@dataclass(frozen=True)
class Work:
    """What a quest asks for."""
    foes: tuple[Foes, ...] = ()
    things: float = 0           # to pick up or to use
    more: float = 0             # minutes, for what can't be counted

    @property
    def kills(self):
        return sum(foe.count for foe in self.foes)

    @property
    def minutes(self):
        """Without the way there, and from one place to the next."""
        return QUEST + self.more + THING * self.things + sum(foe.minutes for foe in self.foes)

    def xp(self, level):
        """What the kills give a character of this level, on top of the quest's own XP."""
        return round(sum(foe.xp(level) for foe in self.foes))

    def part(self, left):
        """The same where only this much is left to do, from 0 to 1."""
        return Work(tuple(replace(foe, count=foe.count * left) for foe in self.foes), self.things * left, self.more * left)


def share(works):
    """What each of these quests still needs when they are done together: a creature counts for all that ask for it. The quests that
    want one kind and no other come first, for what they leave dead is there for the rest."""
    asked = [who for work in works for foe in work.foes for who in foe.who]
    if len(asked) == len(set(asked)):
        return works
    killed: dict[int, float] = defaultdict(float)
    rest = [list(work.foes) for work in works]
    for _kinds, _count, quest, n in sorted((len(foe.who), -foe.count, quest, n) for quest, foes in enumerate(rest) for n, foe in enumerate(foes)):
        foe = rest[quest][n]
        missing = max(0, foe.count - sum(killed[who] for who in foe.who))
        for who in foe.who:
            killed[who] += missing / len(foe.who)
        rest[quest][n] = replace(foe, count=missing)
    return [replace(work, foes=tuple(foes)) for work, foes in zip(works, rest)]


def _level(rows: list[dict], quest_level):
    """The middle of theirs, or the quest's own where nobody knows it."""
    known = [mean(filter(None, (row.get(4), row.get(5)))) for row in rows if 0 < (row.get(4) or 0) < danger.UNKNOWN]
    return mean(known) if known else quest_level


def _single(db, npc, words):
    """Whether there is only one of this creature: it stands in one place, is stronger than others, or the quest calls it by its name."""
    row = db.npc(npc)
    return bool(row.get(6)) or len(db.npc_spawns(npc)) < 2 or bool(re.search(r"\b%s\b" % re.escape(row.get(1) or "?"), words))


def _killed(db, npc, quest_level, said, words):
    """The creatures of a goal that names them."""
    row = db.npc(npc)
    count = said or (1 if _single(db, npc, words) else SOME)
    return Foes(count, _level([row], quest_level), row.get(6) in danger.ELITE, frozenset([npc]))


def _looted(db, npcs, quest_level, said, words):
    """The creatures to kill for something they drop. What a quest wants from a single one, that one always has."""
    rows = [db.npc(npc) for npc in npcs]
    common = [row for row in rows if row.get(6) not in danger.ELITE]
    near = [row for row in common or rows if abs(_level([row], quest_level) - quest_level) <= NEAR]
    sure = said == len(npcs) == 1 and _single(db, npcs[0], words)
    return Foes(1 if sure else min(said / LOOT, MOST), _level(near or common or rows, quest_level), not common, frozenset(npcs))


def _used(db, quest):
    """The people and creatures that the quest data lists like a kill, but that are there to talk to or to use something on."""
    goals = db._safe("Quest-%d-10" % quest) or []
    killed: Any = goals.get(1) if isinstance(goals, dict) else goals[0] if goals else None
    return {goal[0] for goal in killed or [] if len(goal) > 2 and goal[2] not in (0, 1)}


def work(db, quest, friends):
    """What a quest asks for, by an installed QuestieDB, or None when it doesn't know the quest. `friends` ("A" or "H") are there to
    talk to, unless its words say to kill them: a boar that leaves people alone counts as everybody's friend."""
    record = db.quest_details(quest)
    if not record:
        return None
    if db.delivery(quest):
        return Work()
    level, words, foes, things = record["level"], "\n".join(record["text"]), [], 0
    said = headway.amounts([name for _kind, _number, name in record["targets"]], words)
    used, fight = _used(db, quest), FIGHT.search(words)
    for (kind, number, _name), amount in zip(record["targets"], said):
        found = db.item_sources(number) if kind == "item" else {}
        if kind == "kill" and number not in used and (fight or friends not in (db.npc(number).get(13) or "")):
            foes.append(_killed(db, number, level, amount, words))
        elif kind == "item" and found["drops"] and not found["objects"] and not found["vendors"]:
            foes.append(_looted(db, found["drops"], level, amount or 1, words))
        else:
            things += 1 if found.get("vendors") else min(amount or 1, MOST)
    return Work(tuple(foes), things, FIND * sum(foe.count == 1 for foe in foes) if record["targets"] else UNSAID)
