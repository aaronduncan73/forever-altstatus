"""Market chart for the MarketTab controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
from functools import partial
import webbrowser

from forever_app.saved import altdata
from forever_altstatus.professions.recipes import colour_at
from forever_altstatus.market import prices as market_prices, selling
from forever_app.professions import skillup
from forever_app.window import theme
from forever_altstatus.market import profit as economics
from forever_altstatus.saved import endings
from forever_altstatus.wording import plural
from forever_app.online import weblinks

if TYPE_CHECKING:
    from collections.abc import Callable
    from tkinter import ttk
    import tkinter as tk
    from forever_app.start.appcore import App
    from forever_ui.textlinks import TextLinks
    from typing import Any


class MarketChart:
    """MarketTab operations on the same window-owned state."""

    # What the Market tab has, and this uses.
    app: App
    table: dict
    traders: Callable
    chart: tk.Canvas
    chart_who: tk.Text
    chart_links: TextLinks
    chart_note: ttk.Label
    chart_title: ttk.Label
    market_tab: Any
    market_tips_var: tk.BooleanVar
    chart_state: dict
    find_wait: dict
    market_hover: dict
    market_rows: dict
    COLOUR_WORD: dict
    market_name: Callable
    record: Callable
    item_where: Callable
    any_name: Callable
    sell_prices: Callable
    by_colour: Callable
    under_vendor: Callable
    fill_market: Callable
    crafts: Callable
    change_text: Callable
    vendor_where: Callable

    def open_forever_gg(self):
        if self.chart_state["item"]:
            webbrowser.open(weblinks.FOREVER_GG_ITEM % endings.number(self.chart_state["item"]))

    def show_chart(self, kind, craft=None):
        self.chart_state.update(item=kind, craft=craft)
        self.draw_chart()

    def _chart_words(self, kind, record, craft):
        """Around the chart: what the item sells for, who can make it, and from what."""
        pays = self.sell_prices().get(endings.number(kind))
        self.chart_title.configure(text="%s%s  -  usually %s, %s when last seen%s" % (
            self.any_name(kind), ", its cheapest ending" if record.get("varied") else "",
            theme.money(market_prices.usual_price(record)), theme.money(record["m"]),
            ("  -  a vendor pays %s%s" % (theme.money(pays), ", more than the auction "
                                          "house" if self.under_vendor(kind) else ""))
            if pays else ""))
        self.chart_who.configure(state="normal")
        self.chart_who.delete("1.0", "end")
        self.chart_links.clear()
        self._price_summary(craft)

        # Linking is free under wow-forever.gg's licence (automatic lookups
        # would need their written permission), so the page opens in the browser.
        self.chart_links.insert("Look it up on wow-forever.gg", "link", self.open_forever_gg)
        self.chart_who.pack(side="top", fill="x", before=self.chart_note)
        self.chart_who.configure(state="disabled")
        if craft:
            bits = []
            for reagent, qty, each, source in craft["reagents"]:
                where = {"vendor": "vendor", "ah": "auction"}.get(source, "no price")
                bits.append("%d x %s (%s%s)" % (
                    qty, self.market_name(reagent), where,
                    ", %s each" % altdata.price_text(each) if each is not None else ""))
            self.chart_note.configure(text="Reagents: " + ("; ".join(bits) or "none known"))
        else:
            self.chart_note.configure(text=plural(len(record.get("days") or ()), "day") + " of scans")

    def draw_chart(self, *_):
        self.chart.delete("all")
        self.chart.unbind("<Motion>")
        kind, craft = self.chart_state["item"], self.chart_state["craft"]
        record = self.record(kind) if kind else None
        if not record:
            self.chart_title.configure(text="Price history")
            self.chart_note.configure(text="Click a row for its price history.")
            return
        days = record.get("days") or []
        self._chart_words(kind, record, craft)
        width, height = self.chart.winfo_width(), self.chart.winfo_height()
        font = theme.font(-1)
        left, right, top, bottom = self.app.layout.px(70), width - self.app.layout.px(16), self.app.layout.px(26), height - self.app.layout.px(22)
        if not days or width < 50 or bottom <= top:
            return
        first, last = days[0][0], days[-1][0]
        span = max(1, (last - first).days)
        lo = min(d[1] for d in days)
        hi = max(d[2] for d in days)
        if hi == lo:
            lo, hi = lo * 0.9, hi * 1.1 + 1
        most = max((d[3] or 0) for d in days) or 1

        def x_of(day):
            return left + (right - left) * ((day - first).days / span if span else 0.5)

        def y_of(price):
            return bottom - (bottom - top) * (price - lo) / (hi - lo)

        bar_w = max(2, min(self.app.layout.px(14), (right - left) / max(span, 1) * 0.6))
        for day, _, _, listed in days:
            if listed:
                x = x_of(day)
                bar_h = (bottom - top) * 0.35 * listed / most
                self.chart.create_rectangle(x - bar_w / 2, bottom - bar_h, x + bar_w / 2, bottom,
                                       fill=theme.CHART_BAR, outline="")
        lines = min(2, (bottom - top) // self.app.layout.px(16))        # as many prices as have room below each other
        for price in ((), (lo, hi), (lo, (lo + hi) / 2, hi))[lines]:
            y = y_of(price)
            self.chart.create_line(left, y, right, y, fill=theme.BORDER, dash=(2, 3))
            self.chart.create_text(left - self.app.layout.px(6), y, anchor="e", fill=theme.DIM, font=font,
                              text=altdata.price_text(price))
        band = [(x_of(d[0]), y_of(d[1])) for d in days] + \
            [(x_of(d[0]), y_of(d[2])) for d in reversed(days)]
        if len(days) > 1 and any(d[1] != d[2] for d in days):
            self.chart.create_polygon(*[c for point in band for c in point],
                                 fill=theme.HEAD_ACTIVE, outline="")
        points = [(x_of(d[0]), y_of(d[2])) for d in days]
        if len(points) > 1:
            self.chart.create_line(*[c for point in points for c in point], fill=theme.GOLD,
                              width=theme.dense(2))
        dot = theme.dense(3)
        for x, y in points:
            self.chart.create_oval(x - dot, y - dot, x + dot, y + dot, fill=theme.GOLD, outline="")
        self.chart.create_text(left, bottom + self.app.layout.px(4), anchor="nw", fill=theme.DIM, font=font,
                          text=first.strftime("%d %b"))
        if span:
            self.chart.create_text(right, bottom + self.app.layout.px(4), anchor="ne", fill=theme.DIM,
                              font=font, text=last.strftime("%d %b"))
        self.chart_key(left, font, any(d[1] != d[2] for d in days) and len(days) > 1,
                       max((d[3] or 0) for d in days))
        self.name_days(days, x_of, (left, right, top, bottom))

    def name_days(self, days, x_of, inside):
        """The day nearest to the pointer says its date and its prices."""
        left, right, top, bottom = inside

        def hover(event):
            nearest = min(days, key=lambda d: abs(x_of(d[0]) - event.x))
            self.chart.delete("hover")
            x = x_of(nearest[0])
            self.chart.create_line(x, top, x, bottom, fill=theme.DIM, tags="hover")
            text = "%s: %s" % (nearest[0].strftime("%a %d %b"), altdata.price_text(nearest[2]))
            if nearest[1] != nearest[2]:
                text += " (as low as %s)" % altdata.price_text(nearest[1])
            if nearest[3]:
                text += ", %s listed" % format(nearest[3], ",")
            self.chart.create_text(min(max(x, left + self.app.layout.px(90)), right - self.app.layout.px(90)), top,
                              anchor="n", fill=theme.TEXT, font=theme.font(-1), text=text,
                              tags="hover")
        self.chart.bind("<Motion>", hover)
        self.chart.bind("<Leave>", lambda e: self.chart.delete("hover"))

    def chart_key(self, x, font, ranges, most):
        """What the line, the band and the bars are, above the chart."""
        px, middle = self.app.layout.px, self.app.layout.px(11)
        for shown, colour, tall, label in (
                (True, theme.GOLD, 1, "Price"),
                (ranges, theme.HEAD_ACTIVE, 5, "Lowest to highest that day"),
                (most, theme.CHART_BAR, 5, "Number listed (most: %s)" % format(most, ","))):
            if shown:
                self.chart.create_rectangle(x, middle - px(tall), x + px(14), middle + px(tall), fill=colour, outline="")
                text = self.chart.create_text(x + px(19), middle, anchor="w", fill=theme.DIM, font=font, text=label)
                x = self.chart.bbox(text)[2] + px(18)

    def find_typed(self, *_):
        if self.find_wait["job"]:
            self.app.callbacks.after_cancel(self.find_wait["job"])
        self.find_wait["job"] = self.app.callbacks.after(250, self.fill_market)

    # ---- Market tooltips: the item, the crafting skill, the recipe --------
    def recipe_info(self, craft):
        """The catalog entry for a crafting row (AtlasLoot / SkillUp Forever)."""
        for info in (self.app.catalog or {}).values():
            if info["item"] == craft["item"] and info["profession"] == craft["profession"]:
                return info
        return None

    def profession_lines(self, craft):
        prof = craft["profession"]
        info = self.recipe_info(craft)
        colours = dict(craft["makers"] + craft.get("learners", []))
        lines = self.recipe_lines(craft, wowhead=False) + ["", prof]
        heading = len(lines)
        for who in self.app.who.visible():
            rank = (self.app.prof_rows.get(who) or {}).get(prof)
            if not rank:
                continue
            colour = colours.get(who)
            if colour is None and info and who not in colours:
                colour = colour_at(info["levels"], rank[0])
            lines.append("%s  %d / %d%s" % (
                who, rank[0], rank[1],
                "  (%s for this recipe)" % self.COLOUR_WORD[colour] if colour in self.COLOUR_WORD
                else ""))
        if len(lines) == heading:
            lines.append("None of your shown characters has it")
        return lines

    def recipe_lines(self, craft, wowhead=True):
        info = self.recipe_info(craft) or {}
        recipe_item = craft.get("recipe_item") or info.get("recipe_item")
        title = self.market_name(recipe_item) if recipe_item else ""
        if not title or title.startswith("item "):
            title = "Recipe: %s" % (craft.get("recipe") or self.market_name(craft["item"]))
        lines = [title]
        if info.get("skill"):
            lines.append("Requires %s (%d)" % (craft["profession"], info["skill"]))
        if info.get("levels"):
            lines.append("Skill-up: orange %d, yellow %d, green %d, grey %d" % info["levels"])
        how = craft.get("source") or info.get("source")
        if how == "trainer":
            fee = craft.get("fee") or info.get("fee")
            lines.append("Learned from a trainer" + (", %s" % altdata.price_text(fee) if fee else ""))
        elif how == "unknown":
            lines.append("Not in AtlasLoot or SkillUp Forever")
        elif how:
            what = self.market_name(recipe_item) if recipe_item else "a recipe item"
            if what.startswith("item "):
                what = "a recipe item"
            if recipe_item and self.item_where(recipe_item)[0]:
                how = "a recipe item"         # the lines below say where
            lines.append("Learned from %s%s" % (what, "" if how == "a recipe item"
                                                else " (%s)" % how))
            if recipe_item:
                lines += ["  " + line for line in self.item_where(recipe_item)[1]]
                if self.app.vendor_prices.get(recipe_item):
                    lines.append("  Vendor price: %s" % altdata.price_text(self.app.vendor_prices[recipe_item]))
            record = self.table.get(recipe_item) if recipe_item else None
            if record and market_prices.usual_price(record):
                lines.append("Recipe at the auction house: %s" %
                             altdata.price_text(market_prices.usual_price(record)))
        lines.append("Makes %s%s" % ("%s x " % craft["made"] if craft["made"] != 1 else "",
                                     self.market_name(craft["item"])))
        if craft["reagents"]:
            lines.append("Reagents:")
            lines += ["  %d x %s" % (qty, self.market_name(reagent))
                      for reagent, qty, _, _ in craft["reagents"]]
        # Wowhead's own tooltip for the recipe item, when it has been fetched.
        cached = ((self.app.gear_tab.art["cache"] or {}).get(str(recipe_item)) or {}) \
            if recipe_item else {}
        if len(cached.get("lines") or []) > 1:
            lines += [""] + self.app.panel.tidy_tooltip(cached["lines"][1:])
        return lines

    def current_craft(self, craft):
        """The same craft worked out from the data shown now."""
        if not craft:
            return craft
        rows = self.crafts(self.traders(), True)
        return next((r for r in rows if (r["item"], r["profession"]) == (craft["item"], craft["profession"])), craft)

    def open_market_item(self, kind, craft=None):
        """A Market row in the details panel: the item's tooltip, then its
        auction prices and vendor prices, then (for a crafting row) the
        profit and the recipe with each shown character's skill."""
        key, item_id = ("market", kind, craft["profession"] if craft else None), endings.number(kind)
        text = self.app.panel.detail_window(key, self.any_name(kind),
                             lambda: self.open_market_item(kind, self.current_craft(craft)))
        if text is None:
            return
        text.tag_configure("q", foreground=self.app.panel.item_colour(item_id), font=theme.font(3, True))
        lines = self.app.panel.item_lines(item_id)
        title = lines[0] if kind == item_id and lines and not lines[0].startswith("item ") else self.any_name(kind)
        parts = [(title + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]

        record = self.record(kind) or {}
        found = selling.offer(record, craft["cost"], craft["made"]) if craft else None
        if found:
            column = self.app.layout.px
            stops = column(88), column(162)
            for tag, wrapped in (("sell", 1), ("takes", 0)):       # under which column a long line goes on
                text.tag_configure(tag, foreground=theme.DIM, tabs=stops, lmargin2=stops[wrapped])
            parts += self.how_to_sell(found, craft)
        parts.append(("\nAt the auction house\n", "sub"))
        self._price_history(record, parts, found)

        pays, charges = self.sell_prices().get(item_id), self.app.vendor_prices.get(item_id)
        if pays or charges:
            parts.append(("\nVendors\n", "sub"))
        if pays:
            cheap = record.get("m") is not None and record["m"] < pays
            parts.append(("A vendor pays %s%s\n" % (
                altdata.price_text(pays), ", more than the cheapest listing" if cheap else ""),
                "gain" if cheap else ""))
        self._vendor_details(charges, item_id, parts, record, pays)

        if craft:
            parts.append(("\nCrafting\n", "sub"))
            if not found:
                self._craft_worth(craft, parts)
            makers = {who for who, _colour in craft["makers"]}
            for line in self.profession_lines(craft):
                who = line.split("  ")[0]
                if who in makers:
                    parts += [(who, "", ("call", partial(self.app.item_links.profession, who, craft["profession"],
                                                        item_id))), (line[len(who):] + "\n", "")]
                else:
                    parts.append((line + "\n", "sub" if line == craft["profession"] else ""))
            info = self.recipe_info(craft) or {}
            recipe_item = craft.get("recipe_item") or info.get("recipe_item")
            if recipe_item:
                parts.append(("\n", ""))
                parts.append((self.market_name(recipe_item) if not self.market_name(
                    recipe_item).startswith("item ") else "The recipe item",
                              "", ("item", recipe_item)))
                parts.append(("\n", ""))

        parts += [("\n", ""), ("Open on Wowhead", "", ("url", weblinks.WOWHEAD_ITEM_PAGE % item_id)),
                  ("   ", ""), ("Look it up on wow-forever.gg", "",
                                ("url", weblinks.FOREVER_GG_ITEM % item_id))]
        self.app.panel.rich_text(text, parts)
        self.app.panel.add_item_picture(text, item_id, key)

    def market_leave(self, _event=None):
        self.market_hover["key"] = None
        self.app.tooltip.hide()

    def _item_lines(self, kind):
        """The item's tooltip. Gear with an ending goes by its full name."""
        lines = self.app.panel.item_lines(endings.number(kind))
        return [self.any_name(kind), *lines[1:]] if isinstance(kind, tuple) else lines

    def market_motion(self, event):
        if not self.market_tips_var.get():
            return
        tree = self.market_tab.tree
        iid, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if (iid, column) == self.market_hover["key"]:
            return
        self.market_leave()
        self.market_hover["key"] = (iid, column)
        if iid not in self.market_rows or not column.startswith("#"):
            return
        if column == "#0":
            craft = self.market_rows[iid][1]
            lines = []
            for label, people in (("Made by", craft["makers"] if craft else []),
                                  ("Could learn", craft.get("learners") if craft else [])):
                if people:
                    lines.append(label + ":")
                    lines += ["  %s%s" % (who, " (%s)" % self.COLOUR_WORD[c] if c in self.COLOUR_WORD
                                          else "") for who, c in self.by_colour(people)]
            if lines:
                kind = self.market_rows[iid][0]
                self.app.tooltip.show(event, [self.market_name(kind)] + lines, self.app.panel.item_colour(endings.number(kind)))
            return
        index = int(column[1:]) - 1
        if not 0 <= index < len(self.market_tab.columns):
            return
        name = self.market_tab.columns[index]
        kind, craft = self.market_rows[iid]
        if name == "Item":
            self.app.tooltip.show(event, self._item_lines(kind), self.app.panel.item_colour(endings.number(kind)))
        elif craft and name == "Profession":
            lines = self.profession_lines(craft)
            if lines:
                self.app.tooltip.show(event, lines, theme.GOLD)
        elif craft and name == "How to learn" and tree.set(iid, "How to learn"):
            self.app.tooltip.show(event, self.recipe_lines(craft), theme.GOLD)

    def _price_summary(self, craft):
        """Who makes it, who could, and how to learn it if nobody can."""
        if not craft:
            return
        for label, people in (("Made by ", craft["makers"]), ("Could learn ", craft.get("learners") or [])):
            if not people:
                continue
            self.chart_who.insert("end", label, "label")
            for n, (who, colour) in enumerate(self.by_colour(people)):
                self.chart_who.insert("end", ", " if n else "")
                recipes = partial(self.app.item_links.profession, who, craft["profession"], craft["item"])
                self.chart_links.insert(who, "c%d" % colour if colour in self.COLOUR_WORD else "",
                                        recipes if people is craft["makers"] else None)
            self.chart_who.insert("end", "    ")
        if not craft["makers"]:
            self.chart_who.insert("end", "How to learn ", "label")
            self.chart_who.insert("end", self._how_to_learn(craft) + "    ")

    def _how_to_learn(self, craft):
        how = craft.get("source") or "trainer"
        if how == "unknown":
            how = "not in AtlasLoot or SkillUp Forever (a Forever recipe)"
        elif how == "trainer" and craft.get("fee"):
            how = "trainer, %s" % altdata.price_text(craft["fee"])
        return self._recipe_to_buy(craft, how) if craft.get("recipe_item") else how

    def _recipe_to_buy(self, craft, how):
        """The recipe item, where it comes from, what it costs and how soon that is earned back."""
        item = craft["recipe_item"]
        name = self.market_name(item)
        named = not name.startswith("item ")
        where = self.item_where(item)[1]
        bits = [where[0][0].lower() + where[0][1:]] if where else [how] if named and how != "a recipe item" else []
        hint = self.app.professions_tab.drop_hint(skillup.load(self.app.game_addons), item)
        if hint:
            bits.append(hint)
        if self.app.vendor_prices.get(item):
            bits.append("%s from the vendor" % altdata.price_text(self.app.vendor_prices[item]))
        if self.table.get(item):
            bits.append("%s at the auction house" % altdata.price_text(market_prices.usual_price(self.table[item])))
        return (name if named else "a recipe item") + (" (%s)" % ", ".join(bits) if bits else "") + self.paid_back(craft)

    def paid_back(self, craft):
        """How many crafts earn back what the recipe costs to buy, or ""."""
        item, profit = craft["recipe_item"], craft["profit"]
        way = craft.get("way") or (True, self.app.vendor_prices.get(item) or self.app.auctions.usual(item))
        times = economics.repaid(way[1], profit)
        if times is None:
            return ""
        return ", paid back after %s" % plural(times, "craft")

    @staticmethod
    def doubt_text(record):
        """Why this price carries a question mark, or ""."""
        found = market_prices.doubt(record)
        if not found or found[0] == "old":          # the line above already says that it is old
            return ""
        kind, low, high = found
        return "Doubtful price: " + {
            "varied": "each ending has a price of its own, and this is that of the cheapest",
            "once": "seen on only one scan day this week"}.get(
            kind, "it went from %s to %s this week" % (altdata.price_text(low), altdata.price_text(high)))

    def how_to_sell(self, found, craft):
        """Four short lines: the price, how low it may go, how many to start with, and what each takes."""
        money = altdata.price_text
        cheapest = "cheapest was %s%s" % (money(found.cheapest), found.seen.strftime(", %d %b") if found.seen else "")
        parts = [("\nHow to sell it", "sub")]
        if found.profit is not None:
            parts.append(("  ·  %s profit each" % money(found.profit), "gain") if found.pays else ("  ·  at a loss right now", "bad"))
        parts.append(("\n", ""))

        def line(label, value, why):
            parts.extend([(label + "\t", "sell"), (value + "\t", ""), (why + "\n", "dim")])
        line("List at", money(found.price) if found.pays else "not yet", cheapest)
        if found.lowest is None:
            line("Lowest price", "?", "a reagent has no price")
        else:
            line("Lowest price", money(found.lowest), "covers reagents and the %s cut" % economics.CUT_LABEL)
        if found.pays:
            line("Start with", str(found.first), ", ".join(
                (["%s listed" % format(found.listed, ",")] if found.listed is not None else [])
                + (["~%s a day sell or expire" % format(round(found.gone), ",")] if found.gone >= 1 else [])))
        if craft["reagents"]:
            parts.append(("Each takes\t" if craft["made"] == 1 else "%d take\t" % craft["made"], "takes"))
            for n, (reagent, count, _each, _source) in enumerate(craft["reagents"]):
                parts += [("%s%d " % (", " if n else "", count), ""), (self.market_name(reagent), "", ("item", reagent))]
            parts.append(("  (%s)\n" % money(craft["cost"]) if craft["cost"] is not None else "\n", "dim"))
        if craft["reagents"] and found.pays:
            crafts = found.first // craft["made"]
            parts += [self.app.shopping.link([(reagent, count * crafts) for reagent, count, *_ in craft["reagents"]],
                                             "Put the materials for %d on the shopping list" % found.first), ("\n", "")]
        return parts

    def _price_history(self, record, parts, told=None):
        """`told`: How to sell it has said already what was listed last, and for how much."""
        if record.get("m") is not None:
            days = record.get("days") or []
            basis = market_prices.price_basis(record)
            parts.append(("Usual price %s" % altdata.price_text(basis["price"]), ""))
            if basis["stale"]:
                parts.append(("  (not listed lately: its cheapest listing when last seen, "
                              "%s)\n" % basis["seen"].strftime("%d %b"), "bad"))
            elif basis["days"]:
                parts.append(("  (the middle of the cheapest listing on %d scan day%s, "
                              "%s to %s)\n" % (
                                  basis["days"], "" if basis["days"] == 1 else "s",
                                  basis["first"].strftime("%d %b"),
                                  basis["last"].strftime("%d %b")), "dim"))
            else:
                parts.append(("\n", ""))
            why = self.doubt_text(record)
            if why:
                parts.append((why + "\n", "bad"))
            if basis["seen"] and not told:
                parts.append(("Cheapest listing when last seen (%s): %s\n" % (
                    basis["seen"].strftime("%d %b"), altdata.price_text(basis["ask"])), ""))
            if days and days[-1][3] is not None and not told:
                parts.append(("%s listed when last seen (%s)\n" % (
                    format(days[-1][3], ","), days[-1][0].strftime("%d %b")), "dim"))
            change = market_prices.price_change(days)
            if change is not None:
                parts.append(("%s on the week before\n" % self.change_text(change), "dim"))
            word, scans = market_prices.turnover(days)
            if word:
                parts.append(({"yes": "Listings move: the cheapest price keeps "
                                      "changing and the count listed drops (Auctionator "
                                      "sees listings, not sales)",
                               "slowly": "Some movement: the listings change now and then",
                               "no sign": "No movement: the same cheapest price in "
                                          "every scan"}[word]
                              + " (%d scans this week)\n" % scans,
                              "gain" if word == "yes" else "dim"))
        else:
            parts.append(("No auction price in Auctionator's data\n", "dim"))

    @staticmethod
    def _craft_worth(craft, parts):
        profit = craft.get("profit")
        parts.append(("Sells for %s, reagents %s" % (
            altdata.price_text(craft["sells"]),
            "?" if craft["cost"] is None else altdata.price_text(craft["cost"])), ""))
        parts.append(("\n\n", "") if profit is None else (", profit %s%s\n\n" % (
            "-" if profit < 0 else "", altdata.price_text(abs(profit))), "bad" if profit < 0 else "gain"))

    def _vendor_details(self, charges, item_id, parts, record, pays):
        if charges:
            where = self.vendor_where(item_id)
            parts.append(("A vendor charges %s%s\n" % (
                altdata.price_text(charges), " (%s)" % where if where else ""), ""))
            if record.get("m") is not None and record["m"] < charges:
                parts.append(("Cheaper at the auction house by %s\n" % altdata.price_text(
                    charges - record["m"]), "gain"))
            sells = market_prices.usual_price(record) if record.get("m") is not None else None
            margin = economics.net(sells) - charges if sells else None
            if economics.profitable(margin):
                parts.append(("Bought there and sold at the auction house: %s profit "
                              "each after the %s cut\n" % (altdata.price_text(margin), economics.CUT_LABEL), "gain"))
        elif not pays:
            kind, where_lines = self.item_where(item_id)
            if kind == "vendor":
                parts.append(("\nVendors\n", "sub"))
                parts += [(line + "\n", "") for line in where_lines]
                parts.append(("Price not seen yet (visit with the Forever Alt Status "
                              "addon on)\n", "dim"))
