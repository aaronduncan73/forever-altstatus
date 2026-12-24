"""The cheapest way up for a profession that no levelling guide covers: Cooking and First Aid."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math

from forever_altstatus.professions.preferred import CHANCE

PROFESSIONS = "Cooking", "First Aid"
SPREAD = 10                 # skill points that the price of learning a recipe is shared over
OWNED = .25                 # what materials they have count for: they could have been sold
STAY = 1.8                  # keep to a recipe until another is this much cheaper


@dataclass(frozen=True)
class Craft:
    """One recipe. `learn`: what learning it costs in copper, None when it is known."""
    name: str
    skill: int              # from which it can be learned and made
    levels: tuple           # orange, yellow, green, grey
    reagents: tuple = ()    # (item, how many, copper for one or None)
    item: int | None = None
    learn: float | None = None
    where: str = ""

    def chance(self, skill: int) -> float:
        _, yellow, green, grey = self.levels
        return CHANCE[0 if skill < yellow else 1 if skill < green else 2 if skill < grey else 3]

    def tries(self, skill: int) -> float:
        """How many it takes for one point, on average."""
        chance = self.chance(skill) if self.skill <= skill else 0
        return 1 / chance if chance else math.inf

    def a_point(self, skill: int, stock: Mapping[int, float], learned: bool = False) -> float:
        """What one skill point costs with it, in copper. Infinite when it gives none or something can't be had."""
        tries, total = self.tries(skill), 0 if learned else (self.learn or 0) / SPREAD
        if tries == math.inf:
            return tries
        for item, each, price in self.reagents:
            have = min(each * tries, stock.get(item, 0))
            missing = each * tries - have
            if missing > 0 and price is None:
                return math.inf
            total += (missing + have * OWNED) * (price or 0)
        return total


@dataclass(frozen=True)
class Stretch:
    """From one skill to another with one craft, or with none when there is nothing to make."""
    start: int
    end: int
    craft: Craft | None

    @property
    def crafts(self) -> int:
        return math.ceil(sum(1 / self.craft.chance(s) for s in range(self.start, self.end)) - 1e-9) if self.craft else 0


def way_up(crafts: Sequence[Craft], skill: int, target: int, stock: Mapping[int, float]) -> list[Stretch]:
    """Point by point, with what is in `stock` used up on the way."""
    left = Counter(stock)
    out: list[Stretch] = []
    using: Craft | None = None
    used = set()
    for at in range(skill, target):
        costs = {c: c.a_point(at, left, c in used) for c in crafts}
        best = min(costs, key=lambda c: (costs[c], c.name), default=None)
        if best is None or costs[best] == math.inf:
            best = None
        elif using and costs[using] <= costs[best] * STAY:
            best = using
        if best:
            for item, each, _price in best.reagents:
                left[item] = max(0, left[item] - each * best.tries(at))
        if out and out[-1].craft is best:
            out[-1] = Stretch(out[-1].start, at + 1, best)
        else:
            out.append(Stretch(at, at + 1, best))
        using = best
        used.add(best)
    return out
