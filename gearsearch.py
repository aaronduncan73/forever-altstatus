"""What the two gear searches share: find every upgrade for one character, or one dungeon's drops for many."""
from functools import partial

from snapshot import worker_view
import background

import addonsource
import gearplan
import wowhead


class GearSearch:
    """One scoring request. It works from copies taken on the window's thread and answers in `finish`."""

    journal = None                          # the Dungeon Journal, for the search that lists dungeon drops

    def freeze(self, app, source):
        """Take what the thread needs. `source` is the loot reader so far, if any."""
        self.app, self.source = app, source
        self.folder = app.sv_dir
        self.completed, self.lockouts = app.loaded.get("completed"), app.loaded.get("lockouts")
        self.revision, self.weights = gearplan.scoring_snapshot()
        self.itemdb = app.gear_tab.planner.get("itemdb")

    def launch(self, slot):
        slot.start(self)
        background.start(self.app.callbacks, self.work, partial(self.finish, err=None), partial(self.finish, None))

    def reader(self):
        if self.source is None:
            self.source = gearplan.loot_planner(self.folder, self.completed, self.lockouts)
        return self.source

    def scorer(self, source):
        # Only the request owns the lazy reward index, scoring revision and scratch fields.
        plan = worker_view(source)
        plan.role_weights = self.weights
        plan.journal = {listed["name"]: [(b["name"], [i["id"] for i in b["loot"]]) for b in rec["bosses"] if not b["hidden"]]
                        for _name, rec, listed in addonsource.paired(self.journal, plan.dungeons) if listed}
        return plan

    def fetch(self, ids, progress=None):
        """Download the details not saved yet. -> whether any came."""
        return bool(wowhead.prime(ids, progress=progress, with_icons=False)[0])

    def tips(self, ids):
        """{item: its tooltip lines}, as saved. What is worn belongs in `ids` too: a worn
        item without stats isn't scored as an empty slot."""
        cache = wowhead.load_cache()
        return {i: (cache.get(str(i)) or {}).get("lines") for i in ids}

    @staticmethod
    def without_details(ids, tips, itemdb):
        """How many of these can't be scored for want of details."""
        return sum(1 for i in ids if not tips.get(i) and not (itemdb and i in itemdb))

    def keep_reader(self):
        """The next search starts from the reader this one opened."""
        planner = self.app.gear_tab.planner
        if planner.get("obj") is None:
            planner["obj" if self.source.db is not None else "drops"] = self.source
