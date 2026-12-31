"""What other addons know about quests, loot and dungeons: one copy, read away from the window as it opens, and again when
one of them was updated, or at F5."""
from __future__ import annotations

from copy import copy
from functools import partial
from typing import TYPE_CHECKING, NamedTuple

from forever_app.dungeons import journal
from forever_app.equipment import gearplan
from forever_app.maps import mailboxes, whoserves
from forever_app.professions import skillup
from forever_app.program import errlog
from forever_app.quests import questdata, questiedb
from forever_app.saved import addonsource
from forever_app.start import companion
from forever_altstatus.professions import training

if TYPE_CHECKING:
    from forever_app.start.appcore import App

UNREADABLE = OSError, AttributeError, *questiedb.DAMAGED        # missing, damaged, or not what this program knows
NO_QUESTS = "The quest data can't be read. Help > Open the error log says why."        # for a page that is nothing without it


class Reading(NamedTuple):
    """Everything at once. `failed` is why Questie's own quests couldn't be read. They then come from the program's
    data, and without that too there is no `plan` and no `zones`: only the loot is left."""
    plan: gearplan.Planner | None       # quests and loot, and which quests everyone has done
    zones: gearplan.ZoneXP | None       # the same quests, by zone
    loot: gearplan.Planner              # bosses and their drops: `plan` itself, or a planner that knows no quests
    journal: journal.Journal | None
    failed: Exception | None
    stamp: tuple                        # which addons it came from


def read(sv_dir, loaded):
    """All of it takes half a second, so do this on a thread of its own. `loaded` says what everyone has done."""
    stamp = addonsource.stamp(companion.addons_dir(sv_dir))     # first: an update meanwhile is then noticed
    book = journal.read(sv_dir)
    done = history(loaded)
    failed = None
    for source in (partial(questdata.quest_reader, sv_dir), questdata.BundledDB):
        try:
            db = source()
            plan = gearplan.Planner(sv_dir, db, *done)
            zones = gearplan.ZoneXP(sv_dir, db)
            zones.quests()
            if not zones.records:                   # such as a newer Questie that keeps them in another way
                raise ValueError("No quests found in %s" % type(db).__name__)
        except UNREADABLE as error:
            errlog.note()
            failed = failed or error
        else:
            return Reading(plan, zones, plan, book, failed, stamp)
    return Reading(None, None, gearplan.Planner(sv_dir, None, *done), book, failed, stamp)


def look_ahead(plan):
    """Three lists made from everybody in the quest data, which the tabs ask for as soon as they are drawn. They stay with
    the data, so make them on the thread that read it: together they hold the window up for a fifth of a second."""
    try:
        training.skill_trainers(plan.db)
        plan.db.rewards_of(0)
        whoserves.quest_data(plan)
        mailboxes.quest_data(plan)
    except UNREADABLE:
        errlog.note()                               # whoever asks for it says what is missing


def history(loaded):
    """What a planner has to know about the characters: the quests they have done and the raids they are locked to."""
    return loaded.get("completed") or {}, loaded.get("lockouts") or {}


class ReferenceData:
    """The latest reading, for every tab."""

    def __init__(self, app: App, reading: Reading):
        self.app = app
        self.notes = ()                 # the player's own quest notes, which go before what the quest data says
        self.use(reading)
        app.snapshot.on_reset(self.follow)

    def use(self, reading):
        self.plan, self.zones, self.loot, self.journal, self.failed, self.stamp = reading
        self.use_notes(self.notes)

    def use_notes(self, notes):
        self.notes = notes
        if self.zones:
            self.zones.notes = notes

    def follow(self):
        """The characters were read again. The quests and the loot stay the same, with what everyone has done since."""
        loot = copy(self.loot)          # a copy, because a search may still be using this one
        loot.completed, loot.lockouts = history(self.app.snapshot.data)
        self.plan, self.loot = loot if self.plan else None, loot

    def look_ahead(self):
        """At the start, for a thread that reads while the window shows its first page."""
        skillup.load(self.app.game_addons)
        if self.plan:
            look_ahead(self.plan)

    def knows_done(self, who):
        """Whether the quests they have finished are recorded. Otherwise any quest may be done already."""
        return self.plan is not None and who in self.plan.completed

    def quest_db(self):
        """(where items, quests and people are looked up, {zone: name}), or (None, {})."""
        return (self.plan.db, self.plan.zones) if self.plan else (None, {})

    def read_again(self, loaded, everything):
        """For the thread that read `loaded`. -> Reading, or None when what there is will do."""
        if self.stamp == addonsource.stamp(self.app.game_addons) and not everything and not self.failed:
            return None
        reading = read(self.app.sv_dir, loaded)
        if reading.plan:
            look_ahead(reading.plan)
        return reading
