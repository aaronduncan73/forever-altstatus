"""Make room, on Bags & Mail: gathers what is known about each item a character carries, and shows the advice."""
from collections import Counter, defaultdict
from functools import partial

from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts
from forever_app.items.itemuses import ItemUses
from forever_app.window import theme
from forever_app.saved.altdata import BAGS_WARN_FREE
from forever_altstatus import bagsize, makeroom
from forever_altstatus.makeroom import AUCTION, BANK, DESTROY, KEEP, SEND, STACK, VENDOR, Around
from forever_altstatus.saved import endings
from forever_altstatus.wording import plural

TITLES = {DESTROY: "Destroy", VENDOR: "Vendor", AUCTION: "Sell on AH", SEND: "Send", BANK: "Put in the bank", STACK: "Put together", KEEP: "Keep"}


class MakeRoom:
    """The Make room page of the details panel."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.uses = ItemUses(self.app)

    # ---- What is known ----------------------------------------------------------------
    def wanted(self, who, family, names):
        """item -> [Use]. Quests and the levelling of a main profession come first, then whoever has room. The others are named
        with a warning."""
        def full(use):
            return use.who != who and not self.uses.spare(use.who)
        return {item: [use._replace(why=use.why + "; their bags are full, but mail keeps for 30 days") if full(use) else use
                       for use in sorted(uses, key=lambda use: (not use.quest and not use.levels, full(use)))]
                for item, uses in self.uses.uses((who,), family, names).items()}

    def around(self, who, names):
        app, bags = self.app, self.app.bags[who]
        family = heldgear.family(self.app, who)
        held, bank = defaultdict(dict), defaultdict(int)
        for row in app.items:
            other, item = row["character"], row.get("id")
            if other in family and self.uses.spare(other) and row["where"] in ("bags", "bank"):
                held[item][other] = held[item].get(other, 0) + row["count"]
            elif other == who and row["where"] == "bank":
                bank[item] += row["count"]
        seen = bags["bank"] is not None
        return Around(who, app.by_name[who]["level"], self.tab.bag_prices(who), app.market_tab.sell_prices(),
                      self.wanted(who, family, names), held, self.uses.kept(who),
                      bank if seen else None, sum(b["free"] for b in bagsize.ordinary(bags["bank"])) if seen else 0)

    def lines(self, who):
        bags, stacks, apart = self.app.bags[who], defaultdict(list), Counter()
        for bag, group in zip(bags["bags"], bags["bag_slots"]):
            for s in group:
                if s and s["id"]:
                    stacks[endings.of(s), bool(s["bound"])].append(s)
                    apart[endings.of(s), bool(s["bound"])] += bagsize.special(bag)
        names = {found[0]["id"]: found[0]["name"] for found in stacks.values()}
        needed = self.uses.supplies.needed(who, names, sure=False)
        leftovers = inventoryfacts.leftovers(self.app, who, self.facts_came)
        return makeroom.Room(self.around(who, names)).advise(
            self.uses.item(who, found, apart=apart[key], leftover=leftovers.get(found[0]["id"], ()), needed=needed.get(found[0]["id"], ""))
            for key, found in stacks.items())

    # ---- On the page ------------------------------------------------------------------
    def facts_came(self):
        """The quest items were looked up, or the gear was scored. Show the page again if it is still there."""
        stack = self.app.panel.nav["stack"]
        if self.app.panel.nav["open"] and stack and stack[-1].key[0] == "room":
            who = stack.pop().key[1]
            self.open(who)

    def open(self, who):
        panel = self.app.panel
        self.app.held.look(self.facts_came)
        self.app.inventory.get(self.facts_came)
        text = panel.detail_window(("room", who), "Make room", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        parts = [("Make room for %s\n" % who, "head")]
        bags = self.app.bags.get(who)
        if not bags:
            panel.rich_text(text, [*parts, ("No bags recorded for %s yet.\n" % who, "dim")])
            return
        lines = self.lines(who)
        free, total = (sum(b[k] for b in bagsize.ordinary(bags["bags"])) for k in ("free", "slots"))
        apart, frees = bagsize.apart(bags["bags"]), sum(line.frees for line in lines)
        parts += [("%d of %d bag slots free%s. " % (free, total, ", and " + apart if apart else ""), "bad" if free <= BAGS_WARN_FREE else ""),
                  ("This list would free %d more.\n" % frees if frees else "Nothing here has to go.\n", "gain" if frees else ""),
                  ("Advice only, from the last time %s logged out. Check it before you sell or destroy anything.\n" % who, "dim")]
        for action in makeroom.ORDER:
            self.group(parts, who, action, [line for line in lines if line.action == action])
        panel.rich_text(text, parts)

    def group(self, parts, who, action, lines):
        if not lines:
            return
        frees, worth = sum(line.frees for line in lines), sum(line.worth for line in lines)
        note = "  ·  ".join(filter(None, (
            "frees %s" % plural(frees, "slot") if frees else "",
            "about " + theme.money(worth) if worth >= 1 and action != SEND else "")))
        parts += [("\n" + TITLES[action], "sub"), ("   " + note + "\n" if note else "\n", "dim")]
        for line in lines:
            item = line.item
            parts += [("\t", ""), (item.name, "", ("item", item.id)), (" x%d" % item.count if item.count > 1 else "", ""),
                      ("  " + line.why if line.why else "", "dim")]
            if line.worth >= 1:
                doubt = self.app.auctions.doubt(item.kind, who) if line.action != VENDOR else ""
                parts.append(("  " + theme.money(line.worth) + doubt, ""))
            if line.frees > 1:
                parts.append(("  %d slots" % line.frees, "gain"))
            parts.append(("\n", ""))
