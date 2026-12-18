"""Market controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altdata
    import errlog
    import os
    import skillup
    import theme
    import tkinter as tk
    from altgui import FOREVER_GG_ITEM, Image, ImageTk, WOWHEAD_ITEM_PAGE, gearplan
    from collections import defaultdict
    from tkinter import ttk

    # ---- Market -----------------------------------------------------------
    # What Auctionator's scans say: which crafts make money, what's worth
    # selling, and how one item's price has moved.
    market_frame = ttk.Frame(notebook)
    notebook.add(market_frame, text="Market")
    app.add_help(market_frame, None,
             "Prices come from Auctionator's scans at the auction house. One scan can "
             "catch an odd price, so this tab goes by each item's usual price: the middle "
             "of its cheapest listings over the last week of scans. Scan more often for "
             "fresher numbers.")
    app.add_help(market_frame, "Crafting profit",
             "Everything your shown characters can make that sells at the auction house. "
             "Find matches the item, recipe, profession, how to learn it and who makes "
             "it; every word typed must match (try: tailoring vendor). "
             "Sells for is one craft at its usual price, less the 5% the auction house "
             "keeps. Reagents cost what a vendor charges where a vendor sells them (seen "
             "with the Forever Alt Status addon), otherwise their usual price; ? means "
             "a reagent has no price. Made by lists who knows it, each name in its "
             "skill-up colour (orange, yellow, green or grey), and who could learn it "
             "now. Recipes nobody has yet are in italics, with How to learn from "
             "SkillUp Forever and AtlasLoot (trainer unless a recipe item teaches it, "
             "? where neither says for a Forever recipe); untick "
             "Recipes they could learn to hide them. Look it up on wow-forever.gg "
             "(under the table, or right-click a row) opens the item on that site, which "
             "says where Forever's own recipes come from. Where Questie knows, How to "
             "learn says who sells or drops a recipe item and where. Hover over Item, "
             "Profession or How to learn for the item, the recipe with your characters' "
             "skill in that profession, or the recipe (View > Settings turns these off).")
    app.add_help(market_frame, "Selling",
             "What your shown characters hold in bags, bank and mail that has an auction "
             "price, most valuable first, at the usual price. Listed is how many were up "
             "for sale at the last scan; 7-day compares the last scan's price with the "
             "week before it, so a big number may just be one odd scan.")
    app.add_help(market_frame, "Below sell-to-vendor price",
             "Items listed on the auction house, at the last scan, for less than a vendor "
             "pays for them: buy them and sell them to any vendor. These rows have a "
             "green background, and so do rows in Crafting profit and Selling whose "
             "cheapest listing is below what a vendor pays. What a vendor pays comes from "
             "the Wowhead tooltips the window has fetched (hover items, or Data > Fetch "
             "icons and tooltips, to learn more). The last scan's cheapest listing may be "
             "a single item, and the deal may have gone since.")
    app.add_help(market_frame, "Below buy-from-vendor price",
             "Items a vendor sells that are listed on the auction house, at the last "
             "scan, for less than the vendor charges: if you need one, buy it there "
             "rather than from the vendor. Saving each is the vendor's price less the "
             "cheapest listing. Vendor prices are only known for vendors visited with the "
             "Forever Alt Status addon; Vendor says which vendor and where.")
    app.add_help(market_frame, "Above vendor price",
             "Items a vendor sells that usually sell on the auction house for well over "
             "the vendor's price: buy them from the vendor and sell them at the auction "
             "house. Profit each is the usual price less the auction house's 5% cut and "
             "the vendor's price (the deposit isn't counted, as a sale returns it). An "
             "item shows when its usual price is at least the markup above the vendor's "
             "and the profit is at least the amount set in View > Settings, so cheap "
             "items with a big ratio but a tiny gain stay out. Vendor prices are only "
             "known for vendors visited with the Forever Alt Status addon; tick Vendor "
             "items with no price yet to also list (in grey) items Questie says a vendor "
             "sells that are worth at least the minimum profit at the auction house, "
             "so you know which vendors to visit. Where says which vendor and zone. "
             "Auctionator records listings, not sales, so Selling? only describes how the "
             "listings changed over the last week of scans: no movement when the cheapest "
             "price is exactly the same in every scan (the same listing still sitting "
             "there, often an overpriced one nobody buys), listings move when the cheapest "
             "price changes in most scans and the count listed drops, some movement in "
             "between, ? with fewer than three scans. "
             "It's a hint (partial scans and reposts move the numbers too) and gets "
             "better the more often you scan. Rows that seem to sell are green. Hide "
             "white items leaves out common (white) items.")
    app.add_help(market_frame, "Price history",
             "Click a row (or type a name in Find) for that item's price over the days "
             "Auctionator scanned it: the gold line is each day's cheapest listing, the "
             "grey bars how many were listed.")

    market_bar = ttk.Frame(market_frame)
    market_bar.pack(side="top", fill="x")
    ttk.Label(market_bar, text="Show:", padding=(4, 6)).pack(side="left")
    market_view = tk.StringVar(value="Crafting profit")
    market_box = ttk.Combobox(market_bar, textvariable=market_view, state="readonly",
                              width=26, values=("Crafting profit", "Selling",
                                                "Below sell-to-vendor price",
                                                "Below buy-from-vendor price",
                                                "Above vendor price"))
    market_box.pack(side="left")
    ttk.Label(market_bar, text="Find:", padding=(14, 6, 4, 6)).pack(side="left")
    market_query = tk.StringVar()
    ttk.Entry(market_bar, textvariable=market_query, width=30).pack(side="left")
    market_profitable = tk.BooleanVar(value=False)
    market_tick = ttk.Checkbutton(market_bar, text="Only profitable",
                                  variable=market_profitable,
                                  command=lambda: fill_market())
    market_tick.pack(side="left", padx=(14, 0))
    market_learn = tk.BooleanVar(value=True)
    market_learn_tick = ttk.Checkbutton(market_bar, text="Recipes they could learn",
                                        variable=market_learn,
                                        command=lambda: fill_market())
    market_learn_tick.pack(side="left", padx=(14, 0))
    market_unpriced = tk.BooleanVar(value=False)
    market_hide_white = tk.BooleanVar(value=bool(app.settings.get("flip_hide_white", False)))

    def toggle_hide_white():
        app.settings["flip_hide_white"] = bool(market_hide_white.get())
        app.persist_settings()
        fill_market()
    market_white_tick = ttk.Checkbutton(market_bar, text="Hide white items",
                                        variable=market_hide_white,
                                        command=toggle_hide_white)
    market_unpriced_tick = ttk.Checkbutton(market_bar, text="Vendor items with no price yet",
                                           variable=market_unpriced,
                                           command=lambda: fill_market())

    market_split = ttk.PanedWindow(market_frame, orient="vertical")
    app.remember_split("market", market_split)
    market_split.pack(fill="both", expand=True)
    CRAFT_COLUMNS = (("Item", "Profession", "Made by", "How to learn", "Sells for",
                      "Reagents", "Profit", "Listed", "7-day"),
                     (230, 100, 230, 100, 85, 85, 85, 65, 60),
                     {"Sells for", "Reagents", "Profit", "Listed", "7-day"})
    SELL_COLUMNS = (("Item", "Count", "Held by", "Each", "Total", "Last scan",
                     "Vendor pays", "Listed", "7-day"),
                    (250, 60, 200, 90, 100, 90, 90, 70, 70),
                    {"Count", "Each", "Total", "Last scan", "Vendor pays", "Listed",
                     "7-day"})
    ABOVE_COLUMNS = (("Item", "Vendor charges", "Usual price", "Profit each", "Markup",
                      "Listed", "Selling?", "Where"),
                     (240, 105, 90, 90, 75, 65, 75, 330),
                     {"Vendor charges", "Usual price", "Profit each", "Markup", "Listed"})
    CHEAPER_COLUMNS = (("Item", "Last scan", "Vendor charges", "Saving each", "Listed",
                        "Vendor"),
                       (260, 90, 105, 95, 70, 330),
                       {"Last scan", "Vendor charges", "Saving each", "Listed"})
    BELOW_COLUMNS = (("Item", "Last scan", "Vendor pays", "Gain each", "Listed"),
                     (300, 100, 100, 100, 80),
                     {"Last scan", "Vendor pays", "Gain each", "Listed"})

    def sell_prices():
        """What a vendor pays for each item, from the cached Wowhead tooltips
        (worked out again only when the cache grows)."""
        cache = app.art["cache"] or {}
        if app.planner.get("sell_size") != len(cache):
            app.planner["sell_prices"] = altdata.vendor_sell_prices(cache)
            app.planner["sell_size"] = len(cache)
        return app.planner.get("sell_prices") or {}

    def under_vendor(item_id):
        """True when the last scan's cheapest listing is below what a vendor pays."""
        record = app.market.get(item_id) or {}
        pays = sell_prices().get(item_id)
        return bool(pays and record.get("m") is not None and record["m"] < pays)

    def any_name(item_id):
        name = market_name(item_id)
        if name.startswith("item "):
            name = ((app.art["cache"] or {}).get(str(item_id)) or {}).get("name") or name
        return name
    # With Pillow, Made by moves into the tree column as a small picture of the
    # names, each in its skill-up colour (a table cell holds only one colour).
    if ImageTk:
        CRAFT_COLUMNS = tuple(
            tuple(v for c, v in zip(CRAFT_COLUMNS[0], part) if c != "Made by")
            for part in CRAFT_COLUMNS[:2]) + (CRAFT_COLUMNS[2],)
    market_tab = app.Table("Market", *CRAFT_COLUMNS, parent=market_split)
    market_tab.tree.tag_configure("loss", foreground=theme.BAD)
    market_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    market_tab.tree.tag_configure("learnable", font=theme.font(0, False, True))
    market_tab.tree.tag_configure("cheap", background=theme.CHEAP_BG)
    market_tab.solid_tags.add("cheap")
    market_tab.tree.tag_configure("unpriced", foreground=theme.DIM)
    market_split.add(market_tab.frame, weight=3)

    chart_box = ttk.Frame(market_split)
    market_split.add(chart_box, weight=2)
    chart_title = ttk.Label(chart_box, anchor="w", padding=(4, 6, 4, 0),
                            font=theme.font(1, True))
    chart_title.pack(side="top", fill="x")
    chart_who = tk.Text(chart_box, height=1, background=theme.BG, foreground=theme.TEXT,
                        borderwidth=0, highlightthickness=0, font=theme.font(-1),
                        wrap="word", padx=4, cursor="arrow")
    for value, colour in theme.DIFFICULTY.items():
        chart_who.tag_configure("c%d" % value, foreground=colour)
    chart_who.tag_configure("label", foreground=theme.DIM)
    chart_who.tag_configure("link", foreground=theme.LINK, underline=True)

    def open_forever_gg(_event=None):
        import webbrowser
        if chart_state["item"]:
            webbrowser.open(FOREVER_GG_ITEM % chart_state["item"])
    chart_who.tag_bind("link", "<Button-1>", open_forever_gg)
    chart_who.tag_bind("link", "<Enter>", lambda e: chart_who.configure(cursor="hand2"))
    chart_who.tag_bind("link", "<Leave>", lambda e: chart_who.configure(cursor="arrow"))
    chart_note = ttk.Label(chart_box, anchor="w", padding=(4, 0, 4, 4),
                           style="Small.TLabel", justify="left")
    chart_note.pack(side="top", fill="x")
    chart_note.bind("<Configure>", lambda e: chart_note.configure(
        wraplength=max(200, e.width - 12)))
    chart = tk.Canvas(chart_box, background=theme.PANEL, highlightthickness=0,
                      height=app.px(170))
    chart.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

    market_rows = {}                     # table row -> (itemID, crafting row or None)
    market_tips_var = tk.BooleanVar(value=bool(app.settings.get("market_tooltips", True)))
    chart_state = {"item": None, "craft": None}

    def market_name(item_id):
        names = dict(app.item_names)
        names.update({r["id"]: r["item"] for r in app.items if r.get("id")})
        return names.get(item_id) or "item %d" % item_id

    COLOUR_WORD = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}
    name_pictures = {}                   # (parts, size) -> PhotoImage
    picture_font = {}

    def names_font():
        """A TrueType font for drawing names, at the window's text size."""
        from PIL import ImageFont
        size = max(8, int(round(theme.SIZE * float(app.root.tk.call("tk", "scaling")))))
        if size not in picture_font:
            windows = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            for path in (os.path.join(windows, "segoeui.ttf"),
                         os.path.join(windows, "arial.ttf"),
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                         "/Library/Fonts/Arial.ttf"):
                try:
                    picture_font[size] = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
            else:
                picture_font[size] = ImageFont.load_default()
        return picture_font[size]

    def names_picture(row):
        """Made by as a picture: each name in its skill-up colour, then who
        could learn it (dimmed label). None without Pillow."""
        if not ImageTk:
            return None
        from PIL import ImageDraw
        parts = []
        for n, (who, colour) in enumerate(by_colour(row["makers"])):
            parts.append(((", " if n else "") + who, theme.DIFFICULTY.get(colour, theme.TEXT)))
        if row.get("learners"):
            parts.append((("   " if parts else "") + "could learn: ", theme.FAINT))
            for n, (who, colour) in enumerate(by_colour(row["learners"])):
                parts.append(((", " if n else "") + who,
                              theme.DIFFICULTY.get(colour, theme.TEXT)))
        # Kept inside the Made by column (the picture would spill over Item):
        # names that don't fit end in "...", and the tooltip lists them all.
        try:
            limit = int(market_tab.tree.column("#0", "width")) - app.px(26)
        except tk.TclError:
            limit = app.px(214)
        limit = max(limit, app.px(40))
        key = (tuple(parts), theme.SIZE, limit)
        if key not in name_pictures:
            font = names_font()
            dots = "\u2026"
            full = sum(font.getlength(text) for text, _ in parts)
            height = theme.row_height() - 2
            picture = Image.new("RGBA", (int(min(full, limit)) + 4, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(picture)
            x = 0.0
            room = limit - (font.getlength(dots) if full > limit else 0)
            for text, colour in parts:
                if full > limit and x + font.getlength(text) > room:
                    while text and x + font.getlength(text) > room:
                        text = text[:-1]
                    draw.text((x, height / 2), text.rstrip(", ") + dots, font=font,
                              fill=colour, anchor="lm")
                    break
                draw.text((x, height / 2), text, font=font, fill=colour, anchor="lm")
                x += font.getlength(text)
            name_pictures[key] = ImageTk.PhotoImage(picture)
        return name_pictures[key]

    def by_colour(people):
        return sorted(people, key=lambda p: (p[1] if p[1] is not None else 9, p[0].lower()))

    def people_text(row):
        """Made by: "Bram (orange), Ada (grey)", then who could learn it."""
        def named(people):
            return ", ".join("%s (%s)" % (w, COLOUR_WORD[c]) if c in COLOUR_WORD else w
                             for w, c in by_colour(people))
        bits = [named(row["makers"])] if row["makers"] else []
        if row.get("learners"):
            bits.append("could learn: " + named(row["learners"]))
        return "; ".join(bits)

    # Where recipe items come from, from QuestieDB (vendors with where they
    # stand, drops, chests, quests): read once, the first time it's wanted.
    recipe_places = {"db": None, "zones": {}, "tried": False, "cache": {}}

    def questie_db():
        if app.planner.get("obj") is not None:
            return app.planner["obj"].db, app.planner["obj"].zones
        if not recipe_places["tried"] and gearplan:
            recipe_places["tried"] = True
            try:
                recipe_places["db"] = gearplan.QuestieDB(app.sv_dir)
                recipe_places["zones"] = gearplan.zone_names(app.sv_dir)
            except Exception:             # Questie not installed, unreadable file
                errlog.note()
        return recipe_places["db"], recipe_places["zones"]

    FACTION_WORD = {"A": "Alliance", "H": "Horde"}

    def item_where(item_id):
        """(kind, [lines]) for how to get an item: kind is "vendor", "drop",
        "object", "quest" or None; lines say who sells or drops it and where."""
        if item_id in recipe_places["cache"]:
            return recipe_places["cache"][item_id]
        try:
            result = find_where(item_id)
        except Exception:                 # odd data in Questie: just say nothing
            errlog.note()
            result = (None, [])
        recipe_places["cache"][item_id] = result
        return result

    def find_where(item_id):
        db, zones = questie_db()
        kind, lines = None, []
        if db is not None:
            found = db.item_sources(item_id)

            def place(npc_id):
                spots = []
                for zone, x, y in db.npc_places(npc_id):
                    name = zones.get(zone, "")
                    if name and x is not None:
                        name += " %.1f, %.1f" % (x, y)
                    if name:
                        spots.append(name)
                return "; ".join(spots)

            def npc_text(npc_id, where=True):
                npc = db.npc(npc_id)
                text = npc.get(1) or "NPC %d" % npc_id
                side = FACTION_WORD.get(npc.get(13))
                if side:
                    text += " (%s)" % side
                spot = place(npc_id) if where else ""
                return text + (", " + spot if spot else "")

            def few(names, most=3):
                names = list(dict.fromkeys(names))
                more = len(names) - most
                return ", ".join(names[:most]) + (" and %d more" % more if more > 0 else "")

            if found.get("vendors"):
                kind = "vendor"
                # Vendors your characters' side can use come first.
                horde = [(app.by_name.get(w) or {}).get("race") in gearplan.HORDE_RACES
                         for w in app.visible()]
                side = "H" if horde and sum(horde) * 2 > len(horde) else "A"
                vendors = sorted(found["vendors"],
                                 key=lambda n: side not in (db.npc(n).get(13) or side))
                lines += ["Sold by " + npc_text(n) for n in vendors[:4]]
                if len(found["vendors"]) > 4:
                    lines.append("  and %d more vendors" % (len(found["vendors"]) - 4))
            if found.get("quests"):
                kind = kind or "quest"
                for quest_id in found["quests"][:3]:
                    quest = db.quest(quest_id) or {}
                    text = "Reward from the quest %s" % (quest.get("name") or quest_id)
                    if quest.get("level"):
                        text += " (level %d)" % quest["level"]
                    start = db.starters(quest_id)
                    givers = start[0] if isinstance(start, list) and start and \
                        isinstance(start[0], list) else []
                    if givers:
                        text += ", from " + npc_text(givers[0])
                    lines.append(text)
            if found.get("drops"):
                kind = kind or "drop"
                drops = found["drops"]
                lines.append("Drops from " + (npc_text(drops[0]) if len(drops) == 1 else
                                              few([npc_text(n, False) for n in drops])))
            if found.get("objects"):
                kind = kind or "object"
                lines.append("Found in " + few(
                    [db.object_name(o) or "object %d" % o for o in found["objects"]]))
        return kind, lines

    def learn_text(row):
        source = row.get("source") or ""
        # Questie's database (Forever's) wins over Skillet's older recipe
        # lists, which call quest rewards and vendor items "world drops".
        if source not in ("trainer", "unknown") and row.get("recipe_item"):
            source = {"vendor": "vendor", "drop": "drop", "object": "world drop",
                      "quest": "quest"}.get(item_where(row["recipe_item"])[0], source)
        return {"sold by a vendor": "vendor", "found in the world": "world drop",
                "drops": "drop", "quest reward": "quest",
                "a recipe item": "recipe item", "unknown": "?"}.get(source, source)

    def change_text(fraction):
        if fraction is None:
            return ""
        return "%+d%%" % round(fraction * 100)

    def matches(*texts):
        """Every word typed in Find appears somewhere in these texts (item,
        recipe, profession, how to learn, who makes or could learn it)."""
        words = market_query.get().lower().split()
        haystack = " ".join(t for t in texts if t).lower()
        return all(word in haystack for word in words)

    def fill_market(*_):
        crafting = market_view.get() == "Crafting profit"
        below = market_view.get() == "Below sell-to-vendor price"
        cheaper = market_view.get() == "Below buy-from-vendor price"
        above = market_view.get() == "Above vendor price"
        columns = CRAFT_COLUMNS if crafting else BELOW_COLUMNS if below else \
            CHEAPER_COLUMNS if cheaper else ABOVE_COLUMNS if above else SELL_COLUMNS
        if market_tab.columns != columns[0]:
            market_tab.set_columns(*columns)
        if crafting and ImageTk:
            market_tab.tree.configure(show=("tree", "headings"))
            market_tab.tree.heading("#0", text="Made by", anchor="w",
                                    command=lambda: market_tab.sort("Made by"))
            market_tab.tree.column("#0", width=app.px(240), stretch=False, minwidth=app.px(80))
        else:
            market_tab.tree.configure(show="headings")
        if crafting:
            market_tick.pack(side="left", padx=(14, 0))
            market_learn_tick.pack(side="left", padx=(14, 0))
        else:
            market_tick.pack_forget()
            market_learn_tick.pack_forget()
        if above:
            market_unpriced_tick.pack(side="left", padx=(14, 0))
            market_white_tick.pack(side="left", padx=(14, 0))
        else:
            market_unpriced_tick.pack_forget()
            market_white_tick.pack_forget()
        needle = market_query.get().strip().lower()
        allowed = set(app.visible())
        market_tab.clear()
        market_rows.clear()
        if crafting:
            mine = {who: profs for who, profs in app.recipes.items() if who in allowed}
            rows = altdata.crafting_profit(
                mine, app.market, app.vendor_ids, app.vendor_prices,
                app.catalog if market_learn.get() else None,
                {who: app.prof_rows.get(who, {}) for who in allowed})
            shown_rows = 0
            for row in rows:
                name = market_name(row["item"])
                if name.startswith("item ") and row["recipe"]:
                    name = row["recipe"]
                if needle and not matches(
                        name, row["recipe"], row["profession"], learn_text(row),
                        *[who for who, _ in row["makers"] + row.get("learners", [])]):
                    continue
                if market_profitable.get() and not (row["profit"] or 0) > 0:
                    continue
                record = app.market.get(row["item"]) or {}
                days = record.get("days") or []
                who_text = people_text(row)
                listed = days[-1][3] if days and days[-1][3] is not None else None
                change = altdata.price_change(days)
                profit = row["profit"]
                label = name + (" (x%d)" % row["made"] if row["made"] > 1 else "")
                if row.get("variant"):
                    label += " · " + row["variant"]
                learn = "" if row["makers"] else learn_text(row)
                tags = ("loss",) if profit is not None and profit < 0 else \
                    ("gain",) if profit else ()
                if not row["makers"]:
                    tags += ("learnable",)
                if under_vendor(row["item"]):
                    tags += ("cheap",)
                cells = (label, row["profession"], who_text, learn, altdata.price_text(row["sells"]),
                         "?" if row["cost"] is None else altdata.price_text(row["cost"]),
                         "?" if profit is None else
                         ("-" + altdata.price_text(-profit) if profit < 0 else altdata.price_text(profit)),
                         "" if listed is None else format(listed, ","), change_text(change))
                picture = names_picture(row)
                if picture:
                    cells = cells[:2] + cells[3:]
                iid = market_tab.add(
                    cells,
                    {"Item": label.lower(), "Profession": row["profession"].lower(),
                     "Made by": (not row["makers"], who_text.lower()),
                     "How to learn": learn, "Sells for": row["sells"],
                     "Reagents": row["cost"] if row["cost"] is not None else 1e12,
                     "Profit": profit if profit is not None else -1e12,
                     "Listed": listed or 0, "7-day": change if change is not None else -9},
                    tags=tags)
                if picture:
                    market_tab.tree.item(iid, image=picture)
                market_rows[iid] = (row["item"], row)
                shown_rows += 1
            good = sum(1 for r in rows if (r["profit"] or 0) > 0)
            known = sum(1 for r in rows if r["makers"])
            market_tab.footer.configure(
                text="%d of %d items with an auction price (%d known, %d could be "
                     "learned)   ·   %d make a profit" % (
                         shown_rows, len(rows), known, len(rows) - known, good))
        elif above:
            fill_above(needle)
        elif cheaper:
            for r in altdata.cheaper_than_vendor(app.market, app.vendor_prices):
                name = any_name(r["item"])
                where = vendor_where(r["item"])
                if needle and not matches(name, where):
                    continue
                days = (app.market.get(r["item"]) or {}).get("days") or []
                listed = days[-1][3] if days and days[-1][3] is not None else None
                market_rows[market_tab.add(
                    (name, altdata.price_text(r["ah"]), altdata.price_text(r["charges"]), altdata.price_text(r["saving"]),
                     "" if listed is None else format(listed, ","), where),
                    {"Item": name.lower(), "Last scan": r["ah"],
                     "Vendor charges": r["charges"], "Saving each": r["saving"],
                     "Listed": listed or 0, "Vendor": where.lower()})] = (r["item"], None)
            market_tab.footer.configure(
                text="%d items listed at the last scan for less than a vendor charges: "
                     "if you need one, buy it at the auction house   ·   vendor prices "
                     "known for %d items (vendors visited with the Forever Alt Status "
                     "addon)" % (len(market_rows), len(app.vendor_prices)))
        elif below:
            found = altdata.below_vendor(app.market, sell_prices())
            for r in found:
                name = any_name(r["item"])
                if needle and not matches(name):
                    continue
                days = (app.market.get(r["item"]) or {}).get("days") or []
                listed = days[-1][3] if days and days[-1][3] is not None else None
                market_rows[market_tab.add(
                    (name, altdata.price_text(r["ah"]), altdata.price_text(r["pays"]), altdata.price_text(r["gain"]),
                     "" if listed is None else format(listed, ",")),
                    {"Item": name.lower(), "Last scan": r["ah"], "Vendor pays": r["pays"],
                     "Gain each": r["gain"], "Listed": listed or 0},
                    tags=("cheap",))] = (r["item"], None)
            market_tab.footer.configure(
                text="%d items listed at the last scan for less than a vendor pays for "
                     "them   ·   what a vendor pays is known for %d items (those whose "
                     "Wowhead tooltip has been fetched)" % (
                         len(market_rows), len(sell_prices())))
        else:
            held, left_bound, unverified, unpriced = {}, 0, 0, 0
            for r in app.items:
                item_id = r.get("id")
                if r["character"] not in allowed or not item_id:
                    continue
                if needle and not matches(r["item"], r["character"]):
                    continue
                # Soulbound copies can't be sold on the auction house; copies
                # whose binding isn't recorded are shown apart, not counted.
                unknown = r.get("unknown", r["count"] if r.get("bound") is None else 0)
                bound = r.get("bound") or 0
                free = r["count"] - bound - unknown
                left_bound += bound
                unverified += unknown
                if free <= 0 and not unknown:
                    continue
                if item_id not in app.market:
                    unpriced += 1
                    continue
                h = held.setdefault(item_id, {"name": r["item"], "count": 0, "unknown": 0,
                                              "who": defaultdict(int)})
                h["count"] += max(0, free)
                h["unknown"] += unknown
                h["who"][r["character"]] += max(0, free) + unknown
            total = 0
            for item_id, h in held.items():
                record = app.market[item_id]
                days = record.get("days") or []
                each = altdata.usual_price(record)
                value = each * h["count"]
                total += value
                people = sorted(h["who"].items(), key=lambda kv: -kv[1])
                who_text = people[0][0] if len(people) == 1 else \
                    ", ".join("%s %d" % kv for kv in people)
                listed = days[-1][3] if days and days[-1][3] is not None else None
                change = altdata.price_change(days)
                pays = sell_prices().get(item_id)
                count_text = "%d" % h["count"] + (" +%d?" % h["unknown"] if h["unknown"]
                                                   else "")
                market_rows[market_tab.add(
                    (h["name"], count_text, who_text, altdata.price_text(each), altdata.price_text(value),
                     altdata.price_text(record["m"]), altdata.price_text(pays) if pays else "",
                     "" if listed is None else format(listed, ","),
                     change_text(change)),
                    {"Item": h["name"].lower(), "Count": h["count"],
                     "Held by": who_text.lower(), "Each": each, "Total": value,
                     "Last scan": record["m"], "Vendor pays": pays or 0,
                     "Listed": listed or 0,
                     "7-day": change if change is not None else -9},
                    tags=("cheap",) if under_vendor(item_id) else ())] = (item_id, None)
            market_tab.footer.configure(
                text=("%d stacks unpriced · " % unpriced if unpriced else "") +
                     "%d items with an auction price   ·   %s at their usual "
                     "prices (before the 5%% cut)%s" % (
                         len(held), altdata.price_text(total if held else None),
                         ("   ·   %d soulbound left out" % left_bound if left_bound else "")
                         + ("   ·   +N? = copies whose binding isn't recorded (Altoholic's "
                            "copy), not counted in the totals" if unverified else "")))
        if market_tab.last_sort:
            market_tab.resort()
        else:                                 # best first
            best = "Profit" if crafting else "Gain each" if below else \
                "Saving each" if cheaper else "Profit each" if above else "Total"
            market_tab.descending[best] = True
            market_tab.sort(best, toggle=False)
        # Nothing in the list matches what was typed: chart the item by name.
        if needle and not market_rows:
            for item_id in app.market:
                if needle in market_name(item_id).lower():
                    show_chart(item_id)
                    break
        elif chart_state["item"] is None and market_rows:
            first = market_tab.tree.get_children("")
            if first:
                show_chart(*market_rows[first[0]])
        else:
            draw_chart()

    SELLING_ORDER = {"yes": 3, "slowly": 2, "no sign": 1}
    SELLING_WORDS = {"yes": "listings move", "slowly": "some movement",
                     "no sign": "no movement"}

    def flip_limits():
        """(markup as a fraction, minimum profit in copper) from the settings."""
        try:
            markup = max(0.0, float(app.settings.get("flip_markup", 100))) / 100
        except (TypeError, ValueError):
            markup = 1.0
        try:
            profit = max(0.0, float(app.settings.get("flip_min_profit", 10))) * 100
        except (TypeError, ValueError):
            profit = 1000
        return markup, profit

    def vendor_where(item_id):
        """Which vendor sells it and where: the one the addon saw, else the
        first vendor Questie names (your characters' side first)."""
        seen = app.vendor_seen.get(item_id)
        if seen:
            return "%s, %s" % seen if seen[1] else seen[0]
        kind, lines = item_where(item_id)
        if kind == "vendor" and lines:
            return lines[0].replace("Sold by ", "", 1)
        return ""

    def fill_above(needle):
        markup, min_profit = flip_limits()
        found = altdata.above_vendor(app.market, app.vendor_prices, markup, min_profit)

        def listed_of(item_id):
            days = (app.market.get(item_id) or {}).get("days") or []
            return days[-1][3] if days and days[-1][3] is not None else None

        def white(item_id):
            return market_hide_white.get() and \
                ((app.art["cache"] or {}).get(str(item_id)) or {}).get("quality") == 1

        def selling(item_id):
            word, _scans = altdata.turnover((app.market.get(item_id) or {}).get("days") or [])
            return SELLING_WORDS.get(word, "?"), SELLING_ORDER.get(word, 0)

        hidden = 0
        for r in found:
            if white(r["item"]):
                hidden += 1
                continue
            name = any_name(r["item"])
            where = vendor_where(r["item"])
            if needle and not matches(name, where):
                continue
            listed = listed_of(r["item"])
            sold, order = selling(r["item"])
            market_rows[market_tab.add(
                (name, altdata.price_text(r["charges"]), altdata.price_text(r["sells"]), altdata.price_text(r["profit"]),
                 "%d%%" % round(r["markup"] * 100),
                 "" if listed is None else format(listed, ","), sold, where),
                {"Item": name.lower(), "Vendor charges": r["charges"],
                 "Usual price": r["sells"], "Profit each": r["profit"],
                 "Markup": r["markup"], "Listed": listed or 0, "Selling?": order,
                 "Where": where.lower()},
                tags=("gain",) if order >= 2 else ())] = (r["item"], None)
        unpriced = 0
        if market_unpriced.get():
            db, _zones = questie_db()
            if db is not None:
                for item_id, record in app.market.items():
                    if item_id in app.vendor_prices or white(item_id):
                        continue
                    sells = altdata.usual_price(record)
                    if not sells or sells * (1 - altdata.AH_CUT) < min_profit:
                        continue
                    # Most vendors charge about four times what they pay, so
                    # skip items whose likely price already rules them out.
                    pays = sell_prices().get(item_id)
                    if pays and (sells / (4 * pays) - 1 < markup or
                                 sells * (1 - altdata.AH_CUT) - 4 * pays < min_profit):
                        continue
                    try:
                        if not db.item_sources(item_id).get("vendors"):
                            continue
                    except Exception:
                        continue
                    name = any_name(item_id)
                    where = vendor_where(item_id)
                    if needle and not matches(name, where):
                        continue
                    listed = listed_of(item_id)
                    sold, order = selling(item_id)
                    unpriced += 1
                    market_rows[market_tab.add(
                        (name, "?", altdata.price_text(sells), "?", "?",
                         "" if listed is None else format(listed, ","), sold, where),
                        {"Item": name.lower(), "Vendor charges": 0, "Usual price": sells,
                         "Profit each": sells - 1e9, "Markup": -1, "Listed": listed or 0,
                         "Selling?": order, "Where": where.lower()},
                        tags=("unpriced",))] = (item_id, None)
        text = ("%d %s a vendor sells usually %s at the auction house for at least "
                "%d%% more and %s profit each   ·   vendor prices known for %d items "
                "(change the limits in View > Settings)" % (
                    len(found), "item" if len(found) == 1 else "items",
                    "sells" if len(found) == 1 else "sell",
                    round(markup * 100), altdata.price_text(min_profit), len(app.vendor_prices)))
        if unpriced:
            text += "   ·   %d in grey: no vendor price seen yet" % unpriced
        if hidden:
            text += "   ·   %d white items hidden" % hidden
        market_tab.footer.configure(text=text)

    def show_chart(item_id, craft=None):
        chart_state.update(item=item_id, craft=craft)
        draw_chart()

    def draw_chart(*_):
        chart.delete("all")
        item_id, craft = chart_state["item"], chart_state["craft"]
        record = app.market.get(item_id) if item_id else None
        if not record:
            chart_title.configure(text="Price history")
            chart_note.configure(text="Click a row for its price history.")
            return
        days = record.get("days") or []
        pays = sell_prices().get(item_id)
        chart_title.configure(text="%s  -  usually %s, %s when last seen%s" % (
            any_name(item_id), theme.money(altdata.usual_price(record)),
            theme.money(record["m"]),
            ("  -  a vendor pays %s%s" % (theme.money(pays), ", more than the auction "
                                          "house" if under_vendor(item_id) else ""))
            if pays else ""))
        chart_who.configure(state="normal")
        chart_who.delete("1.0", "end")
        if craft:
            for label, people in (("Made by ", craft["makers"]),
                                  ("Could learn ", craft.get("learners") or [])):
                if not people:
                    continue
                chart_who.insert("end", label, "label")
                for n, (who, colour) in enumerate(by_colour(people)):
                    chart_who.insert("end", (", " if n else "") + who,
                                     "c%d" % colour if colour in COLOUR_WORD else ())
                chart_who.insert("end", "    ")
            if not craft["makers"]:
                how = craft.get("source") or "trainer"
                if how == "unknown":
                    how = "not in AtlasLoot or SkillUp Forever (a Forever recipe)"
                elif how == "trainer" and craft.get("fee"):
                    how = "trainer, %s" % altdata.price_text(craft["fee"])
                if craft.get("recipe_item"):
                    recipe = app.market.get(craft["recipe_item"])
                    recipe_name = market_name(craft["recipe_item"])
                    named = not recipe_name.startswith("item ")
                    where = item_where(craft["recipe_item"])[1]
                    bits = [where[0][0].lower() + where[0][1:]] if where else \
                        [how] if named and how != "a recipe item" else []
                    hint = app.drop_hint(skillup.load(app.game_addons), craft["recipe_item"])
                    if hint:
                        bits.append(hint)
                    if app.vendor_prices.get(craft["recipe_item"]):
                        bits.append("%s from the vendor" %
                                    altdata.price_text(app.vendor_prices[craft["recipe_item"]]))
                    if recipe:
                        bits.append("%s at the auction house" % altdata.price_text(altdata.usual_price(recipe)))
                    how = (recipe_name if named else "a recipe item") + (
                        " (%s)" % ", ".join(bits) if bits else "")
                chart_who.insert("end", "How to learn ", "label")
                chart_who.insert("end", how + "    ")
        # Linking is free under wow-forever.gg's licence (automatic lookups
        # would need their written permission), so the page opens in the browser.
        chart_who.insert("end", "Look it up on wow-forever.gg", "link")
        chart_who.pack(side="top", fill="x", before=chart_note)
        chart_who.configure(state="disabled")
        if craft:
            bits = []
            for reagent, qty, each, source in craft["reagents"]:
                where = {"vendor": "vendor", "ah": "auction"}.get(source, "no price")
                bits.append("%d x %s (%s%s)" % (
                    qty, market_name(reagent), where,
                    ", %s each" % altdata.price_text(each) if each is not None else ""))
            chart_note.configure(text="Reagents: " + ("; ".join(bits) or "none known"))
        else:
            chart_note.configure(text="%d days of scans" % len(days))
        width, height = chart.winfo_width(), chart.winfo_height()
        if len(days) < 1 or width < 50 or height < 50:
            return
        font = theme.font(-1)
        left, right, top, bottom = app.px(70), width - app.px(60), app.px(10), height - app.px(22)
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

        bar_w = max(2, min(app.px(14), (right - left) / max(span, 1) * 0.6))
        for day, _, _, listed in days:
            if listed:
                x = x_of(day)
                bar_h = (bottom - top) * 0.35 * listed / most
                chart.create_rectangle(x - bar_w / 2, bottom - bar_h, x + bar_w / 2, bottom,
                                       fill=theme.FAINT, outline="")
        for price in (lo, (lo + hi) / 2, hi):
            y = y_of(price)
            chart.create_line(left, y, right, y, fill=theme.BORDER, dash=(2, 3))
            chart.create_text(left - app.px(6), y, anchor="e", fill=theme.DIM, font=font,
                              text=altdata.price_text(price))
        band = [(x_of(d[0]), y_of(d[1])) for d in days] + \
            [(x_of(d[0]), y_of(d[2])) for d in reversed(days)]
        if len(days) > 1 and any(d[1] != d[2] for d in days):
            chart.create_polygon(*[c for point in band for c in point],
                                 fill=theme.HEAD_ACTIVE, outline="")
        points = [(x_of(d[0]), y_of(d[2])) for d in days]
        if len(points) > 1:
            chart.create_line(*[c for point in points for c in point], fill=theme.GOLD,
                              width=2)
        for x, y in points:
            chart.create_oval(x - 3, y - 3, x + 3, y + 3, fill=theme.GOLD, outline="")
        chart.create_text(left, bottom + app.px(4), anchor="nw", fill=theme.DIM, font=font,
                          text=first.strftime("%d %b"))
        if span:
            chart.create_text(right, bottom + app.px(4), anchor="ne", fill=theme.DIM,
                              font=font, text=last.strftime("%d %b"))
        chart.create_text(right + app.px(6), bottom, anchor="sw", fill=theme.DIM, font=font,
                          text="%s listed" % format(most, ",") if most > 1 else "")

        def hover(event):
            nearest = min(days, key=lambda d: abs(x_of(d[0]) - event.x))
            chart.delete("hover")
            x = x_of(nearest[0])
            chart.create_line(x, top, x, bottom, fill=theme.DIM, tags="hover")
            text = "%s: %s" % (nearest[0].strftime("%a %d %b"), altdata.price_text(nearest[2]))
            if nearest[1] != nearest[2]:
                text += " (as low as %s)" % altdata.price_text(nearest[1])
            if nearest[3]:
                text += ", %s listed" % format(nearest[3], ",")
            chart.create_text(min(max(x, left + app.px(90)), right - app.px(90)), top,
                              anchor="n", fill=theme.TEXT, font=font, text=text,
                              tags="hover")
        chart.bind("<Motion>", hover)
        chart.bind("<Leave>", lambda e: chart.delete("hover"))

    chart.bind("<Configure>", draw_chart)
    market_box.bind("<<ComboboxSelected>>", lambda e: (
        market_tab.__setattr__("last_sort", None), chart_state.update(item=None),
        fill_market()))
    # Refill once typing pauses, not on every key press.
    find_wait = {"job": None}

    def find_typed(*_):
        if find_wait["job"]:
            app.callbacks.after_cancel(find_wait["job"])
        find_wait["job"] = app.callbacks.after(250, fill_market)

    market_query.trace_add("write", find_typed)

    market_tab.tree.bind("<<TreeviewSelect>>", lambda e: (
        market_tab.tree.focus() in market_rows and
        show_chart(*market_rows[market_tab.tree.focus()])), add="+")

    # ---- Market tooltips: the item, the crafting skill, the recipe --------
    def recipe_info(craft):
        """The catalog entry for a crafting row (AtlasLoot / SkillUp Forever)."""
        for info in (app.catalog or {}).values():
            if info["item"] == craft["item"] and info["profession"] == craft["profession"]:
                return info
        return None

    def profession_lines(craft):
        prof = craft["profession"]
        info = recipe_info(craft)
        colours = dict(craft["makers"] + craft.get("learners", []))
        lines = recipe_lines(craft, wowhead=False) + ["", prof]
        heading = len(lines)
        for who in app.visible():
            rank = (app.prof_rows.get(who) or {}).get(prof)
            if not rank:
                continue
            colour = colours.get(who)
            if colour is None and info and who not in colours:
                colour = altdata._colour_at(info["levels"], rank[0])
            lines.append("%s  %d / %d%s" % (
                who, rank[0], rank[1],
                "  (%s for this recipe)" % COLOUR_WORD[colour] if colour in COLOUR_WORD
                else ""))
        if len(lines) == heading:
            lines.append("None of your shown characters has it")
        return lines

    def recipe_lines(craft, wowhead=True):
        info = recipe_info(craft) or {}
        recipe_item = craft.get("recipe_item") or info.get("recipe_item")
        title = market_name(recipe_item) if recipe_item else ""
        if not title or title.startswith("item "):
            title = "Recipe: %s" % (craft.get("recipe") or market_name(craft["item"]))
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
            what = market_name(recipe_item) if recipe_item else "a recipe item"
            if what.startswith("item "):
                what = "a recipe item"
            if recipe_item and item_where(recipe_item)[0]:
                how = "a recipe item"         # the lines below say where
            lines.append("Learned from %s%s" % (what, "" if how == "a recipe item"
                                                else " (%s)" % how))
            if recipe_item:
                lines += ["  " + line for line in item_where(recipe_item)[1]]
                if app.vendor_prices.get(recipe_item):
                    lines.append("  Vendor price: %s" % altdata.price_text(app.vendor_prices[recipe_item]))
            record = app.market.get(recipe_item) if recipe_item else None
            if record and altdata.usual_price(record):
                lines.append("Recipe at the auction house: %s" %
                             altdata.price_text(altdata.usual_price(record)))
        lines.append("Makes %s%s" % ("%s x " % craft["made"] if craft["made"] != 1 else "",
                                     market_name(craft["item"])))
        if craft["reagents"]:
            lines.append("Reagents:")
            lines += ["  %d x %s" % (qty, market_name(reagent))
                      for reagent, qty, _, _ in craft["reagents"]]
        # Wowhead's own tooltip for the recipe item, when it has been fetched.
        cached = ((app.art["cache"] or {}).get(str(recipe_item)) or {}) \
            if recipe_item and wowhead else {}
        if len(cached.get("lines") or []) > 1:
            lines += [""] + app.tidy_tooltip(cached["lines"][1:])
        return lines

    def open_market_item(item_id, craft=None):
        """A Market row in the details panel: the item's tooltip, then its
        auction prices and vendor prices, then (for a crafting row) the
        profit and the recipe with each shown character's skill."""
        key = ("market", item_id, craft["profession"] if craft else None)
        text = app.detail_window(key, any_name(item_id),
                             lambda: open_market_item(item_id, craft))
        if text is None:
            return
        text.tag_configure("q", foreground=app.item_colour(item_id), font=theme.font(3, True))
        lines = app.item_lines(item_id)
        title = lines[0] if lines and not lines[0].startswith("item ") else any_name(item_id)
        parts = [(title + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]

        record = app.market.get(item_id) or {}
        parts.append(("\nAt the auction house\n", "sub"))
        if record.get("m") is not None:
            days = record.get("days") or []
            basis = altdata.price_basis(record)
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
            if basis["seen"]:
                parts.append(("Cheapest listing when last seen (%s): %s\n" % (
                    basis["seen"].strftime("%d %b"), altdata.price_text(basis["ask"])), ""))
            if days and days[-1][3] is not None:
                parts.append(("%s listed when last seen (%s)\n" % (
                    format(days[-1][3], ","), days[-1][0].strftime("%d %b")), "dim"))
            change = altdata.price_change(days)
            if change is not None:
                parts.append(("%s on the week before\n" % change_text(change), "dim"))
            word, scans = altdata.turnover(days)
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
        pays, charges = sell_prices().get(item_id), app.vendor_prices.get(item_id)
        if pays or charges:
            parts.append(("\nVendors\n", "sub"))
        if pays:
            cheap = record.get("m") is not None and record["m"] < pays
            parts.append(("A vendor pays %s%s\n" % (
                altdata.price_text(pays), ", more than the cheapest listing" if cheap else ""),
                "gain" if cheap else ""))
        if charges:
            where = vendor_where(item_id)
            parts.append(("A vendor charges %s%s\n" % (
                altdata.price_text(charges), " (%s)" % where if where else ""), ""))
            if record.get("m") is not None and record["m"] < charges:
                parts.append(("Cheaper at the auction house by %s\n" % altdata.price_text(
                    charges - record["m"]), "gain"))
            sells = altdata.usual_price(record) if record.get("m") is not None else None
            if sells and sells * (1 - altdata.AH_CUT) > charges:
                parts.append(("Bought there and sold at the auction house: %s profit "
                              "each after the 5%% cut\n" % altdata.price_text(
                                  sells * (1 - altdata.AH_CUT) - charges), "gain"))
        elif not pays:
            kind, where_lines = item_where(item_id)
            if kind == "vendor":
                parts.append(("\nVendors\n", "sub"))
                parts += [(line + "\n", "") for line in where_lines]
                parts.append(("Price not seen yet (visit with the Forever Alt Status "
                              "addon on)\n", "dim"))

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
            for line in profession_lines(craft):
                parts.append((line + "\n", "sub" if line == craft["profession"] else ""))
            info = recipe_info(craft) or {}
            recipe_item = craft.get("recipe_item") or info.get("recipe_item")
            if recipe_item:
                parts.append(("\n", ""))
                parts.append((market_name(recipe_item) if not market_name(
                    recipe_item).startswith("item ") else "The recipe item",
                              "", ("item", recipe_item)))
                parts.append(("\n", ""))

        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("   ", ""), ("Look it up on wow-forever.gg", "",
                                ("url", FOREVER_GG_ITEM % item_id))]
        app.rich_text(text, parts)
        app.add_item_picture(text, item_id, key)

    market_hover = {"key": None}

    def market_leave(_event=None):
        market_hover["key"] = None
        app.hide_tip()

    def market_motion(event):
        if not market_tips_var.get():
            return
        tree = market_tab.tree
        iid, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if (iid, column) == market_hover["key"]:
            return
        market_leave()
        market_hover["key"] = (iid, column)
        if iid not in market_rows or not column.startswith("#"):
            return
        if column == "#0":
            craft = market_rows[iid][1]
            lines = []
            for label, people in (("Made by", craft["makers"] if craft else []),
                                  ("Could learn", craft.get("learners") if craft else [])):
                if people:
                    lines.append(label + ":")
                    lines += ["  %s%s" % (who, " (%s)" % COLOUR_WORD[c] if c in COLOUR_WORD
                                          else "") for who, c in by_colour(people)]
            if lines:
                app.show_tip(event, [market_name(market_rows[iid][0])] + lines,
                         app.item_colour(market_rows[iid][0]))
            return
        index = int(column[1:]) - 1
        if not 0 <= index < len(market_tab.columns):
            return
        name = market_tab.columns[index]
        item_id, craft = market_rows[iid]
        if name == "Item":
            app.show_tip(event, app.item_lines(item_id), app.item_colour(item_id))
        elif craft and name == "Profession":
            lines = profession_lines(craft)
            if lines:
                app.show_tip(event, lines, theme.GOLD)
        elif craft and name == "How to learn" and tree.set(iid, "How to learn"):
            app.show_tip(event, recipe_lines(craft), theme.GOLD)

    market_tab.tree.bind("<Motion>", market_motion, add="+")
    market_tab.tree.bind("<Leave>", market_leave, add="+")
    market_tab.tree.bind("<ButtonPress>", market_leave, add="+")

    def market_column_resized(event):
        # Made by's names are drawn to fit its width, so redraw after a drag.
        if market_tab.tree.identify_region(event.x, event.y) == "separator" or \
                market_hover.get("dragging"):
            market_hover["dragging"] = False
            app.callbacks.after(10, fill_market)

    market_tab.tree.bind("<ButtonPress-1>", lambda e: market_hover.__setitem__(
        "dragging", market_tab.tree.identify_region(e.x, e.y) == "separator"), add="+")
    market_tab.tree.bind("<ButtonRelease-1>", market_column_resized, add="+")

    app.tab(notebook, market_frame, "market", fill_market)

    # Interfaces used by the other pages.
    app.fill_market = fill_market
    app.flip_limits = flip_limits
    app.item_where = item_where
    app.market_leave = market_leave
    app.market_rows = market_rows
    app.market_tab = market_tab
    app.market_tips_var = market_tips_var
    app.market_view = market_view
    app.open_market_item = open_market_item
    app.questie_db = questie_db
    return recipe_places,
