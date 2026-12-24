"""Market chart for the MarketTab controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
from functools import partial
import math

import altdata
from forever_altstatus.professions.recipes import colour_at
from forever_altstatus.market import prices as market_prices
import skillup
import theme
from forever_altstatus.market import profit as economics
import weblinks

if TYPE_CHECKING:
    from collections.abc import Callable
    from tkinter import ttk
    import tkinter as tk
    from appcore import App
    from typing import Any


class MarketChart:
    """MarketTab operations on the same window-owned state."""

    # What the Market tab has, and this uses.
    app: App
    chart: tk.Canvas
    chart_who: tk.Text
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
    item_where: Callable
    any_name: Callable
    sell_prices: Callable
    by_colour: Callable
    under_vendor: Callable
    fill_market: Callable
    crafts: Callable
    change_text: Callable
    vendor_where: Callable

    def show_chart(self, item_id, craft=None):
        self.chart_state.update(item=item_id, craft=craft)
        self.draw_chart()

    def draw_chart(self, *_):
        self.chart.delete("all")
        item_id, craft = self.chart_state["item"], self.chart_state["craft"]
        record = self.app.market.get(item_id) if item_id else None
        if not record:
            self.chart_title.configure(text="Price history")
            self.chart_note.configure(text="Click a row for its price history.")
            return
        days = record.get("days") or []
        pays = self.sell_prices().get(item_id)
        self.chart_title.configure(text="%s  -  usually %s, %s when last seen%s" % (
            self.any_name(item_id), theme.money(market_prices.usual_price(record)),
            theme.money(record["m"]),
            ("  -  a vendor pays %s%s" % (theme.money(pays), ", more than the auction "
                                          "house" if self.under_vendor(item_id) else ""))
            if pays else ""))
        self.chart_who.configure(state="normal")
        self.chart_who.delete("1.0", "end")
        self._price_summary(craft)

        # Linking is free under wow-forever.gg's licence (automatic lookups
        # would need their written permission), so the page opens in the browser.
        self.chart_who.insert("end", "Look it up on wow-forever.gg", "link")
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
            self.chart_note.configure(text="%d days of scans" % len(days))
        width, height = self.chart.winfo_width(), self.chart.winfo_height()
        if len(days) < 1 or width < 50 or height < 50:
            return
        font = theme.font(-1)
        left, right, top, bottom = self.app.layout.px(70), width - self.app.layout.px(16), self.app.layout.px(26), height - self.app.layout.px(22)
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
        for price in (lo, (lo + hi) / 2, hi):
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
                              width=2)
        for x, y in points:
            self.chart.create_oval(x - 3, y - 3, x + 3, y + 3, fill=theme.GOLD, outline="")
        self.chart.create_text(left, bottom + self.app.layout.px(4), anchor="nw", fill=theme.DIM, font=font,
                          text=first.strftime("%d %b"))
        if span:
            self.chart.create_text(right, bottom + self.app.layout.px(4), anchor="ne", fill=theme.DIM,
                              font=font, text=last.strftime("%d %b"))
        self.chart_key(left, font, any(d[1] != d[2] for d in days) and len(days) > 1,
                       max((d[3] or 0) for d in days))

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
                              anchor="n", fill=theme.TEXT, font=font, text=text,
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
            record = self.app.market.get(recipe_item) if recipe_item else None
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
        rows = self.crafts(set(self.app.who.visible()), True)
        return next((r for r in rows if (r["item"], r["profession"]) == (craft["item"], craft["profession"])), craft)

    def open_market_item(self, item_id, craft=None):
        """A Market row in the details panel: the item's tooltip, then its
        auction prices and vendor prices, then (for a crafting row) the
        profit and the recipe with each shown character's skill."""
        key = ("market", item_id, craft["profession"] if craft else None)
        text = self.app.panel.detail_window(key, self.any_name(item_id),
                             lambda: self.open_market_item(item_id, self.current_craft(craft)))
        if text is None:
            return
        text.tag_configure("q", foreground=self.app.panel.item_colour(item_id), font=theme.font(3, True))
        lines = self.app.panel.item_lines(item_id)
        title = lines[0] if lines and not lines[0].startswith("item ") else self.any_name(item_id)
        parts = [(title + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]

        record = self.app.market.get(item_id) or {}
        parts.append(("\nAt the auction house\n", "sub"))
        self._price_history(record, parts)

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
            profit = craft.get("profit")
            parts.append(("Sells for %s, reagents %s" % (
                altdata.price_text(craft["sells"]),
                "?" if craft["cost"] is None else altdata.price_text(craft["cost"])), ""))
            if profit is not None:
                parts.append((", profit %s%s\n" % ("-" if profit < 0 else "",
                                                    altdata.price_text(abs(profit))),
                              "bad" if profit < 0 else "gain"))
            else:
                parts.append(("\n", ""))
            parts.append(("\n", ""))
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
                self.app.tooltip.show(event, [self.market_name(self.market_rows[iid][0])] + lines,
                         self.app.panel.item_colour(self.market_rows[iid][0]))
            return
        index = int(column[1:]) - 1
        if not 0 <= index < len(self.market_tab.columns):
            return
        name = self.market_tab.columns[index]
        item_id, craft = self.market_rows[iid]
        if name == "Item":
            self.app.tooltip.show(event, self.app.panel.item_lines(item_id), self.app.panel.item_colour(item_id))
        elif craft and name == "Profession":
            lines = self.profession_lines(craft)
            if lines:
                self.app.tooltip.show(event, lines, theme.GOLD)
        elif craft and name == "How to learn" and tree.set(iid, "How to learn"):
            self.app.tooltip.show(event, self.recipe_lines(craft), theme.GOLD)

    def _price_summary(self, craft):
        if craft:
            for label, people in (("Made by ", craft["makers"]),
                                  ("Could learn ", craft.get("learners") or [])):
                if not people:
                    continue
                self.chart_who.insert("end", label, "label")
                for n, (who, colour) in enumerate(self.by_colour(people)):
                    self.chart_who.insert("end", ", " if n else "")
                    tags = ("c%d" % colour,) if colour in self.COLOUR_WORD else ()
                    if people is craft["makers"]:
                        tags += (self._maker_link(who, craft),)
                    self.chart_who.insert("end", who, tags)
                self.chart_who.insert("end", "    ")
            if not craft["makers"]:
                how = craft.get("source") or "trainer"
                if how == "unknown":
                    how = "not in AtlasLoot or SkillUp Forever (a Forever recipe)"
                elif how == "trainer" and craft.get("fee"):
                    how = "trainer, %s" % altdata.price_text(craft["fee"])
                if craft.get("recipe_item"):
                    recipe = self.app.market.get(craft["recipe_item"])
                    recipe_name = self.market_name(craft["recipe_item"])
                    named = not recipe_name.startswith("item ")
                    where = self.item_where(craft["recipe_item"])[1]
                    bits = [where[0][0].lower() + where[0][1:]] if where else \
                        [how] if named and how != "a recipe item" else []
                    hint = self.app.professions_tab.drop_hint(skillup.load(self.app.game_addons), craft["recipe_item"])
                    if hint:
                        bits.append(hint)
                    if self.app.vendor_prices.get(craft["recipe_item"]):
                        bits.append("%s from the vendor" %
                                    altdata.price_text(self.app.vendor_prices[craft["recipe_item"]]))
                    if recipe:
                        bits.append("%s at the auction house" % altdata.price_text(market_prices.usual_price(recipe)))
                    how = (recipe_name if named else "a recipe item") + (
                        " (%s)" % ", ".join(bits) if bits else "")
                    how += self.paid_back(craft)
                self.chart_who.insert("end", "How to learn ", "label")
                self.chart_who.insert("end", how + "    ")

    def paid_back(self, craft):
        """How many crafts earn back what the recipe costs to buy, or ""."""
        item, profit = craft["recipe_item"], craft["profit"]
        price = self.app.vendor_prices.get(item) or market_prices.usual_price(self.app.market.get(item) or {})
        if not price or not economics.profitable(profit):
            return ""
        times = math.ceil(price / profit)
        return ", paid back after %s craft%s" % (format(times, ","), "" if times == 1 else "s")

    def _maker_link(self, who, craft):
        """A tag that opens this character's recipes at the craft."""
        text, tag = self.chart_who, "maker:" + who
        text.tag_configure(tag, underline=True)
        text.tag_bind(tag, "<Button-1>", lambda _e: self.app.item_links.profession(
            who, craft["profession"], craft["item"]))
        text.tag_bind(tag, "<Enter>", lambda _e: text.configure(cursor="hand2"))
        text.tag_bind(tag, "<Leave>", lambda _e: text.configure(cursor=""))
        return tag

    @staticmethod
    def doubt_text(record):
        """Why this price carries a question mark, or ""."""
        found = market_prices.doubt(record)
        if not found or found[0] == "old":          # the line above already says that it is old
            return ""
        kind, low, high = found
        return "Doubtful price: " + (
            "seen on only one scan day this week" if kind == "once" else
            "it went from %s to %s this week" % (altdata.price_text(low), altdata.price_text(high)))

    def _price_history(self, record, parts):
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
            if basis["seen"]:
                parts.append(("Cheapest listing when last seen (%s): %s\n" % (
                    basis["seen"].strftime("%d %b"), altdata.price_text(basis["ask"])), ""))
            if days and days[-1][3] is not None:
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
