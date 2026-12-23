"""Items controls and actions for one Forever Alt Status window."""
import panelpages
import weblinks
import altdata
import theme
import tkinter as tk
from altdata import BUCKETS
from forever_altstatus.saved.mail import MAIL_WARN_DAYS
from collections import defaultdict
from tkinter import ttk


class ItemsTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        self.item_rows = {}
        nav.on_click(self.items_tab, lambda iid: self.item_rows.get(iid) and self.app.panel.open_item(self.item_rows[iid]))
        self.items_tab.context_menu(self.items_menu)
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
        if item in self.app.market:
            more.append(("Show in Market", lambda: self.app.item_links.market(item)))
        return [("Item details", lambda: self.app.panel.open_item(item)), *more,
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_ITEM_PAGE, item))]

    def build(self):
        self._build_controls()
        self._build_publish()

    def _build_controls(self):
        # ---- Items ------------------------------------------------------------
        self.items_tab = self.app.layout.Table("Items", ("Item", "Character", "Where", "Count", "Each", "Value",
                                    "Last seen", "Days left"),
                          (270, 120, 70, 70, 110, 110, 118, 80), {"Count", "Each", "Value", "Last seen", "Days left"})
        self.items_tab.full_names(self.app.tooltip)
        self.items_tab.tree.tag_configure("expiring", foreground=theme.BAD)
        self.app.help.add(self.items_tab.frame, None,
                 "Every stack in bags, bank and mail (bank only where that character has "
                 "opened it), from Altoholic or Syndicator, valued at the last known Auctionator "
                 "buyout. Type in Find to filter by name, pick Bags, Bank or Mail to see one "
                 "place, and tick Group by item for one row per item with totals. Days left "
                 "is how long mail has before it runs out (from DataStore_Mails, counted from "
                 "when the mailbox was last opened); under %d days it shows red. Right-click "
                 "a row to copy it or open the item." % MAIL_WARN_DAYS)

        search = ttk.Frame(self.items_tab.frame)
        search.pack(side="top", fill="x", before=self.items_tab.body)
        ttk.Label(search, text="Find:", padding=(4, 6)).pack(side="left")
        self.query = tk.StringVar()
        self.box = ttk.Entry(search, textvariable=self.query, width=34)
        self.box.pack(side="left", padx=4)
        ttk.Label(search, text="In:", padding=(12, 6, 4, 6)).pack(side="left")
        self.where_var = tk.StringVar(value="Everywhere")
        self.where_box = ttk.Combobox(search, textvariable=self.where_var, state="readonly", width=11,
                                 values=("Everywhere", "Bags", "Bank", "Mail"))
        self.where_box.pack(side="left")
        self.group_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(search, text="Group by item", variable=self.group_var,
                        command=lambda: self.fill_items()).pack(side="left", padx=(14, 0))

        price_footer = ttk.Frame(self.items_tab.frame)
        price_footer.pack(side="bottom", fill="x", before=self.items_tab.body)
        self.items_tab.footer.pack_forget()
        ttk.Button(price_footer, text="Auctionator help", command=self.auction_help).pack(side="right", padx=6)
        self.items_tab.footer.pack(in_=price_footer, side="left", fill="x", expand=True)
        self.items_tab.footer.lift()  # The label is a sibling of its new packing frame.
        self.scan_cache = {}

        self.query.trace_add("write", self.fill_items)

    def _build_publish(self):
        self.where_box.bind("<<ComboboxSelected>>", self.fill_items)

        self.app.commands.add("find", "Find items", self.find_items, shortcut="Ctrl+F",
                     keys=("<Control-f>", "<Control-F>"))

        self.app.tab(self.notebook, self.items_tab.frame, "items", self.fill_items)

        # Interfaces used by the other pages.

    def mail_days(self, who, item_id):
        """Fewest days left on that character's mail holding this item."""
        lefts = [l["left"] for l in self.app.mail.get(who, []) if l["item_id"] == item_id]
        return min(lefts) if lefts else None

    def days_text(self, left):
        if left is None:
            return ""
        return "<1" if left < 1 else "%d" % int(left)

    def auction_help(self, _event=None):
        import capabilities
        text = self.app.panel.detail_window(("auction-help",), "Auctionator", self.auction_help, after=panelpages.keep)
        if text is not None:
            self.app.panel.rich_text(text, [("Auctionator prices\n", "head"),
                             ("Enable Auctionator, run a full scan at the auction house, then "
                              "log out or /reload and press F5. Last seen is the date of the "
                              "item listing. The newest scan can be later. Items without "
                              "a recorded price are excluded from the subtotal.\n\n", ""),
                             ("Open download page", "link", ("url", capabilities.PAGES["Auctionator"]))])

    def fill_items(self, *_):
        def seen(i):
            days = (self.app.market.get(i) or {}).get("days")
            return days[-1][0].isoformat() if days else "-"

        needle = self.query.get().strip().lower()
        place = self.where_var.get().lower()
        allowed = set(self.app.who.visible())
        self.items_tab.clear()
        self.item_rows.clear()
        picked = []
        for row in self.app.items:
            if row["character"] not in allowed:
                continue
            if place in BUCKETS and row["where"] != place:
                continue
            if needle and needle not in row["item"].lower():
                continue
            left = self.mail_days(row["character"], row.get("id")) if row["where"] == "mail" \
                else None
            picked.append(dict(row, left=left))
        if self.app.market is not self.scan_cache.get("source"):
            self.scan_cache.update(source=self.app.market, date=max(
                (r["today"] for r in self.app.market.values() if r.get("today")), default=None))

        if self.group_var.get():
            groups = {}
            for r in picked:
                g = groups.setdefault(r.get("id") or r["item"], {
                    "item": r["item"], "id": r.get("id"), "unit": r["unit"], "count": 0,
                    "value": None, "who": defaultdict(int), "where": set(), "left": None})
                g["count"] += r["count"]
                if r["value"] is not None:
                    g["value"] = (g["value"] or 0) + r["value"]
                    g["unit"] = r["unit"]
                g["who"][r["character"]] += r["count"]
                g["where"].add(r["where"])
                if r["left"] is not None:
                    g["left"] = r["left"] if g["left"] is None else min(g["left"], r["left"])
            rows = sorted(groups.values(), key=lambda g: (-(g["value"] or 0), g["item"].lower()))
            for g in rows:
                people = sorted(g["who"].items(), key=lambda kv: -kv[1])
                who_text = people[0][0] if len(people) == 1 else \
                    ", ".join("%s %d" % kv for kv in people)
                where = ", ".join(b for b in BUCKETS if b in g["where"])
                self.item_rows[self.items_tab.add(
                    (g["item"], who_text, where, g["count"], altdata.price_text(g["unit"]),
                     altdata.price_text(g["value"]), seen(g.get("id")), self.days_text(g["left"])),
                    {"Item": g["item"].lower(), "Character": (-len(people), who_text.lower()),
                     "Where": where, "Count": g["count"], "Each": g["unit"], "Last seen": seen(g.get("id")),
                     "Value": g["value"], "Days left": 999 if g["left"] is None else g["left"]},
                    tags=("expiring",) if g["left"] is not None and g["left"] < MAIL_WARN_DAYS
                    else ())] = g["id"]
            counted = "%d items in %d stacks" % (len(rows), len(picked))
        else:
            for row in sorted(picked, key=lambda r: (-(r["value"] or 0), r["item"].lower())):
                left = row["left"]
                self.item_rows[self.items_tab.add(
                    (row["item"], row["character"], row["where"], row["count"],
                     altdata.price_text(row["unit"]), altdata.price_text(row["value"]), seen(row.get("id")), self.days_text(left)),
                    {"Item": row["item"].lower(), "Character": row["character"].lower(),
                     "Where": row["where"], "Count": row["count"],
                     "Each": row["unit"], "Last seen": seen(row.get("id")), "Value": row["value"],
                     "Days left": 999 if left is None else left},
                    tags=("expiring",) if left is not None and left < MAIL_WARN_DAYS
                    else ())] = row.get("id")
            counted = "%d of %d stacks" % (len(picked), len(self.app.items))
        older = sorted({r["character"] for r in picked if "Altoholic" in r.get("source", "")})
        if older:
            names = ", ".join(older[:4]) + (" and %d more" % (len(older) - 4)
                                            if len(older) > 4 else "")
            older = "   ·   Altoholic's copy for %s (Help > Setup check)" % names
        scan = self.scan_cache["date"]
        stamp = " · Newest scan " + scan.isoformat() if scan else ""
        self.items_tab.footer.configure(
            text=altdata.coverage(picked) + stamp + "\n" + counted +
            (" matching '%s'" % needle if needle else "") + (older or ""))
        self.items_tab.resort()

    def find_items(self, _event=None):
        self.notebook.select(self.items_tab.frame)
        self.box.focus_set()
        self.box.select_range(0, "end")
        return "break"
