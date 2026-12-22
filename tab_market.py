"""Market controls and actions for one Forever Alt Status window."""
import altdata
from forever_altstatus.market import prices as market_prices
import errlog
import os
import theme
from forever_altstatus.market import profit as economics
import tkinter as tk
from collections import defaultdict
from tkinter import ttk
import altgui

try:
    import gearplan
except ImportError:
    gearplan = None

try:
    from PIL import ImageTk
except ImportError:
    ImageTk = None

try:
    from PIL import Image
except ImportError:
    Image = None
from marketchart import MarketChart


class MarketTab(MarketChart):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        nav.on_click(self.market_tab, lambda iid: iid in self.market_rows and self.open_market_item(
            *self.market_rows[iid]))

        self.market_tab.context_menu(self.market_menu)
        self.wowhead_link = nav.wowhead_link
        nav.empty(lambda show: show(self.market_tab.body, None if self.app.market else "market"))

    def refresh_markup(self):
        if self.market_view.get() == "Above vendor price":
            self.fill_market()

    def market_menu(self, iid):
        if iid not in self.market_rows:
            return []
        item = self.market_rows[iid][0]
        return [("Item details", lambda: (self.app.nav["stack"].clear(),
                                          self.open_market_item(*self.market_rows[iid]))),
                ("Look it up on wow-forever.gg", self.wowhead_link(altgui.FOREVER_GG_ITEM, item)),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_ITEM_PAGE, item))]

    def build(self):
        self._build_help()
        self._build_filters()
        self._build_split()
        self._build_columns()
        self._build_table()
        self._build_prices()
        self._build_events()
        self._build_publish()

    def _build_help(self):
        # ---- Market -----------------------------------------------------------
        # What Auctionator's scans say: which crafts make money, what's worth
        # selling, and how one item's price has moved.
        self.market_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.market_frame, text="Market")
        self.app.add_help(self.market_frame, None,
                 "Prices come from Auctionator's scans at the auction house. One scan can "
                 "catch an odd price, so this tab goes by each item's usual price: the middle "
                 "of its cheapest listings over the last week of scans. Scan more often for "
                 "fresher numbers.")
        self.app.add_help(self.market_frame, "Crafting profit",
                 "Everything your shown characters can make that sells at the auction house. "
                 "Find matches the item, recipe, profession, how to learn it and who makes "
                 "it; every word typed must match (try: tailoring vendor). "
                 f"Sells for is one craft at its usual price, less the {economics.CUT_LABEL} the auction house "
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
        self.app.add_help(self.market_frame, "Selling",
                 "What your shown characters hold in bags, bank and mail that has an auction "
                 "price, most valuable first, at the usual price. Listed is how many were up "
                 "for sale at the last scan; 7-day compares the last scan's price with the "
                 "week before it, so a big number may just be one odd scan.")
        self.app.add_help(self.market_frame, "Below sell-to-vendor price",
                 "Items listed on the auction house, at the last scan, for less than a vendor "
                 "pays for them: buy them and sell them to any vendor. These rows have a "
                 "green background, and so do rows in Crafting profit and Selling whose "
                 "cheapest listing is below what a vendor pays. What a vendor pays comes from "
                 "the Wowhead tooltips the window has fetched (hover items, or Data > Fetch "
                 "icons and tooltips, to learn more). The last scan's cheapest listing may be "
                 "a single item, and the deal may have gone since.")
        self.app.add_help(self.market_frame, "Below buy-from-vendor price",
                 "Items a vendor sells that are listed on the auction house, at the last "
                 "scan, for less than the vendor charges: if you need one, buy it there "
                 "rather than from the vendor. Saving each is the vendor's price less the "
                 "cheapest listing. Vendor prices are only known for vendors visited with the "
                 "Forever Alt Status addon; Vendor says which vendor and where.")
        self.app.add_help(self.market_frame, "Above vendor price",
                 "Items a vendor sells that usually sell on the auction house for well over "
                 "the vendor's price: buy them from the vendor and sell them at the auction "
                 f"house. Profit each is the usual price less the auction house's {economics.CUT_LABEL} cut and "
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
        self.app.add_help(self.market_frame, "Price history",
                 "Click a row (or type a name in Find) for that item's price over the days "
                 "Auctionator scanned it: the gold line is each day's cheapest listing, the "
                 "grey bars how many were listed.")

    def _build_filters(self):
        market_bar = ttk.Frame(self.market_frame)
        market_bar.pack(side="top", fill="x")
        ttk.Label(market_bar, text="Show:", padding=(4, 6)).pack(side="left")
        self.market_view = tk.StringVar(value="Crafting profit")
        self.market_box = ttk.Combobox(market_bar, textvariable=self.market_view, state="readonly",
                                  width=26, values=("Crafting profit", "Selling",
                                                    "Below sell-to-vendor price",
                                                    "Below buy-from-vendor price",
                                                    "Above vendor price"))
        self.market_box.pack(side="left")
        ttk.Label(market_bar, text="Find:", padding=(14, 6, 4, 6)).pack(side="left")
        self.market_query = tk.StringVar()
        ttk.Entry(market_bar, textvariable=self.market_query, width=30).pack(side="left")
        self.market_profitable = tk.BooleanVar(value=False)
        self.market_tick = ttk.Checkbutton(market_bar, text="Only profitable",
                                      variable=self.market_profitable,
                                      command=lambda: self.fill_market())
        self.market_tick.pack(side="left", padx=(14, 0))
        self.market_learn = tk.BooleanVar(value=True)
        self.market_learn_tick = ttk.Checkbutton(market_bar, text="Recipes they could learn",
                                            variable=self.market_learn,
                                            command=lambda: self.fill_market())
        self.market_learn_tick.pack(side="left", padx=(14, 0))
        self.market_unpriced = tk.BooleanVar(value=False)
        self.market_hide_white = tk.BooleanVar(value=bool(self.app.settings.get("flip_hide_white", False)))

        self.market_white_tick = ttk.Checkbutton(market_bar, text="Hide white items",
                                            variable=self.market_hide_white,
                                            command=self.toggle_hide_white)
        self.market_unpriced_tick = ttk.Checkbutton(market_bar, text="Vendor items with no price yet",
                                               variable=self.market_unpriced,
                                               command=lambda: self.fill_market())

    def _build_split(self):
        self.market_split = ttk.PanedWindow(self.market_frame, orient="vertical")
        self.app.remember_split("market", self.market_split)
        self.market_split.pack(fill="both", expand=True)

    def _build_columns(self):
        self.CRAFT_COLUMNS = (("Item", "Profession", "Made by", "How to learn", "Sells for",
                          "Reagents", "Profit", "Listed", "7-day"),
                         (230, 100, 230, 100, 85, 85, 85, 65, 60),
                         {"Sells for", "Reagents", "Profit", "Listed", "7-day"})
        self.SELL_COLUMNS = (("Item", "Count", "Held by", "Each", "Total", "Last scan",
                         "Vendor pays", "Listed", "7-day"),
                        (250, 60, 200, 90, 100, 90, 90, 70, 70),
                        {"Count", "Each", "Total", "Last scan", "Vendor pays", "Listed",
                         "7-day"})
        self.ABOVE_COLUMNS = (("Item", "Vendor charges", "Usual price", "Profit each", "Markup",
                          "Listed", "Selling?", "Where"),
                         (240, 105, 90, 90, 75, 65, 75, 330),
                         {"Vendor charges", "Usual price", "Profit each", "Markup", "Listed"})
        self.CHEAPER_COLUMNS = (("Item", "Last scan", "Vendor charges", "Saving each", "Listed",
                            "Vendor"),
                           (260, 90, 105, 95, 70, 330),
                           {"Last scan", "Vendor charges", "Saving each", "Listed"})
        self.BELOW_COLUMNS = (("Item", "Last scan", "Vendor pays", "Gain each", "Listed"),
                         (300, 100, 100, 100, 80),
                         {"Last scan", "Vendor pays", "Gain each", "Listed"})

        # With Pillow, Made by moves into the tree column as a small picture of the
        # names, each in its skill-up colour (a table cell holds only one colour).
        if ImageTk:
            self.CRAFT_COLUMNS = tuple(
                tuple(v for c, v in zip(self.CRAFT_COLUMNS[0], part) if c != "Made by")
                for part in self.CRAFT_COLUMNS[:2]) + (self.CRAFT_COLUMNS[2],)

    def _build_table(self):
        self.market_tab = self.app.Table("Market", *self.CRAFT_COLUMNS, parent=self.market_split)
        self.market_tab.tree.tag_configure("loss", foreground=theme.BAD)
        self.market_tab.tree.tag_configure("gain", foreground=theme.GOOD)
        self.market_tab.tree.tag_configure("learnable", font=theme.font(0, False, True))
        self.market_tab.tree.tag_configure("cheap", background=theme.CHEAP_BG)
        self.market_tab.solid_tags.add("cheap")
        self.market_tab.tree.tag_configure("unpriced", foreground=theme.DIM)
        self.market_split.add(self.market_tab.frame, weight=3)

        chart_box = ttk.Frame(self.market_split)
        self.market_split.add(chart_box, weight=2)
        self.chart_title = ttk.Label(chart_box, anchor="w", padding=(4, 6, 4, 0),
                                font=theme.font(1, True))
        self.chart_title.pack(side="top", fill="x")
        self.chart_who = tk.Text(chart_box, height=1, background=theme.BG, foreground=theme.TEXT,
                            borderwidth=0, highlightthickness=0, font=theme.font(-1),
                            wrap="word", padx=4, cursor="arrow")
        for value, colour in theme.DIFFICULTY.items():
            self.chart_who.tag_configure("c%d" % value, foreground=colour)
        self.chart_who.tag_configure("label", foreground=theme.DIM)
        self.chart_who.tag_configure("link", foreground=theme.LINK, underline=True)

        self.chart_who.tag_bind("link", "<Button-1>", self.open_forever_gg)
        self.chart_who.tag_bind("link", "<Enter>", lambda e: self.chart_who.configure(cursor="hand2"))
        self.chart_who.tag_bind("link", "<Leave>", lambda e: self.chart_who.configure(cursor="arrow"))
        self.chart_note = ttk.Label(chart_box, anchor="w", padding=(4, 0, 4, 4),
                               style="Small.TLabel", justify="left")
        self.chart_note.pack(side="top", fill="x")
        self.chart_note.bind("<Configure>", lambda e: self.chart_note.configure(
            wraplength=max(200, e.width - 12)))
        self.chart = tk.Canvas(chart_box, background=theme.PANEL, highlightthickness=0,
                          height=self.app.px(170))
        self.chart.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

        self.market_rows = {}                     # table row -> (itemID, crafting row or None)
        self.market_tips_var = tk.BooleanVar(value=bool(self.app.settings.get("market_tooltips", True)))

    def _build_prices(self):
        self.chart_state = {"item": None, "craft": None}

        self.COLOUR_WORD = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}
        self.name_pictures = {}                   # (parts, size) -> PhotoImage
        self.picture_font = {}

        # Where recipe items come from, from QuestieDB (vendors with where they
        # stand, drops, chests, quests): read once, the first time it's wanted.
        self.recipe_places = {"db": None, "zones": {}, "tried": False, "cache": {}}

        self.FACTION_WORD = {"A": "Alliance", "H": "Horde"}

        self.SELLING_ORDER = {"yes": 3, "slowly": 2, "no sign": 1}
        self.SELLING_WORDS = {"yes": "listings move", "slowly": "some movement",
                         "no sign": "no movement"}

    def _build_events(self):
        self.chart.bind("<Configure>", self.draw_chart)
        self.market_box.bind("<<ComboboxSelected>>", lambda e: (
            self.market_tab.__setattr__("last_sort", None), self.chart_state.update(item=None),
            self.fill_market()))
        # Refill once typing pauses, not on every key press.
        self.find_wait = {"job": None}

        self.market_query.trace_add("write", self.find_typed)

        self.market_tab.tree.bind("<<TreeviewSelect>>", lambda e: (
            self.market_tab.tree.focus() in self.market_rows and
            self.show_chart(*self.market_rows[self.market_tab.tree.focus()])), add="+")

        self.market_hover = {"key": None}

        self.market_tab.tree.bind("<Motion>", self.market_motion, add="+")
        self.market_tab.tree.bind("<Leave>", self.market_leave, add="+")
        self.market_tab.tree.bind("<ButtonPress>", self.market_leave, add="+")

        self.market_tab.tree.bind("<ButtonPress-1>", lambda e: self.market_hover.__setitem__(
            "dragging", self.market_tab.tree.identify_region(e.x, e.y) == "separator"), add="+")
        self.market_tab.tree.bind("<ButtonRelease-1>", self.market_column_resized, add="+")

    def _build_publish(self):
        self.app.tab(self.notebook, self.market_frame, "market", self.fill_market)

        # Interfaces used by the other pages.
        self.app.fill_market = self.fill_market
        self.app.flip_limits = self.flip_limits
        self.app.item_where = self.item_where
        self.app.market_leave = self.market_leave
        self.app.refresh_markup = self.refresh_markup
        self.app.market_tips_var = self.market_tips_var
        self.app.questie_db = self.questie_db

    def toggle_hide_white(self):
        self.app.settings["flip_hide_white"] = bool(self.market_hide_white.get())
        self.app.persist_settings()
        self.fill_market()

    def sell_prices(self):
        """What a vendor pays for each item, from the cached Wowhead tooltips
        (worked out again only when the cache grows)."""
        cache = self.app.art["cache"] or {}
        if self.app.planner.get("sell_size") != len(cache):
            self.app.planner["sell_prices"] = market_prices.vendor_sell_prices(cache)
            self.app.planner["sell_size"] = len(cache)
        return self.app.planner.get("sell_prices") or {}

    def under_vendor(self, item_id):
        """True when the last scan's cheapest listing is below what a vendor pays."""
        record = self.app.market.get(item_id) or {}
        pays = self.sell_prices().get(item_id)
        return bool(pays and record.get("m") is not None and record["m"] < pays)

    def any_name(self, item_id):
        name = self.market_name(item_id)
        if name.startswith("item "):
            name = ((self.app.art["cache"] or {}).get(str(item_id)) or {}).get("name") or name
        return name

    def open_forever_gg(self, _event=None):
        import webbrowser
        if self.chart_state["item"]:
            webbrowser.open(altgui.FOREVER_GG_ITEM % self.chart_state["item"])

    def market_name(self, item_id):
        names = dict(self.app.item_names)
        names.update({r["id"]: r["item"] for r in self.app.items if r.get("id")})
        return names.get(item_id) or "item %d" % item_id

    def names_font(self):
        """A TrueType font for drawing names, at the window's text size."""
        from PIL import ImageFont
        size = max(8, int(round(theme.SIZE * float(self.app.root.tk.call("tk", "scaling")))))
        if size not in self.picture_font:
            windows = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            for path in (os.path.join(windows, "segoeui.ttf"),
                         os.path.join(windows, "arial.ttf"),
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                         "/Library/Fonts/Arial.ttf"):
                try:
                    self.picture_font[size] = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
            else:
                self.picture_font[size] = ImageFont.load_default()
        return self.picture_font[size]

    def names_picture(self, row):
        """Made by as a picture: each name in its skill-up colour, then who
        could learn it (dimmed label). None without Pillow."""
        if not ImageTk:
            return None
        from PIL import ImageDraw
        parts = []
        for n, (who, colour) in enumerate(self.by_colour(row["makers"])):
            parts.append(((", " if n else "") + who, theme.DIFFICULTY.get(colour, theme.TEXT)))
        if row.get("learners"):
            parts.append((("   " if parts else "") + "could learn: ", theme.FAINT))
            for n, (who, colour) in enumerate(self.by_colour(row["learners"])):
                parts.append(((", " if n else "") + who,
                              theme.DIFFICULTY.get(colour, theme.TEXT)))
        # Kept inside the Made by column (the picture would spill over Item):
        # names that don't fit end in "...", and the tooltip lists them all.
        try:
            limit = int(self.market_tab.tree.column("#0", "width")) - self.app.px(26)
        except tk.TclError:
            limit = self.app.px(214)
        limit = max(limit, self.app.px(40))
        key = (tuple(parts), theme.SIZE, limit)
        if key not in self.name_pictures:
            font = self.names_font()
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
            self.name_pictures[key] = ImageTk.PhotoImage(picture)
        return self.name_pictures[key]

    def by_colour(self, people):
        return sorted(people, key=lambda p: (p[1] if p[1] is not None else 9, p[0].lower()))

    def people_text(self, row):
        """Made by: "Bram (orange), Ada (grey)", then who could learn it."""
        def named(people):
            return ", ".join("%s (%s)" % (w, self.COLOUR_WORD[c]) if c in self.COLOUR_WORD else w
                             for w, c in self.by_colour(people))
        bits = [named(row["makers"])] if row["makers"] else []
        if row.get("learners"):
            bits.append("could learn: " + named(row["learners"]))
        return "; ".join(bits)

    def questie_db(self):
        if self.app.planner.get("obj") is not None:
            return self.app.planner["obj"].db, self.app.planner["obj"].zones
        if not self.recipe_places["tried"] and gearplan:
            self.recipe_places["tried"] = True
            try:
                self.recipe_places["db"] = gearplan.quest_reader(self.app.sv_dir)
                self.recipe_places["zones"] = self.recipe_places["db"].zone_names()
            except Exception:             # Questie not installed, unreadable file
                errlog.note()
        return self.recipe_places["db"], self.recipe_places["zones"]

    def item_where(self, item_id):
        """(kind, [lines]) for how to get an item: kind is "vendor", "drop",
        "object", "quest" or None; lines say who sells or drops it and where."""
        if item_id in self.recipe_places["cache"]:
            return self.recipe_places["cache"][item_id]
        try:
            result = self.find_where(item_id)
        except Exception:                 # odd data in Questie: just say nothing
            errlog.note()
            result = (None, [])
        self.recipe_places["cache"][item_id] = result
        return result

    def find_where(self, item_id):
        db, zones = self.questie_db()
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
                side = self.FACTION_WORD.get(npc.get(13))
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
                horde = [(self.app.by_name.get(w) or {}).get("race") in gearplan.HORDE_RACES
                         for w in self.app.visible()]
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

    def learn_text(self, row):
        source = row.get("source") or ""
        # Questie's database (Forever's) wins over Skillet's older recipe
        # lists, which call quest rewards and vendor items "world drops".
        if source not in ("trainer", "unknown") and row.get("recipe_item"):
            source = {"vendor": "vendor", "drop": "drop", "object": "world drop",
                      "quest": "quest"}.get(self.item_where(row["recipe_item"])[0], source)
        return {"sold by a vendor": "vendor", "found in the world": "world drop",
                "drops": "drop", "quest reward": "quest",
                "a recipe item": "recipe item", "unknown": "?"}.get(source, source)

    def change_text(self, fraction):
        if fraction is None:
            return ""
        return "%+d%%" % round(fraction * 100)

    def matches(self, *texts):
        """Every word typed in Find appears somewhere in these texts (item,
        recipe, profession, how to learn, who makes or could learn it)."""
        words = self.market_query.get().lower().split()
        haystack = " ".join(t for t in texts if t).lower()
        return all(word in haystack for word in words)

    def fill_market(self, *_):
        view = self.market_view.get()
        columns, best = self._view_layout(view)
        self._market_columns(columns, view)
        needle = self.market_query.get().strip().lower()
        self.market_tab.clear()
        self.market_rows.clear()
        if view == "Crafting profit":
            self._craft_profits(set(self.app.visible()), needle)
        elif view == "Above vendor price":
            self.fill_above(needle)
        elif view == "Below buy-from-vendor price":
            self._below_buy(needle)
        elif view == "Below sell-to-vendor price":
            self._below_sell(needle)
        else:
            self._holdings(set(self.app.visible()), needle)
        self._sort_market(best)
        self._chart_result(needle)

    def _view_layout(self, view):
        """Keep each view's default sort key beside its column definitions."""
        return {
            "Crafting profit": (self.CRAFT_COLUMNS, "Profit"),
            "Above vendor price": (self.ABOVE_COLUMNS, "Profit each"),
            "Below buy-from-vendor price": (self.CHEAPER_COLUMNS, "Saving each"),
            "Below sell-to-vendor price": (self.BELOW_COLUMNS, "Gain each"),
        }.get(view, (self.SELL_COLUMNS, "Total"))

    def _market_columns(self, columns, view):
        crafting = view == "Crafting profit"
        above = view == "Above vendor price"
        if self.market_tab.columns != columns[0]:
            self.market_tab.set_columns(*columns)
        if crafting and ImageTk:
            self.market_tab.tree.configure(show=("tree", "headings"))
            self.market_tab.tree.heading("#0", text="Made by", anchor="w",
                                    command=lambda: self.market_tab.sort("Made by"))
            self.market_tab.tree.column("#0", width=self.app.px(240), stretch=False, minwidth=self.app.px(80))
        else:
            self.market_tab.tree.configure(show="headings")
        if crafting:
            self.market_tick.pack(side="left", padx=(14, 0))
            self.market_learn_tick.pack(side="left", padx=(14, 0))
        else:
            self.market_tick.pack_forget()
            self.market_learn_tick.pack_forget()
        if above:
            self.market_unpriced_tick.pack(side="left", padx=(14, 0))
            self.market_white_tick.pack(side="left", padx=(14, 0))
        else:
            self.market_unpriced_tick.pack_forget()
            self.market_white_tick.pack_forget()

    def _matching_craft(self, row, needle):
        name = self.market_name(row["item"])
        if name.startswith("item ") and row["recipe"]:
            name = row["recipe"]
        if needle and not self.matches(
                name, row["recipe"], row["profession"], self.learn_text(row),
                *[who for who, _ in row["makers"] + row.get("learners", [])]):
            return None
        if self.market_profitable.get() and not economics.profitable(row["profit"]):
            return None
        return name

    def _craft_profits(self, allowed, needle):
        mine = {who: profs for who, profs in self.app.recipes.items() if who in allowed}
        rows = economics.crafting_profit(
            mine, self.app.market, self.app.vendor_ids, self.app.vendor_prices,
            self.app.catalog if self.market_learn.get() else None,
            {who: self.app.prof_rows.get(who, {}) for who in allowed})
        shown_rows = 0
        for row in rows:
            name = self._matching_craft(row, needle)
            if name is None:
                continue

            self._craft_row(row, name)
            shown_rows += 1
        good = sum(1 for r in rows if economics.profitable(r["profit"]))
        known = sum(1 for r in rows if r["makers"])
        self.market_tab.footer.configure(
            text="%d of %d items with an auction price (%d known, %d could be "
                 "learned)   ·   %d make a profit" % (
                     shown_rows, len(rows), known, len(rows) - known, good))

    @staticmethod
    def _profit_text(profit):
        if profit is None:
            return "?"
        if profit < 0:
            return "-" + altdata.price_text(-profit)
        return altdata.price_text(profit)

    def _craft_tags(self, row, profit):
        tags = ("loss",) if profit is not None and profit < 0 else ("gain",) if profit else ()
        if not row["makers"]:
            tags += ("learnable",)
        if self.under_vendor(row["item"]):
            tags += ("cheap",)
        return tags

    def _craft_row(self, row, name):
        record = self.app.market.get(row["item"]) or {}
        days = record.get("days") or []
        who_text = self.people_text(row)
        listed = days[-1][3] if days and days[-1][3] is not None else None
        change = market_prices.price_change(days)
        profit = row["profit"]
        label = name + (" (x%d)" % row["made"] if row["made"] > 1 else "")
        if row.get("variant"):
            label += " · " + row["variant"]
        learn = "" if row["makers"] else self.learn_text(row)
        tags = self._craft_tags(row, profit)
        cells = (label, row["profession"], who_text, learn, altdata.price_text(row["sells"]),
                 "?" if row["cost"] is None else altdata.price_text(row["cost"]),
                 self._profit_text(profit),
                 "" if listed is None else format(listed, ","), self.change_text(change))
        picture = self.names_picture(row)
        if picture:
            cells = cells[:2] + cells[3:]
        iid = self.market_tab.add(
            cells,
            {"Item": label.lower(), "Profession": row["profession"].lower(),
             "Made by": (not row["makers"], who_text.lower()),
             "How to learn": learn, "Sells for": row["sells"],
             "Reagents": row["cost"] if row["cost"] is not None else 1e12,
             "Profit": profit if profit is not None else -1e12,
             "Listed": listed or 0, "7-day": change if change is not None else -9},
            tags=tags)
        if picture:
            self.market_tab.tree.item(iid, image=picture)
        self.market_rows[iid] = (row["item"], row)

    def _below_buy(self, needle):
        for r in market_prices.cheaper_than_vendor(self.app.market, self.app.vendor_prices):
            name = self.any_name(r["item"])
            where = self.vendor_where(r["item"])
            if needle and not self.matches(name, where):
                continue
            days = (self.app.market.get(r["item"]) or {}).get("days") or []
            listed = days[-1][3] if days and days[-1][3] is not None else None
            self.market_rows[self.market_tab.add(
                (name, altdata.price_text(r["ah"]), altdata.price_text(r["charges"]), altdata.price_text(r["saving"]),
                 "" if listed is None else format(listed, ","), where),
                {"Item": name.lower(), "Last scan": r["ah"],
                 "Vendor charges": r["charges"], "Saving each": r["saving"],
                 "Listed": listed or 0, "Vendor": where.lower()})] = (r["item"], None)
        self.market_tab.footer.configure(
            text="%d items listed at the last scan for less than a vendor charges: "
                 "if you need one, buy it at the auction house   ·   vendor prices "
                 "known for %d items (vendors visited with the Forever Alt Status "
                 "addon)" % (len(self.market_rows), len(self.app.vendor_prices)))

    def _below_sell(self, needle):
        found = market_prices.below_vendor(self.app.market, self.sell_prices())
        for r in found:
            name = self.any_name(r["item"])
            if needle and not self.matches(name):
                continue
            days = (self.app.market.get(r["item"]) or {}).get("days") or []
            listed = days[-1][3] if days and days[-1][3] is not None else None
            self.market_rows[self.market_tab.add(
                (name, altdata.price_text(r["ah"]), altdata.price_text(r["pays"]), altdata.price_text(r["gain"]),
                 "" if listed is None else format(listed, ",")),
                {"Item": name.lower(), "Last scan": r["ah"], "Vendor pays": r["pays"],
                 "Gain each": r["gain"], "Listed": listed or 0},
                tags=("cheap",))] = (r["item"], None)
        self.market_tab.footer.configure(
            text="%d items listed at the last scan for less than a vendor pays for "
                 "them   ·   what a vendor pays is known for %d items (those whose "
                 "Wowhead tooltip has been fetched)" % (
                     len(self.market_rows), len(self.sell_prices())))

    @staticmethod
    def _binding_counts(r):
        # Unknown copies are displayed separately and never contribute to sale value.
        unknown = r.get("unknown", r["count"] if r.get("bound") is None else 0)
        bound = r.get("bound") or 0
        return r["count"] - bound - unknown, bound, unknown

    def _sellable(self, allowed, needle):
        held, left_bound, unverified, unpriced = {}, 0, 0, 0
        for r in self.app.items:
            item_id = r.get("id")
            if r["character"] not in allowed or not item_id:
                continue
            if needle and not self.matches(r["item"], r["character"]):
                continue
            free, bound, unknown = self._binding_counts(r)
            left_bound += bound
            unverified += unknown
            if free <= 0 and not unknown:
                continue
            if item_id not in self.app.market:
                unpriced += 1
                continue
            h = held.setdefault(item_id, {"name": r["item"], "count": 0, "unknown": 0,
                                          "who": defaultdict(int)})
            h["count"] += max(0, free)
            h["unknown"] += unknown
            h["who"][r["character"]] += max(0, free) + unknown
        return held, left_bound, unverified, unpriced

    def _holdings(self, allowed, needle):
        held, left_bound, unverified, unpriced = self._sellable(allowed, needle)
        total = 0
        for item_id, h in held.items():
            total += self._holding_row(item_id, h)
        self.market_tab.footer.configure(
            text=("%d stacks unpriced · " % unpriced if unpriced else "") +
                 "%d items with an auction price   ·   %s at their usual "
                 "prices (before the %s cut)%s" % (
                     len(held), altdata.price_text(total if held else None), economics.CUT_LABEL,
                     ("   ·   %d soulbound left out" % left_bound if left_bound else "")
                     + ("   ·   +N? = copies whose binding isn't recorded (Altoholic's "
                        "copy), not counted in the totals" if unverified else "")))

    def _holding_row(self, item_id, h):
        record = self.app.market[item_id]
        days = record.get("days") or []
        each = market_prices.usual_price(record)
        value = each * h["count"]
        people = sorted(h["who"].items(), key=lambda kv: -kv[1])
        who_text = people[0][0] if len(people) == 1 else \
            ", ".join("%s %d" % kv for kv in people)
        listed = days[-1][3] if days and days[-1][3] is not None else None
        change = market_prices.price_change(days)
        pays = self.sell_prices().get(item_id)
        count_text = "%d" % h["count"] + (" +%d?" % h["unknown"] if h["unknown"]
                                           else "")
        self.market_rows[self.market_tab.add(
            (h["name"], count_text, who_text, altdata.price_text(each), altdata.price_text(value),
             altdata.price_text(record["m"]), altdata.price_text(pays) if pays else "",
             "" if listed is None else format(listed, ","),
             self.change_text(change)),
            {"Item": h["name"].lower(), "Count": h["count"],
             "Held by": who_text.lower(), "Each": each, "Total": value,
             "Last scan": record["m"], "Vendor pays": pays or 0,
             "Listed": listed or 0,
             "7-day": change if change is not None else -9},
            tags=("cheap",) if self.under_vendor(item_id) else ())] = (item_id, None)
        return value

    def _sort_market(self, best):
        if self.market_tab.last_sort:
            self.market_tab.resort()
        else:
            self.market_tab.descending[best] = True
            self.market_tab.sort(best, toggle=False)

    def _chart_result(self, needle):
        # Nothing in the list matches what was typed: chart the item by name.
        if needle and not self.market_rows:
            for item_id in self.app.market:
                if needle in self.market_name(item_id).lower():
                    self.show_chart(item_id)
                    break
        elif self.chart_state["item"] is None and self.market_rows:
            first = self.market_tab.tree.get_children("")
            if first:
                self.show_chart(*self.market_rows[first[0]])
        else:
            self.draw_chart()

    def flip_limits(self):
        return economics.flip_limits(self.app.settings)

    def vendor_where(self, item_id):
        """Which vendor sells it and where: the one the addon saw, else the
        first vendor Questie names (your characters' side first)."""
        seen = self.app.vendor_seen.get(item_id)
        if seen:
            return "%s, %s" % seen if seen[1] else seen[0]
        kind, lines = self.item_where(item_id)
        if kind == "vendor" and lines:
            return lines[0].replace("Sold by ", "", 1)
        return ""

    def fill_above(self, needle):
        markup, min_profit = self.flip_limits()
        found = economics.above_vendor(self.app.market, self.app.vendor_prices, markup, min_profit)

        def listed_of(item_id):
            days = (self.app.market.get(item_id) or {}).get("days") or []
            return days[-1][3] if days and days[-1][3] is not None else None

        def white(item_id):
            return self.market_hide_white.get() and \
                ((self.app.art["cache"] or {}).get(str(item_id)) or {}).get("quality") == 1

        def selling(item_id):
            word, _scans = market_prices.turnover((self.app.market.get(item_id) or {}).get("days") or [])
            return self.SELLING_WORDS.get(word, "?"), self.SELLING_ORDER.get(word, 0)

        hidden = 0
        for r in found:
            if white(r["item"]):
                hidden += 1
                continue
            name = self.any_name(r["item"])
            where = self.vendor_where(r["item"])
            if needle and not self.matches(name, where):
                continue
            listed = listed_of(r["item"])
            sold, order = selling(r["item"])
            self.market_rows[self.market_tab.add(
                (name, altdata.price_text(r["charges"]), altdata.price_text(r["sells"]), altdata.price_text(r["profit"]),
                 "%d%%" % round(r["markup"] * 100),
                 "" if listed is None else format(listed, ","), sold, where),
                {"Item": name.lower(), "Vendor charges": r["charges"],
                 "Usual price": r["sells"], "Profit each": r["profit"],
                 "Markup": r["markup"], "Listed": listed or 0, "Selling?": order,
                 "Where": where.lower()},
                tags=("gain",) if order >= 2 else ())] = (r["item"], None)
        unpriced = 0
        if self.market_unpriced.get():
            db, _zones = self.questie_db()
            if db is not None:
                for item_id, record in self.app.market.items():
                    if item_id in self.app.vendor_prices or white(item_id):
                        continue
                    sells = market_prices.usual_price(record)
                    if not economics.possible_flip(sells, self.sell_prices().get(item_id), markup, min_profit):
                        continue
                    try:
                        if not db.item_sources(item_id).get("vendors"):
                            continue
                    except Exception:
                        continue
                    name = self.any_name(item_id)
                    where = self.vendor_where(item_id)
                    if needle and not self.matches(name, where):
                        continue
                    listed = listed_of(item_id)
                    sold, order = selling(item_id)
                    unpriced += 1
                    self.market_rows[self.market_tab.add(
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
                    round(markup * 100), altdata.price_text(min_profit), len(self.app.vendor_prices)))
        if unpriced:
            text += "   ·   %d in grey: no vendor price seen yet" % unpriced
        if hidden:
            text += "   ·   %d white items hidden" % hidden
        self.market_tab.footer.configure(text=text)

    def market_column_resized(self, event):
        # Made by's names are drawn to fit its width, so redraw after a drag.
        if self.market_tab.tree.identify_region(event.x, event.y) == "separator" or \
                self.market_hover.get("dragging"):
            self.market_hover["dragging"] = False
            self.app.callbacks.after(10, self.fill_market)
