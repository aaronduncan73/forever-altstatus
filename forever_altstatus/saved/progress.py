"""What each character had at every logout, and so what they gained since a given day."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
import datetime as dt
from typing import NamedTuple

from forever_altstatus.wording import money

DAY = 86_400
DAILY = 40 * DAY            # older than this, one record a week is kept
LONGEST = 400 * DAY
NUMBERS = "at", "level", "xp", "gold", "played"


class State(NamedTuple):
    """A character at one logout. `xp`: per cent of the way to the next level."""
    at: int
    level: int
    xp: float
    gold: int
    played: int
    skills: dict

    @property
    def levels(self) -> float:
        return self.level + self.xp / 100


class Gain(NamedTuple):
    """One character's change. `since`: when the count starts, if later than what was asked for."""
    before: State
    now: State
    since: int | None
    first_level: int

    @property
    def gold(self) -> int:
        return self.now.gold - self.before.gold

    @property
    def played(self) -> int:
        return max(0, self.now.played - self.before.played)

    @property
    def exact(self) -> bool:
        """Not when the companion addon's dates reach further back than the records: they leave out the XP."""
        return self.first_level == self.before.level

    @property
    def levels(self) -> float:
        return self.now.levels - self.before.levels if self.exact else self.now.level - self.first_level

    @property
    def skills(self) -> list[tuple[str, int, int]]:
        """(skill, from, to) for those that went up, the most first. One learned since then starts from 0."""
        rose = [(name, self.before.skills.get(name, 0), rank) for name, rank in self.now.skills.items()]
        return sorted((r for r in rose if r[2] > r[1]), key=lambda r: (r[1] - r[2], r[0]))

    @property
    def any(self) -> bool:
        return bool(self.gold or self.levels > 0 or self.skills or self.played)


def news(gain: Gain) -> str:
    """What a character did between two readings: '+1 level, +2g 10s 00c, Cooking 75', or "" for nothing."""
    bits = []
    if gain.now.level > gain.before.level:
        bits.append("level %d" % gain.now.level)
    elif gain.now.xp > gain.before.xp:
        bits.append("+%.0f%% XP" % max(1, gain.now.xp - gain.before.xp))
    if gain.gold:
        bits.append(("+" if gain.gold > 0 else "-") + money(abs(gain.gold)))
    return ", ".join([*bits, *("%s %d" % (name, rank) for name, _from, rank in gain.skills[:3])])


def state(raw: object) -> State | None:
    """A saved record, or None for one that can't be right."""
    if not isinstance(raw, Mapping):
        return None
    numbers = [raw.get(k, -1) for k in NUMBERS]
    skills = raw.get("skills")
    if not all(type(n) in (int, float) and 0 <= n < 10**12 for n in numbers) or not isinstance(skills, Mapping):
        return None
    if not all(isinstance(k, str) and type(v) is int and v >= 0 for k, v in skills.items()):
        return None
    at, level, xp, gold, played = numbers
    return State(at, level, xp, gold, played, dict(skills))


def valid(data: Mapping) -> dict[str, list[State]]:
    """The records in a file, oldest first."""
    everyone = data.get("characters")
    out = {}
    for owner, rows in (everyone.items() if isinstance(everyone, Mapping) else ()):
        states = sorted(filter(None, map(state, rows if isinstance(rows, list) else ())), key=lambda s: s.at)
        if states:
            out[owner] = states
    return out


def document(book: Mapping[str, Iterable[State]]) -> dict:
    return dict(version=1, characters={owner: [s._asdict() for s in states] for owner, states in book.items()})


def day(at: int) -> dt.date:
    return dt.datetime.fromtimestamp(at).date()


def added(states: list[State], new: State) -> list[State]:
    """With what was just read. The last of a day stands for that day, but the very first record always stays, or
    the first day's gains would be lost."""
    if states and (new.at <= states[-1].at or new[1:] == states[-1][1:]):
        return states
    if len(states) > 1 and day(states[-1].at) == day(new.at):
        states = states[:-1]
    return thinned([*states, new])


def thinned(states: list[State]) -> list[State]:
    """Every day for a while, then the last of each week."""
    newest = states[-1].at
    weeks, kept = {}, []
    for one in states:
        age = newest - one.at
        if age <= DAILY:
            kept.append(one)
        elif age <= LONGEST:
            weeks[day(one.at).isocalendar()[:2]] = one
    return [*weeks.values(), *kept]


def gain(states: list[State], start: int, level_ups: Mapping[int, Mapping] | None = None) -> Gain | None:
    """What changed since `start`. `level_ups`: level -> {"at": when}, from the companion addon."""
    if not states:
        return None
    before = next((s for s in reversed(states) if s.at <= start), states[0])
    since = before.at if before.at > start else None
    first = before.level
    if since:
        reached = [n for n, row in (level_ups or {}).items() if start <= (row.get("at") or 0) <= since and n <= first]
        first = min([first, *(n - 1 for n in reached)])
    return Gain(before, states[-1], since, first)
