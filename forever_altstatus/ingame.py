"""The to-do list as the companion addon shows it in the game: who can be played, and what each has to do."""
from collections import Counter, defaultdict
from collections.abc import Sequence
from typing import Any, NamedTuple

from forever_altstatus import todo

VERSION = 1             # of the shape that Todo.lua reads
PARKED = "Parked: "     # begins a line that only says where the character is


class Person(NamedTuple):
    """One character of the list."""
    shown: str          # as the tasks name them
    name: str           # as the game does: "First Last"
    guid: str
    cls: str            # "Mage"
    level: int
    seen: int           # when the game last saved them
    place: str = ""


def plain(text: str) -> str:
    """The game takes a bar for the start of a colour or a link, unless there are two."""
    return text.replace("|", "||")


def _entry(task: todo.Task) -> dict[str, Any]:
    """One line. Where the character is parked says nothing to somebody who is playing them."""
    out: dict[str, Any] = {"key": task.key, "what": plain(task.what)}
    if task.where and task.kind != todo.POINTS and not task.where.startswith(PARKED):
        out["where"] = plain(task.where)
    if task.style == "bad":
        out["bad"] = True
    return out


def listing(people: Sequence[Person], tasks: Sequence[todo.Task], now: int) -> dict[str, Any]:
    """Everything the addon shows. `tasks` in the order of the list on the Characters tab."""
    theirs = defaultdict(list)
    for task in tasks:
        theirs[task.who].append(task)
    names, best = Counter(p.name for p in people), todo.suggestion(tasks)
    # Whoever the program would play next, then whoever has something pressing, then the rest. Everybody has next stops.
    pressing = [t.who for t in tasks if t.kind != todo.NEXT]
    rank = {who: n for n, who in enumerate(dict.fromkeys([*(best[:1] if best else ()), *pressing]))}
    order, chars = [], {}
    for person in sorted(people, key=lambda p: rank.get(p.shown, len(rank))):
        key = person.name if names[person.name] == 1 else person.shown
        order.append(key)
        kinds = theirs[person.shown]
        chars[key] = {
            "name": plain(person.shown), "class": person.cls.upper(), "level": person.level, "guid": person.guid,
            "at": person.seen, "place": plain(person.place), "rested": any(t.kind == todo.RESTED for t in kinds),
            "todo": [_entry(t) for t in kinds if t.kind != todo.RESTED]}
    return {"v": VERSION, "made": now, "order": order, "chars": chars}
