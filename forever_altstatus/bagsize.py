"""Bigger bags: how many slots better ones would add, and the cheapest way to get each size."""
from collections.abc import Iterable, Sequence
import re
from typing import NamedTuple

SPOTS = 4                       # bag slots beside the backpack
_SLOTS = re.compile(r"(\d+) Slot Bag$")
HAVE, MAKE, BUY = "have", "make", "buy"
ORDER = HAVE, MAKE, BUY


class Offer(NamedTuple):
    """One way to a bag. `count` is how many there are to be had: None is no limit."""
    item: int
    slots: int
    way: str
    who: str = ""               # who has it or makes it
    price: int = 0
    count: int | None = None


class Swap(NamedTuple):
    """Putting offered bags in place of the smallest ones."""
    offer: Offer
    bags: int
    more: int                   # slots gained


def slots_of(lines: Iterable[str]) -> int | None:
    """From a tooltip. Quivers and the bags for one kind of item say so, and don't count."""
    return next((int(m[1]) for line in lines if (m := _SLOTS.match(line))), None)


def swaps(worn: Sequence[int], offers: Iterable[Offer], purse: int, most: int = 3) -> list[Swap]:
    """What gains the most slots first, then only what is easier to come by: what you have, can make, or costs less.

    `worn`: the slots of each bag that may be replaced, 0 for an empty spot. `purse`: what they have, in copper."""
    found = []
    for offer in offers:
        smaller = sorted(s for s in worn if s < offer.slots)
        number = min([len(smaller)] + ([] if offer.count is None else [offer.count])
                     + ([purse // offer.price] if offer.price else []))
        if number:
            found.append(Swap(offer, number, sum(offer.slots - s for s in smaller[:number])))

    def cost(swap):
        return ORDER.index(swap.offer.way), swap.offer.price * swap.bags
    out: list[Swap] = []
    for swap in sorted(found, key=lambda s: (-s.more, cost(s), s.offer.item)):
        if not out or cost(swap) < cost(out[-1]):
            out.append(swap)
    return out[:most]
