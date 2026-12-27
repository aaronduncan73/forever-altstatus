"""Things a character runs out of: what their spells use up, ammunition, and the tools of their professions."""
from forever_altstatus import stocks, todo
from forever_app.equipment import itemstats
from forever_app.saved import inventoryfacts


class Supplies:
    """What is low, for the to-do list, and what must stay, for Make room."""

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

    def tooltip(self, item):
        return (self.app.gear_tab.art["cache"].get(str(item)) or {}).get("lines") or ()

    def kind(self, item):
        """"Bow", "Gun", "Cloth"... "" when that isn't known."""
        gear = self.app.gear_tab
        return itemstats.described(item, gear.art["cache"], gear.planner.itemdb or self.app.held.itemdb).get("type") or ""

    def shoots(self, who):
        """The kind of what they wear in the ranged slot, None when it is empty."""
        weapon = ((self.app.equipment.get(who) or {}).get("slots") or {}).get(18)
        return self.kind(weapon["item_id"]) if weapon else None

    def ammunition(self, who, row, carried):
        kind = self.shoots(who) if row["class"] == "Hunter" else None
        if kind not in stocks.FIRES:
            return None
        rounds = [count for item, count in carried.items()
                  if stocks.round_of(self.app.panel.item_name(item), self.tooltip(item)) == stocks.FIRES[kind]]
        return stocks.rounds(kind, sum(here for here, _away in rounds), sum(away for _here, away in rounds))

    def needed(self, who, names, sure=True):
        """item -> why they need it, for the items in `names`: a spell uses it up, or their weapon fires it.

        Not `sure`: ammunition as well while the kind of their weapon isn't known."""
        spells = stocks.used_up(self.app.by_name[who].get("known_spells") or ())
        out = {item: why for item, why in spells.items() if item in names}
        rounds = {item: fired for item, name in names.items() if (fired := stocks.round_of(name, self.tooltip(item)))}
        if rounds:
            worn, better = self.shoots(who), (self.kind(row["item"]) for row in self.app.held.shared.get(who, ()))
            fires = {stocks.FIRES[kind]: "for their " + kind.lower() for kind in (*better, worn) if kind in stocks.FIRES}
            unknown = "for a weapon whose kind isn't known" if worn == "" and not sure else ""
            out.update((item, why) for item, fired in rounds.items() if (why := fires.get(fired, unknown)))
        return out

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
