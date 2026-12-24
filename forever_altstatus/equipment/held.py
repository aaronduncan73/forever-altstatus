"""Gear the characters already hold: who could wear each piece, and who gains most from it."""
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from typing import NamedTuple

LEAST = 1.0                     # points: a smaller gain isn't worth a trip to the mailbox


class Copy(NamedTuple):
    """A piece of gear in somebody's bags, bank or mail."""
    item: int
    who: str
    where: str                  # "bags", "bank" or "mail"
    link: str | None = None
    bound: bool | None = None
    name: str = ""              # with its random bonus: "... of the Monkey"

    def source(self, wearer: str) -> dict:
        """As the upgrade search names where an item comes from."""
        return {"kind": "held", "who": self.who, "where": self.where, "own": self.who == wearer, "called": self.name,
                "name": "%s's %s" % (self.who, self.where)}


def within_reach(copies: Iterable[Copy], who: str, family: Collection[str]) -> list[Copy]:
    """What this character has, or could be sent. Without a record of its binding, another's stays where it is."""
    return [c for c in copies if c.who == who or c.who in family and c.bound is False]


def places(row: Mapping) -> set[int]:
    """The slots it fills. A two-handed weapon needs both hands."""
    return {16, 17} if row["info"].get("slot") == "twohand" else {row["slot_id"]}


def shared_out(found: Mapping[str, Iterable[dict]], least: float = LEAST) -> dict[str, list[dict]]:
    """Each piece goes to whoever gains most from it, and each slot gets one: {character: rows, best first}."""
    offers = sorted(((row["gain"], who, row) for who, rows in found.items() for row in rows
                     if row["best"] and row["gain"] >= least), key=lambda o: (-o[0], o[1], o[2]["item"]))
    given, filled, out = set(), defaultdict(set), defaultdict(list)
    for _gain, who, row in offers:
        if row["item"] in given or filled[who] & places(row):
            continue
        given.add(row["item"])
        filled[who] |= places(row)
        out[who].append(row)
    return dict(out)
