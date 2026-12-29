"""Green gear with a random ending: one "of the Bear" can be worth ten "of the Owl", and all of them share an item number.

What has a price of its own is called its kind: the item number, or for such a piece (item number, ending). The ending is the
bonus in its link.
"""
from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

Kind = int | tuple[int, int]

_LINK = re.compile(r"item:([-\d:]*)")
_BONUSES = 12                           # which part of a link says how many bonuses come after it


def bonuses(link: object) -> list[int]:
    """The bonuses in an item's link: [12728] for "item:6268::::::::13:1488:::1:12728"."""
    found = _LINK.search(link) if isinstance(link, str) else None
    parts = found[1].split(":") if found else []
    try:
        return [int(part) for part in parts[_BONUSES + 1:_BONUSES + 1 + int(parts[_BONUSES] or 0)] if part]
    except (IndexError, ValueError):
        return []


def kind(item: int, link: object) -> Kind:
    found = bonuses(link)
    return (item, found[0]) if found else item


def of(held: Mapping[str, Any]) -> Kind:
    """The kind of a stack in somebody's bags, or of a row in the list of items."""
    return held.get("kind") or kind(held["id"], held.get("link"))


def number(kind: Kind) -> int:
    """The item number."""
    return kind[0] if isinstance(kind, tuple) else kind


def plain(name: str) -> str:
    """The name without its ending, which always starts with "of"."""
    return name.rpartition(" of ")[0] or name


def words(held: Mapping[str, Any]) -> str:
    """" of the Bear" for a row in the list of items, or "" for what has no ending."""
    return held["item"][len(plain(held["item"])):] if isinstance(of(held), tuple) else ""
