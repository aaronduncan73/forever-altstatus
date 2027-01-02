"""The room in the quest log along a route."""
from .ranking import LOG

TIGHT = 5                   # with room for fewer quests than this, the page says so


def along(stops, count):
    """For each stop: how many quests are in the log while they work there, and when they leave. `count`: how many there are now.
    What is ready goes before something new is taken, and what is handed in somewhere else stays."""
    found = []
    for hub in stops:
        taken = sum(quest["status"] != "log" for quest in hub["quests"])
        there = count + taken - sum(bool(quest["ready"]) for quest in hub["quests"])
        count += taken - sum(not quest["later"] for quest in hub["quests"])
        found.append((there, count))
    return found


def over(stops, count):
    """How many quests too many a route has at its fullest."""
    return max([0, *(there - LOG for there, _after in along(stops, count))])


def spare(stops, count, number):
    """How many more could be taken along from stop `number` (the first is 1) without getting in the way of the stops after it."""
    sizes = along(stops, count)
    return LOG - max([sizes[number - 1][1], *(there for there, _after in sizes[number:])])
