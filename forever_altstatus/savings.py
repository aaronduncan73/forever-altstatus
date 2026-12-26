"""Gold to save up for something: the saved goals, how far along they are and how long the rest should take."""
from __future__ import annotations

from collections.abc import Sequence
import math
from typing import NamedTuple

from forever_altstatus.market.watch import copper
from forever_altstatus.saved.progress import DAY, State

LONGEST = 60                            # letters
SPAN = 14                               # days the pace is taken from
LEAST = 2                               # days of records before there is a pace


class Goal(NamedTuple):
    owner: str                          # the character key it is for
    price: int                          # copper
    what: str


def asked(said: str) -> tuple[int, str] | None:
    """(price, what for) from "90g for a mount" or "a mount for 90g". A bare number is gold, because nobody saves up for 90
    silver. None when it can't be read."""
    first, _, last = said.partition(" for ")
    what, _, amount = said.rpartition(" for ")
    for price, words in ((copper(first, "g"), last), (copper(amount, "g"), what)):
        if price and words.strip():
            return price, " ".join(words.split())[:LONGEST]
    return None


def read(saved: object) -> list[Goal]:
    """The saved list without whatever can't be read."""
    return [Goal(r["char"], r["copper"], r["for"]) for r in (saved if isinstance(saved, list) else ()) if isinstance(r, dict)
            and isinstance(r.get("char"), str) and type(r.get("copper")) is int and r["copper"] > 0
            and isinstance(r.get("for"), str) and r["for"].strip()]


def written(goals: Sequence[Goal]) -> list[dict]:
    return [{"char": g.owner, "copper": g.price, "for": g.what} for g in goals]


def changed(goals: Sequence[Goal], new: Goal, old: Goal | None = None) -> list[Goal]:
    """With `new` at the end, in place of `old` and of an earlier goal with the same words."""
    return [*(g for g in goals if g != old and (g.owner, g.what) != (new.owner, new.what)), new]


def pace(records: Sequence[State]) -> float | None:
    """Copper a day over the last fortnight of records, or None when there are too few or it went down."""
    if not records:
        return None
    last = records[-1]
    first = next(r for r in records if last.at - r.at <= SPAN * DAY)
    days = (last.at - first.at) / DAY
    gained = last.gold - first.gold
    return gained / days if days >= LEAST and gained > 0 else None


def days_left(missing: float, per_day: float | None) -> int | None:
    return math.ceil(missing / per_day) if per_day and missing > 0 else None


def bar(part: float, width: int = 20) -> str:
    """A line of blocks, full only when there is enough."""
    full = min(width, int(max(0.0, part) * width))
    return "█" * full + "░" * (width - full)
