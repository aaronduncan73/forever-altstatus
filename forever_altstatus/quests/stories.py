"""Which stories a zone holds for one character, and why its quests fit. No files and no Tk."""
from dataclasses import dataclass
import math

NEAR_LEVEL = 2      # quests this close to the character's level fit best
FADING = 2          # this many quests losing XP is worth a mention
TOGETHER = 3        # this many quests starting in one place is worth a mention
CAMP = 6            # percent of the map: spawns this close belong together
TOWN = 8            # and quest givers this close share a town


@dataclass(frozen=True)
class Story:
    """A chain of quests, and the chapter this character has reached."""
    quest: int
    chapter: int
    total: int
    started: bool
    opening: int        # the first quest, whose name the story goes by
    last: int


def story(quest, line, done):
    """`line` is ZoneXP.chain_line. None when the chain is one quest, or was missed further back."""
    steps = [(qid, step) for qid, step, kind in line if kind != "lead"]
    chapter = next((step for qid, step in steps if qid == quest), 0)
    total = max((step for _, step in steps), default=0)
    if total < 2 or not chapter:
        return None
    before = [qid for qid, step in steps if step == chapter - 1]
    started = any(qid in done for qid in before)
    if before and not started:
        return None
    return Story(quest, chapter, total, started, steps[0][0], steps[-1][0])


def stories(quests, line, done):
    """Stories with a chapter to do now, the ones already begun first, then the longest."""
    found = {}
    for quest in quests:
        one = story(quest, line(quest), done)
        if one and (one.last not in found or rank(one) < rank(found[one.last])):
            found[one.last] = one
    return sorted(found.values(), key=rank)


def rank(one):
    return not one.started, -one.total, one.quest


def around(places, radius):
    """(how many, name) for the busiest place quests start from. `places` are (x, y, name)."""
    best = 0, ""
    for x, y, name in places:
        close = sum(math.hypot(x-a, y-b) <= radius for a, b, _ in places)
        if close > best[0]:
            best = close, name
    return best


def camp(points):
    """Where most of a monster's spawns are: (x, y), and how many are there."""
    def close(point):
        return [p for p in points if math.dist(p, point) <= CAMP]
    group = max(map(close, points), key=len)
    return tuple(sum(axis)/len(group) for axis in zip(*group)), len(group)


def plural(number, one, many):
    return f"1 {one}" if number == 1 else f"{number} {many}"


def reasons(level, quests, begun, place, told):
    """Plain reasons to quest here, the strongest first.

    quests: [(quest level, XP now, XP after the next level)] the character can do now.
    begun: stories(). place: around(). told: (story) -> (its name, who begins it)."""
    out = []
    if begun and begun[0].started:
        out.append(f"You have begun {told(begun[0])[0]}: chapter {begun[0].chapter} of {begun[0].total} is here")
    fading = sum(later < now for _, now, later in quests)
    if fading >= FADING:
        out.append(f"{fading} quests are worth less XP after your next level")
    new = next((one for one in begun if not one.started), None)
    if new:
        name, giver = told(new)
        out.append(f"A story of {new.total} chapters begins with {giver or name}")
    if place[0] >= TOGETHER and place[1]:
        out.append(f"{place[0]} quests start close together, around {place[1]}")
    near = sum(abs(quest - level) <= NEAR_LEVEL for quest, _, _ in quests)
    if near:
        out.append(f"{plural(near, 'quest is', 'quests are')} within {NEAR_LEVEL} levels of you")
    elif quests and all(quest > level for quest, _, _ in quests):
        out.append("Every quest here is above your level")
    return out
