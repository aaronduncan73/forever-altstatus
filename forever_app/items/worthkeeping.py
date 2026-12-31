"""The "Worth keeping?" lines on an item's page: who has a use for it and why, or what it sells for. The rules are Make room's."""
from collections import defaultdict
from dataclasses import replace
from functools import partial

from forever_altstatus.equipment import held
from forever_altstatus.makeroom import AUCTION, DESTROY, NO, PERHAPS, VENDOR, WHERE, YES, Around, Worth, sale, sold, worth_posting
from forever_altstatus.saved import endings
from forever_altstatus.wording import listed
from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts
from forever_app.items.itemuses import BETTER
from forever_app.market import marketsalvage
from forever_app.panel import panelpages
from forever_app.window import theme

TITLE = "\nWorth keeping?"
ANSWERS = {YES: ("   Yes\n", "gain"), PERHAPS: ("   Up to you\n", "warn"), NO: ("   No use found\n", "dim")}
LATER = "   For later\n", "warn"
MOST = 4                        # names on one line, whether of characters or of recipes


def few(names):
    """The first of them, and how many more there are."""
    return listed(names if len(names) <= MOST else [*names[:MOST - 1], "%d more" % (len(names) - MOST + 1)])


def sentence(words):
    return words[:1].upper() + words[1:]


class WorthKeeping:
    def __init__(self, app):
        self.app = app

    @property
    def uses(self):
        """The same answers as Make room gives."""
        return self.app.bags_tab.room.uses

    def parts(self, item):
        """The answer beside the heading, then why. Nothing for an item that nobody has."""
        copies = [(who, slot) for who in self.app.who.visible()
                  for _where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}) if slot["id"] == item]
        if not copies:
            return []
        self.app.held.look(partial(self.came, item))
        self.app.inventory.get(partial(self.came, item))
        if self.app.held.looking() and self.uses.about(item).get("slot"):
            return [(TITLE, "sub"), ("   Working out who would wear it…\n", "dim")]
        holders = list(dict.fromkeys(who for who, _slot in copies))
        others = list(dict.fromkeys(w for who, slot in copies if not slot["bound"] for w in heldgear.family(self.app, who) if w not in holders))
        everyone, uses = (*holders, *others), self.uses.uses(holders, others, {item: copies[0][1]["name"]})[item]
        if any(use.weak for use in uses) and not self.worth_posting(copies):
            uses = [use for use in uses if not use.weak]
        if now := [use for use in uses if not use.later]:
            return [(TITLE, "sub"), ANSWERS[YES], *self.wanted(item, now, everyone)]
        answer, words = self.unwanted(item, holders, copies, everyone)
        if uses and answer != YES:
            return [(TITLE, "sub"), LATER, *self.wanted(item, uses, everyone), *(words if answer == NO else ())]
        return [(TITLE, "sub"), ANSWERS[answer], *words, *(self.outgrown(item, everyone) if answer == NO else ())]

    def worth_posting(self, copies):
        """Whether any of those who have some have enough to send, as Make room would say."""
        stacks = defaultdict(list)
        for who, slot in copies:
            if not slot["bound"]:
                stacks[who].append(slot)
        verdicts = (self.verdict(who, some) for who, some in stacks.items())
        return any(worth_posting(line.item, around) for _answer, line, around in verdicts)

    def came(self, item):
        """The gear was scored, or the quest items were looked up. Show the page again if it is still there."""
        panel = self.app.panel
        if panel.showing() == ("item", item):
            panelpages.redraw(panel, panel.nav["stack"][-1])

    # ---- Somebody has a use for it ----------------------------------------------------
    def wanted(self, item, uses, everyone):
        """One line for each reason, with everyone it goes for."""
        reasons = defaultdict(list)
        for use in uses:
            reasons[use.why].append(use)
        parts = []
        for why, found in reasons.items():
            parts.append((sentence(why) + ": ", ""))
            if why == BETTER:
                parts += self.wearers(item, everyone)
            else:
                parts += self.people([use.who for use in found])
            parts += self.recipes(found)
        return parts

    @staticmethod
    def recipes(uses):
        """What they make from it, with the skill it takes where they don't have that yet. The end of the line."""
        makes = {}
        for skill, name in (made for use in uses for made in use.makes):
            makes[name] = min(skill, makes.get(name, skill))
        names = [name + (" at %d" % skill if skill else "") for name, skill in sorted(makes.items(), key=lambda made: made[1])]
        return [("  (%s)\n" % few(names) if names else "\n", "dim")]

    def people(self, names):
        shown = names if len(names) <= MOST else names[:MOST - 1]
        parts = []
        for n, who in enumerate(shown):
            parts += [((" and " if n == len(names) - 1 else ", ") if n else "", ""), (who, "", ("char", who))]
        return parts + ([(" and %d more" % (len(names) - len(shown)), "")] if len(names) > len(shown) else [])

    def wearers(self, item, everyone):
        """Whoever gains most comes first, with how much: a click compares it with what they wear."""
        found = sorted(((row["gain"], who, row) for who in everyone for row in self.app.held.found.get(who, ())
                        if row["item"] == item and row["best"] and row["gain"] >= held.LEAST), key=lambda f: (-f[0], f[1]))
        parts = []
        for n, (gain, who, row) in enumerate(found[:MOST]):
            parts += [(", " if n else "", ""), (who, "", ("char", who)), (" ", ""),
                      ("+%.1f" % gain, "gain", ("call", partial(self.app.held.compare, who, row)))]
        return parts

    # ---- Nobody has -------------------------------------------------------------------
    def unwanted(self, item, holders, copies, everyone):
        """-> (answer, what to do with it), by the same rules for each of those who have some."""
        found, stacks = defaultdict(list), defaultdict(list)
        for who, slot in copies:
            stacks[who, endings.of(slot)].append(slot)
        for (who, _kind), some in stacks.items():
            answer, line, around = self.verdict(who, some)
            found[answer].append((who, line, around))
        answer = next(a for a in ANSWERS if a in found)         # one of them may have a use for theirs
        parts, several = [], len({kind for _who, kind in stacks}) > 1
        for words, names in self.advice(found[answer], several).items():
            parts.append((words, ""))
            if several or len(names) < len(holders) or answer == YES and found[answer][0][1].item.gear:
                parts += [(": ", ""), *self.people(names)]
            parts.append(("\n", ""))
        return answer, parts + (self.taken_apart(stacks, everyone, found[answer], several) if answer == NO else [])

    def taken_apart(self, stacks, everyone, found, several):
        """When disenchanting it brings more than selling it, with the way to the page that compares them all. It gives the
        same with any ending, so of `several` it is the one that sells for the least."""
        for who, line, _around in sorted(found, key=lambda f: f[1].worth / f[1].item.count):
            kind, others = line.item.kind, [w for w in everyone if w != who]
            better = self.app.market_tab.salvage.beats(who, stacks[who, kind][0], others, line.worth / line.item.count)
            if better:
                return [("Disenchanting", "link", ("call", partial(self.app.item_links.market, kind, marketsalvage.VIEW))),
                        ("%s brings more: about %s on average, by %s\n" % (
                            " " + line.item.name if several else "", theme.money(better[0]), better[1]), "")]
        return []

    def verdict(self, who, stacks):
        """-> (answer, Make room's line, what that depended on)"""
        app, item = self.app, stacks[0]["id"]
        leftover = inventoryfacts.leftovers(app, who, partial(self.came, item)).get(item, ())
        needed = self.uses.supplies.needed(who, {item: stacks[0]["name"]}, sure=False).get(item, "")
        around = Around(who, app.by_name[who]["level"], app.bags_tab.bag_prices(who), app.market_tab.sell_prices(), kept=self.uses.kept(who))
        return *Worth(around).answer(self.uses.item(who, stacks, leftover=leftover, needed=needed)), around

    def advice(self, found, several=False):
        """{words: whoever they are about}. Several characters on one side sell what they have together, but gear with
        `several` endings each for its own price."""
        out, together = defaultdict(list), defaultdict(list)
        for who, line, around in found:
            if line.action in (VENDOR, AUCTION):
                together[line.item.kind, around.asks.get(line.item.kind), around.vendor.get(line.item.id)].append((who, line, around))
            else:
                out[("No quest can want it again: " if line.action == DESTROY else "") + sentence(line.why)].append(who)
        for some in together.values():
            out[self.sells(some, several)] += [who for who, _line, _around in some]
        return {words: list(dict.fromkeys(names)) for words, names in out.items()}

    def sells(self, some, named):
        """Such as "Sells for 1g 42s at the auction house"."""
        who, line, around = some[0]
        count, worth, action, where = sum(other.item.count for _w, other, _a in some), line.worth, line.action, sold(line)
        if len(some) > 1:
            action, worth = sale(replace(line.item, count=count), around) or (action, 0)
            where = WHERE[action]
        price = " for " + theme.money(worth) + (self.app.auctions.doubt(line.item.kind, who) if action == AUCTION else "") if worth >= 1 else ""
        what = "All %d sell" % count if count > 1 else "Sells"
        if named:
            what = line.item.name + (" sells" if count == 1 else " x%d sell" % count)
        return "%s%s %s" % (what, price, where)

    def outgrown(self, item, everyone):
        """Recipes that still take it, but give no more skill."""
        found = [use for i, use in self.uses.crafts(everyone, grey=True) if i == item]
        if not found:
            return []
        return [("Used in recipes that give no more skill: ", "dim"), *self.people([use.who for use in found]), *self.recipes(found)]
