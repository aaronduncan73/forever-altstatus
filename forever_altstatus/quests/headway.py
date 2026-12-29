"""How far a quest in the log is: its objectives, and the items held for it.

The game's "done" always wins. Its "not done" doesn't: the companion addon saved that for every quest
before 1.18.0, and the game may say it of a quest that only has to be handed in. Items in the bank or on
other characters are only counted on top of it, and an amount nobody recorded stays unknown.
"""
import re
from dataclasses import dataclass

NUMBERS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
NUMBERS.update(fifteen=15, twenty=20)
_AMOUNT = re.compile(r"\b(\d+|" + "|".join(NUMBERS) + r")\b", re.IGNORECASE)
_SERIES = re.compile(r"^(.*\S)\s+(?:\d+|[ivx]+|\(.*\))$", re.IGNORECASE)
_LAST = re.compile(r"^\s*(.*?)\s*:\s*(\d+)\s*/\s*(\d+)\s*$")
_FIRST = re.compile(r"^\s*(\d+)\s*/\s*(\d+)\s+(.*?)\s*$")


@dataclass(frozen=True)
class Goal:
    """One line of the quest log, as the game counts it."""
    kind: str
    name: str
    have: int
    need: int

    @property
    def met(self):
        return self.have >= self.need


@dataclass(frozen=True)
class Stock:
    """One item as one character holds it. `sendable` leaves out soulbound ones."""
    who: str
    where: str
    count: int
    sendable: int


@dataclass(frozen=True)
class Need:
    name: str
    item: int | None
    need: int | None            # None: the amount isn't recorded anywhere
    bags: int = 0
    bank: int = 0
    mail: int = 0
    others: tuple[Stock, ...] = ()
    made_by: tuple | None = None    # (quest ID, name, needs): the quest that gives this item

    @property
    def held(self):
        return self.bags + self.bank

    @property
    def met(self):
        return self.need is not None and self.held >= self.need

    @property
    def missing(self):
        return max(0, (self.need or 1) - self.held)


@dataclass(frozen=True)
class Headway:
    state: int | None = None        # the game: 1 done, 0 not yet, -1 failed, None not recorded
    items: tuple[Need, ...] = ()
    goals: tuple[Goal, ...] = ()    # everything else the quest counts
    other_work: bool = False        # it asks for more, with no count recorded
    delivery: bool = False          # nothing to do but take it to somebody

    @property
    def ready(self):
        return self.state == 1 or (self.delivery and self.state != -1)

    @property
    def collected(self):
        """Every item is held, by amounts that are known, though the game has not said the quest is done."""
        if self.ready or self.state == -1 or not self.items or self.other_work:
            return False
        return all(n.met for n in self.items) and all(g.met for g in self.goals)

    @property
    def hand_in(self):
        """Worth the trip: it can be handed in, or looks like it."""
        return self.ready or self.collected

    @property
    def fetch(self):
        """How many of the items wait in the bank."""
        return sum(max(0, min(n.need or 0, n.held) - n.bags) for n in self.items)

    @property
    def short(self):
        """Known to need more before it can be handed in."""
        if self.hand_in:
            return False
        return self.state is not None or any(n.need is not None and not n.met for n in self.items)

    @property
    def left(self):
        """How much of its work is still to do, from 0 to 1. All of it where nothing was counted."""
        parts = [min(1, n.held / n.need) for n in self.items if n.need] + [g.have / g.need for g in self.goals]
        return 1 - sum(parts) / len(parts) if parts else 1

    def summary(self):
        if self.state == -1:
            return "failed"
        if self.ready:
            return "objectives done" if self.state == 1 else "nothing left to do"
        if self.collected:
            return f"you have everything, {self.fetch} in the bank" if self.fetch else "looks ready, you have everything"
        bits = [*self._counts(), *self._helpers()]
        if bits:
            return ", ".join(bits)
        return "not finished yet" if self.state == 0 else "progress not known"

    def _counts(self):
        if len(self.items) == 1:
            n = self.items[0]
            yield f"{min(n.held, n.need)} of {n.need} {n.name}" if n.need else \
                f"{n.held} {n.name} so far" if n.held else f"no {n.name} yet"
        elif self.items and all(n.need for n in self.items):
            yield f"{sum(n.met for n in self.items)} of {len(self.items)} items"
        elif self.items:
            yield f"{sum(n.held > 0 for n in self.items)} of {len(self.items)} items started"
        parts = self._parts()
        if parts:
            yield f"{sum(p.met for p in parts)} of {len(parts)} parts for the rest"
        if len(self.goals) == 1:
            g = self.goals[0]
            yield f"{g.have} of {g.need} {g.name}" if g.name else f"{g.have} of {g.need} done"
        elif self.goals:
            yield f"{sum(g.met for g in self.goals)} of {len(self.goals)} other objectives" if self.items else \
                  f"{sum(g.met for g in self.goals)} of {len(self.goals)} objectives"

    def _parts(self):
        """The items that make the ones still missing, such as pages for a chapter."""
        return [p for n in self.items if not n.met and n.made_by for p in n.made_by[2]]

    def _helpers(self):
        """Who could send what is missing, most helpful first."""
        missing = [n for n in (*self.items, *self._parts()) if not n.met]
        if any(n.mail for n in missing):
            yield "more in the mail"
        found = {}
        for n in missing:
            for s in n.others:
                found.setdefault(s.who, {}).setdefault(n.name, 0)
                found[s.who][n.name] += s.sendable
        if not found:
            return
        who = min(found, key=lambda w: (-len(found[w]), -sum(found[w].values()), w))
        amount = len(found[who]) if len(self.items) + len(self._parts()) > 1 else sum(found[who].values())
        yield f"{who} has {amount} more" + (f" (+{len(found) - 1} others)" if len(found) > 2 else
                                            " (+1 other)" if len(found) == 2 else "")


def goal(kind, text, have=None, need=None):
    """A log line such as "Crystal Fang: 3/8" or "3/8 Crystal Fang", or None when it can't be counted."""
    text = text or ""
    name = text.strip()
    for pattern, order in ((_LAST, (2, 3, 1)), (_FIRST, (1, 2, 3))):
        if found := pattern.match(text):
            shown_have, shown_need, name = (found[i] for i in order)
            have = int(shown_have) if have is None else have
            need = int(shown_need) if need is None else need
            break
    if type(have) is not int or type(need) is not int or need < 1 or have < 0:
        return None
    return Goal(kind or "", name, min(have, need), need)


def numbered(table):
    """[(number, value)] from a saved Lua table with whole-number keys, however it was read."""
    if isinstance(table, list):
        return list(enumerate(table, 1))
    return [(int(k), v) for k, v in table.items() if str(k).isdigit()] if isinstance(table, dict) else []


def saved_goals(characters):
    """-> {character: {questID: (Goal, ...)}} from the companion addon (1.16.0 on, reliably from 1.17.0)."""
    out = {}
    for who, c in characters.items():
        for qid, lines in numbered(c.get("objectives")):
            goals = [goal(row.get("kind"), row.get("text"), row.get("have"), row.get("need"))
                     for _n, row in sorted(numbered(lines)) if isinstance(row, dict)]
            # A line that can't be counted would make the rest look complete.
            if goals and all(goals):
                out.setdefault(who, {})[qid] = tuple(goals)
    return out


def _stem(word):
    return re.sub(r"(ies|ves|es|s|y|fe|f|e)$", "", word)


def _words(text):
    return [_stem(w) for w in re.findall(r"[a-z']+", text.casefold())]


def same_name(a, b):
    return " ".join(_words(a)) == " ".join(_words(b)) and re.findall(r"\d+", a) == re.findall(r"\d+", b)


def amounts(names, text):
    """How many of each item the quest's own words ask for. None where they don't say."""
    series = [_SERIES.match(name) for name in names]
    if len(names) > 1 and all(series) and len({m[1].casefold() for m in series}) == 1:
        return [1] * len(names)         # Page 1, Page 4, Page 6, or a stone (Azshara) and a stone (Jaedenar): one of each
    return [_amount(name, text) for name in names]


def _amount(name, text):
    wanted = set(_words(name))
    best, answer = 0, None
    for found in _AMOUNT.finditer(text):
        phrase = re.split(r"[.,;:]| and ", text[found.end():], maxsplit=1)[0]
        hits = len(wanted & set(_words(phrase)[:6]))
        if hits > best:
            best = hits
            answer = int(found[1]) if found[1].isdigit() else NUMBERS[found[1].casefold()]
    # "a Mo'grosh Crystal", "the Wooden Figurine": one. A bare plural could be any number.
    single = re.search(r"\b(?:a|an|the)\s+" + re.escape(name) + r"\b", text, re.IGNORECASE)
    if answer and best >= max(1, (len(wanted) + 1) // 2) and (best == len(wanted) or not single):
        return answer
    single = single or _listed(name, text)
    return 1 if single and not name.casefold().endswith("s") else None


def _listed(name, text):
    """A line of its own that starts with the name and gives no number, such as "Red Fish from the Long Lake."."""
    line = re.search(r"^\W*" + re.escape(name) + r"\b.*$", text, re.IGNORECASE | re.MULTILINE)
    return line and not _AMOUNT.search(line[0])
