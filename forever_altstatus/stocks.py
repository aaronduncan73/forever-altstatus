"""What a character shouldn't be without: spell reagents, ammunition and profession tools, and when to buy more."""
from collections.abc import Collection, Mapping
from typing import NamedTuple

Carried = Mapping[int, tuple[int, int]]         # item -> (in the bags, in the bank and mail)


class Reagent(NamedTuple):
    item: int
    spells: frozenset[int]                      # any of these uses one up
    least: int                                  # fewer than this is low
    use: str


# Only what a vendor sells. Which spells use what is from the Classic spell list.
REAGENTS = (
    Reagent(17031, frozenset({3561, 3562, 3563, 3565, 3566, 3567}), 2, "to teleport"),
    Reagent(17032, frozenset({10059, 11416, 11417, 11418, 11419, 11420}), 2, "for portals"),
    Reagent(17020, frozenset({23028}), 5, "for Arcane Brilliance"),
    Reagent(17030, frozenset({20608}), 1, "for Reincarnation"),
    Reagent(17028, frozenset({21562}), 5, "for Prayer of Fortitude"),
    Reagent(17029, frozenset({21564}), 5, "for Prayer of Fortitude"),
    Reagent(17033, frozenset({19752}), 1, "for Divine Intervention"),
    Reagent(21177, frozenset({25782, 25890, 25894, 25898, 25899, 25916, 25918}), 20, "for the greater blessings"),
    Reagent(17034, frozenset({20484}), 1, "for Rebirth"),
    Reagent(17035, frozenset({20739}), 1, "for Rebirth"),
    Reagent(17036, frozenset({20742}), 1, "for Rebirth"),
    Reagent(17037, frozenset({20747}), 1, "for Rebirth"),
    Reagent(17038, frozenset({20748}), 1, "for Rebirth"),
    Reagent(17021, frozenset({21849}), 5, "for Gift of the Wild"),
    Reagent(17026, frozenset({21850}), 5, "for Gift of the Wild"),
    Reagent(5140, frozenset({1856, 1857}), 3, "for Vanish"),
    Reagent(5530, frozenset({2094}), 3, "for Blind"))
REBIRTH = 20484, 20739, 20742, 20747, 20748     # each rank replaces the seed of the one before

TOOLS = {"Mining": (2901, {2901, 778, 756, 1819, 1893, 1959, 9465}, "to mine"),
         "Skinning": (7005, {7005, 12709, 19901}, "to skin"),
         "Blacksmithing": (5956, {5956}, "for blacksmithing")}

AMMO = {"Bow": r"\bArrow$", "Crossbow": r"\bArrow$", "Gun": r"\b(Shot|Shells?|Bullets?|Slugs?|Pellets?)$"}
STACK = 200                                     # rounds


class Low(NamedTuple):
    """Something that has run low. `away` is what waits in the bank or the mail."""
    item: int | None
    left: int
    away: int
    use: str
    name: str = ""                              # for what is more than one item

    def words(self, name: str) -> str:
        """As a line of the to-do list."""
        left = f"{self.left} left" if self.left else "none left"
        if self.away:
            return f"Fetch {name} from the bank or mail {self.use}: {left}"
        return f"Buy {name} {self.use}: {left}"


def reagents(known: Collection[int], carried: Carried) -> list[Low]:
    known = set(known)
    best = next((spell for spell in reversed(REBIRTH) if spell in known), None)
    known -= {spell for spell in REBIRTH if spell != best}
    out = []
    for reagent in REAGENTS:
        here, away = carried.get(reagent.item, (0, 0))
        if known & reagent.spells and here < reagent.least:
            out.append(Low(reagent.item, here, away, reagent.use))
    return out


def tools(professions: Collection[str], carried: Carried) -> list[Low]:
    """Without the tool the profession can't be used at all."""
    out = []
    for profession, (item, any_of, use) in TOOLS.items():
        if profession in professions and not any(carried.get(i, (0, 0))[0] for i in any_of):
            out.append(Low(item, 0, sum(carried.get(i, (0, 0))[1] for i in any_of), use))
    return out


def rounds(kind: str, here: int, away: int) -> Low | None:
    """Ammunition for a bow, crossbow or gun, when there is less than a stack of it."""
    if here >= STACK:
        return None
    return Low(None, here, away, "for their " + kind.lower(), "bullets" if kind == "Gun" else "arrows")
