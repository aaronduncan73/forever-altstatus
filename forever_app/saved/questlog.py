"""A character's quest log, sorted: what to hand in, what is worth doing by zone, and what has little left to give."""
from collections import defaultdict

from forever_app.program import errlog
from forever_altstatus.quests import danger, experience
from forever_altstatus.wording import plural
from forever_app.saved.questheadway import Progress

HAND_IN, DO, LEAVE = range(3)
ODD_DATA = AttributeError, LookupError, TypeError, ValueError      # missing or unexpected quest data


class QuestLog:
    """One reading of the log. The details panel shows its `parts`."""

    def __init__(self, app, who):
        self.app, self.who = app, who
        self.row = app.by_name.get(who) or {}
        self.plan = app.reference.plan
        self.zones = app.reference.zones if self.plan else None
        self.done = self.plan.completed.get(who, set()) if self.plan else set()
        self.progress = Progress(app, who)

    def parts(self):
        log = sorted(self.app.quest_logs.get(self.who) or ())
        if not log:
            return [("No quests in the log (or Questie and DataStore_Quests haven't seen it).\n", "dim")]
        if self.plan is None:
            return [("%s in the log. The quest data to say more couldn't be read.\n" % plural(len(log), "quest"), "dim")]
        self.wanted = self.upgrades()
        sorted_log = {HAND_IN: [], DO: [], LEAVE: []}
        for qid in log:
            d = self.details(qid)
            sorted_log[self.verdict(qid, d)].append((qid, d))
        parts = []
        if sorted_log[HAND_IN]:
            parts.append(("Hand in now\n", "gain"))
            self.lines(parts, sorted_log[HAND_IN], zone=True)
        by_zone = defaultdict(list)
        for qid, d in sorted_log[DO]:
            by_zone[d.get("zone") or "Elsewhere"].append((qid, d))
        for zone in sorted(by_zone, key=lambda z: (z == "Elsewhere", z)):
            parts.append((zone + "\n", "sub"))
            self.lines(parts, by_zone[zone])
        if sorted_log[LEAVE]:
            parts += [("Little left to gain\n", "sub"),
                      ("Low quests that give half their XP, with no upgrade among the rewards and nothing higher after them. "
                       "The first to drop when the log is full.\n", "dim")]
            self.lines(parts, sorted_log[LEAVE], zone=True)
        return parts

    def to_drop(self):
        """The names of those with little left to gain, the first to drop when the log is full."""
        if self.plan is None:
            return []
        self.wanted = self.upgrades()
        found = [(qid, self.details(qid)) for qid in sorted(self.app.quest_logs.get(self.who) or ())]
        return [d.get("name") or "quest %d" % qid for qid, d in found if self.verdict(qid, d) == LEAVE]

    def details(self, qid):
        try:
            return self.plan.db.quest_details(qid, self.plan.zones) or {}
        except ODD_DATA:
            errlog.note()
            return {}

    def upgrades(self):
        """The quests with a reward that beats what is worn, or None when that wasn't checked."""
        results = [v for k, v in self.app.gear_tab.planner.results.items() if k[0] == self.who]
        return {s.get("id") for rows, _places, _stamp in results for r in rows for s in r["sources"] if s["kind"] == "quest"} \
            if results else None

    def chain(self, qid):
        try:
            return self.zones.chain(qid, self.row.get("class"), self.row.get("race")) if self.zones else []
        except ODD_DATA:
            errlog.note()
            return []

    # ---- Which part of the list it belongs in -------------------------------------------
    def verdict(self, qid, d):
        if self.progress.quest(qid, d).hand_in:
            return HAND_IN
        return LEAVE if self.spent(qid, d) else DO

    def spent(self, qid, d):
        """Nothing much comes of it. Where something isn't known, it stays with the rest."""
        level = self.row.get("level")
        if not level or not d.get("level") or not experience.far_below(d["level"], level):
            return False
        if d.get("rewards") and (self.wanted is None or qid in self.wanted):
            return False
        steps = self.chain(qid)
        here = dict(steps).get(qid, 0)
        return all(experience.far_below(self.level_of(q), level) for q, step in steps if step > here)

    def level_of(self, qid):
        records = self.zones.records if self.zones else {}
        return (records.get(qid) or {}).get("level") or experience.MAX_LEVEL

    # ---- In words -----------------------------------------------------------------------
    def lines(self, parts, quests, zone=False):
        for qid, d in sorted(quests, key=lambda t: t[1].get("level") or 0):
            parts += [("\t", ""), (d.get("name") or "quest %d" % qid, "", ("quest", qid))]
            end = next((p for p in d.get("ends", ()) if p[0] == "npc"), None)
            found = self.progress.quest(qid, d)
            if end:
                parts.append((("  hand in to " if found.hand_in else "  returns to ") + end[2], "dim",
                              self.app.panel.person_link(self.zones, end, self.who, "end")))
            bits = self.facts(qid, d, found)
            if zone and d.get("zone"):
                bits.insert(0, d["zone"])
            parts.append(("  " + "  ·  ".join(bits) + "\n", "dim"))

    def facts(self, qid, d, found):
        elites = [] if found.hand_in else self.progress.elites(qid)
        bits = ["[%d%s]" % (d["level"], "+" if elites else "")] if d.get("level") else []
        if not danger.alone(self.row.get("level") or 0, elites, d.get("level")):
            bits.append("elite, bring a group")
        xp = self.zones.xp_at(qid, self.row["level"]) if self.zones and self.row.get("level") else 0
        if xp:
            bits.append(format(xp, ",") + " XP")
        if self.wanted and qid in self.wanted:
            bits.append("gives an upgrade")
        steps = self.chain(qid)
        if steps:
            depth = dict(steps)
            bits.append("step %d of %d" % (depth.get(qid, 1), max(depth.values())))
        if qid in self.done:
            bits.append("done")
        if found.state == 1 and self.progress.uncertain:
            bits.append("probably done, hand in (incomplete log read)")
        elif found.hand_in or qid not in self.done:
            bits.append(found.summary())
        return bits
