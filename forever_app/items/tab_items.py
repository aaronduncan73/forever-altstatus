"""The Items tab: everything everyone holds."""
from forever_app.items import itemuses
from forever_app.online import weblinks
from forever_app.panel import panelpages
from forever_app.saved import altdata
from forever_app.window import theme
import tkinter as tk
from forever_app.saved.altdata import BUCKETS
from forever_altstatus.saved.mail import MAIL_WARN_DAYS
from collections import defaultdict
from forever_altstatus.spread import freed
from forever_altstatus.wording import part, plural
from tkinter import ttk
from forever_app.window.findbox import FindBox
from forever_app.window.theme import QUALITY
from forever_app.window import widgets

EVERYONE = "Everyone"


def grouped(picked):
    """One row for each item, with who has how many, the most valuable first. "rows" are the stacks it is made of."""
    groups = {}
    for r in picked:
        g = groups.setdefault(r.get("id") or r["item"], {
            "item": r["item"], "id": r.get("id"), "unit": r["unit"], "count": 0, "value": None, "who": defaultdict(int),
            "where": set(), "left": None, "rows": [], "priced": 0})
        g["count"] += r["count"]
        if r["value"] is not None:
            g["value"], g["priced"] = (g["value"] or 0) + r["value"], g["priced"] + r["count"]
            g["unit"] = g["value"] / g["priced"]        # the two sides can have their own price
        g["who"][r["character"]] += r["count"]
        g["where"].add(r["where"])
        g["rows"].append(r)
        if r["left"] is not None:
            g["left"] = r["left"] if g["left"] is None else min(g["left"], r["left"])
    return sorted(groups.values(), key=lambda g: (-(g["value"] or 0), g["item"].lower()))


class ItemsTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        self.item_rows = {}
        nav.on_click(self.items_tab, lambda iid: self.item_rows.get(iid) and self.app.panel.open_item(self.item_rows[iid]))
        self.items_tab.context_menu(self.items_menu)
        self.box.leads_to(self.items_tab.keyboard)
        self.wowhead_link = nav.wowhead_link
        nav.empty(lambda show: show(self.items_tab.body, None if self.app.items else "items"))

    def items_menu(self, iid):
        item = self.item_rows.get(iid)
        if not item:
            return []
        who, places = self.items_tab.tree.set(iid, "Character"), self.items_tab.tree.set(iid, "Where")
        more = []
        if who in self.app.by_name:         # a grouped row can name several
            more.append(("Show in " + self.app.bags_tab.bag_label, lambda: self.app.item_links.bags(
                who, item, places.split(", ")[0])))
        if item in self.app.auctions.table():
            more.append(("Show in Market", lambda: self.app.item_links.market(item)))
        return [("Item details", lambda: self.app.panel.open_item(item)), *more,
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_ITEM_PAGE, item))]

    def build(self):
        self._build_controls()
        self._build_publish()

    def _build_controls(self):
        # ---- Items ------------------------------------------------------------
        self.items_tab = self.app.layout.Table("Items", ("Item", "Character", "Where", "Count", "Each", "Value",
                                    "Last seen", "Days left", "Frees"),
                          (270, 120, 70, 70, 110, 110, 118, 80, 60), {"Count", "Each", "Value", "Last seen", "Days left", "Frees"})
        self.items_tab.identity = "Item", "Character", "Where"
        self.items_tab.full_names(self.app.tooltip)
        for quality, colour in QUALITY.items():
            self.items_tab.tree.tag_configure("quality%d" % quality, foreground=colour)
        self.items_tab.tree.tag_configure("expiring", foreground=theme.BAD)
        self.app.help.add(self.items_tab.frame, None,
                 "Every stack in bags, bank and mail (bank only where that character has "
                 "opened it), valued at the last known Auctionator "
                 "buyout. Type in Find to filter by name, pick Bags, Bank or Mail to see one "
                 "place, and tick Group by item for one row per item with totals. Spread out has "
                 "only what is kept in several places, and how many slots one place would free. Days left "
                 "is how long mail has before it runs out (from DataStore_Mails, counted from "
                 "when the mailbox was last opened); under %d days it shows red. Right-click "
                 "a row to copy it or open the item." % MAIL_WARN_DAYS)

        search = ttk.Frame(self.items_tab.frame)
        search.pack(side="top", fill="x", before=self.items_tab.body)
        ttk.Label(search, text="Find:", padding=(4, 6)).pack(side="left")
        self.query = tk.StringVar()
        self.box = FindBox(search, self.query, 24)
        self.box.pack(side="left", padx=4)
        ttk.Label(search, text="In:", padding=(12, 6, 4, 6)).pack(side="left")
        self.where_var = tk.StringVar(value="Everywhere")
        self.where_box = ttk.Combobox(search, textvariable=self.where_var, state="readonly", width=11,
                                 values=("Everywhere", "Bags", "Bank", "Mail"))
        self.where_box.pack(side="left")
        ttk.Label(search, text="Whose:", padding=(12, 6, 4, 6)).pack(side="left")
        self.whose_var = tk.StringVar(value=EVERYONE)
        self.whose_box = ttk.Combobox(search, textvariable=self.whose_var, state="readonly", width=13)
        self.whose_box.pack(side="left")
        self.group_var = tk.BooleanVar(value=False)
        self.spread_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(search, text="Group by item", variable=self.group_var,
                        command=lambda: self.fill_items()).pack(side="left", padx=(14, 0))
        self.spread_box = ttk.Checkbutton(search, text="Spread out", variable=self.spread_var, command=self.fill_items)
        self.spread_box.pack(side="left", padx=(14, 0))
        self.app.layout.reflows.append(widgets.wrap_controls(search, 2, 2, 2, 1, 1))

        for name, var, allowed in (("where", self.where_var, self.where_box.cget("values")),
                                   ("group", self.group_var, (False, True)), ("spread", self.spread_var, (False, True))):
            self.app.layout.remember_choice("items_" + name, var, allowed)

        price_footer = ttk.Frame(self.items_tab.frame)
        price_footer.pack(side="bottom", fill="x", before=self.items_tab.body)
        self.items_tab.footer.pack_forget()
        ttk.Button(price_footer, text="Auctionator help", command=self.auction_help).pack(side="right", padx=6)
        self.items_tab.footer.pack(in_=price_footer, side="left", fill="x", expand=True)
        self.items_tab.footer.lift()  # The label is a sibling of its new packing frame.

        self.query.trace_add("write", self.fill_items)

    def _build_publish(self):
        for box in (self.where_box, self.whose_box):
            box.bind("<<ComboboxSelected>>", self.fill_items)

        self.app.commands.add("find", "Find items", self.find_items, shortcut="Ctrl+F",
                     keys=("<Control-f>", "<Control-F>"))

        self.app.tab(self.notebook, self.items_tab.frame, self.fill_items)

        # Interfaces used by the other pages.

    def mail_days(self, who, item_id):
        """Fewest days left on that character's mail holding this item."""
        lefts = [l["left"] for l in self.app.mail.get(who, []) if l["id"] == item_id and l["left"] is not None]
        return min(lefts) if lefts else None

    def days_text(self, left):
        if left is None:
            return ""
        return "<1" if left < 1 else "%d" % int(left)

    def auction_help(self, _event=None):
        from forever_app.start import capabilities
        text = self.app.panel.detail_window(("auction-help",), "Auctionator", self.auction_help, after=panelpages.keep)
        if text is not None:
            self.app.panel.rich_text(text, [("Auctionator prices\n", "head"),
                             ("Enable Auctionator, run a full scan at the auction house, then "
                              "log out or /reload and press F5. Last seen is the day of the "
                              "item's newest listing. The last full scan can be later. Items without "
                              "a recorded price are left out of the subtotal.\n\n", ""),
                             ("Get Auctionator", "link", ("url", capabilities.BY_FOLDER["Auctionator"].page))])

    # ---- The list -----------------------------------------------------------------------
    def seen(self, item, who):
        """The day of its last auction listing where they trade, or None."""
        days = (self.app.auctions.table(who).get(item) or {}).get("days")
        return days[-1][0] if days else None

    def chosen(self) -> list[dict]:
        """The stacks In and Whose leave, each with the days left on mail."""
        place, person = self.where_var.get().lower(), self.whose()
        allowed = {person} if person else set(self.app.who.visible())
        return [dict(row, left=self.mail_days(row["character"], row.get("id")) if row["where"] == "mail" else None)
                for row in self.app.items if row["character"] in allowed and (place not in BUCKETS or row["where"] == place)]

    def listed(self, stacks):
        """-> (the rows these stacks make, in words)"""
        spread = self.spread_var.get()
        if not spread and not self.group_var.get():
            rows = [{**row, "who": {row["character"]: row["count"]}, "where": {row["where"]}, "frees": 0} for row in stacks]
            return (sorted(rows, key=lambda r: (-(r["value"] or 0), r["item"].lower())),
                    part(len(rows), len(self.app.items), "stack"))
        rows = grouped(stacks)
        for row in rows:
            row["frees"] = freed(row["rows"], self.stack_of(row["id"])) if spread else 0
        rows = [row for row in rows if row["frees"] or not spread]
        counted = "%s in %s" % (plural(len(rows), "item"), plural(sum(len(row["rows"]) for row in rows), "stack"))
        if spread:
            counted += "   ·   one place for each would free " + plural(sum(row["frees"] for row in rows), "slot")
        return rows, counted

    def whose(self):
        """The character chosen in the list, or None for everyone. One who is no longer shown counts as everyone."""
        who = self.whose_var.get()
        return who if who in self.app.who.visible() else None

    def fill_items(self, *_):
        needle = self.query.get().strip().lower()
        self.whose_box.configure(values=(EVERYONE, *self.app.who.visible()))
        if not self.whose():
            self.whose_var.set(EVERYONE)
        self.items_tab.clear()
        self.item_rows.clear()
        spread, stacks = self.spread_var.get(), self.chosen()
        picked = [row for row in stacks if needle in row["item"].lower()]
        rows, counted = self.listed(picked)
        if needle:
            self.box.found(len(rows), len(self.listed(stacks)[0]))
            counted += " matching '%s'" % needle
        for row in rows:
            self.add_row(row)
        self.items_tab.hide_columns(*(() if spread else ("Frees",)))
        self.show_totals(picked if not spread else [r for row in rows for r in row["rows"]], counted)
        self.items_tab.resort()

    def add_row(self, row):
        people = sorted(row["who"].items(), key=lambda kv: -kv[1])
        who = people[0][0] if len(people) == 1 else ", ".join("%s %d" % pair for pair in people)
        where = ", ".join(b for b in BUCKETS if b in row["where"])
        item, left = row.get("id"), row["left"]
        seen = self.seen(item, people[0][0])
        doubt = self.app.auctions.doubt(item, people[0][0]) if row["unit"] else ""
        iid = self.items_tab.add(
            (row["item"], who, where, row["count"], altdata.price_text(row["unit"]) + doubt, altdata.price_text(row["value"]),
             altdata.day_words(seen), self.days_text(left), row["frees"] or ""),
            {"Item": row["item"].lower(), "Character": (-len(people), who.lower()), "Where": where, "Count": row["count"],
             "Each": row["unit"], "Last seen": seen.isoformat() if seen else "-", "Value": row["value"],
             "Days left": 999 if left is None else left, "Frees": row["frees"]},
            tags=("expiring",) if left is not None and left < MAIL_WARN_DAYS else (self.quality_tag(item),))
        self.item_rows[iid] = item

    def quality_tag(self, item):
        """The colour the game gives its name. White is the list's own."""
        quality = (self.app.gear_tab.art["cache"].get(str(item)) or {}).get("quality")
        return "quality%d" % quality if quality in QUALITY and quality != 1 else ""

    def stack_of(self, item):
        """How many fit in one slot, from its saved tooltip."""
        return itemuses.number((self.app.gear_tab.art["cache"].get(str(item)) or {}).get("lines") or (), "Max Stack")

    def show_totals(self, picked, counted):
        """The line below the list."""
        unsure = sorted({r["character"] for r in picked if r.get("unknown") and r["where"] != "mail"})
        if unsure:
            counted += "   ·   what is soulbound isn't known for " + (
                ", ".join(unsure[:4]) + (" and %d more" % (len(unsure) - 4) if len(unsure) > 4 else ""))
        age = self.app.auctions.age(self.whose())
        self.items_tab.footer.configure(text=" · ".join(filter(None, (altdata.coverage(picked), age))) + "   ·   " + counted)

    def find_items(self, _event=None):
        self.notebook.select(self.items_tab.frame)
        self.box.focus_set()
        self.box.select_range(0, "end")
        return "break"
