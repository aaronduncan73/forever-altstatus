"""Locked boxes: how much Lockpicking one takes, and which rogue could open it."""
from collections.abc import Iterable
import re
from typing import NamedTuple

PICK_LOCK = 1804                        # the spell
FROM_LEVEL = 16                         # when a rogue can learn it
PER_LEVEL = 5                           # the most skill a rogue can have


class Picker(NamedTuple):
    """A rogue who knows Pick Lock."""
    who: str
    level: int

    @property
    def most(self) -> int:
        return self.level * PER_LEVEL


def needed(lines: Iterable[str]) -> int | None:
    """The Lockpicking a tooltip asks for, or None when it isn't a locked box."""
    lines = list(lines)
    if "Locked" not in lines:
        return None
    return next((int(m[1]) for line in lines if (m := re.fullmatch(r"Requires Lockpicking \((\d+)\)", line))), 1)


def opener(need: int, holder: str, pickers: Iterable[Picker]) -> Picker | None:
    """Whoever could open it: the holder if they can, else the highest rogue."""
    able = [p for p in pickers if p.most >= need]
    return max(able, key=lambda p: (p.who == holder, p.level), default=None)
