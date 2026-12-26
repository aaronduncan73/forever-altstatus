"""What other addons know about quests, loot and dungeons: one copy, kept until one of them changes or F5 asks for all of it."""
from __future__ import annotations

from copy import copy
from functools import partial
from typing import TYPE_CHECKING, NamedTuple

import addonsource
import background
import errlog
import gearplan
import journal
import questiedb
from snapshot import worker_view

if TYPE_CHECKING:
    from appcore import App

UNREADABLE = OSError, AttributeError, *questiedb.DAMAGED        # missing, damaged, or not what this program knows


class Reading(NamedTuple):
    """Everything at once, read away from the window."""
    plan: gearplan.Planner | None
    zones: gearplan.ZoneXP | None
    journal: journal.Journal | None
    failed: Exception | None
    stamp: tuple


class ReferenceData:
    """`plan` and `zones` are None until something needs them. After a failure they stay None until the next refresh."""

    def __init__(self, app: App):
        self.app = app
        self.plan: gearplan.Planner | None = None       # quests, loot, and which quests everyone has done
        self.drops: gearplan.Planner | None = None      # loot alone, where there is no quest data to read
        self.zones: gearplan.ZoneXP | None = None       # the same quests, by zone
        self.failed: Exception | None = None            # why the quests could not be read
        self.stamp = addonsource.stamp(app.game_addons)
        self.busy = False
        self.waiting = []                               # what to do once the quests have been read
        app.snapshot.on_reset(self.follow)

    def follow(self):
        """The characters were read again. The addons' own data stays, with what everyone has done since."""
        self.failed, self.busy = None, False
        self.waiting.clear()                            # the pages that waited are drawn again
        done = self._history(self.app.snapshot.data)
        for name in ("plan", "drops"):
            kept = copy(getattr(self, name))            # a copy, because a search may still be using this one
            if kept is not None:
                kept.completed, kept.lockouts = done
                setattr(self, name, kept)

    @staticmethod
    def _history(loaded):
        return loaded.get("completed") or {}, loaded.get("lockouts") or {}

    # ---- Now, where something needs it -----------------------------------------------
    def planner(self):
        """The quests and the loot, read now if nothing has asked before. None when they can't be read: that is tried
        once for each refresh."""
        if self.plan is None and self.failed is None:
            try:
                self.plan = gearplan.Planner(self.app.sv_dir, *self._history(self.app.loaded))
            except UNREADABLE as error:
                errlog.note()
                self.failed = error
        return self.plan

    def zone_xp(self):
        """The quests by zone, once there is a planner."""
        if self.zones is None and self.plan is not None and self.failed is None:
            try:
                self.zones = gearplan.ZoneXP(self.app.sv_dir, db=self.plan.db, zones=self.plan.zones,
                                             notes=self.app.panel.quest_book)
            except UNREADABLE as error:
                errlog.note()
                self.failed = error
        return self.zones

    def quest_db(self):
        """(where items, quests and people are looked up, {zone: name}), or (None, {})."""
        plan = self.planner()
        return (plan.db, plan.zones) if plan else (None, {})

    def loot(self):
        """Bosses and what they drop: with the quests, or alone where those can't be read."""
        if self.planner() is None and self.drops is None:
            self.drops = gearplan.Planner(self.app.sv_dir, *self._history(self.app.loaded), drops_only=True)
        return self.plan or self.drops

    def for_search(self):
        """The same for a search, which reads it on its own thread when nothing has yet."""
        return self.loot() if self.failed else self.plan or self.drops

    def keep(self, source):
        """A search read this for itself. Loot without quests must never pass for the planner."""
        if source.db is None:
            self.drops = source
        elif self.plan is None:
            self.plan = source

    # ---- On a thread of its own ------------------------------------------------------
    def ready(self):
        return self.plan is not None and self.zones is not None

    def when_read(self, then):
        """Call `then` once the quests have been read, or could not be."""
        if self.ready() or self.failed is not None:
            then()
            return
        self.waiting.append(then)
        if self.busy:
            return
        self.busy = True
        done = self.app.snapshot.guard(self._read)
        background.start(self.app.callbacks, partial(read_quests, self.app.sv_dir, self._history(self.app.loaded),
                                                     self.app.panel.quest_book, self.plan, self.zones),
                         lambda found: done(*found, None), lambda error: done(None, None, error))

    def _read(self, plan, zones, failed):
        self.plan, self.zones = self.plan or plan, self.zones or zones
        self.busy, self.failed = False, failed
        waiting, self.waiting = self.waiting, []
        for then in waiting:
            then()

    def read_again(self, loaded, everything):
        """For the thread that read `loaded`. -> Reading, or None when no addon has changed since the last time."""
        stamp = addonsource.stamp(self.app.game_addons)
        if not everything and stamp == self.stamp:
            return None
        plan = zones = failed = None
        try:
            plan, zones = read_quests(self.app.sv_dir, self._history(loaded), self.app.panel.quest_book)
        except UNREADABLE as error:
            errlog.note()
            failed = error
        return Reading(plan, zones, journal.read(self.app.sv_dir), failed, stamp)

    def replace(self, found):
        """Use what `read_again` read. After the data it was read with was published."""
        self.plan, self.zones, _book, self.failed, self.stamp = found
        self.drops = None
        self.app.dungeons_tab.book.use(found.journal)


def read_quests(sv_dir, history, notes, plan=None, zones=None):
    """(planner, quests by zone), with every quest read. What there is already is used, never changed."""
    source = plan or gearplan.Planner(sv_dir, *history)
    if zones is None:
        # A planner that the window has is in use there, so its lazy lists are copied.
        db = worker_view(source).db if plan else source.db
        zones = gearplan.ZoneXP(sv_dir, db=db, zones=source.zones, notes=notes)
        zones.quests()
    return source, zones
