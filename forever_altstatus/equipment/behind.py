"""Which worn pieces are furthest behind the character's level."""
from collections.abc import Mapping

ALWAYS = (5, 6, 7, 8, 9, 10, 15, 16)            # slots anyone can fill from early on
LATER = (1, 2, 3, 11, 12)                       # gear for these is rare before level 20
SLACK = 3                                       # item levels below the character's own that are nothing to mind
UNPRACTISED = 25                                # points of weapon skill, five levels' worth
HEIRLOOM = 7                                    # the quality of gear that grows with its wearer


def furthest(level: int, worn: Mapping[int, tuple[int | None, int | None]], most: int = 3) -> list[tuple[int, int]]:
    """[(slot, item level, 0 when empty)], the worst first. `worn`: slot -> (item level or None, quality)."""
    slots = (*ALWAYS, *(LATER if level >= 20 else ()))
    out = [(slot, 0) for slot in slots if slot not in worn]
    out += [(slot, at) for slot, (at, quality) in worn.items()
            if at and at > 1 and quality != HEIRLOOM and slot in (*ALWAYS, *LATER, 13, 14, 17, 18) and at <= level - SLACK]
    return sorted(out, key=lambda pair: (pair[1], pair[0]))[:most]


def unpractised(rank: int, top: int) -> bool:
    """Whether a weapon skill is so far below its most that many swings miss."""
    return rank < top - UNPRACTISED
