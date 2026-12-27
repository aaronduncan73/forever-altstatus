"""The quest that earns a profession's rank: which one is next, how far it is, and what is still missing."""
from typing import NamedTuple

from forever_app.panel import questchecklist
from forever_altstatus.professions import training
from forever_app.saved.questheadway import Progress

TAKE, FINISH, HAND_IN = "take", "finish", "hand in"


class RankQuest(NamedTuple):
    quest: int
    name: str
    step: str                   # TAKE, FINISH or HAND_IN
    people: tuple = ()          # the NPCs to see for that: who gives it, or takes it back
    summary: str = ""           # "1 of 4 items"
    missing: tuple = ()         # ((name, how to get it), ...)
    first: bool = False         # another quest follows before the rank is earned

    @property
    def words(self):
        """'finish "Nat Pagle, Angler Extreme": 1 of 4 items', for a line that has room for no more."""
        if self.step == TAKE:
            return 'quest "%s"' % self.name
        return '%s "%s"%s' % (self.step, self.name, ": " + self.summary if self.step == FINISH else "")


def read(app, who, profession, rank):
    """-> RankQuest, or None for a rank that a trainer or a book teaches, or without quest data."""
    plan, progress = app.reference.plan, Progress(app, who)
    line = training.RANK_QUESTS.get((profession, rank), {}).get("H" if progress.horde else "A")
    if not line or not plan:
        return None
    log = app.quest_logs.get(who, ())
    quest = training.next_in_line(line, log, plan.completed.get(who, ()))
    record = plan.db.quest_details(quest, plan.zones) or {}
    name = record.get("name") or "quest %d" % quest
    if quest not in log:
        return RankQuest(quest, name, TAKE, _people(record, "starts"), first=quest != line[-1])
    found = progress.quest(quest, record or None)
    if found.hand_in:
        return RankQuest(quest, name, HAND_IN, _people(record, "ends"))
    checklist = questchecklist.read(progress, quest, record)
    missing = tuple((row.name, how) for row, how in zip(checklist.rows, checklist.how) if not row.met) if checklist else ()
    return RankQuest(quest, name, FINISH, (), found.summary(), missing)


def _people(record, end):
    return tuple(person[1] for person in record.get(end) or () if person[0] == "npc")
