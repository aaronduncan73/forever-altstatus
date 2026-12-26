"""What a character's talents say about their gear, and the talent and Legacy points they have still to spend."""
from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

from .wording import plural

FIRST = 10                      # the level that brings the first talent point. Every level after it brings one more
CLEAR = 5                       # how many points a role must be ahead of the others before it counts as theirs

# Each class's trees as the talent window shows them from left to right, and the gear role each is for. Discipline is for
# none: healers and Shadow priests both start there.
TREES: dict[str, tuple[tuple[str, str], ...]] = {
    "Warrior": (("Arms", "Damage"), ("Fury", "Damage"), ("Protection", "Tank")),
    "Paladin": (("Holy", "Holy"), ("Protection", "Protection"), ("Retribution", "Retribution")),
    "Hunter": (("Beast Mastery", "Damage"), ("Marksmanship", "Damage"), ("Survival", "Damage")),
    "Rogue": (("Assassination", "Damage"), ("Combat", "Damage"), ("Subtlety", "Damage")),
    "Priest": (("Discipline", ""), ("Holy", "Holy"), ("Shadow", "Shadow")),
    "Shaman": (("Elemental", "Elemental"), ("Enhancement", "Enhancement"), ("Restoration", "Restoration")),
    "Mage": (("Arcane", "Arcane"), ("Fire", "Fire"), ("Frost", "Frost")),
    "Warlock": (("Affliction", "Damage"), ("Demonology", "Damage"), ("Destruction", "Damage")),
    "Druid": (("Balance", "Balance"), ("Feral", "Feral"), ("Restoration", "Restoration"))}


class Talents(NamedTuple):
    """One character's points. None where nobody recorded them."""
    trees: tuple[int, ...] = ()     # how many are in each tree, () when that isn't known
    left: int | None = None         # talent points still to spend
    legacy: int | None = None       # Legacy points still to spend

    @property
    def waiting(self) -> bool:
        return bool(self.left or self.legacy)


UNKNOWN = Talents()


def unspent(level: int, spent: int) -> int:
    return max(0, level - FIRST + 1 - spent)


def role(cls: str, trees: Sequence[int]) -> str | None:
    """The gear role that their talents clearly are for, or None."""
    points: Counter[str] = Counter()
    for (_name, what_for), spent in zip(TREES.get(cls, ()), trees):
        points[what_for] += spent
    points.pop("", None)
    ahead = [*points.most_common(2), ("", 0), ("", 0)]
    return ahead[0][0] if ahead[0][1] - ahead[1][1] >= CLEAR else None


def spread(cls: str, trees: Sequence[int]) -> str:
    """"11 Frost, 3 Arcane": the trees with points in them, most first."""
    named = [(spent, name) for (name, _role), spent in zip(TREES.get(cls, ()), trees) if spent]
    return ", ".join("%d %s" % pair for pair in sorted(named, key=lambda pair: -pair[0]))


def waiting(points: Talents) -> str:
    """"1 talent point and 2 Legacy points"."""
    return " and ".join(plural(n, kind + " point") for n, kind in ((points.left, "talent"), (points.legacy, "Legacy")) if n)
