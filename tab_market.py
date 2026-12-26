"""The Market tab: what to craft, sell or buy."""
import altdata
from auctions import DOUBT
from forever_altstatus.market import prices as market_prices
import errlog
import questiedb
import os
import theme
from forever_altstatus.market import profit as economics
from forever_altstatus.wording import plural
import tkinter as tk
from collections import defaultdict
from functools import partial
import itemsources
from tkinter import ttk
import weblinks

import gearplan
from pictures import Image, ImageTk
from marketchart import MarketChart
import marketsalvage
import widgets


class MarketTab(MarketChart):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.salvage = marketsalvage.Salvage(self)
        self.table = {}                 # {item: its scans}, on the side of the picked character

    def bind_navigation(self, nav):
        nav.on_click(self.market_tab, lambda iid: iid in self.market_rows and self.open_market_item(
            *self.market_rows[iid]))

        self.market_tab.context_menu(self.market_menu)
        self.wowhead_link = nav.wowhead_link
        nav.empty(lambda show: show(self.market_tab.body, None if self.app.auctions.table() else "market"))
        nav.visit(self.market_frame, self.follow)

    def refresh_markup(self):
        if self.market_view.get() == "Above vendor price":
            self.fill_market()

    def market_menu(self, iid):
        if iid not in self.market_rows:
            return []
        item, craft = self.market_rows[iid]
        makers = [(f"{who}'s {craft['profession']} recipes", partial(
            self.app.item_links.profession, who, craft["profession"], item))
            for who, _colour in craft["makers"][:4]] if craft else []
        return [("Item details", lambda: (self.app.panel.nav["stack"].clear(),
                                          self.open_market_item(*self.market_rows[iid]))),
                *makers,
                ("Look it up on wow-forever.gg", self.wowhead_link(weblinks.FOREVER_GG_ITEM, item)),
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_ITEM_PAGE, item))]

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
        self.app.help.add(self.market_frame, None,
                 "Prices come from Auctionator's scans at the auction house. One scan can "
                 "catch an odd price, so this tab goes by each item's usual price: the middle "
                 "of its cheapest listings over the last week of scans. Scan more often for "
                 "fresher numbers.")
        self.app.help.add(self.market_frame, "Crafting profit",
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
                 "learn says who sells or drops a recipe item and where. Repaid after is how many sales earn "
                 "back what the recipe costs. Grey rows come last: no way to learn them is known. Hover over Item, "
                 "Profession or How to learn for the item, the recipe with your characters' "
                 "skill in that profession, or the recipe (View > Settings turns these off).")
        self.app.help.add(self.market_frame, "Selling",
                 "What your shown characters hold in bags, bank and mail that has an auction "
                 "price, most valuable first, at the usual price. Listed is how many were up "
                 "for sale at the last scan; 7-day compares the last scan's price with the "
                 "week before it, so a big number may just be one odd scan.")
        self.app.help.add(self.market_frame, "Below sell-to-vendor price",
                 "Items listed on the auction house, at the last scan, for less than a vendor "
                 "pays for them: buy them and sell them to any vendor. These rows have a "
                 "green background, and so do rows in Crafting profit and Selling whose "
                 "cheapest listing is below what a vendor pays. What a vendor pays comes from "
                 "the Wowhead tooltips the window has fetched (hover items, or Data > Fetch "
                 "icons and tooltips, to learn more). The last scan's cheapest listing may be "
                 "a single item, and the deal may have gone since.")
        self.app.help.add(self.market_frame, "Below buy-from-vendor price",
                 "Items a vendor sells that are listed on the auction house, at the last "
                 "scan, for less than the vendor charges: if you need one, buy it there "
                 "rather than from the vendor. Saving each is the vendor's price less the "
                 "cheapest listing. Vendor prices are only known for vendors visited with the "
                 "Forever Alt Status addon; Vendor says which vendor and where.")
        self.app.help.add(self.market_frame, "Above vendor price",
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
        self.app.help.add(self.market_frame, marketsalvage.VIEW,
                 "Green and blue gear in your characters' bags, banks and mail, when one of them knows Enchanting. Sells for "
                 "is the better of the auction house and a vendor. Disenchanted is the average worth of the materials, from "
                 "Classic's odds. A single item can turn out better or worse. Gear that one of your characters could wear "
                 "is left out.")
        self.app.help.add(self.market_frame, "Price history",
                 "Click a row (or type a name in Find) for that item's price over the days "
                 "Auctionator scanned it: the gold line is each day's cheapest listing, the "
                 "grey bars how many were listed.")

    def _build_filters(self):
        market_bar = ttk.Frame(self.market_frame)
        market_bar.pack(side="top", fill="x")
        which, self.market_ticks = ttk.Frame(market_bar), ttk.Frame(market_bar)
        ttk.Label(which, text="Show:", padding=(4, 6)).pack(side="left")
        self.market_view = tk.StringVar(value="Crafting profit")
        self.market_box = ttk.Combobox(which, textvariable=self.market_view, state="readonly",
                                  width=26, values=("Crafting profit", "Selling",
                                                    "Below sell-to-vendor price",
                                                    "Below buy-from-vendor price",
                                                    "Above vendor price", marketsalvage.VIEW))
        self.market_box.pack(side="left")
        ttk.Label(which, text="Find:", padding=(14, 6, 4, 6)).pack(side="left")
        self.market_query = tk.StringVar()
        self.market_find = ttk.Entry(which, textvariable=self.market_query, width=30)
        self.market_find.pack(side="left")
        last = ttk.Frame(market_bar)
        self.age_label = ttk.Label(last, style="Small.TLabel", padding=(10, 0))
        self.age_label.pack(side="left")
        self.shopping_button = ttk.Button(last, text="Shopping list", command=lambda: self.app.shopping.open())
        self.shopping_button.pack(side="left")
        self.market_profitable = tk.BooleanVar(value=False)
        self.market_tick = ttk.Checkbutton(self.market_ticks, text="Only profitable",
                                      variable=self.market_profitable,
                                      command=lambda: self.fill_market())
        self.market_tick.pack(side="left", padx=(14, 0))
        self.market_learn = tk.BooleanVar(value=True)
        self.market_learn_tick = ttk.Checkbutton(self.market_ticks, text="Recipes they could learn",
                                            variable=self.market_learn,
                                            command=lambda: self.fill_market())
        self.market_learn_tick.pack(side="left", padx=(14, 0))
        self.market_unpriced = tk.BooleanVar(value=False)
        self.market_hide_white = tk.BooleanVar(value=bool(self.app.settings.get("flip_hide_white", False)))

        self.market_white_tick = ttk.Checkbutton(self.market_ticks, text="Hide white items",
                                            variable=self.market_hide_white,
                                            command=self.toggle_hide_white)
        for name, var, allowed in (("view", self.market_view, self.market_box.cget("values")),
                                   ("profitable", self.market_profitable, (False, True)),
                                   ("learn", self.market_learn, (False, True)),
                                   ("unpriced", self.market_unpriced, (False, True))):
            self.app.layout.remember_choice("market_" + name, var, allowed)
        self.market_unpriced_tick = ttk.Checkbutton(self.market_ticks, text="Vendor items with no price yet",
                                               variable=self.market_unpriced,
                                               command=lambda: self.fill_market())
        self.arrange_bar = widgets.drop_when_narrow(market_bar, which, self.market_ticks, last)
        self.app.layout.reflows.append(self.arrange_bar)

    def _build_split(self):
        self.market_split = ttk.PanedWindow(self.market_frame, orient="vertical")
        self.app.layout.remember_split("market", self.market_split)
        self.market_split.pack(fill="both", expand=True)

    def _build_columns(self):
        self.CRAFT_COLUMNS = (("Item", "Profession", "Made by", "How to learn", "Sells for",
                          "Reagents", "Profit", "Repaid after", "Listed", "7-day"),
                         (230, 100, 230, 100, 85, 85, 85, 90, 65, 60),
                         {"Sells for", "Reagents", "Profit", "Repaid after", "Listed", "7-day"})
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
        self.market_tab = self.app.layout.Table("Market", *self.CRAFT_COLUMNS, parent=self.market_split)
        self.market_tab.tree.tag_configure("loss", foreground=theme.BAD)
        self.market_tab.tree.tag_configure("gain", foreground=theme.GOOD)
        self.market_tab.tree.tag_configure("doubt", foreground=theme.WARN)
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
                          height=self.app.layout.px(170))
        self.chart.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

        self.market_rows = {}                     # table row -> (itemID, crafting row or None)
        self.market_tips_var = tk.BooleanVar(value=bool(self.app.settings.get("market_tooltips", True)))

    def _build_prices(self):
        self.chart_state = {"item": None, "craft": None}

        self.COLOUR_WORD = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}
        self.names_from, self.held_names = None, {}     # what market_name() last read, and the names in it
        self.name_pictures = {}                   # parts -> PhotoImage, all drawn for one size:
        self.pictures_for = None                  # (text size, width)
        self.picture_font = {}

        # Where recipe items come from, from QuestieDB (vendors with where they
        # stand, drops, chests, quests): read once, the first time it's wanted.
        self.recipe_places = {"db": None, "zones": {}, "tried": False, "cache": {}}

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

    def toggle_hide_white(self):
        self.app.settings["flip_hide_white"] = bool(self.market_hide_white.get())
        self.app.saving.persist_settings()
        self.fill_market()

    def sell_prices(self):
        """What a vendor pays for each item, from the cached Wowhead tooltips
        (worked out again only when the cache grows)."""
        cache = self.app.gear_tab.art["cache"] or {}
        if self.app.gear_tab.planner.sell_size != len(cache):
            self.app.gear_tab.planner.sell_prices = market_prices.vendor_sell_prices(cache)
            self.app.gear_tab.planner.sell_size = len(cache)
        return self.app.gear_tab.planner.sell_prices or {}

    def under_vendor(self, item_id):
        """True when the last scan's cheapest listing is below what a vendor pays."""
        record = self.table.get(item_id) or {}
        pays = self.sell_prices().get(item_id)
        return bool(pays and record.get("m") is not None and record["m"] < pays)

    def any_name(self, item_id):
        name = self.market_name(item_id)
        if name.startswith("item "):
            name = ((self.app.gear_tab.art["cache"] or {}).get(str(item_id)) or {}).get("name") or name
        return name

    def open_forever_gg(self, _event=None):
        import webbrowser
        if self.chart_state["item"]:
            webbrowser.open(weblinks.FOREVER_GG_ITEM % self.chart_state["item"])

    def market_name(self, item_id):
        known = self.app.item_names, self.app.items
        if self.names_from is None or any(a is not b for a, b in zip(self.names_from, known)):
            self.names_from = known               # both are replaced when the saved files are read again
            self.held_names = {r["id"]: r["item"] for r in self.app.items if r.get("id")}
        return self.held_names.get(item_id) or self.app.item_names.get(item_id) or "item %d" % item_id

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
                         "/System/Library/Fonts/Supplemental/Arial.ttf"):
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
            limit = int(self.market_tab.tree.column("#0", "width")) - self.app.layout.px(26)
        except tk.TclError:
            limit = self.app.layout.px(214)
        limit = max(limit, self.app.layout.px(40))
        if self.pictures_for != (theme.SIZE, limit):
            self.name_pictures.clear()            # those of another width are never asked for again
            self.pictures_for = theme.SIZE, limit
        key = tuple(parts)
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
        if self.app.gear_tab.planner.obj is not None:
            return self.app.gear_tab.planner.obj.db, self.app.gear_tab.planner.obj.zones
        if not self.recipe_places["tried"]:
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
        kind, lines = self.item_sources(item_id)
        return kind, [itemsources.text(line) for line in lines]

    def source_lines(self, item_id):
        try:
            return self.item_sources(item_id)[1]
        except Exception:                 # odd data in Questie: just say nothing
            errlog.note()
            return []

    def item_sources(self, item_id):
        db, zones = self.questie_db()
        if db is None:
            return None, []
        horde = [(self.app.by_name.get(w) or {}).get("race") in gearplan.HORDE_RACES for w in self.app.who.visible()]
        side = "H" if horde and sum(horde) * 2 > len(horde) else "A"
        return itemsources.Sources(db, zones, side).find(item_id)

    def reveal(self, item_id):
        """Select the item's row, leaving the view and filters alone. Its chart shows either way."""
        self.notebook.select(self.market_frame)
        iid = next((i for i, (item, _craft) in self.market_rows.items() if item == item_id), None)
        if iid:
            self.market_tab.tree.selection_set(iid)
            self.market_tab.tree.focus(iid)
            self.market_tab.tree.see(iid)
        else:
            self.app.say("%s isn't in this Market list. Its price chart is shown." % self.any_name(item_id))
        self.show_chart(item_id, self.market_rows[iid][1] if iid else None)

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

    def traders(self):
        """The characters shown who buy and sell at the auction house on this page."""
        return [who for who in self.app.who.visible() if self.app.auctions.table(who) is self.table]

    def show_age(self):
        """How old the prices are, and which side's they are when your characters are on both."""
        auctions, sides = self.app.auctions, {self.app.auctions.side(who) for who in self.app.order}
        age = auctions.age()
        if age and len(sides) > 1:
            age = {"A": "Alliance", "H": "Horde"}[auctions.side()] + ", " + age
        self.age_label.configure(text=age[:1].upper() + age[1:], style="Aged.TLabel" if auctions.aged() else "Small.TLabel")
        self.arrange_bar()

    def follow(self, _who):
        """The picked character may be on the other side, which has its own auction house."""
        if self.app.auctions.table() is not self.table:
            self.chart_state.update(item=None, craft=None)
            self.fill_market()
            self.app.navigation.mark_empty_tabs()

    def fill_market(self, *_):
        self.table = self.app.auctions.table()
        self.show_age()
        view = self.market_view.get()
        columns, best = self._view_layout(view)
        self._market_columns(columns, view)
        needle = self.market_query.get().strip().lower()
        self.market_tab.clear(view)
        self.market_rows.clear()
        if view == "Crafting profit":
            self._craft_profits(self.traders(), needle)
        elif view == "Above vendor price":
            self.fill_above(needle)
        elif view == "Below buy-from-vendor price":
            self._below_buy(needle)
        elif view == "Below sell-to-vendor price":
            self._below_sell(needle)
        elif view == marketsalvage.VIEW:
            self.salvage.fill(needle)
        else:
            self._holdings(self.traders(), needle)
        self._sort_market(best)
        self._chart_result(needle)

    def _view_layout(self, view):
        """Keep each view's default sort key beside its column definitions."""
        return {
            "Crafting profit": (self.CRAFT_COLUMNS, "Profit"),
            "Above vendor price": (self.ABOVE_COLUMNS, "Profit each"),
            "Below buy-from-vendor price": (self.CHEAPER_COLUMNS, "Saving each"),
            "Below sell-to-vendor price": (self.BELOW_COLUMNS, "Gain each"),
            marketsalvage.VIEW: (marketsalvage.COLUMNS, "Gain each"),
        }.get(view, (self.SELL_COLUMNS, "Total"))

    def _market_columns(self, columns, view):
        crafting = view == "Crafting profit"
        above = view == "Above vendor price"
        changed = self.market_tab.columns != columns[0] or self.market_tab.unshared
        if self.market_tab.columns != columns[0]:
            self.market_tab.set_columns(*columns)
        if crafting and ImageTk:
            self.market_tab.tree.configure(show=("tree", "headings"))
            self.market_tab.tree.heading("#0", text="Made by", anchor="w",
                                    command=lambda: self.market_tab.sort("Made by"))
            self.market_tab.tree.column("#0", width=self.app.layout.px(170), stretch=False, minwidth=self.app.layout.px(80))
        else:
            self.market_tab.tree.configure(show="headings")
        if changed:
            self.market_tab.share()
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
        self.app.callbacks.after_idle(self.arrange_bar, name="market-bar")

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

    def crafts(self, allowed, learn):
        mine = {who: profs for who, profs in self.app.recipes.items() if who in allowed}
        return economics.crafting_profit(
            mine, self.table, self.app.vendor_ids, self.app.vendor_prices,
            self.app.catalog if learn else None,
            {who: self.app.prof_rows.get(who, {}) for who in allowed})

    def _craft_profits(self, allowed, needle):
        rows = self._with_ways(self.crafts(allowed, self.market_learn.get()))
        shown_rows = 0
        for row in rows:
            name = self._matching_craft(row, needle)
            if name is None:
                continue

            self._craft_row(row, name)
            shown_rows += 1
        good = [r for r in rows if economics.profitable(r["profit"])]
        doubtful = sum(1 for r in good if self.doubt(r["item"]))
        known = sum(1 for r in rows if r["makers"])
        lost = sum(1 for r in good if self.out_of_reach(r))
        self.market_tab.hide_empty("Repaid after")
        self.market_tab.footer.configure(
            text="%d of %d items with an auction price (%d known, %d could be "
                 "learned)   ·   %d make a profit%s" % (
                     shown_rows, len(rows), known, len(rows) - known, len(good),
                     ", %d of them at a doubtful price (?), listed last" % doubtful if doubtful else "") +
            ("   ·   %d grey: no known way to learn the recipe" % lost if lost else ""))

    def _with_ways(self, rows):
        """Each craft nobody knows yet with its way to learn it: (whether one is known, cost)."""
        held, learn = {r.get("id") for r in self.app.items}, self.app.professions_tab.learn
        for row in rows:
            row["way"] = (True, None) if row["makers"] else learn.price(row, held)
        return rows

    def out_of_reach(self, row):
        return not row["makers"] and (not row["way"][0] or self.market_name(row["item"]).startswith("item "))

    def _repaid(self, row):
        """-> (how many sales earn back the recipe, or None; in words)"""
        times = None if row["makers"] or self.out_of_reach(row) else economics.repaid(row["way"][1], row["profit"])
        return times, "" if times is None else plural(times, "sale")

    def _worth(self, row, doubtful):
        """The order by profit: sound prices, doubtful ones, recipes with no known way to learn them, then losses."""
        if row["profit"] is None:
            return -1e12
        lost = self.out_of_reach(row)
        return market_prices.rank(market_prices.rank(row["profit"], doubtful or lost), lost)

    def doubt(self, item_id):
        return market_prices.doubt(self.table.get(item_id) or {})

    @staticmethod
    def _profit_text(profit):
        if profit is None:
            return "?"
        if profit < 0:
            return "-" + altdata.price_text(-profit)
        return altdata.price_text(profit)

    def _craft_tags(self, row, profit):
        tags = ("loss",) if profit is not None and profit < 0 else ("gain",) if profit else ()
        if tags == ("gain",) and self.doubt(row["item"]):
            tags = ("doubt",)
        if self.out_of_reach(row):
            tags = ("unpriced",)
        if not row["makers"]:
            tags += ("learnable",)
        if self.under_vendor(row["item"]):
            tags += ("cheap",)
        return tags

    def _craft_row(self, row, name):
        record = self.table.get(row["item"]) or {}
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
        doubtful = self.doubt(row["item"])
        times, repaid = self._repaid(row)
        cells = (label, row["profession"], who_text, learn, altdata.price_text(row["sells"]) + DOUBT * bool(doubtful),
                 "?" if row["cost"] is None else altdata.price_text(row["cost"]),
                 self._profit_text(profit), repaid,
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
             "Profit": self._worth(row, doubtful), "Repaid after": 1e12 if times is None else times,
             "Listed": listed or 0, "7-day": change if change is not None else -9},
            tags=tags)
        if picture:
            self.market_tab.tree.item(iid, image=picture)
        self.market_rows[iid] = (row["item"], row)

    def _below_buy(self, needle):
        for r in market_prices.cheaper_than_vendor(self.table, self.app.vendor_prices):
            name = self.any_name(r["item"])
            where = self.vendor_where(r["item"])
            if needle and not self.matches(name, where):
                continue
            days = (self.table.get(r["item"]) or {}).get("days") or []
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
        found = market_prices.below_vendor(self.table, self.sell_prices())
        for r in found:
            name = self.any_name(r["item"])
            if needle and not self.matches(name):
                continue
            days = (self.table.get(r["item"]) or {}).get("days") or []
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
            if item_id not in self.table:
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
        record = self.table[item_id]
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
            (h["name"], count_text, who_text, altdata.price_text(each) + DOUBT * bool(self.doubt(item_id)), altdata.price_text(value),
             altdata.price_text(record["m"]), altdata.price_text(pays) if pays else "",
             "" if listed is None else format(listed, ","),
             self.change_text(change)),
            {"Item": h["name"].lower(), "Count": h["count"],
             "Held by": who_text.lower(), "Each": each, "Total": market_prices.rank(value, self.doubt(item_id)),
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
            for item_id in self.table:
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
        found = economics.above_vendor(self.table, self.app.vendor_prices, markup, min_profit)

        def listed_of(item_id):
            days = (self.table.get(item_id) or {}).get("days") or []
            return days[-1][3] if days and days[-1][3] is not None else None

        def white(item_id):
            return self.market_hide_white.get() and \
                ((self.app.gear_tab.art["cache"] or {}).get(str(item_id)) or {}).get("quality") == 1

        def selling(item_id):
            word, _scans = market_prices.turnover((self.table.get(item_id) or {}).get("days") or [])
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
            doubtful = self.doubt(r["item"])
            self.market_rows[self.market_tab.add(
                (name, altdata.price_text(r["charges"]), altdata.price_text(r["sells"]) + DOUBT * bool(doubtful),
                 altdata.price_text(r["profit"]),
                 "%d%%" % round(r["markup"] * 100),
                 "" if listed is None else format(listed, ","), sold, where),
                {"Item": name.lower(), "Vendor charges": r["charges"],
                 "Usual price": r["sells"], "Profit each": market_prices.rank(r["profit"], doubtful),
                 "Markup": r["markup"], "Listed": listed or 0, "Selling?": order,
                 "Where": where.lower()},
                tags=("doubt",) if doubtful else ("gain",) if order >= 2 else ())] = (r["item"], None)
        unpriced = 0
        if self.market_unpriced.get():
            db, _zones = self.questie_db()
            if db is not None:
                for item_id, record in self.table.items():
                    if item_id in self.app.vendor_prices or white(item_id):
                        continue
                    sells = market_prices.usual_price(record)
                    if not economics.possible_flip(sells, self.sell_prices().get(item_id), markup, min_profit):
                        continue
                    try:
                        if not db.item_sources(item_id).get("vendors"):
                            continue
                    except questiedb.DAMAGED:
                        errlog.note()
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
