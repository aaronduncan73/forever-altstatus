"""What disenchanting an item brings on average, against selling it."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import NamedTuple

from forever_altstatus.market.profit import net

Outcome = tuple[str, float, int, int]           # material, chance in per cent, fewest, most


class Yield(NamedTuple):
    worth: float                                # copper on average, after the auction house's cut
    likeliest: Outcome


def expected(outcomes: Iterable[Outcome], price: Callable[[str], float | None]) -> Yield | None:
    """None when a material that matters has no price: the average would be too low."""
    outcomes, total = list(outcomes), 0.0
    for material, chance, low, high in outcomes:
        each = price(material)
        if each is None:
            if chance > 10:
                return None
            continue
        total += net(each) * chance / 100 * (low + high) / 2
    return Yield(total, max(outcomes, key=lambda o: o[1])) if outcomes else None
