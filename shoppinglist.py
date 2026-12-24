"""The shopping list: things to buy, from anywhere in the program, with a line to paste into Auctionator."""
from collections import Counter
from functools import partial
from tkinter import simpledialog

import altdata
from forever_altstatus.market import prices, shopping

SETTING = "shopping"
TITLE = "Forever Alt Status"


class ShoppingList:
    def __init__(self, app):
        self.app = app
        app.commands.add("shopping", "Shopping list", self.open, aliases=("buy", "auctionator", "materials to buy"))

    def wanted(self):
        return shopping.read(self.app.settings.get(SETTING))

    def link(self, things, words="Put on the shopping list"):
        """A link that adds [(item, count)]."""
        things = [(item, count) for item, count in things if item and count > 0]
        return (words, "link", ("call", partial(self.add, things))) if things else ("", "")

    def for_recipe(self, who, recipe):
        """The link on a recipe's page."""
        return ("Put the materials on the shopping list…", "link", ("call", partial(self.ask_recipe, who, recipe)))

    def ask_recipe(self, who, recipe):
        """What is missing for so many, after what the character has."""
        count = simpledialog.askinteger("Shopping list", "How many %s do you want to make?" % recipe["name"], minvalue=1, maxvalue=999,
                                        initialvalue=1, parent=self.app.root)
        if count:
            missing = [(item, each * count - have) for item, each, have in recipe["reagents"]]
            if any(n > 0 for _item, n in missing):
                self.add([(item, n) for item, n in missing if n > 0])
            else:
                self.app.say("%s has all of it already." % who)

    def add(self, things):
        """Keep the page on show, so that more can be added from it."""
        self.keep(shopping.added(self.wanted(), things))
        self.app.say("On the shopping list: %s. Open it from the Market tab or with Ctrl+K." % (
            self.app.panel.item_name(things[0][0]) if len(things) == 1 else "%d things" % len(things)))

    def keep(self, wanted):
        self.app.settings[SETTING] = shopping.written(wanted)
        self.app.saving.persist_settings()

    # ---- The page ---------------------------------------------------------------------
    def held(self):
        """item -> how many your characters have that aren't soulbound."""
        out = Counter()
        for row in self.app.items:
            if row.get("id") and row["character"] in self.app.who.visible():
                out[row["id"]] += row["count"] - (row.get("bound") or 0)
        return out

    def costs(self, item):
        """(copper for one or None, whether a vendor sells it)"""
        if item in self.app.vendor_ids:
            return self.app.vendor_prices.get(item), True
        record = self.app.market.get(item)
        return prices.usual_price(record) if record else None, False

    def open(self):
        panel = self.app.panel
        text = panel.detail_window(("shopping",), "Shopping list", self.open, refresh=True)
        if text is None:
            return
        wanted = self.wanted()
        parts = [("Shopping list\n", "head"),
                 ("Add things from an item's page, a recipe or a levelling plan.\n", "directions")]
        if not wanted:
            panel.rich_text(text, [*parts, ("\nNothing on it yet.\n", "")])
            return
        auction = [i for i in wanted if not self.costs(i)[1]]
        if auction:
            parts += [("\n", ""), ("Copy for Auctionator", "link", ("call", self.copy)),
                      ("\nIn the game, open Auctionator's Shopping tab at the auction house, press Import and paste it.\n", "dim")]
        held = self.held()
        total = self.section(parts, "At the auction house", auction, wanted, held)
        total += self.section(parts, "From a vendor", [i for i in wanted if i not in auction], wanted, held)
        unknown = any(self.costs(i)[0] is None for i in wanted)
        parts += [("\nTogether about %s%s\n" % (altdata.coin(round(total)) if total else "0c", " and what has no price yet" if unknown else ""), "sub"),
                  ("\n", ""), ("Empty the list", "link", ("call", self.empty)), ("\n", "")]
        panel.rich_text(text, parts)

    def section(self, parts, title, items, wanted, held):
        """-> what it comes to"""
        total = 0
        if items:
            parts.append(("\n%s\n" % title, "sub"))
        for item in sorted(items, key=self.app.panel.item_name):
            each, count = self.costs(item)[0], wanted[item]
            total += (each or 0) * count
            parts += [("\t%d " % count, "", ("call", partial(self.ask, item))), (self.app.panel.item_name(item), "", ("item", item)),
                      ("   %s" % (altdata.price_text(each * count) if each is not None else "no price yet"), ""),
                      ("  ·  you have %d" % held[item] if held[item] else "", "gain" if held[item] >= count else "dim"), ("   ", ""),
                      ("bought", "link", ("call", partial(self.change, item, 0))), ("\n", "")]
        return total

    def ask(self, item):
        count = simpledialog.askinteger("Shopping list", "How many %s?" % self.app.panel.item_name(item), minvalue=0, maxvalue=shopping.MOST,
                                        initialvalue=self.wanted().get(item, 1), parent=self.app.root)
        if count is not None:
            self.change(item, count)

    def change(self, item, count):
        wanted = {i: n for i, n in self.wanted().items() if i != item or count}
        self.keep(wanted | {item: count} if count else wanted)
        self.open()

    def empty(self):
        self.keep({})
        self.open()

    def copy(self):
        name = self.app.panel.item_name
        things = [(name(i), n) for i, n in self.wanted().items() if not self.costs(i)[1]]
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(shopping.importable(TITLE, things))
        self.app.say("Copied. In Auctionator's Shopping tab, press Import and paste it.")
