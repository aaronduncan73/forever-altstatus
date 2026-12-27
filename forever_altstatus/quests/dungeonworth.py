"""Is a dungeon worth a run for one character, or is questing the better use of the time?

Gear, quest XP and level decide it. How long a run takes and what its kills
give depend on the group, so neither is guessed at.
"""
from collections import defaultdict
from dataclasses import dataclass, field

GO, QUESTS, WAIT, QUESTING, UNKNOWN, CLOSED = "go", "quests", "wait", "questing", "unknown", "closed"
RANK = {GO: 0, QUESTS: 1, UNKNOWN: 2, WAIT: 3, QUESTING: 4, CLOSED: 5}
LIKELY = .2                 # one run in five
USUAL_CHANCE = .15          # a boss's drop with no recorded rate
TRASH_CHANCE = .01          # and one that only the creatures between the bosses drop
BIG = .10                   # of what everything worn is worth
BIG_CHANCE = .1             # worth hoping for when it is a big one
GOOD_RUN = .05              # the same, for what one run can be expected to bring
QUEST_LEVELS = .25          # levels from its quests that make a run worthwhile
LATER_LEVELS = .5           # ... and that make it worth waiting for


@dataclass(frozen=True)
class Prize:
    """One upgrade in there: a drop, or a quest's reward."""
    item: int
    gain: float
    slot: int
    chance: float | None = None
    quest: bool = False
    trash: bool = False

    @property
    def odds(self):
        if self.trash and self.chance is None:
            return TRASH_CHANCE
        return USUAL_CHANCE if self.chance is None else self.chance

    @property
    def likely(self):
        """Known to turn up: an unrecorded rate counts towards a run, but is never called likely."""
        return self.quest or (self.chance or 0) >= LIKELY


@dataclass(frozen=True)
class Work:
    """The dungeon's quests, by what stands between them and the character."""
    ready: int = 0              # in the log, or there to take
    ready_levels: float = 0
    first: int = 0              # another quest comes first
    first_levels: float = 0
    later: int = 0              # the character is too low
    later_levels: float = 0
    later_at: int = 0
    done: int = 0
    unpriced: int = 0           # among those still to do, how many have no XP recorded
    guessed: int = 0            # and for how many it is worked out from the quest's level

    @property
    def total(self):
        return self.ready + self.first + self.later + self.done


@dataclass(frozen=True)
class Case:
    level: int
    levels: tuple               # enter, recommended from, recommended to
    prizes: tuple | None        # None: nobody has looked
    worn: float = 0             # points of everything worn
    work: Work | None = None    # None: no quest data
    may_enter: bool = True
    checked_to: int = 0         # loot was looked at for dungeons that start by this level. 0: for all
    key: str = ""               # one that opens it, and that they don't have
    key_note: str = ""          # where it is, or where it comes from
    cap: int = 60


@dataclass(frozen=True)
class Verdict:
    kind: str
    level: int = 0              # what to wait for
    worth: float = 0            # to rank dungeons with the same answer
    reasons: tuple = ()
    missing: tuple = field(default=())      # what it had to leave out
    key: str = ""               # to get before going

    @property
    def text(self):
        if self.key and self.kind in (GO, QUESTS):
            return "Get the %s first" % self.key
        return {GO: "Go now", QUESTS: "Worth it with its quests", WAIT: "Wait until level %d" % self.level,
                QUESTING: "Questing is better", UNKNOWN: "Not enough known",
                CLOSED: "Closed to this faction"}[self.kind]

    @property
    def short(self):
        if self.key and self.kind in (GO, QUESTS):
            return "Needs key"
        return {GO: "Go now", QUESTS: "With quests", WAIT: "At %d" % self.level, QUESTING: "Quest instead",
                UNKNOWN: "?", CLOSED: "—"}[self.kind]

    @property
    def order(self):
        return RANK[self.kind], bool(self.key), self.level, -self.worth


def run_gain(prizes):
    """Points one run can be expected to bring: per slot, the best that turns up."""
    slots = defaultdict(list)
    for prize in prizes:
        slots[prize.slot].append(prize)
    total = 0.0
    for found in slots.values():
        nothing_yet = 1.0
        for prize in sorted(found, key=lambda p: -p.gain):
            total += prize.gain * prize.odds * nothing_yet
            nothing_yet *= 1 - prize.odds
    return total


def _count(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else many or one + "s")


def about(levels):
    if levels >= .95:
        return "about %.1f levels" % levels
    if levels < .1:
        return "less than a tenth of a level"
    return "about %d%% of a level" % (round(levels * 20) * 5)


def _worth(levels):
    return ", worth " + about(levels) if levels else ""


def _gear_reason(case, big):
    """"7 upgrades, 2 of them likely, and a big weapon upgrade"."""
    prizes = case.prizes
    if prizes is None:
        return "Its loot has not been checked for this character."
    if not prizes and case.checked_to and case.levels[1] > case.checked_to:
        return "Its loot is looked at from level %d on." % (case.levels[1] - case.checked_to + case.level)
    if not prizes:
        return "Nothing in there beats what they wear."
    likely = {p.item for p in prizes if p.likely}
    total = len({p.item for p in prizes})
    text = _count(total, "upgrade")
    if likely:
        text += ", %d likely" % len(likely) if total > 1 else ", a likely one"
    elif all(p.chance is None for p in prizes):
        text += " (drop rates not recorded)"
    else:
        text += ", but a rare drop" if total == 1 else ", but none likely"
    if big:
        text += ". One is a big %supgrade" % ("weapon " if big.slot in (16, 17, 18) else "")
    return text + "."


def _quest_reasons(case):
    work = case.work
    if work is None:
        return ["Its quests are left out: no quest history recorded."]
    if case.level >= case.cap:
        return []
    if not work.total:
        return ["It has no quests for this character."]
    if not (work.ready or work.first or work.later):
        return ["Its quests are done."]
    out = []
    if work.ready:
        out.append("%s ready%s." % (_count(work.ready, "quest"), _worth(work.ready_levels)))
    if work.first:
        out.append("%s once an earlier quest is done%s." % (
            _count(work.first, "more quest" if work.ready else "quest"), _worth(work.first_levels)))
    if work.later:
        out.append("%s from level %d%s." % (
            _count(work.later, "more quest" if work.ready or work.first else "quest"), work.later_at,
            _worth(work.later_levels)))
    if work.guessed:
        out.append("(The XP of %s is an estimate.)" % ("one quest" if work.guessed == 1 else "%d quests" % work.guessed))
    if work.unpriced:
        out.append("(%s no XP recorded.)" % ("One quest has" if work.unpriced == 1 else
                                             "%d quests have" % work.unpriced))
    return out


def judge(case):
    """The verdict on one dungeon for one character."""
    enter, low, high = case.levels
    if not case.may_enter:
        return Verdict(CLOSED)
    prizes, work = case.prizes or (), case.work or Work()
    big = max((p for p in prizes if p.odds >= BIG_CHANCE and p.gain >= BIG * case.worn), key=lambda p: p.gain, default=None)
    reasons = [_gear_reason(case, big), *_quest_reasons(case)]
    missing = tuple(name for name, had in (("loot", case.prizes), ("quests", case.work)) if had is None)
    levelling = case.level < case.cap
    gear = run_gain(prizes) / case.worn if case.worn else 0
    worth = gear + (work.ready_levels + work.first_levels if levelling else 0)

    def verdict(kind, level=0):
        if case.key and kind in (GO, QUESTS):
            reasons.insert(0, "Somebody in the group needs the %s: %s." % (case.key, case.key_note))
        return Verdict(kind, level, worth, tuple(reasons), missing, case.key)

    if case.level < low:
        reasons.insert(0, "Recommended from level %d%s." % (
            low, ", though they can enter now" if case.level >= min(enter, low) else ""))
        return verdict(WAIT, low)
    if case.level > high:
        reasons.insert(0, "They are above its levels, so its kills give little.")
    if big or prizes and gear >= GOOD_RUN:
        return verdict(GO)
    if levelling and work.ready_levels + work.first_levels >= QUEST_LEVELS:
        return verdict(QUESTS)
    if levelling and case.level < work.later_at <= high and work.later_levels >= LATER_LEVELS:
        return verdict(WAIT, work.later_at)
    if missing:
        return verdict(UNKNOWN)
    return verdict(QUESTING)
