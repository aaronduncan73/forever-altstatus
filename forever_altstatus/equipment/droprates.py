"""How often something drops an item: what Wowhead has counted in Forever, or else AtlasLoot's rate, which is Classic's."""
from collections.abc import Iterable
import re
from typing import NamedTuple

# Wowhead's tooltip runs this on from the line before: "Sell Price: 1 2 34Dropped by: Old SquintDrop Chance: 1.02%".
DROPPED = re.compile(r"Dropped by: (.+?)(?:Drop Chance: ([\d.]+)%)?$")


class Count(NamedTuple):
    boss: str                       # or whatever else drops it most
    chance: float | None            # in per cent


def counted(lines: Iterable[str]) -> Count | None:
    """Who drops an item most, and how often, from the lines of its Wowhead tooltip."""
    for line in lines:
        if found := DROPPED.search(line):
            return Count(found[1], float(found[2]) if found[2] else None)
    return None


def settle(sources: Iterable[dict], lines: Iterable[str]) -> None:
    """Give the boss that Wowhead names the chance it counted, in place of Classic's. Forever changed what bosses drop."""
    count = counted(lines)
    if count is None or count.chance is None:
        return
    for source in sources:
        if count.boss.casefold() in (name.strip().casefold() for name in (source.get("boss") or "").split("/")):
            source.update(chance=count.chance, classic=False)


def percent(chance: float) -> str:
    return "%.0f%%" % chance if chance >= 1 else "%.2g%%" % chance


def words(source: dict) -> str:
    """After the boss's name: " (31%)", or " (47% in Classic)" while nobody has counted Forever's."""
    chance = source.get("chance")
    return " (%s%s)" % (percent(chance), " in Classic" if source.get("classic") else "") if chance else ""


def said(count: Count) -> str:
    """Wowhead's line, put plainly."""
    return "Drops from %s%s (Wowhead)" % (count.boss, ", " + percent(count.chance) if count.chance else "")
