"""Legacy reward catalogue, account evidence and next-step estimates."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
import re

from forever_app.maps import outdoor
from forever_app.professions import profplan
from forever_app.saved import addonsource, charread
from forever_altstatus.wording import plural


GROUPS = ("Exploration", "Dungeons and raids", "Kills and rares", "Quests",
          "Professions", "Levels, classes and ranks", "Reputations", "PvP",
          "Achievements", "Events", "Collections", "Gold and vendors", "Other")
# Forever Criteria.Type, matching Legacy Forever tools/db2.py.
TYPES = {43: 0, 165: 1, 0: 2, 78: 2, 27: 3, 7: 4, 5: 5, 261: 5, 46: 6, 243: 6,
         8: 8}
WORDS = (r"explor\w*", r"dungeons?|raids?|spelunker|onyxia|barrow deeps|hyjal summit",
         r"kills?|slay|rares?", r"quests?|questline", r"professions?|artisan|skill",
         r"levels?|ranks?|classes", r"reputation|exalted|revered|honou?red",
         r"pvp|battlegrounds?|honou?r kills?", r"achievements?", r"holidays?|festivals?|events?",
         r"collect(?:ion|ions)?|mounts?|pets?", r"gold|vendors?|merchants?")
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
    contributors: set = field(default_factory=set)
    evidence: str = ""
    candidate: str = ""
    guess: list = field(default_factory=list)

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
    def left(self):
        if self.total == 1 and self.criteria and self.criteria[0].get("required"):
            c = self.criteria[0]
            more = max(0, c["required"] - (number(c.get("quantity")) or 0))
            return "%s to go" % plural(more, "level") if c.get("estimated") else f"{more:,} to go"
        return f"{self.total - self.complete} left"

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


# These IDs were checked against both 65-entry reward sets in the Forever
# catalogue. Use them only as a fallback, never for names, points or progress.
CATALOGUE_GROUPS = {
    "Levels, classes and ranks": (*range(61499, 61505), 61989, *range(61992, 62012),
                                  *range(63969, 63996)),
    "Professions": (*range(62012, 62027), 62028, 62029, 62030, *range(63996, 64014)),
    "Reputations": (*range(62046, 62050), *range(64026, 64030)),
    "PvP": (*range(62041, 62046), *range(64021, 64026)),
    "Quests": (*range(63340, 63343), *range(64031, 64034)),
    "Dungeons and raids": (62034, 62035, 64019, 64020),
}
BY_ID = {aid: group for group, ids in CATALOGUE_GROUPS.items() for aid in ids}
SKILL = {2937: "Alchemy", 2938: "Blacksmithing", 2940: "Enchanting", 2941: "Engineering",
         2945: "Leatherworking", 2948: "Tailoring"}
TRADES = {"Alchemist": "Alchemy", "Blacksmith": "Blacksmithing", "Enchanter": "Enchanting",
          "Engineer": "Engineering", "Leatherworker": "Leatherworking", "Tailor": "Tailoring"}


def trade_text(text):
    return text + " " + " ".join(skill for title, skill in TRADES.items() if mentions(title, text))


def shown_name(state, name):
    label = charread.label(name, state.get("_local"))
    return state.get("_labels", {}).get(label, label)


def attribution(row, criterion, state, people, professions):
    """Return a display label and the names supported by this criterion alone."""
    records = table(table(state.get("credit")).get(row.id))
    credit = table(records.get(criterion.get("index")))
    by = {shown_name(state, w): n for w, n in credit.items() if string(w) and number(n)}
    amount = number(criterion.get("quantity"))
    if by:
        pieces = [f"{w} +{n}" for w, n in sorted(by.items())]
        if amount and amount > sum(by.values()):
            pieces.append(f"{amount - sum(by.values())} unknown")
        return "Recorded · " + ", ".join(pieces), set(by)

    text = " ".join((row.name, row.description, string(criterion.get("text"))))
    kind = criterion.get("kind")
    matches = set()
    if kind == 43 or row.group == "Exploration":
        cid = criterion.get("id")
        matches = {shown_name(state, w) for w, ids in table(state.get("explored")).items()
                   if string(w) and cid and table(ids).get(cid) is True and
                   (amount or criterion.get("done"))}
    elif kind == 7 or row.group == "Professions":
        threshold = amount or (criterion.get("required") if criterion.get("done") else None)
        if threshold:
            skill = SKILL.get(criterion.get("asset"))
            label = skill or trade_text(text)
            for who in people:
                ranks = {p: r for p, (r, _) in professions.get(who, {}).items()}
                for key in ("ranks", "backups"):
                    for p, rank in table(table(state.get(key)).get(who)).items():
                        ranks[p] = max(ranks.get(p, 0), number(rank) or 0)
                if any(rank >= threshold and mentions(p, label) for p, rank in ranks.items()):
                    matches.add(who)
    elif kind == 5 or row.group == "Levels, classes and ranks":
        level = amount
        if not level and (criterion.get("done") or row.done):
            match = re.search(r"\blevel\s+(\d+)\b", text, re.I)
            level = criterion.get("required") if kind == 5 else None
            level = level or (int(match[1]) if match else None)
        if level:
            matches = {w for w, person in people.items() if (person.get("level") or 0) >= level
                       and mentions(person.get("class"), text)}
    return ("probably " + " or ".join(sorted(matches)) if matches else "unknown"), matches


FREQUENT_FLIER = 110300


def bought(allocations, who, node):
    """True or False from a recorded snapshot, None without one."""
    spent = table(table(allocations).get(who)).get("legacySpent")
    return bool(number(spent.get(node))) if isinstance(spent, dict) else None


def allocation(state, who):
    """A snapshot, never a fabricated sum of ranks times the current node cost."""
    row = table(table(state.get("allocations")).get(who))
    if not isinstance(row.get("legacySpent"), dict):
        return ["Nothing is recorded for them yet. Log in with the companion addon on, and out again."]
    points = number(row.get("legacyPoints"))
    lines = [f"{points} Legacy points spent" if points is not None else "Purchased ranks"]
    for node, rank in sorted(row["legacySpent"].items(), key=lambda pair: str(pair[0])):
        if not number(node) or not number(rank):
            continue
        info = table(table(row.get("legacyNodes")).get(node))
        name = string(info.get("name")) or f"Node {node}"
        cost = number(info.get("cost"))
        quote = f" · listed cost {cost}" if cost is not None else ""
        lines.append(f"{name} · rank {rank}{quote}")
    if row.get("legacySpentAt"):
        lines.append("Last read " + recorded({"updated": row["legacySpentAt"], "who": who}))
    return lines


def classify(row, text):
    kinds = {p["kind"] for p in row.places}
    for kind, group in (("explore", 0), ("quest", 3), ("instance", 1), ("kill", 2)):
        if kind in kinds:
            return GROUPS[group]
    if re.search(r"\b(pvp|player vs\.? player|battlegrounds?)\b", text, re.I) and not any(
            c.get("kind") in (46, 243) for c in row.criteria):
        return "PvP"
    if any(c.get("kind") == 261 for c in row.criteria) and BY_ID.get(row.id) == "PvP":
        return "PvP"
    if re.search(r"\b(Barrow Deeps|Hyjal Summit|raid bosses)\b", text, re.I):
        return "Dungeons and raids"
    for c in row.criteria:
        if c.get("kind") in TYPES:
            return GROUPS[TYPES[c["kind"]]]
    for i, pattern in enumerate(WORDS):
        if re.search(r"\b(" + pattern + r")\b", text, re.I):
            return GROUPS[i]
    return BY_ID.get(row.id, GROUPS[-1])


def mentions(name, text):
    return name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I)


def suggest(row, text, people, professions, factions):
    if row.group == GROUPS[5]:
        candidates = [(c["level"], who) for who, c in people.items() if mentions(c.get("class"), text)]
        if candidates:
            level, who = max(candidates)
            row.candidate = who
            row.best = f"{who} · level {level}"
            row.links.append((row.best, ("character", who)))
    if row.group == GROUPS[4]:
        candidates = [(rank, who, prof) for who, values in professions.items() if who in people
                      for prof, (rank, _) in values.items() if mentions(prof, text)]
        if candidates:
            rank, who, prof = max(candidates)
            row.candidate = who
            row.best = f"{who} · {prof} {rank}"
            if profplan.route_key(prof):
                row.links.append((row.best, ("plan", who, prof)))
    if row.group == GROUPS[6]:
        assets = {c.get("asset") for c in row.criteria if c.get("kind") == 46}
        for fid, name in factions.items():
            if fid in assets or mentions(name, text):
                row.links.append((name, ("reputation", name, fid)))


def level_criterion(row, people):
    """The game records nothing to count for "Reach level 25 on a Warrior", so take the level of whoever is nearest.
    Only the game says when it's done."""
    goal = re.search(r"\breach level (\d+)\b", row.description, re.I)
    if not goal or row.criteria or row.total or row.done is not False or row.candidate not in people:
        return
    level, required = people[row.candidate].get("level") or 0, int(goal[1])
    row.criteria.append(dict(index=1, text=f"Level of {row.candidate}", quantity=min(level, required), required=required,
                             done=False, kind=5, asset=None, estimated=True,
                             evidence="From your characters' levels. The game keeps no count for this one."))
    row.total = 1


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
        listed = scope.get(aid) is True if scope else r.get("listed") is not False
        row = Challenge(aid, string(r.get("name")), string(r.get("description")),
                        number(r.get("points")), done, string(r.get("date")), listed,
                        criteria, count, places[aid], state.get("scopeKnown") is not False)
        text = " ".join([row.name, row.description, *(string(c.get("text")) for c in criteria)])
        row.group = classify(row, text)
        if not row.name:
            row.name = (row.group if row.group != "Other" else "Challenge") + f" #{aid}"
        suggest(row, trade_text(text), people or {}, professions or {}, factions)
        for criterion in criteria or [{}]:
            label, names = attribution(row, criterion, state, people or {}, professions or {})
            if criterion:
                criterion["evidence"] = label
            else:
                row.evidence = label
            row.contributors.update(names)
        level_criterion(row, people or {})
        if row.group == "Exploration":
            # A supporting sighting belongs in the filter, but never proves
            # completion of a different, account-wide parent criterion.
            areas = {p["id"] for p in row.places if p["kind"] == "explore"}
            row.contributors.update(shown_name(state, w) for w, ids in table(state.get("explored")).items()
                                    if string(w) and any(table(ids).get(cid) is True for cid in areas))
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
    return rows if scope else unique(rows)


def unique(rows):
    """Without a client list, prefer a visible variant with known progress."""
    best = {}
    for row in rows:
        key = " ".join(row.name.casefold().split())
        rank = (row.listed, row.done is True, row.done is not None, row.known)
        if key not in best or rank > best[key][0]:
            best[key] = rank, row
    return [row for _, row in best.values()]


def dungeon_evidence(rows, people, completed, zone_of, ranges):
    """Only positive progress with a unique instance and no stronger evidence."""
    counts = defaultdict(lambda: defaultdict(int))
    for who in people:
        for quest in completed.get(who, ()):
            zone = zone_of(quest)
            if zone:
                counts[addonsource.place_key(ALIASES.get(zone, zone))][who] += 1
    for row in rows:
        doors = [p for p in row.places if destination(p)]
        for c in row.criteria or [None]:
            if c is None:
                if not row.done or row.evidence != "unknown":
                    continue
            elif (c.get("evidence") != "unknown" or
                  not (c.get("done") or number(c.get("quantity")) or row.done)):
                continue
            exact = [p for p in doors if c and c.get("id") and p.get("id") == c["id"]]
            names = {destination(p) for p in exact or doors}
            if not names:
                names = {name for name, link in row.links if link[0] == "instance"}
            if len(names) != 1:
                continue
            name = names.pop()
            scores = counts.get(addonsource.place_key(name))
            if not scores:
                continue
            low, high = ranges.get(name, (0, 100))

            def rank(who):
                return scores[who], low <= (people[who].get("level") or 0) <= high

            best = max(map(rank, scores))
            winners = sorted(w for w in scores if rank(w) == best)
            guess = "probably " + " or ".join(winners)
            reason = [name, f"Most completed quests here: {best[0]}",
                      "Current level in range breaks ties. This is an estimate."]
            if c is not None:
                c.update(evidence=guess, guess=reason)
            else:
                row.evidence, row.guess = guess, reason
            row.contributors.update(winners)


def destination(p):
    name = p.get("dungeon") or ("Ragefire Chasm" if p.get("instance") == 389 else "")
    return ALIASES.get(name, name)


def quickest(rows):
    # Never recommend incomplete reads, hidden variants or unknown rewards.
    eligible = (r for r in rows if r.listed and r.verified and r.done is False and r.points
                and r.known == r.total and r.total > r.complete and r.fraction < 1)
    # Nearly alike counts as alike, so that a tenth of the way doesn't outweigh the points.
    return sorted(eligible, key=lambda r: (-round(r.fraction, 1), -r.points, -r.fraction,
                                           r.name.casefold(), r.id))[:5]


def totals(rows):
    active = unique(r for r in rows if r.listed)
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
        return f"Legacy points unknown   ·   {len(active)} challenges"
    score = points(earned)
    if unknown and score.isdecimal():
        score += "+"
    label = f"{score} / {points(active)} Legacy points   ·   {len(earned)} done   ·   {left} left"
    if unknown:
        label += f"   ·   {unknown} unknown"
    return label
