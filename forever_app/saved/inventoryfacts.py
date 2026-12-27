"""One lazy item lookup per published account snapshot, for the Bags controller."""
from forever_app.program import background
from functools import partial

from forever_app.equipment import gearplan
from forever_app.program import errlog
from forever_app.quests import itemquests
from forever_altstatus.quests.leftovers import reasons
from forever_app.quests.questiedb import addon_file
from forever_ui.jobs import Slot
from forever_app.saved.snapshot import worker_view


def slots(bags):
    for bag in ("bag_slots", "bank_slots"):
        for group in bags.get(bag) or ():
            for slot in group:
                if slot and slot.get("id"):
                    yield slot


def placed(bags):
    """(where, slot) for everything one character holds: "bags", "bank" or "mail"."""
    for where, groups in (("bags", bags.get("bag_slots")), ("bank", bags.get("bank_slots")), ("mail", [bags.get("mail_slots")])):
        for group in groups or ():
            for slot in group or ():
                if slot and slot.get("id"):
                    yield where, slot


def read(sv_dir, ids, db):
    """What `db`, the quest data, says about these items, and which quests use them."""
    index = None
    try:
        index = itemquests.load(addon_file(sv_dir, "VoidQuest"))
    except (OSError, ValueError, KeyError, TypeError):
        errlog.note("VoidQuest item uses")
    if not db or not index or ids.isdisjoint(index[0]):
        return {}, index
    return {i: db.item(i) or {} for i in ids}, index


class InventoryFacts:
    def __init__(self, app):
        self.app = app
        self.job = Slot()
        app.snapshot.on_reset(self.reset)
        app.callbacks.on_close(self.reset)
        self.reset()

    def reset(self):
        self.job.clear()
        self.result = None
        self.waiting = set()

    def get(self, refresh):
        if self.result is not None:
            return self.result
        self.waiting.add(refresh)
        if self.job.owner is None:
            ids = frozenset(s["id"] for b in self.app.bags.values() if b for s in slots(b))
            token = object()
            self.job.start(token)
            background.start(self.app.callbacks, partial(read, self.app.sv_dir, ids, worker_view(self.app.reference.loot).db),
                             partial(self.finish, token), lambda _err: self.finish(token, ({}, None)))

    def finish(self, token, result):
        if self.job.finish(token):
            self.result = result
            waiting, self.waiting = self.waiting, set()
            for refresh in waiting:
                refresh()


def leftovers(app, who, refresh):
    if who in app.loaded.get("quest_partial", {}):
        return {}
    if who not in app.quest_logs and who not in app.quest_progress:
        return {}
    facts = app.inventory.get(refresh)
    if not facts or not facts[1]:
        return {}
    items, index = facts
    row = app.by_name[who]
    active = set(app.quest_logs.get(who, ())).union(app.quest_progress.get(who, ()))
    done = app.loaded.get("completed", {}).get(who, ())
    race = gearplan.RACE_BIT.get(row.get("race"))
    cls = gearplan.CLASS_BIT.get(row.get("class"))
    result = {}
    for i in {s["id"] for s in slots(app.bags.get(who) or {})}:
        kind = items.get(i, {}).get("class")
        tip = (app.gear_tab.art["cache"].get(str(i)) or {}).get("lines") or ()
        if kind == 12 or (kind is None and "Quest Item" in tip):
            if why := reasons(i, index, active, done, race, cls):
                result[i] = why
    return result
