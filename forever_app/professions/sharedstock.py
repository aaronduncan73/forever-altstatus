"""Materials across characters who can send each other mail, for the recipe list on Professions."""
from collections import Counter

from forever_app.saved import altdata
from forever_app.saved.altdata import coin
from forever_altstatus.professions import pooled
from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts


class SharedStock:
    """What a character has, and what the others could send: everything in bags, banks and mail that isn't soulbound."""

    def __init__(self, app):
        self.app = app
        self.made_from, self.stacks = None, {}
        app.snapshot.register_cache(self.stacks)

    def held(self, who):
        """[(character, item, count)]"""
        key = who, tuple(self.app.who.visible())
        if key not in self.stacks:
            self.stacks[key] = [
                (w, slot["id"], slot.get("count") or 1) for w in (who, *heldgear.family(self.app, who))
                for _where, slot in inventoryfacts.placed(self.app.bags.get(w) or {}) if w == who or not slot.get("bound")]
        return self.stacks[key]

    def stock(self, who):
        """item -> how many there are altogether."""
        stock = Counter()
        for _who, item, number in self.held(who):
            stock[item] += number
        return stock

    def count(self, who, recipe):
        return pooled.count(recipe["reagents"], self.stock(who), self.app.vendor_ids)

    def shown(self, who, recipe):
        """For the list: (text, sort key)."""
        count = self.count(who, recipe)
        return ("—", -1) if count is None else (count, count)

    def words(self, parts, who, recipe):
        """For the recipe's page: how many together, and who has what."""
        count = self.count(who, recipe)
        if count is None:
            return
        parts.append(("With everyone's materials: %d%s\n" % (
            count, ", buying what a vendor sells" if any(r[0] in self.app.vendor_ids for r in recipe["reagents"]) else ""),
            "gain" if count else "dim"))
        for item, _needed, *_have in recipe["reagents"]:
            others = {w: n for w, n in pooled.holders(item, self.held(who)).items() if w != who}
            if others and item not in self.app.vendor_ids:
                parts += [("\t", ""), (self.app.panel.item_name(item), "", ("item", item)),
                          (": " + ", ".join("%s has %d" % pair for pair in others.items()) + "\n", "dim")]

    def reagents(self, parts, r):
        """For the recipe's page: what it takes, and what a vendor asks."""
        parts.append(("\nReagents\n", "sub"))
        total, known = 0, True
        if not r["reagents"]:
            parts.append(("Not recorded yet: open the profession window in game.\n", "dim"))
        for item_id, qty, have in r["reagents"]:
            parts.append(("\t%d x\t" % qty, ""))
            parts.append((self.app.panel.item_name(item_id), "", ("item", item_id)))
            parts.append(("   have %d" % have, "gain" if have >= qty else "bad"))
            if item_id in self.app.vendor_ids:
                each = self.app.vendor_prices.get(item_id)
                if each is None:
                    known = False
                    parts.append(("   vendor, price not seen yet", "dim"))
                else:
                    total += each * qty
                    parts.append(("   vendor %s each" % coin(each), "dim"))
            parts.append(("\n", ""))
        if any(i in self.app.vendor_ids for i, _q, _h in r["reagents"]):
            parts.append(("\nVendor reagents cost %s per craft\n" %
                          altdata.recipe_vendor_cost(total, known), ""))
