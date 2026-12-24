"""Quests waiting in plain sight, for the to-do list: ones to hand in, and items that start one."""
import errlog
from forever_altstatus import todo
from forever_altstatus.quests import eligibility
import inventoryfacts
from questlog import ODD_DATA, QuestLog


class QuestFinds:
    """Read again only when the saved data was, or the quest data has loaded since."""

    def __init__(self, app):
        self.app = app
        self.made_from, self.known = None, {}

    def tasks(self, names):
        """[todo.Task] for each of these characters."""
        inputs = self.app.snapshot.epoch, bool(self.app.gear_tab.planner.get("obj"))
        if inputs != self.made_from:
            self.made_from, self.known = inputs, {}
        out = []
        for who in names if inputs[1] else ():
            if who not in self.known:
                try:
                    log = QuestLog(self.app, who)
                    self.known[who] = [*self.hand_ins(who, log), *self.beginnings(who, log)]
                except ODD_DATA:
                    errlog.note()
                    self.known[who] = []
            out += self.known[who]
        return out

    # ---- Done, but not handed in --------------------------------------------------------
    def hand_ins(self, who, log):
        done, xp = [], 0
        for quest in sorted(self.app.quest_logs.get(who) or ()):
            details = log.details(quest)
            found = log.progress.quest(quest, details)
            if found.ready or found.collected:
                done.append(details)
                xp += log.zones.xp_at(quest, log.row["level"]) if log.zones else 0
        if done:
            what = "Hand in %s" % (done[0].get("name") or "a quest") if len(done) == 1 else "Hand in %d quests" % len(done)
            if xp:
                what += ": %s XP%s" % (format(xp, ","), self.level_up(log.row, xp))
            yield todo.Task(todo.HAND_IN, who, what, self.places(done), ("call", lambda: self.show_log(who)), -xp, style="gain")

    @staticmethod
    def level_up(row, xp):
        left = (row.get("max_xp") or 0) - (row.get("xp") or 0)
        return ", enough for level %d" % (row["level"] + 1) if row.get("max_xp") and xp >= left else ""

    @staticmethod
    def places(done):
        """To whom and where, for the first few."""
        ends = [next((p for p in d.get("ends", ()) if p[0] == "npc"), None) for d in done]
        named = list(dict.fromkeys(", ".join(x for x in e[2:4] if x) for e in ends if e))
        return "To " + "  ·  ".join(named[:3]) + ("  ·  and more" if named[3:] else "") if named else "Their quest log says where"

    def show_log(self, who):
        self.app.characters_tab.open_character(who, show_log=True)

    # ---- Items that start a quest -------------------------------------------------------
    def beginnings(self, who, log):
        """What they hold, soulbound or not, that starts a quest they haven't had."""
        seen, active = set(), self.app.quest_logs.get(who) or ()
        if log.plan is None or who not in log.plan.completed:       # they may have done it already
            return
        for where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}):
            quest = (log.plan.db.item(slot["id"]) or {}).get("starts") if slot["id"] not in seen else None
            seen.add(slot["id"])
            if not quest or quest in active or quest in log.done:
                continue
            state, needs = self.state(who, log, quest)
            if state not in ("open", "level"):
                continue
            name = (log.plan.db.quest(quest) or {}).get("name") or "a quest"
            place = {"bags": "In their bags", "bank": "In the bank", "mail": "In the mail"}[where]
            yield todo.Task(todo.BEGIN, who, "%s starts a quest: %s" % (slot["name"], name),
                            place + (". They can take it at level %d" % needs if state == "level" else ". Right-click it in the game"),
                            ("quest", quest), needs if state == "level" else 0, str(slot["id"]), "gain" if state == "open" else "")

    def state(self, who, log, quest):
        """(whether they can take it, the level it needs)"""
        record = log.zones.character_record(quest) if log.zones else None
        if not record:
            return "unknown", 0
        level = log.row.get("level") or 0
        return eligibility.status(quest, record, level, log.done, self.app.quest_logs.get(who) or (),
                                  fits=log.zones.applies(log.row.get("class"), log.row.get("race"))(quest, record)), record.get("req") or 0
