"""Which quests to abandon when the quest log is nearly full, and what that makes room for. They choose, so nothing here changes the
route: it is planned once more without the quests that would go first, and the two are compared."""
from dataclasses import dataclass

from . import evenings, logroom
from .ranking import LOG

# Why a quest can go, those that lose least first.
SPENT, FAILED, GOODS, AWAY, NOWHERE, HARD, INSIDE, NEAR = range(8)
MOST = 5                # are dropped for a better route
BETTER = 1.03           # times the XP an hour: with less than that, it isn't worth giving up a quest


@dataclass(frozen=True)
class Candidate:
    """A quest in the log that could go, as far as the quest itself is concerned."""
    quest: int
    name: str
    why: int | None = None      # SPENT, FAILED or GOODS. None: the route has to say
    goods: str = ""             # what it asks for and nobody holds
    zone_id: int = 0
    zone: str = ""              # where its work is
    pace: float = float("inf")  # XP a minute, for the work alone. Unknown counts as good
    upgrade: bool = False


@dataclass(frozen=True)
class Drop:
    quest: int
    name: str
    why: int
    goods: str = ""
    zone: str = ""


@dataclass(frozen=True)
class Advice:
    drops: tuple = ()           # Drop, the first to go first
    makes_room: tuple = ()      # (quest ID, name, the stop it is taken at): what a route without `drops` has on top
    gain: float = 0.0           # XP an hour more, with that route


def ranked(route, candidates):
    """Those that aren't on the route, in the order they should go."""
    used = {quest["id"] for hub in route["stops"] for quest in hub["quests"]}
    zones = {hub["zone_id"] for hub in route["stops"]}
    inside = {row[0] for row in route.get("dungeon") or ()}
    nowhere = {row[0] for row in route.get("waiting") or ()}
    hard = {row[0] for row in route.get("tough") or ()} | {quest["id"] for quest in route.get("group") or ()}

    def reason(quest):
        if quest.why is not None:
            return quest.why
        if quest.quest in inside:
            return INSIDE
        if quest.zone_id not in zones:
            return AWAY
        return NOWHERE if quest.quest in nowhere else HARD if quest.quest in hard else NEAR

    found = [(reason(quest), quest) for quest in candidates if quest.quest not in used]
    found.sort(key=lambda pair: (pair[1].upgrade, pair[0], pair[1].pace, pair[1].quest))
    return [Drop(quest.quest, quest.name, why, quest.goods, quest.zone) for why, quest in found]


def rate(stops, least):
    """XP an hour, over at least so many minutes: a short evening isn't better for its good hour."""
    minutes = sum(hub["minutes"] + hub["travel"] for hub in stops)
    return 60 * sum(hub["xp"] + hub["kills"] + hub["rested"] for hub in stops) / max(1, least, minutes)


def advise(route, candidates, count, budget, again):
    """-> Advice, or None when there is nothing to drop. `count`: the quests in the log now. `again(quest IDs)`: the route without them."""
    drops = ranked(route, candidates)
    if not drops:
        return None
    stops = route["stops"]
    other = again(frozenset(drop.quest for drop in drops[:MOST]))
    need = logroom.over(other["stops"], count)
    now, then = (rate(each, evenings.FULL * budget) for each in (stops, other["stops"]))
    used = {quest["id"] for hub in stops for quest in hub["quests"]}
    more = tuple((quest["id"], quest["name"], hub) for hub in other["stops"] for quest in hub["quests"]
                 if quest["status"] != "log" and quest["id"] not in used)
    if 0 < need <= len(drops) and more and then > now * BETTER and bool(other.get("chosen")) == bool(route.get("chosen")):
        return Advice(tuple(drops[:need]), more, then - now)
    return Advice(tuple(drops[:max(0, logroom.TIGHT - (LOG - count))]))
