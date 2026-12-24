"""How many of a recipe could be made with what several characters hold."""
from collections.abc import Collection, Iterable, Mapping


def count(reagents: Iterable[tuple], stock: Mapping[int, int], sold: Collection[int] = ()) -> int | None:
    """`reagents`: (item, needed, ...). What a vendor sells is bought. None when nothing limits it, or nothing is known."""
    limits = [stock.get(r[0], 0) // r[1] for r in reagents if r[1] and r[0] not in sold]
    return min(limits, default=None)


def holders(item: int, held: Iterable[tuple[str, int, int]]) -> dict[str, int]:
    """{character: how many}, the most first. `held`: (character, item, count)."""
    out: dict[str, int] = {}
    for who, one, number in held:
        if one == item:
            out[who] = out.get(who, 0) + number
    return dict(sorted(out.items(), key=lambda pair: (-pair[1], pair[0])))
