"""Locked boxes that your characters hold, and the rogue who could open them, for the to-do list."""
from forever_altstatus import locks, todo
from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts


class LockedBoxes:
    def __init__(self, app):
        self.app = app

    def held(self, who):
        """[(slot, where, Lockpicking needed)]"""
        cache = self.app.gear_tab.art["cache"] or {}
        for where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}):
            need = locks.needed((cache.get(str(slot["id"])) or {}).get("lines") or ())
            if need is not None:
                yield slot, where, need

    def pickers(self, names):
        """The rogues who know Pick Lock. How far they have practised it isn't recorded."""
        people = [(w, self.app.by_name[w]) for w in names]
        return [locks.Picker(w, row["level"]) for w, row in people if locks.PICK_LOCK in (row.get("known_spells") or ())]

    def tasks(self, names):
        out = []
        for who in names:
            boxes, rogues = list(self.held(who)), self.pickers([who, *heldgear.family(self.app, who)]) if who in self.app.by_name else []
            for own in (True, False):
                mine = [(slot, where, need) for slot, where, need in boxes
                        if (rogue := locks.opener(need, who, rogues if not slot.get("bound") else [r for r in rogues if r.who == who]))
                        and (rogue.who == who) == own]
                if mine:
                    out.append(self.task(who, mine, locks.opener(max(need for _s, _w, need in mine), who, rogues)))
        return out

    @staticmethod
    def task(who, boxes, rogue):
        names = list(dict.fromkeys(slot["name"] for slot, _where, _need in boxes))
        count, places = sum(slot.get("count") or 1 for slot, *_rest in boxes), dict.fromkeys(where for _slot, where, _need in boxes)
        things = names[0] if count == 1 else "%d locked boxes" % count
        what = "Open " + things if rogue.who == who else "Send %s to %s, who can open %s" % (things, rogue.who, "it" if count == 1 else "them")
        need = max(need for _slot, _where, need in boxes)
        return todo.Task(todo.LOCKED, who, what, "In their %s. Needs Lockpicking %d%s" % (
            " and ".join(places), need, "" if rogue.who == who else ". Boxes hold money and gear"),
            ("item", boxes[0][0]["id"]), -count, "" if rogue.who == who else "send")
