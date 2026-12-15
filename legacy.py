"""Legacy reward catalogue, account evidence and next-step estimates."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
import re

import outdoor
import profplan


GROUPS = ("Exploration", "Dungeons and raids", "Kills and rares", "Quests",
          "Professions", "Levels, classes and ranks", "Reputations", "Other")
# Forever Criteria.Type, matching Legacy Forever tools/db2.py.
TYPES = {43: 0, 165: 1, 0: 2, 78: 2, 27: 3, 7: 4, 5: 5, 261: 5, 46: 6, 243: 6}
WORDS = (r"explor\w*", r"dungeons?|raids?|spelunker|onyxia|barrow deeps|hyjal summit",
         r"kills?|slay|rares?", r"quests?|questline", r"professions?|artisan|skill",
         r"levels?|ranks?|classes", r"reputation|exalted|revered|honou?red")
ALIASES = {"The Temple of Atal'Hakkar": "Sunken Temple", "The Shaper's Terrace": "Shaper's Terrace",
           "Stratholme: Live": "Stratholme: Living", "Stratholme: Dead": "Stratholme: Undead"}


def table(value):
    return value if isinstance(value, dict) else {}


def number(n):
    return n if type(n) is int and n >= 0 else None


def string(value):
    return value.strip() if isinstance(value, str) else ""


def recorded(state):
    try:
        when = datetime.fromtimestamp(state["updated"]).strftime("%d %b %Y, %H:%M")
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return "Time unknown"
    return when + "  ·  " + (string(state.get("who")) or "Character unknown")


@dataclass
class Challenge:
    id: int
    name: str
    description: str
    points: int | None
    done: bool | None
    date: str
    listed: bool
    criteria: list
    total: int
    places: list
    verified: bool = True
    group: str = "Other"
    links: list = field(default_factory=list)
    best: str = ""

    @property
    def known(self):
        return sum(type(c.get("done")) is bool for c in self.criteria)

    @property
    def complete(self):
        return sum(c.get("done") is True for c in self.criteria)

    @property
    def status(self):
        if not self.listed:
            return "Unlisted"
        if self.done is None:
            return "Unknown"
        if self.done:
            return "Done"
        if self.complete or any(c.get("quantity") for c in self.criteria):
            return "In progress"
        return "Not started" if self.total and self.known == self.total else "Open"

    @property
    def fraction(self):
        if self.done:
            return 1
        if self.done is None or not self.total or self.known != self.total:
            return -1
        if self.total == 1 and self.criteria[0].get("required"):
            c = self.criteria[0]
            return min(1, (number(c.get("quantity")) or 0) / c["required"])
        return self.complete / self.total

    @property
    def progress(self):
        if self.done:
            return "100%"
        if self.total == 1 and self.criteria and self.criteria[0].get("required"):
            return quantity(self.criteria[0])
        if self.total:
            return f"{self.complete}/{self.total}" + (" +" if self.known < self.total else "")
        return "—"

    def matches(self, query):
        return query.casefold() in " ".join([self.name, str(self.id), self.description, self.group, self.best,
                                            *(string(c.get("text")) for c in self.criteria),
                                            *(label for label, _ in self.links),
                                            *(string(p.get("name")) for p in self.places)]).casefold()


def quantity(c):
    amount = number(c.get("quantity"))
    return f"{amount if amount is not None else '?'}/{c['required']}" if c.get("required") else ""


def classify(row, text):
    kinds = {p["kind"] for p in row.places}
    for kind, group in (("explore", 0), ("quest", 3), ("instance", 1), ("kill", 2)):
        if kind in kinds:
            return GROUPS[group]
    for c in row.criteria:
        if c.get("kind") in TYPES:
            return GROUPS[TYPES[c["kind"]]]
    for i, pattern in enumerate(WORDS):
        if re.search(r"\b(" + pattern + r")\b", text, re.I):
            return GROUPS[i]
    return GROUPS[-1]


def mentions(name, text):
    return name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I)


def suggest(row, text, people, professions, factions):
    if row.group == GROUPS[5]:
        candidates = [(c["level"], who) for who, c in people.items() if mentions(c.get("class"), text)]
        if candidates:
            level, who = max(candidates)
            row.best = f"{who} · level {level}"
            row.links.append((row.best, ("character", who)))
    if row.group == GROUPS[4]:
        candidates = [(rank, who, prof) for who, values in professions.items() if who in people
                      for prof, (rank, _) in values.items() if mentions(prof, text)]
        if candidates:
            rank, who, prof = max(candidates)
            row.best = f"{who} · {prof} {rank}"
            if profplan.route_key(prof):
                row.links.append((row.best, ("plan", who, prof)))
    if row.group == GROUPS[6]:
        assets = {c.get("asset") for c in row.criteria if c.get("kind") == 46}
        for fid, name in factions.items():
            if fid in assets or mentions(name, text):
                row.links.append((name, ("reputation", name, fid)))


def challenges(data, state, people=None, professions=None, factions=None, instances=None):
    records = table(state.get("achievements"))
    scope = table(state.get("listed"))
    places = defaultdict(list)
    for p in data["places"]:
        aid = p["achievement"]
        for target in data["feeds"].get(str(aid), [aid]):
            places[target].append(p)
    factions = {**{int(k): v for k, v in data["factions"].items()}, **(factions or {})}
    rows = []
    for aid in data["rewards"]:
        r = table(records.get(aid))
        criteria = []
        for i, item in table(r.get("criteria")).items():
            if not number(i) or not isinstance(item, dict):
                continue
            criteria.append(dict(item, index=i, required=number(item.get("required")),
                                 kind=number(item.get("kind")), asset=number(item.get("asset"))))
        criteria.sort(key=lambda c: c["index"])
        count = max(number(r.get("count")) or 0, len(criteria))
        done = r.get("done") if type(r.get("done")) is bool else None
        listed = not scope or scope.get(aid) is True
        row = Challenge(aid, string(r.get("name")), string(r.get("description")),
                        number(r.get("points")), done, string(r.get("date")), listed,
                        criteria, count, places[aid], state.get("scopeKnown") is not False)
        text = " ".join([row.name, row.description, *(string(c.get("text")) for c in criteria)])
        row.group = classify(row, text)
        if not row.name:
            row.name = (row.group if row.group != "Other" else "Challenge") + f" #{aid}"
        suggest(row, text, people or {}, professions or {}, factions)
        if instances:
            for name, raid in instances.items():
                if mentions(name, text) or any(destination(p) == name for p in row.places):
                    row.links.append((name, ("instance", name, raid)))
            if any(link[0] == "instance" for _, link in row.links) and row.group in (GROUPS[2], "Other"):
                row.group = GROUPS[1]
        for zone in sorted({p["zone"] for p in row.places}):
            if zone in outdoor.ZONES:
                name = outdoor.ZONES[zone][0]
                row.links.append((name, ("zone", name)))
        rows.append(row)
    return rows


def destination(p):
    name = p.get("dungeon") or ("Ragefire Chasm" if p.get("instance") == 389 else "")
    return ALIASES.get(name, name)


def quickest(rows):
    # Never recommend incomplete reads, hidden variants or unknown rewards.
    eligible = (r for r in rows if r.listed and r.verified and r.done is False and r.points
                and r.known == r.total and r.total > r.complete)
    return sorted(eligible, key=lambda r: (r.total - r.complete, -r.points, -r.fraction,
                                           r.name.casefold(), r.id))[:5]


def totals(rows):
    active = [r for r in rows if r.listed]
    if any(not r.verified for r in active):
        return "Account totals pending · log in again to record the visible challenge set"
    earned = [r for r in active if r.done is True]
    left = sum(r.done is False for r in active)
    unknown = len(active) - len(earned) - left

    def points(group):
        value = sum(r.points or 0 for r in group)
        if group and all(r.points is None for r in group):
            return "?"
        return str(value) + ("+" if any(r.points is None for r in group) else "")

    if unknown == len(active):
        return f"Legacy points unknown   ·   {len(rows)} challenges"
    score = points(earned)
    if unknown and score.isdecimal():
        score += "+"
    label = f"{score} / {points(active)} Legacy points   ·   {len(earned)} done   ·   {left} left"
    if unknown:
        label += f"   ·   {unknown} unknown"
    return label
