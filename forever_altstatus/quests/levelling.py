"""Evaluate ordered Fast level steps against one character snapshot, without Tk."""
from dataclasses import dataclass, replace
from functools import lru_cache

from . import eligibility
from .paths import Step, decode

# FastLevelData quest and pickup IDs minus ForeverQuests.lua keys at 2990f8c.
# QuestieDB still knows both. Do not apply this exception to a newer path set.
ABSENT = {"2026-11-26": frozenset({1149, 1150})}


@dataclass(frozen=True)
class PathChoice:
    key: str
    steps: tuple
    source: str
    role: str
    note: str
    absent: frozenset = frozenset()


@lru_cache(maxsize=4)
def _steps(lines):
    return tuple(map(decode, lines))


def choose(documents, race, cls, group, override=""):
    """Prefer an exact installed key, then the same bundled key. Never borrow another race."""
    prefix = f"{'Undead' if race == 'Scourge' else race}:{cls.upper()}:"
    role = override or ("tank" if group == "Tank" else "damage")
    note = "Healers follow the damage path." if group == "Healer" and not override else ""
    for option in dict.fromkeys((role, "damage")):
        key = prefix + option
        for source, doc in zip(("Installed", "Bundled"), documents):
            rows = doc.get("routes", {}).get(key)
            if not rows:
                continue
            if option != role:
                note = "No tank path for this combination. Using damage."
            elif option == "damage" and not any(prefix + "tank" in d.get("routes", {}) for d in documents):
                note = note or "Only the damage path is available for this class."
            version = doc["version"]
            return PathChoice(key, _steps(tuple(rows)), source + " " + version, option, note,
                              ABSENT.get(version, frozenset()))
    return PathChoice(prefix + role, (), "", role, f"No levelling route for {race} {cls}.")


@dataclass(frozen=True)
class Progress:
    level: int
    xp: int | None
    maximum: int
    done: frozenset
    active: frozenset
    ready: frozenset

    def hand_in(self, qid, reward, xp_table):
        """Forecast one confirmed hand-in without publishing simulated history."""
        if qid not in self.ready or qid not in self.active or self.xp is None:
            return None
        level, xp, maximum = self.level, self.xp + reward, self.maximum
        while maximum and xp >= maximum and level < 60:
            level, xp = level + 1, xp - maximum
            maximum = xp_table[level - 1] if level < 60 else 0
        return replace(self, level=level, xp=xp, maximum=maximum, done=self.done | {qid},
                       active=self.active - {qid}, ready=self.ready - {qid})


@dataclass(frozen=True)
class Visit:
    index: int
    step: Step
    state: str
    reason: str = ""
    actions: tuple = ()  # (quest ID, action or reason, can act now)


def grey_range(level):
    if level <= 5:
        return 99
    if level < 40:
        return level // 10 + 4
    return level // 5 if level < 60 else 9


def grind(index, step, progress):
    target, pct = step.target
    level = progress.level
    reached = level > target or (level == target and (pct == 0 or (
        progress.xp is not None and progress.maximum and 100 * progress.xp >= pct * progress.maximum)))
    if level > step.level + 2:
        return Visit(index, step, "Skippable", "past this camp")
    if reached:
        return Visit(index, step, "Done", "XP target reached")
    if level + 2 < step.level:
        return Visit(index, step, "Later", "higher level camp")
    if target == level and (progress.xp is None or not progress.maximum):
        return Visit(index, step, "Check XP", "current XP unknown")
    return Visit(index, step, "Open")


class Evaluation:
    """Only history, eligibility and route pacing affect which step is current."""

    def __init__(self, choice, progress, records, applies):
        self.choice = choice
        self.progress = progress
        self.records = records
        self.applies = applies

    def restriction(self, q, status):
        if status == "character":
            return "wrong race, class or faction"
        if status == "conflict":
            return "conflicting quest"
        if status == "unavailable":
            return "unavailable for this character"
        p = self.progress
        reasons = eligibility.reasons(q, p.level, p.done, p.active, self.records, self.applies)
        return "needs " + ", ".join(text for text, _ in reasons) if reasons else "earlier quest required"

    def action(self, qid, dungeon):
        p = self.progress
        if qid in p.done:
            return "done", False
        if qid in p.active:
            return ("hand in" if qid in p.ready else "in log"), True
        if qid in self.choice.absent:
            return "absent from the Forever catalogue", False
        q = self.records.get(qid)
        if not q:
            return "quest data missing", False
        state = eligibility.status(qid, q, p.level, p.done, p.active, fits=self.applies(qid))
        if state != "open":
            return self.restriction(q, state), False
        if p.level - q["level"] > grey_range(p.level):
            return "out-levelled", False
        if not dungeon and q["level"] > p.level + (1 if self.choice.role == "tank" else 2):
            return f"quest level {q['level']}", False
        return "pick up", True

    def visit(self, index, step):
        p = self.progress
        if step.kind == "g":
            return grind(index, step, p)
        dungeon = step.kind == "d"
        actions = [(qid, *self.action(qid, dungeon)) for qid in step.quests]
        logged = any(qid in p.active and qid not in p.done for qid in step.quests)
        actions.extend((qid, *self.action(qid, dungeon)) for qid in step.pickups
                       if qid not in p.done and qid not in p.active)
        return classify(index, step, p.level, tuple(actions), logged)

    def resolve(self, full=False):
        entries = []
        current = None
        for index, step in enumerate(self.choice.steps, 1):
            item = self.visit(index, step)
            if item.state == "Open" and current is None:
                current = index
            if full or current:
                entries.append(item)
            if not full and len(entries) == 6:
                break
        return current, entries


def classify(index, step, level, actions, logged):
    pending = [label for _, label, _ in actions if label != "done"]
    if not pending:
        state, why = "Done", ""
    elif logged:
        state, why = "Open", ""
    elif step.level <= level - 4 or all(label == "out-levelled" for label in pending):
        state, why = "Skippable", "out-levelled"
    elif step.level > level + (1 if step.kind == "d" else 2):
        state, why = "Later", f"planned at level {step.level}"
    elif any(ok for _, _, ok in actions):
        state, why = "Open", ""
    elif all(label.startswith(("quest level ", "needs level ")) for label in pending):
        state, why = "Later", pending[0]
    else:
        state, why = "Blocked", pending[0]
    return Visit(index, step, state, why, actions)
