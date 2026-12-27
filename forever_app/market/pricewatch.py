"""Prices to watch: set on an item's page, and told in the to-do list when the newest auction scan has them."""
from functools import partial
from tkinter import simpledialog

from forever_app.saved import altdata
from forever_altstatus import todo
from forever_altstatus.market import watch
from forever_altstatus.market.watch import BUY, SELL, Watch

SAVED = "price_watch"                               # setting


class PriceWatch:
    """Own the saved list. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    def watches(self):
        return watch.read(self.app.settings.get(SAVED))

    def tasks(self, names):
        out = []
        for w in self.watches():
            who = self.app.who.owner_of(w.owner)
            record = self.app.auctions.table(who).get(w.item) if who in names else None
            if not record or not watch.met(w, record):
                continue
            held = sum(r["count"] - (r.get("bound") or 0) for r in self.app.items if r.get("id") == w.item and r["character"] == who)
            if w.kind == SELL and not held:
                continue
            what = "%s %s: %s each, you asked for %s or %s" % (
                "Buy" if w.kind == BUY else "Sell their %d" % held, self.app.panel.item_name(w.item), altdata.coin(record["m"]),
                altdata.coin(w.price), "less" if w.kind == BUY else "more")
            out.append(todo.Task(todo.PRICE, who, what, "Auction house, scanned %s" % altdata.day_words(record["days"][-1][0]),
                                 ("item", w.item), about="%s %d" % (w.kind, w.item), style="gain"))
        return out

    # ---- On an item's page ----------------------------------------------------------------
    def parts(self, item):
        """The lines under Auction house: what is watched, and links to add or drop one."""
        who, out = self.app.panel.detail_who(), []
        owner = self.app.who.char_key(who) if who else None
        mine = {w.kind: w for w in self.watches() if w.item == item and w.owner == owner}
        for kind, words, side in ((BUY, "low price to buy", "less"), (SELL, "high price to sell", "more")) if who else ():
            if kind in mine:
                out += [("Watching for %s or %s, to %s with %s  " % (altdata.coin(mine[kind].price), side, kind, who), "gain"),
                        ("stop", "", ("call", partial(self.keep, mine[kind], False))), ("\n", "")]
            else:
                out += [("Watch for a %s at, for %s…" % (words, who), "", ("call", partial(self.ask, item, who, kind))), ("\n", "")]
        return out

    def ask(self, item, who, kind):
        now = (self.app.auctions.table(who).get(item) or {}).get("m")
        text = simpledialog.askstring(
            "Watch a price", "%s\n\nTell %s when one costs how much%s? For example 1g 50s." % (
                self.app.panel.item_name(item), who, " or less" if kind == BUY else " or more"),
            initialvalue=altdata.coin(now) if now else "", parent=self.app.root)
        price = watch.copper(text) if text else None
        if price:
            self.keep(Watch(self.app.who.char_key(who), item, kind, price))
        elif text:
            self.app.say("That price couldn't be read. Write it like 1g 50s, or 80s.")

    def keep(self, new, on=True):
        self.app.settings[SAVED] = watch.written(watch.changed(self.watches(), new, on))
        self.app.saving.persist_settings()
        self.tab.fill_characters()
        stack = self.app.panel.nav["stack"]
        if stack and stack[-1][0] == ("item", new.item):        # read the page again in its own place
            stack.pop()
        self.app.panel.open_item(new.item)
