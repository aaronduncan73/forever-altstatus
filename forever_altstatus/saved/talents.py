"""Talent and Legacy points, as the companion addon (1.18.0 on) and AltsForever save them."""
from collections import defaultdict
from collections.abc import Mapping
import re
from typing import NamedTuple

from ..quests.headway import numbered
from ..talents import Talents, unspent
from . import companion


class Reading(NamedTuple):
    """What one addon knew about one character when it last saw them."""
    seen: int
    level: int
    trees: tuple[int, ...] = ()
    spent: int | None = None        # talent points
    legacy: int | None = None       # Legacy points spent


def whole(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _companion(c: Mapping) -> Reading:
    trees = tuple(n for _tree, n in numbered(c.get("talents")) if whole(n) is not None)
    known = len(trees) == 3
    return Reading(whole(c.get("seen")) or 0, whole(c.get("level")) or 0, trees if known else (), sum(trees) if known else None,
                   whole(c.get("legacyPoints")))


def _altsforever(c: Mapping, layouts: Mapping) -> Reading:
    """It keeps "node:rank,..." for each of their two sets of talents, and which tree a node is in for each class."""
    ranks = dict(numbered(c.get("talents"))).get(c.get("specGroup") or 1)
    points = {node: int(rank) for node, rank in re.findall(r"(\d+):(\d+)", ranks)} if isinstance(ranks, str) else {}
    trees = [0, 0, 0]
    for node, tree in re.findall(r"(?:^|;)(\d+),([123]),", str(layouts.get(c.get("class")) or "")):
        trees[int(tree) - 1] += points.get(node, 0)
    spent = sum(points.values()) if isinstance(ranks, str) else None
    return Reading(whole(c.get("seen")) or 0, whole(c.get("level")) or 0, tuple(trees) if sum(trees) == spent else (), spent,
                   whole(c.get("legacySpent")))


def collect(af: Mapping, fas: Mapping, *, label=str) -> dict[str, Talents]:
    """{character: their Talents}. The account earns Legacy points, and each character spends them all over again."""
    readings, earned = defaultdict(list), [whole(af.get("legacyPool")) or 0]
    for who, c in companion.characters(fas, label=label).items():
        readings[who].append(_companion(c))
        earned.append((whole(c.get("legacyPoints")) or 0) + (whole(c.get("legacyLeft")) or 0))
    layouts = af.get("talentTrees")
    layouts = layouts if isinstance(layouts, dict) else {}
    for who, c in companion.characters(af, label=label).items():
        readings[who].append(_altsforever(c, layouts))
    out = {}
    for who, theirs in readings.items():
        known = Talents()
        for reading in sorted(theirs, key=lambda r: r.seen):                # the latest has the last word on what it knows
            if reading.spent is not None:
                known = known._replace(trees=reading.trees, left=unspent(reading.level, reading.spent))
            if reading.legacy is not None:
                known = known._replace(legacy=max(0, max(earned) - reading.legacy))
        out[who] = known
    return out
