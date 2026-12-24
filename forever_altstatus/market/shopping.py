"""The shopping list: what is on it, and the text that Auctionator can import."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

MOST = 9999
# Auctionator's fields for one search, parted by ";": the name, ten limits left open, "#" for any quality tier, the
# expansion and how many are wanted. A name in quotes has to match exactly.
SEARCH = '"%s";;;;;;;;;;;#;;%d'


def read(saved: object) -> dict[int, int]:
    """item -> how many, without whatever can't be read."""
    return {r["item"]: r["count"] for r in (saved if isinstance(saved, list) else ()) if isinstance(r, dict)
            and type(r.get("item")) is int and type(r.get("count")) is int and 0 < r["count"] <= MOST}


def written(wanted: Mapping[int, int]) -> list[dict]:
    return [{"item": item, "count": count} for item, count in wanted.items()]


def added(wanted: Mapping[int, int], more: Iterable[tuple[int, int]]) -> dict[int, int]:
    """More of each on top of what was asked for already."""
    out = dict(wanted)
    for item, count in more:
        if count > 0:
            out[item] = min(MOST, out.get(item, 0) + count)
    return out


def importable(title: str, things: Iterable[tuple[str, int]]) -> str:
    """The line to paste into Auctionator. A name that holds one of its separators is left out."""
    return "^".join([title.replace("^", " "), *(SEARCH % pair for pair in things if not set(pair[0]) & set('^;"\n'))])
