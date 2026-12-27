"""What one place is worth: which of its upgrades can be had together, and which of them today."""
import re

LIST = re.compile(r"Quest Rewards|\((?:\w+ )?Quest\)")      # how AtlasLoot heads a list that no boss drops
SIDES = "Horde", "Alliance"
LONG_CHAIN = 5              # this many quests before the one with the reward


def quest_list(boss):
    """Whether this heading in the loot lists stands for a quest's rewards instead of a boss."""
    return bool(LIST.search(boss))


def for_side(boss, horde):
    """Whether such a list is for this side. Most say nothing, for both."""
    named = [side for side in SIDES if side in boss]
    return not named or SIDES[not horde] in named


def identity(source):
    """Two quests can have one name, such as the parts of The Defias Brotherhood."""
    return source["kind"], source.get("id") if source["kind"] == "quest" and source.get("id") else source["name"]


def _asks_a_choice(source):
    if source["kind"] == "quest" and source.get("id"):
        return source["id"]
    boss = source.get("boss") or ""
    return boss if quest_list(boss) else None


def together(hits):
    """{slot: its best gain} from [(row, source)]. A quest lets you choose one reward, so only its best counts."""
    slots, chosen = {}, {}
    for row, source in hits:
        choice = _asks_a_choice(source)
        if choice is None:
            slots[row["slot_id"]] = max(slots.get(row["slot_id"], 0), row["gain"])
        elif choice not in chosen or row["gain"] > chosen[choice]["gain"]:
            chosen[choice] = row
    for row in chosen.values():
        slots[row["slot_id"]] = max(slots.get(row["slot_id"], 0), row["gain"])
    return slots


def today(row, source, level):
    """Whether somebody of this level can wear it, and get it without other quests or levels first."""
    if (row["info"].get("req") or 0) > level or source.get("after"):
        return False
    if source["kind"] in ("dungeon", "raid"):
        return "levels" not in source or level >= source["levels"][1]
    return source.get("known", True) and (source.get("needs") or 0) <= level


def far_off(sources):
    """Whether something can only be had from quests at the end of a long chain."""
    return bool(sources) and all((source.get("after") or 0) >= LONG_CHAIN for source in sources)


def weigh(place, level):
    """Fill in what a place's "hits" come to: all of them ("total", in "count" slots), and today ("now")."""
    slots = together(place["hits"])
    now = together([(row, source) for row, source in place["hits"] if today(row, source, level)])
    place.update(slots=slots, total=sum(slots.values()), count=len(slots), now=sum(now.values()))


def ranked(places, level):
    """What helps today comes first."""
    for place in places:
        weigh(place, level)
    return sorted(places, key=lambda p: (-p["now"], -p["total"]))
