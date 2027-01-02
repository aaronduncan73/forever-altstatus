"""One to-do list for every character: what comes first, what was put away and who to log in on."""
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
import datetime as dt
from typing import NamedTuple

from forever_altstatus.wording import plural

MAIL, BAGS, NOTE, PRICE, RANK, GOAL, GEAR = "mail", "bags", "note", "price", "rank", "goal", "gear"
SPELLS, POINTS, SUPPLIES, SEND, RESTED = "spells", "points", "supplies", "send", "rested"
HAND_IN, NEXT, BEGIN, SAVED, LOCKED, CLASS = "hand-in", "next", "begin", "saved", "locked", "class"
WEEK, DAY = dt.timedelta(days=7), dt.timedelta(days=1)
FOR_GOOD = "always"

# Mail and bags can cost you something, training makes a character better, rested XP only waits.
ORDER = MAIL, BAGS, NOTE, SAVED, PRICE, CLASS, HAND_IN, NEXT, RANK, GOAL, GEAR, SPELLS, POINTS, BEGIN, SUPPLIES, SEND, LOCKED, RESTED
# How much each says for playing a character. Quests don't: everybody always has some.
WORTH = {MAIL: 100, BAGS: 40, NOTE: 13, SAVED: 13, PRICE: 13, CLASS: 14, HAND_IN: 13, RANK: 12, GOAL: 12, GEAR: 11, SPELLS: 10, POINTS: 9,
         BEGIN: 8, SUPPLIES: 7, SEND: 7, LOCKED: 5, RESTED: 6}
# What many characters have at once. In a list for everyone it is one line for all of them.
FEW = 3                         # characters: each one's next stop is in the list for everyone when there are no more
TOGETHER = {POINTS: "Spend their talent or Legacy points", RESTED: "Play any of them: rested XP is full"}


class Task(NamedTuple):
    """One thing to do for one character."""
    kind: str
    who: str
    what: str                   # "Learn 6 spells"
    where: str = ""
    link: tuple | None = None   # what opens when it is clicked
    pressing: float = 0         # among tasks of its kind: the lowest first
    about: str = ""             # which profession or item, where a character can have several
    style: str = ""
    people: tuple[str, ...] = ()        # everyone it is for, when one line stands for several characters

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.about}" if self.about else self.kind

    @property
    def group(self) -> str:
        """What is put away with it: all the next stops at once, as others would take their place."""
        return self.kind if self.kind == NEXT else self.key


def in_order(tasks: Iterable[Task]) -> list[Task]:
    return sorted(tasks, key=lambda t: (ORDER.index(t.kind), t.pressing, t.who))


def lines(tasks: Sequence[Task], order: Sequence[str], only: str | None = None) -> list[Task]:
    """What the list shows. For everyone, full rested XP is one line and points to spend another, with the names in this
    `order`, and only a few characters have their next stop in it. For `only` one character it is theirs, and mail that
    somebody else is about to lose."""
    if only:
        return [t for t in tasks if t.who == only or t.kind == MAIL]
    tasks = [t for t in tasks if t.kind != NEXT or len(order) <= FEW and not t.pressing]
    shared: dict[str, tuple[str, ...]] = {
        kind: people for kind in TOGETHER
        if len(people := tuple(sorted((t.who for t in tasks if t.kind == kind), key=order.index))) > 1}
    out = []
    for task in tasks:
        if task.kind not in shared:
            out.append(task)
        elif people := shared[task.kind]:
            out.append(task._replace(who=plural(len(people), "character"), what=TOGETHER[task.kind], where=", ".join(people), people=people))
            shared[task.kind] = ()                      # the others are in that line
    return out


# ---- Put away --------------------------------------------------------------------------------------
def time_away(key: str) -> dt.timedelta:
    """How long a task stays hidden. Mail is announced three days before it is lost, so a week would be too long."""
    return DAY if key.partition(":")[0] == MAIL else WEEK


def put_away(hidden: Sequence[Mapping], owner: str, key: str, today: dt.date | None = None) -> list[dict]:
    """The saved list with this task hidden: for a while from `today`, or for good without it."""
    until = (today + time_away(key)).isoformat() if today else FOR_GOOD
    return [*brought_back(hidden, owner, key), {"char": owner, "task": key, "until": until}]


def brought_back(hidden: Sequence[Mapping], owner: str, key: str) -> list[dict]:
    return [dict(h) for h in hidden if (h.get("char"), h.get("task")) != (owner, key)]


def still_hidden(hidden: object, today: dt.date) -> list[dict]:
    """The saved entries that still count. Anything unreadable, or whose week is over, is dropped."""
    return [h for h in (hidden if isinstance(hidden, list) else ()) if isinstance(h, dict)
            and isinstance(h.get("char"), str) and isinstance(h.get("task"), str) and isinstance(h.get("until"), str)
            and (h["until"] == FOR_GOOD or today.isoformat() < h["until"] <= (today + time_away(h["task"])).isoformat())]


# ---- Their own reminders ---------------------------------------------------------------------------
LONGEST = 200                   # letters


def reminders(saved: object) -> list[dict]:
    """The saved reminders that can be read: {"char", "text", "added", "at"}."""
    return [r for r in (saved if isinstance(saved, list) else ()) if isinstance(r, dict)
            and isinstance(r.get("char"), str) and isinstance(r.get("text"), str) and r["text"].strip()]


def remind(saved: object, owner: str, text: str, now: dt.datetime) -> list[dict]:
    """The list with this reminder at its end. The same words for the same character are kept once."""
    text = " ".join(text.split())[:LONGEST]
    others = forget(saved, owner, text)
    return [*others, {"char": owner, "text": text, "added": now.date().isoformat(), "at": int(now.timestamp())}] if text else others


def forget(saved: object, owner: str, text: str) -> list[dict]:
    return [r for r in reminders(saved) if (r["char"], r["text"]) != (owner, text)]


def ticked_off(reminder: Mapping, ticks: Mapping[str, float]) -> bool:
    """Whether it was ticked off in the game after it was written. The same words can be a new reminder."""
    written = reminder.get("at")
    return ticks.get(Task(NOTE, "", "", about=reminder["text"]).key, 0) > (written if isinstance(written, (int, float)) else 0)


# ---- Who to log in on ------------------------------------------------------------------------------
def suggestion(tasks: Iterable[Task]) -> tuple[str, list[Task]] | None:
    """(character, their two best reasons): whoever has the most to gain from being played next. What they could send to
    the others counts once, or a bank character would always come first."""
    theirs = defaultdict(list)
    for task in in_order(tasks):
        if task.kind != NEXT:
            theirs[task.who].append(task)
    if not theirs:
        return None

    def worth(who):
        repeated = max(0, sum(t.kind == SEND for t in theirs[who]) - 1) * WORTH[SEND]
        return sum(WORTH[t.kind] - (min(t.pressing, 9) * 5 if t.kind in (MAIL, BAGS) else 0) for t in theirs[who]) - repeated
    best = max(theirs, key=worth)               # the first of equals, as `theirs` is in order
    return best, theirs[best][:2]


# ---- Room ------------------------------------------------------------------------------------------
def share_rows(total: int, people: int, tasks: int, least: int = 4) -> int:
    """How many of `total` rows the table of characters gets, with the list of tasks below it."""
    if people + tasks <= total:
        return people
    if total <= least + 2:      # hardly any room: a line of tasks says more than a fourth person
        return min(people, max(2, total - 2))
    return max(min(people, least), min(people, max(total - tasks, round(total * .6))))
