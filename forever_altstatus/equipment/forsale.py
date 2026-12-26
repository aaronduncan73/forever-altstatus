"""Gear at the auction house: what was listed lately and can be paid for."""
from collections.abc import Callable, Mapping

from forever_altstatus.market import prices


def offers(market: Mapping[int, dict], purse: int | None) -> dict[int, dict]:
    """{item: its source, as the upgrade search names one} for what this week's scans saw, at a usual price within `purse`."""
    out = {}
    for item, record in market.items():
        basis = prices.price_basis(record)
        price = basis["price"]
        if price and not basis["stale"] and basis["seen"] and (purse is None or price <= purse):
            out[item] = {"kind": "auction", "name": "Auction house", "price": price, "seen": basis["seen"]}
    return out


def wearable_soon(found: Mapping[int, dict], needs: Callable[[int], int | None], limit: int) -> dict[int, list[dict]]:
    """Those whose required level is known and within reach, ready for scoring."""
    return {item: [source] for item, source in found.items() if (level := needs(item)) and level <= limit}
