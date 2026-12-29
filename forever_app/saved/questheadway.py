"""Read one character's quest progress from the loaded snapshot."""
from dataclasses import replace

from forever_app.equipment import gearplan
from forever_app.program import errlog
from forever_altstatus.quests import danger, headway, routes
from forever_altstatus.quests.headway import Goal, Headway, Need, Stock

QUEST_ITEM = 12     # item class: worth asking which quest gives it. The bundled data has no classes


def _stock(app):
    """Every stack by item and by name, rebuilt only when the items are."""
    cached = app.gear_tab.planner.stock
    if cached and cached[0] is app.items:
        return cached[1:]
    by_id, names = {}, {}
    for row in app.items:
        if row.get("id"):
            by_id.setdefault(row["id"], []).append(row)
            names.setdefault((row.get("item") or "").casefold(), row["id"])
    app.gear_tab.planner.stock = app.items, by_id, names
    return by_id, names


class Progress:
    """Ask about any quest for one character. Reads only, so a worker may use it."""

    def __init__(self, app, who):
        self.app, self.who = app, who
        self.states = app.quest_progress.get(who) or {}
        self.uncertain = who in app.loaded.get("quest_partial", {})
        self.goals = app.loaded.get("quest_goals", {}).get(who) or {}
        self.stock, self.names = _stock(app)
        plan = app.reference.plan
        self.db, self.zones = (plan.db, plan.zones) if plan else (None, {})
        self.horde = (app.by_name.get(who) or {}).get("race") in gearplan.HORDE_RACES
        self.found = {}

    def quest(self, qid, record=None):
        if qid not in self.found:
            try:
                self.found[qid] = self._read(qid, record)
            except Exception:       # missing or unexpected quest data
                errlog.note()
                self.found[qid] = Headway(self.states.get(qid))
        return self.found[qid]

    def _read(self, qid, record):
        record = record or self._record(qid)
        goals = self.goals.get(qid) or ()
        targets = [t for t in record.get("targets", ()) if t[0] == "item"]
        counted = [g for g in goals if g.kind == "item"]
        others = tuple(g for g in goals if g.kind != "item")
        if counted and len(counted) != len(targets):
            targets = [("item", self.names.get(g.name.casefold()), g.name) for g in counted]
        needs = self._needs(targets, record, counted, deep=True)
        work = not goals and (any(t[0] != "item" for t in record.get("targets", ()))
                              or bool(needs and self.db and self.db.scripted(qid)))
        return Headway(self.states.get(qid), needs, others, work, not goals and self._delivery(qid))

    def _delivery(self, qid):
        return bool(self.db) and self.db.delivery(qid)

    def _record(self, qid):
        return (self.db.quest_details(qid) if self.db else None) or {}

    def _needs(self, targets, record, counted=(), deep=False):
        amounts = headway.amounts([t[2] for t in targets], "\n".join(record.get("text") or ()))
        needs = []
        for i, (_kind, item, name) in enumerate(targets):
            line = next((g for g in counted if headway.same_name(g.name, name)), None)
            if line is None and len(counted) == len(targets):
                line = counted[i]
            needs.append(self._need(item, name, line, amounts[i], deep))
        return tuple(needs)

    def _need(self, item, name, line: Goal | None, amount, deep):
        have, others = {"bags": 0, "bank": 0, "mail": 0}, []
        for row in self.stock.get(item, ()):
            who, count = row["character"], row.get("count") or 0
            if who == self.who:
                if row["where"] in have:
                    have[row["where"]] += count
            elif self._can_send(who):
                free = count - (row.get("bound") or 0)
                if free > 0:
                    others.append(Stock(who, row["where"], count, free))
        if line:
            have["bags"] = max(have["bags"], line.have)
        others.sort(key=lambda s: (-s.sendable, s.who, s.where))
        need = Need(name, item, line.need if line else amount, others=tuple(others), **have)
        return need if need.met or not deep else self._with_source(need)

    def _can_send(self, who):
        row = self.app.by_name.get(who)
        return bool(row) and (row.get("race") in gearplan.HORDE_RACES) == self.horde

    def _with_source(self, need):
        """A chapter is made from pages by a quest of its own: show those too."""
        info = (self.db.item(need.item) if self.db and need.item else None) or {}
        if info.get("class") not in (QUEST_ITEM, None):
            return need
        for qid in info.get("quest_rewards") or ():
            record = self._record(qid)
            targets = [t for t in record.get("targets", ()) if t[0] == "item"]
            if targets:
                return replace(need, made_by=(qid, record["name"], self._needs(targets, record)))
        return need

    def elites(self, qid):
        """[(name, level or None)]: who has to be beaten, where only an elite will do."""
        zones = self.app.reference.zones
        return danger.outdoors(zones, qid, "H" if self.horde else "A") if zones else []

    def finished(self, log):
        """What the route may treat as a hand-in, and what it must not."""
        found = {qid: self.quest(qid) for qid in log}
        return routes.Finished(self.ready() | {q for q, h in found.items() if h.hand_in},
                               {q for q, h in found.items() if h.short}, {q: h.left for q, h in found.items()})

    def ready(self, sure=False):
        """The quests in the log that have nothing left to do. `sure` leaves out what an incomplete reading says."""
        log = self.app.quest_logs.get(self.who) or ()
        done = () if sure and self.uncertain else (q for q, state in self.states.items() if state == 1)
        return frozenset(done) | {q for q in log if self.states.get(q) != -1 and q not in self.goals and self._delivery(q)}
