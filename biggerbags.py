"""Bigger bags, on Bags & Mail: who has small ones, and what they could have instead."""
from collections import Counter

import altdata
from forever_altstatus import bagsize
from forever_altstatus.bagsize import BUY, HAVE, MAKE, Offer
import heldgear
import inventoryfacts
import itemstats

SPECIAL = "Quiver", "Ammo", "Soul", "Herb", "Reagent", "Enchant", "Mining"      # bags for one kind of item stay where they are


class BiggerBags:
    """The Bigger bags page of the details panel."""

    def __init__(self, app):
        self.app = app
        app.commands.add("bigger-bags", "Bigger bags", self.open, aliases=("bag slots", "larger bags"))

    # ---- What there is ----------------------------------------------------------------
    def sizes(self):
        """item -> its slots: from the bags your characters wear, and from saved item details."""
        out = {int(item): slots for item, saved in (self.app.gear_tab.art["cache"] or {}).items()
               if item.isdigit() and isinstance(saved, dict) and not itemstats.teaches(saved.get("lines") or ())
               and (slots := bagsize.slots_of(saved.get("lines") or ()))}
        for bags in self.app.bags.values():
            for bag in (*bags["bags"], *(bags["bank"] or ())):
                if bag["kind"] == "bag" and bag.get("item_id") and not self.special(bag["name"]):
                    out[bag["item_id"]] = bag["slots"]
        return out

    @staticmethod
    def special(name):
        return any(word in (name or "") for word in SPECIAL)

    def replaceable(self, who):
        """The slots of each bag that a bigger one could take the place of."""
        return [bag["slots"] for bag in self.app.bags[who]["bags"] if bag["kind"] != "backpack" and not self.special(bag.get("name"))]

    def offers(self, who, sizes):
        app, family = self.app, (who, *heldgear.family(self.app, who))
        loose = Counter()
        for w in family:
            for _where, slot in inventoryfacts.placed(app.bags.get(w) or {}):
                if slot["id"] in sizes and (w == who or not slot.get("bound")):
                    loose[w, slot["id"]] += slot.get("count") or 1
        for (w, item), count in loose.items():
            yield Offer(item, sizes[item], HAVE, w, count=count)
        for item, slots in sizes.items():
            for maker, _profession, recipe in app.item_links.recipes(item):
                count = app.professions_tab.shared.count(maker, recipe) if maker in family else 0
                if count:
                    yield Offer(item, slots, MAKE, maker, count=count)
            asked = (app.market.get(item) or {}).get("m")
            if asked:
                yield Offer(item, slots, BUY, price=asked)

    def swaps(self, who, sizes):
        return bagsize.swaps(self.replaceable(who), self.offers(who, sizes), heldgear.purse(self.app, who))

    # ---- In words ---------------------------------------------------------------------
    def open(self):
        panel = self.app.panel
        text = panel.detail_window(("bigger-bags",), "Bigger bags", self.open, refresh=True)
        if text is None:
            return
        parts = [("Bigger bags\n", "head"),
                 ("What each character could carry with better bags: ones you have, ones a character can make from everyone's "
                  "materials, or the cheapest at the last auction scan. Those with the least room come first.\n", "directions")]
        sizes = self.sizes()
        people = [w for w in self.app.who.visible() if self.app.bags.get(w)]
        total = {w: sum(bag["slots"] for bag in self.app.bags[w]["bags"]) for w in people}
        fine = []
        for who in sorted(people, key=lambda w: (total[w], w)):
            swaps = self.swaps(who, sizes)
            if not swaps:
                fine.append(who)
                continue
            parts += [("\n", ""), (who, "sub", ("bags", who)), ("   %d slots\n" % total[who], "dim")]
            for swap in swaps:
                self.line(parts, who, swap)
        if fine:
            parts.append(("\nNothing better is known for %s.\n" % (", ".join(fine[:-1]) + " and " + fine[-1] if fine[1:] else fine[0]), "dim"))
        parts.append(("\nEach line is a choice of its own. The size of a bag is known once its details have been saved, or one of "
                      "your characters wears it.\n", "dim"))
        panel.rich_text(text, parts)

    def line(self, parts, who, swap):
        offer = swap.offer
        parts += [("\t+%d slots" % swap.more, "gain"), ("  with %d " % swap.bags, ""), (self.app.panel.item_name(offer.item), "", ("item", offer.item)),
                  (" (%d slots)  " % offer.slots, "")]
        if offer.way == HAVE:
            words = "they have it" if offer.who == who else "%s has it" % offer.who
        elif offer.way == MAKE:
            words = "%s can make %s" % ("they" if offer.who == who else offer.who, "it" if swap.bags == 1 else "them")
        else:
            words = "%s at the auction house" % altdata.coin(offer.price * swap.bags)
        parts.append((words + "\n", "dim"))
