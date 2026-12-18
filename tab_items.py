"""Items controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altdata
    import theme
    import tkinter as tk
    from altdata import BUCKETS, MAIL_WARN_DAYS
    from collections import defaultdict
    from tkinter import ttk

    # ---- Items ------------------------------------------------------------
    items_tab = app.Table("Items", ("Item", "Character", "Where", "Count", "Each", "Value",
                                "Last seen", "Days left"),
                      (270, 120, 70, 70, 110, 110, 118, 80), {"Count", "Each", "Value", "Last seen", "Days left"})
    items_tab.tree.tag_configure("expiring", foreground=theme.BAD)
    app.add_help(items_tab.frame, None,
             "Every stack in bags, bank and mail (bank only where that character has "
             "opened it), from Altoholic or Syndicator, valued at the last known Auctionator "
             "buyout. Type in Find to filter by name, pick Bags, Bank or Mail to see one "
             "place, and tick Group by item for one row per item with totals. Days left "
             "is how long mail has before it runs out (from DataStore_Mails, counted from "
             "when the mailbox was last opened); under %d days it shows red. Right-click "
             "a row to copy it or open the item." % MAIL_WARN_DAYS)

    search = ttk.Frame(items_tab.frame)
    search.pack(side="top", fill="x", before=items_tab.body)
    ttk.Label(search, text="Find:", padding=(4, 6)).pack(side="left")
    query = tk.StringVar()
    box = ttk.Entry(search, textvariable=query, width=34)
    box.pack(side="left", padx=4)
    ttk.Label(search, text="In:", padding=(12, 6, 4, 6)).pack(side="left")
    where_var = tk.StringVar(value="Everywhere")
    where_box = ttk.Combobox(search, textvariable=where_var, state="readonly", width=11,
                             values=("Everywhere", "Bags", "Bank", "Mail"))
    where_box.pack(side="left")
    group_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(search, text="Group by item", variable=group_var,
                    command=lambda: fill_items()).pack(side="left", padx=(14, 0))

    def mail_days(who, item_id):
        """Fewest days left on that character's mail holding this item."""
        lefts = [l["left"] for l in app.mail.get(who, []) if l["item_id"] == item_id]
        return min(lefts) if lefts else None

    def days_text(left):
        if left is None:
            return ""
        return "<1" if left < 1 else "%d" % int(left)

    def auction_help(_event=None):
        import capabilities
        text = app.detail_window(("auction-help",), "Auctionator", auction_help)
        if text is not None:
            app.rich_text(text, [("Auctionator prices\n", "head"),
                             ("Enable Auctionator, run a full scan at the auction house, then "
                              "log out or /reload and press F5. Last seen is the date of the "
                              "item listing. The newest scan can be later. Items without "
                              "a recorded price are excluded from the subtotal.\n\n", ""),
                             ("Open download page", "link", ("url", capabilities.PAGES["Auctionator"]))])

    price_footer = ttk.Frame(items_tab.frame)
    price_footer.pack(side="bottom", fill="x", before=items_tab.body)
    items_tab.footer.pack_forget()
    ttk.Button(price_footer, text="Auctionator help", command=auction_help).pack(side="right", padx=6)
    items_tab.footer.pack(in_=price_footer, side="left", fill="x", expand=True)
    items_tab.footer.lift()  # The label is a sibling of its new packing frame.
    scan_cache = {}

    def fill_items(*_):
        def seen(i):
            days = (app.market.get(i) or {}).get("days")
            return days[-1][0].isoformat() if days else "-"

        needle = query.get().strip().lower()
        place = where_var.get().lower()
        allowed = set(app.visible())
        items_tab.clear()
        app.item_rows.clear()
        picked = []
        for row in app.items:
            if row["character"] not in allowed:
                continue
            if place in BUCKETS and row["where"] != place:
                continue
            if needle and needle not in row["item"].lower():
                continue
            left = mail_days(row["character"], row.get("id")) if row["where"] == "mail" \
                else None
            picked.append(dict(row, left=left))
        if app.market is not scan_cache.get("source"):
            scan_cache.update(source=app.market, date=max(
                (r["today"] for r in app.market.values() if r.get("today")), default=None))

        if group_var.get():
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
                app.item_rows[items_tab.add(
                    (g["item"], who_text, where, g["count"], altdata.price_text(g["unit"]),
                     altdata.price_text(g["value"]), seen(g.get("id")), days_text(g["left"])),
                    {"Item": g["item"].lower(), "Character": (-len(people), who_text.lower()),
                     "Where": where, "Count": g["count"], "Each": g["unit"], "Last seen": seen(g.get("id")),
                     "Value": g["value"], "Days left": 999 if g["left"] is None else g["left"]},
                    tags=("expiring",) if g["left"] is not None and g["left"] < MAIL_WARN_DAYS
                    else ())] = g["id"]
            counted = "%d items in %d stacks" % (len(rows), len(picked))
        else:
            for row in sorted(picked, key=lambda r: (-(r["value"] or 0), r["item"].lower())):
                left = row["left"]
                app.item_rows[items_tab.add(
                    (row["item"], row["character"], row["where"], row["count"],
                     altdata.price_text(row["unit"]), altdata.price_text(row["value"]), seen(row.get("id")), days_text(left)),
                    {"Item": row["item"].lower(), "Character": row["character"].lower(),
                     "Where": row["where"], "Count": row["count"],
                     "Each": row["unit"], "Last seen": seen(row.get("id")), "Value": row["value"],
                     "Days left": 999 if left is None else left},
                    tags=("expiring",) if left is not None and left < MAIL_WARN_DAYS
                    else ())] = row.get("id")
            counted = "%d of %d stacks" % (len(picked), len(app.items))
        older = sorted({r["character"] for r in picked if "Altoholic" in r.get("source", "")})
        if older:
            names = ", ".join(older[:4]) + (" and %d more" % (len(older) - 4)
                                            if len(older) > 4 else "")
            older = "   ·   Altoholic's copy for %s (Help > Setup check)" % names
        scan = scan_cache["date"]
        stamp = " · Newest scan " + scan.isoformat() if scan else ""
        items_tab.footer.configure(
            text=altdata.coverage(picked) + stamp + "\n" + counted +
            (" matching '%s'" % needle if needle else "") + (older or ""))
        items_tab.resort()

    query.trace_add("write", fill_items)
    where_box.bind("<<ComboboxSelected>>", fill_items)

    def find_items(_event=None):
        notebook.select(items_tab.frame)
        box.focus_set()
        box.select_range(0, "end")
        return "break"
    app.commands.add("find", "Find items", find_items, shortcut="Ctrl+F",
                 keys=("<Control-f>", "<Control-F>"))

    app.tab(notebook, items_tab.frame, "items", fill_items)

    # Interfaces used by the other pages.
    app.items_tab = items_tab
    return fill_items, group_var, items_tab
