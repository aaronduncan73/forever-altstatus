"""The same item kept in several places, and the bag slots that one place for it would free."""
from collections.abc import Iterable, Mapping
import math


def slots(count: int, stack: int) -> int:
    return math.ceil(count / stack) if count else 0


def freed(rows: Iterable[Mapping], stack: int | None) -> int:
    """`rows`: each character's bags, bank or mail with this item, {"character", "where", "count", "bound"}. 0 when it
    isn't spread out. Mail takes no slots, and soulbound ones can't be sent, so both are left out."""
    if not stack or stack < 2:
        return 0
    piles = [row["count"] - (row.get("bound") or 0) for row in rows if row["where"] != "mail"]
    piles = [count for count in piles if count > 0]
    return sum(slots(count, stack) for count in piles) - slots(sum(piles), stack) if len(piles) > 1 else 0
