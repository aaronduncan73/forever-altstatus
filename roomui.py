"""Make room, on Bags & Mail: gathers what is known about each item a character carries, and shows the advice."""
from collections import Counter, defaultdict
from functools import partial
import re

import heldgear
import inventoryfacts
import itemstats
import theme
from altdata import BAGS_WARN_FREE
from forever_altstatus import bagsize, makeroom
from forever_altstatus.makeroom import BANK, DESTROY, KEEP, SELL, SEND, STACK, Around, Item, Use
from forever_altstatus.wording import plural
from questheadway import Progress
from supplies import Supplies

TITLES = {DESTROY: "Destroy", SELL: "Sell", SEND: "Send", BANK: "Put in the bank", STACK: "Put together", KEEP: "Keep"}
GREY = 3                                            # a recipe that gives no more skill
SLOTS = {"head": (1,), "neck": (2,), "shoulder": (3,), "chest": (5,), "waist": (6,), "legs": (7,), "feet": (8,),
         "wrist": (9,), "hands": (10,), "finger": (11, 12), "trinket": (13, 14), "back": (15,), "mainhand": (16,),
         "onehand": (16,), "twohand": (16,), "offhand": (17,), "holdable": (17,), "ranged": (18,)}


def number(lines, words):
    """The number after `words` in a tooltip, or None."""
    found = next((m for line in lines if (m := re.search(words + r":?\s*(\d+)", line))), None)
    return int(found[1]) if found else None


class MakeRoom:
    """The Make room page of the details panel."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.supplies = Supplies(self.app)

    # ---- What is known ----------------------------------------------------------------
    def tooltip(self, item):
        return (self.app.gear_tab.art["cache"].get(str(item)) or {}).get("lines") or ()

    def worn(self, who, slot):
        """The item level of the weakest thing worn there. None when one of them isn't known."""
        gear = (self.app.equipment.get(who) or {}).get("slots", {})
        levels = [number(self.tooltip(gear[s]["item_id"]), "Item Level") if gear.get(s) else None
                  for s in SLOTS.get(slot, ())]
        known = [level for level in levels if level is not None]
        return min(known) if known and len(known) == len(levels) else None

    def item(self, who, stacks, apart, leftover, needed):
        """`apart`: how many of the stacks are in a bag for one kind of thing. `needed`: why they use it up, if they do."""
        first = stacks[0]
        lines = self.tooltip(first["id"])
        about = itemstats.parse_tooltip(lines) if lines else {}
        slot = about.get("slot")
        tool = needed or ("for fishing" if "fishing pole" in " ".join([first["name"], *lines]).lower() else "")
        if any(r["item"] == first["id"] for r in self.app.held.shared.get(who, ())):
            tool = "better than what they wear"
        recipe = itemstats.teaches(lines)
        if recipe:
            tool = self.to_learn(who, first["name"], lines)
        return Item(
            first["id"], first["name"], sum(s["count"] for s in stacks), len(stacks),
            1 if first["quality"] is None else first["quality"], bool(first["bound"]),
            number(lines, "Max Stack") or (1 if slot else None), bool(lines), "Quest Item" in lines, leftover,
            not slot and not recipe and any(x.startswith("Use:") for x in lines), number(lines, "Requires Level") or 0,
            (number(lines, "Item Level") or 0) if slot else 0, self.worn(who, slot) if slot else None, tool, apart)

    def to_learn(self, who, name, lines):
        """Why to keep a recipe: they have its profession and don't know it yet."""
        needs = next((m[1] for line in lines if (m := re.match(r"Requires ([A-Z][A-Za-z ]+) \(\d+\)$", line))), None)
        if not needs or needs not in (self.app.prof_rows.get(who) or {}):
            return ""
        book = (self.app.recipes.get(who) or {}).get(needs) or {}
        makes = name.partition(": ")[2].lower()
        known = any((r.get("name") or "").lower() == makes for r in book.get("recipes") or ())
        return "" if known else "a recipe for their " + needs

    def uses(self, who, family, names):
        """item -> who wants it and why: quests in the log first, then goals, gear, what they use up, and professions by skill."""
        out = defaultdict(list)
        self.quest_items(out, who)
        for w in (who, *family):
            for item, name in self.collecting(w, w == who):
                out[item].append(Use(w, "for the quest %s" % name if name else "for a quest in the log", True))
        for goal in self.app.panel.goal_list():
            if goal["who"] == who or goal["who"] in family:
                out[goal["item"]].append(Use(goal["who"], "a goal you pinned"))
        for item, w in self.app.held.wanted().items():
            if w in family:
                out[item].append(Use(w, "better than what they wear"))
        for w in family:
            for item, why in self.supplies.needed(w, names).items():
                out[item].append(Use(w, why))
        self.crafts(out, (who, *family))
        # Whoever has room comes first. The others are named with a warning.
        for item, wanted in out.items():
            out[item] = [u if u.who == who or self.spare(u.who) else
                         u._replace(why=u.why + "; their bags are full, but mail keeps for 30 days")
                         for u in sorted(wanted, key=lambda u: u.who != who and not self.spare(u.who))]
        return out

    def crafts(self, out, names):
        """What their recipes are made from, the highest skill first."""
        books = []
        for w in names:
            for prof, book in (self.app.recipes.get(w) or {}).items():
                wanted = {r[0] for recipe in book["recipes"] if recipe.get("colour") != GREY
                          for r in recipe.get("reagents") or ()}
                books.append((-(book.get("skill") or 0), w, prof, wanted))
        for _skill, w, prof, wanted in sorted(books, key=lambda c: c[:3]):
            for item in wanted:
                if item and all(u.who != w for u in out[item]):
                    out[item].append(Use(w, "for %s" % prof))

    def collecting(self, who, all_of_it):
        """(item, quest name) for what their quests ask for, or only for what they don't have enough of."""
        progress = Progress(self.app, who)
        for quest in self.app.quest_logs.get(who) or ():
            name = (progress.db.quest_details(quest) or {}).get("name") if progress.db else None
            yield from ((need.item, name) for need in progress.quest(quest).items
                        if need.item and (all_of_it or not need.met))

    def spare(self, who):
        """Whether they have room for more."""
        bags = self.app.bags.get(who)
        return bool(bags) and sum(b["free"] for b in bagsize.ordinary(bags["bags"])) > BAGS_WARN_FREE

    def quest_items(self, out, who):
        """Items that start or belong to a quest in the log, from VoidQuest's list."""
        facts = self.app.inventory.get(self.facts_came)
        if not facts or not facts[1]:
            return
        uses, titles = facts[1][:2]
        active = set(self.app.quest_logs.get(who) or ())
        for item in {s["id"] for s in inventoryfacts.slots(self.app.bags[who])}:
            for quest in active.intersection(uses.get(item, ())):
                name = titles.get(quest)
                out[item].append(Use(who, "for the quest %s" % name if name else "for a quest in the log", True))

    def around(self, who, names):
        app, bags = self.app, self.app.bags[who]
        family = heldgear.family(self.app, who)
        held, bank = defaultdict(dict), defaultdict(int)
        for row in app.items:
            other, item = row["character"], row.get("id")
            if other in family and self.spare(other) and row["where"] in ("bags", "bank"):
                held[item][other] = held[item].get(other, 0) + row["count"]
            elif other == who and row["where"] == "bank":
                bank[item] += row["count"]
        kept = app.professions_tab.load_plan_data()["reserves"].get(who) or {}
        seen = bags["bank"] is not None
        return Around(who, app.by_name[who]["level"], self.tab.bag_prices(who), app.market_tab.sell_prices(),
                      self.uses(who, family, names), held, frozenset(k.lower() for k, n in kept.items() if n),
                      bank if seen else None, sum(b["free"] for b in bagsize.ordinary(bags["bank"])) if seen else 0)

    def lines(self, who):
        bags, stacks, apart = self.app.bags[who], defaultdict(list), Counter()
        for bag, group in zip(bags["bags"], bags["bag_slots"]):
            for s in group:
                if s and s["id"]:
                    stacks[s["id"], bool(s["bound"])].append(s)
                    apart[s["id"], bool(s["bound"])] += bagsize.special(bag)
        names = {item: found[0]["name"] for (item, _bound), found in stacks.items()}
        needed = self.supplies.needed(who, names, sure=False)
        leftovers = inventoryfacts.leftovers(self.app, who, self.facts_came)
        return makeroom.Room(self.around(who, names)).advise(
            self.item(who, found, apart[key], leftovers.get(key[0], ()), needed.get(key[0], "")) for key, found in stacks.items())

    # ---- On the page ------------------------------------------------------------------
    def facts_came(self):
        """The quest items were looked up. Show the page again if it is still there."""
        stack = self.app.panel.nav["stack"]
        if self.app.panel.nav["open"] and stack and stack[-1].key[0] == "room":
            who = stack.pop().key[1]
            self.open(who)

    def open(self, who):
        panel = self.app.panel
        self.app.held.look(self.facts_came)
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
            self.group(parts, action, [line for line in lines if line.action == action])
        panel.rich_text(text, parts)

    def group(self, parts, action, lines):
        if not lines:
            return
        frees, worth = sum(line.frees for line in lines), sum(line.worth for line in lines)
        note = "  ·  ".join(filter(None, (
            "frees %s" % plural(frees, "slot") if frees else "",
            "about " + theme.money(worth) if worth >= 1 else "")))
        parts += [("\n" + TITLES[action], "sub"), ("   " + note + "\n" if note else "\n", "dim")]
        for line in lines:
            item = line.item
            parts += [("\t", ""), (item.name, "", ("item", item.id)), (" x%d" % item.count if item.count > 1 else "", ""),
                      ("  " + line.why, "dim")]
            if line.worth >= 1:
                parts.append(("  " + theme.money(line.worth), ""))
            if line.frees > 1:
                parts.append(("  %d slots" % line.frees, "gain"))
            parts.append(("\n", ""))
