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
STAY = 1, 1.3, 1.8          # to try: keep to a recipe until another is this much cheaper
EFFORT = 5                  # copper that the trouble of one craft counts for, so that 80 cheap ones don't beat 25
SWITCH = 25                 # and that of getting ready for another recipe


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


def _greedy(crafts: Sequence[Craft], skill: int, target: int, stock: Mapping[int, float], stay: float) -> list[Stretch]:
    """Point by point the cheapest craft, with what is in `stock` used up on the way. `stay`: keep to one until another
    is this much cheaper."""
    left = Counter(stock)
    out: list[Stretch] = []
    using: Craft | None = None
    used = set()
    for at in range(skill, target):
        costs = {c: c.a_point(at, left, c in used) + EFFORT * c.tries(at) for c in crafts}
        best = min(costs, key=lambda c: (costs[c], c.name), default=None)
        if best is None or costs[best] == math.inf:
            best = None
        elif using and costs[using] <= costs[best] * stay:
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


def _burden(way: Sequence[Stretch], stock: Mapping[int, float]) -> tuple[int, float]:
    """(points no craft gives, what all of it costs in copper with its lessons and the trouble), to compare whole ways."""
    left, learned = Counter(stock), set()
    gaps, total = 0, 0.
    for stretch in way:
        craft = stretch.craft
        if craft is None:
            gaps += stretch.end - stretch.start
            continue
        total += SWITCH + EFFORT * stretch.crafts + (0 if craft in learned else craft.learn or 0)
        learned.add(craft)
        for item, each, price in craft.reagents:
            need = each * stretch.crafts
            have = min(need, left[item])
            left[item] -= have
            total += (need - have + have * OWNED) * (price or 0)
    return gaps, total


def way_up(crafts: Sequence[Craft], skill: int, target: int, stock: Mapping[int, float]) -> list[Stretch]:
    """The cheapest of several whole ways: each way of keeping to a craft, then without each craft that doesn't pay."""
    def attempt(pool: Sequence[Craft]) -> tuple[tuple[int, float], list[Stretch]]:
        ways = [_greedy(pool, skill, target, stock, stay) for stay in STAY]
        return min(((_burden(way, stock), way) for way in ways), key=lambda pair: pair[0])

    pool = list(crafts)
    burden, way = attempt(pool)
    while True:
        used = {s.craft for s in way if s.craft}
        trials = [attempt([c for c in pool if c is not without]) + (without,) for without in sorted(used, key=lambda c: c.name)]
        best = min(trials, key=lambda trial: trial[0], default=None)
        if best is None or best[0] >= burden:
            return way
        burden, way, without = best
        pool = [c for c in pool if c is not without]
