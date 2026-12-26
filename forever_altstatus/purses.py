"""Whose gold pays for what: everyone's savings and training against everyone's gold, with each coin counted once."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import NamedTuple


class Bill(NamedTuple):
    """What something costs a character, against the gold they have for it."""
    cost: int                   # copper
    short: int = 0
    sender: str = ""            # who can send all that is missing


class Saving(NamedTuple):
    """Something a character saves up for."""
    who: str
    price: int
    shown: bool = True          # put away in the to-do list, it still keeps their gold, but asks nobody for more


class Purses:
    """What a character saved up for comes first, then their own training. Only the rest is there for the others.

    `training` has what each character needs for it, from the top of the to-do list down, and `family` gives whoever can
    send gold to a character."""

    def __init__(self, gold: Mapping[str, int], savings: Sequence[Saving], training: Mapping[str, int],
                 family: Callable[[str], Iterable[str]]) -> None:
        self.family = family
        self.left = dict(gold)                          # what each has to spare, once everything here is paid
        self.kept = dict.fromkeys(gold, 0)              # towards what they can't pay for yet
        self.there = [s.shown and self._pay(s.who, s.price) for s in savings]         # which can be paid for now
        self.towards = list(self._towards(savings))     # how much of each its character has
        short = {who: self._training(who, cost) for who, cost in training.items()}
        missing = [0 if there else self._keep(s) for s, there in zip(savings, self.there)]
        for n, saving in enumerate(savings):
            self.there[n] = self.there[n] or saving.shown and self._collect(saving.who, missing[n])
        self.bills = {who: Bill(training[who], gap, self._send(who, gap)) for who, gap in short.items()}

    def _pay(self, who: str, price: int) -> bool:
        if self.left[who] < price:
            return False
        self.left[who] -= price
        return True

    def _towards(self, savings: Sequence[Saving]) -> Iterable[int]:
        own = dict(self.left)
        for saving, there in zip(savings, self.there):
            part = saving.price if there else min(own[saving.who], saving.price)
            own[saving.who] -= 0 if there else part
            yield part

    def _training(self, who: str, cost: int) -> int:
        """Pay with what they have. -> what is missing"""
        paid = min(self.left[who], cost)
        self.left[who] -= paid
        return cost - paid

    def _keep(self, saving: Saving) -> int:
        """Put by what they have. -> what is missing"""
        own = min(self.left[saving.who], saving.price)
        self.left[saving.who] -= own
        self.kept[saving.who] += own
        return saving.price - own

    def spare(self, who: str) -> int:
        """What the others could still send to a character."""
        return sum(self.left[w] for w in self.family(who))

    def _collect(self, who: str, missing: int) -> bool:
        """From as many of the others as it takes, or from nobody."""
        if self.spare(who) < missing:
            return False
        for other in sorted(self.family(who), key=lambda w: -self.left[w]):
            sent = min(self.left[other], missing)
            self.left[other] -= sent
            missing -= sent
        return True

    def _sender(self, who: str, missing: int) -> str:
        """Whoever has the most to spare, if that is enough."""
        able = [w for w in self.family(who) if self.left[w] >= missing] if missing else ()
        return max(able, key=lambda w: self.left[w], default="")

    def _send(self, who: str, missing: int) -> str:
        sender = self._sender(who, missing)
        if sender:
            self.left[sender] -= missing
        return sender

    def quote(self, who: str, cost: int) -> Bill:
        """For something that isn't in the list, after everything that is. It reserves nothing."""
        short = max(0, cost - self.left[who] - self.kept[who])
        return Bill(cost, short, self._sender(who, short))
