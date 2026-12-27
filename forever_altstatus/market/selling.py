"""How to sell something they make: at what price, how low it may go, and how many to start with."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import datetime as dt
import math

from .prices import price_basis, turnover
from .profit import AH_CUT, net

MOST = 5                # to start with, however many are listed
ODD = 1.5               # a cheapest listing this far above the usual price is an odd one: go by the usual price
WEEK = 7


@dataclass(frozen=True)
class Offer:
    """Prices are in copper, for one."""
    price: int                  # to list at
    cheapest: int               # the listing to beat, when last seen
    seen: dt.date | None
    lowest: int | None          # below this it brings a loss. None: a reagent has no price
    profit: float | None        # at `price`
    first: int                  # how many to try
    listed: int | None
    gone: float                 # how many listings go in a day, sold or expired

    @property
    def pays(self) -> bool:
        return self.profit is None or self.profit > 0


def lowest(cost: float) -> int:
    """The smallest price that still covers `cost` after the auction house's cut."""
    price = math.ceil(cost / (1 - AH_CUT) - 1e-9)
    return max(1, price)


def gone_a_day(record: Mapping) -> float:
    """By how much the number listed fell from scan to scan this week, for each day. New listings hide some of it."""
    days = [day for day in record.get("days") or () if day[3] is not None]
    days = [day for day in days if (days[-1][0] - day[0]).days < WEEK]
    if len(days) < 2:
        return 0
    falls = sum(max(0, before[3] - after[3]) for before, after in zip(days, days[1:]))
    return falls / max(1, (days[-1][0] - days[0][0]).days)


def offer(record: Mapping, cost: float | None, made: int = 1) -> Offer | None:
    """`cost`: what the reagents of one craft cost, which gives `made`. None when nobody has ever listed it."""
    basis = price_basis(record)
    if not basis["price"] or not basis["ask"]:
        return None
    price = basis["ask"] - 1 if basis["ask"] <= ODD * basis["price"] else basis["price"]
    price = max(1, math.floor(price))
    each = None if cost is None else cost / made
    days = record.get("days") or []
    gone = gone_a_day(record)
    moving = not basis["stale"] and turnover(days)[0] in ("yes", "slowly")
    first = max(1, min(MOST, round(gone))) if moving else 1
    return Offer(price, basis["ask"], basis["seen"], None if each is None else lowest(each),
                 None if each is None else net(price) - each, math.ceil(first / made) * made,       # whole crafts
                 days[-1][3] if days else None, gone)
