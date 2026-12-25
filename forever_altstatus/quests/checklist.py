"""One row for each thing a quest asks for: how much is done, and what is left."""
import re
from dataclasses import dataclass

from .headway import Goal, Headway, Need, Stock, same_name

_DEED = re.compile(r"\s+(?:slain|killed|destroyed)$", re.IGNORECASE)
VERBS = {"kill": "Kill ", "object": "Use "}


@dataclass(frozen=True)
class Row:
    target: tuple                   # (kind, ID) in the quest data, () when it isn't known
    name: str
    have: int | None = None         # None: nobody counted it
    need: int | None = None         # None: the amount isn't recorded
    met: bool = False
    bank: int = 0                   # to fetch from the bank or the mail
    mail: int = 0
    others: tuple[Stock, ...] = ()
    source: str = ""                # the quest that gives it

    @property
    def count(self):
        if self.have is None:
            return ""
        return f"{min(self.have, self.need)} of {self.need}" if self.need else f"{self.have} held"


def _item(need: Need):
    fetch = max(0, min(need.held, need.need or need.held) - need.bags)
    return Row(("item", need.item) if need.item else (), need.name, need.held, need.need, need.met, fetch,
               0 if need.met else need.mail, () if need.met else need.others, need.made_by[1] if need.made_by else "")


def _goal(goal: Goal, targets):
    name = _DEED.sub("", goal.name)
    target = next((t[:2] for t in targets if t[0] != "item" and same_name(t[2], name)), ())
    return Row(target, goal.name or "Objective", goal.have, goal.need, goal.met)


def rows(found: Headway, targets):
    """Items first, then what the game counts, or the quest data's own list where it recorded no count."""
    out = [_item(n) for n in found.items]
    if found.goals:
        out += [_goal(g, targets) for g in found.goals]
    else:
        out += [Row(t[:2], VERBS.get(t[0], "") + t[2]) for t in targets if t[0] != "item"]
    return tuple(out)


def finished(found: Headway, targets):
    """The targets that need no more visits."""
    return {row.target for row in rows(found, targets) if row.met and row.target}


def hint(name, text):
    """The rest of a line that lists this by name: "A Red Fish from the Long Lake." -> "from the Long Lake"."""
    for line in text:
        if found := re.match(r"\W*(?:(?:an?|the)\s+)?" + re.escape(name) + r",?\s+(\S.*?)[\s.;,]*$", line, re.IGNORECASE):
            return found[1]
    return ""
