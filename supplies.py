"""Things a character runs out of: what their spells use up, ammunition, and the tools of their professions."""
import re

from forever_altstatus import stocks, todo
import inventoryfacts
import itemstats


class Supplies:
    """What is low, for the to-do list."""

    def __init__(self, app):
        self.app = app

    def carried(self, who):
        """item -> (how many in the bags, how many in the bank and mail)"""
        out = {}
        for where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}):
            here, away = out.get(slot["id"], (0, 0))
            count = slot.get("count") or 1
            out[slot["id"]] = (here + count, away) if where == "bags" else (here, away + count)
        return out

    def low(self, who):
        """[stocks.Low] for one character. Nothing when their bags or spells were never recorded."""
        row, carried = self.app.by_name[who], self.carried(who)
        if not carried:
            return []
        out = stocks.reagents(row.get("known_spells") or (), carried)
        out += stocks.tools(self.app.prof_rows.get(who) or {}, carried)
        ammo = self.ammunition(who, row, carried)
        return out + [ammo] if ammo else out

    def ammunition(self, who, row, carried):
        weapon = ((self.app.equipment.get(who) or {}).get("slots") or {}).get(18)
        if row["class"] != "Hunter" or not weapon:
            return None
        planner, cache = self.app.gear_tab.planner, self.app.gear_tab.art["cache"]
        kind = itemstats.described(weapon["item_id"], cache, planner.get("itemdb")).get("type")
        if kind not in stocks.AMMO:
            return None
        rounds = [count for item, count in carried.items() if re.search(stocks.AMMO[kind], self.app.panel.item_name(item))]
        return stocks.rounds(kind, sum(here for here, _away in rounds), sum(away for _here, away in rounds))

    def where(self, who, low):
        """The nearest vendor, or that it's a matter of fetching it."""
        if low.away:
            return "In their bank or mail"
        places = self.app.panel.vendor_places(who, low.item) if low.item else ()
        return "%(name)s, %(zone)s" % places[0] if places else "Any vendor of trade goods" if low.item else "Any ammunition vendor"

    def tasks(self, names):
        out = []
        for who in names:
            for low in self.low(who):
                name = low.name or self.app.panel.item_name(low.item)
                out.append(todo.Task(todo.SUPPLIES, who, low.words(name), self.where(who, low),
                                     ("item", low.item) if low.item else ("bags", who), low.left, str(low.item or low.name), "warn"))
        return out
