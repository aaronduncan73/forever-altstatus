"""Everyone's gold together on each day, which AltsForever keeps for a year: longer than the app's own records."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import datetime as dt
from typing import NamedTuple

from . import companion
from .progress import Gain, day

EPOCH = dt.date(1970, 1, 1)


class Days(NamedTuple):
    """What these characters had between them at the end of each day."""
    people: tuple[str, ...]
    gold: Mapping[dt.date, int]         # copper

    def before(self, first: dt.date) -> tuple[dt.date, int]:
        """The last day before `first` that has a number, else the first of all."""
        found = max((d for d in self.gold if d < first), default=min(self.gold))
        return found, self.gold[found]


class Total(NamedTuple):
    """What everyone gained together."""
    gold: int
    since: dt.date | None = None        # when the count starts, if that is later than what was asked for
    kept: bool = False                  # AltsForever's numbers are in it


def _days(saved: object) -> dict[dt.date, int]:
    """It numbers the days from 1970, in local time."""
    return {EPOCH + dt.timedelta(days=n): copper for n, copper in (saved.items() if isinstance(saved, dict) else ())
            if type(n) is int and 0 < n < 10**5 and type(copper) is int and copper >= 0}


def collect(af: Mapping, *, label=str) -> list[Days]:
    """It keeps one total for each faction and kind of realm, without saying who is in it. They are the ones whose gold adds
    up to its last number now. A total that nobody adds up to is left out."""
    everyone, others, out = companion.characters(af, label=label), af.get("goldDaysBy"), []
    totals = {str(af.get("goldGroup") or ""): af.get("goldDays"), **(others if isinstance(others, dict) else {})}
    for group, saved in totals.items():
        gold, faction = _days(saved), group.rpartition("|")[2]
        theirs = {who: c for who, c in everyone.items() if faction in ("", c.get("faction"))}
        realms = dict.fromkeys(c.get("realm") for c in theirs.values())
        for some in (theirs, *({who: c for who, c in theirs.items() if c.get("realm") == realm} for realm in realms)):
            if some and gold and sum(c.get("money") or 0 for c in some.values()) == gold[max(gold)]:
                out.append(Days(tuple(some), gold))
                break
    return out


def total(gains: Mapping[str, Gain], histories: Sequence[Days], first: dt.date) -> Total:
    """What everyone in `gains` gained since the start of `first`. Their own records come first. AltsForever's days stand in
    where those start too late, as long as nobody in them is left out of `gains`."""
    own, gold, late, kept = dict(gains), 0, [], False
    for history in histories:
        theirs = [own[who] for who in history.people if who in own]
        starts = [g.since for g in theirs if g.since]
        at, before = history.before(first)
        if len(theirs) == len(history.people) and starts and at < day(min(starts)):
            gold, kept = gold + sum(g.now.gold for g in theirs) - before, True
            late += [at] if at >= first else []
            own = {who: g for who, g in own.items() if who not in history.people}
    return Total(gold + sum(g.gold for g in own.values()), min(late, default=None), kept)
