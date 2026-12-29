"""The Bags & Mail tab."""
from forever_app.items.biggerbags import BiggerBags
from forever_app.window.findbox import FindBox
from forever_app.program import macos
from forever_app.saved import inventoryfacts
from forever_app.window import theme
from forever_ui.canvaskeys import CanvasKeys
from forever_altstatus import bagsize
from forever_altstatus.saved import endings
import tkinter as tk
from collections import defaultdict
from forever_app.saved.altdata import money
from forever_app.window.theme import DOLL_BG, QUALITY, dense
from forever_altstatus.saved.mail import MAIL_WARN_DAYS, inventory_worth, mail_time, ran_out, slots_worth, soon
from forever_altstatus.wording import plural
from tkinter import ttk
from forever_app.online import weblinks
from forever_app.window import widgets
from forever_app.items.roomui import MakeRoom

from forever_app.window.pictures import ImageTk, item_icon


class BagsTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.room = MakeRoom(self)
        self.bigger = BiggerBags(app)

    def refresh_icons(self, arrivals):
        for item in arrivals:
            if self.bag_photos.get(item) is None:
                self.bag_photos.pop(item, None)
        self.draw_inventory()

    def bind_navigation(self, nav):
        nav.visit(self.bag_frame, self.visit)
        nav.empty(lambda show: show(self.bag_canvas, None if self.app.bags or self.app.mail else "bags"))

    def visit(self, who):
        if who and who != self.bag_state["who"]:
            self.fill_bags()
        if self.bag_state.get("widen"):
            self.app.callbacks.after(250, self.bag_state["widen"])

    def build(self):
        self._build_overview()
        self._build_inventory()
        self._build_events()
        self._build_publish()

    def _build_overview(self):
        # ---- Bags, bank and mail -------------------------------------------------------------
        # One tab, two sides: every character's bags at a glance on the left, and
        # the one picked shown Baganator-style on the right - bags, bank and mail as
        # grids of item buttons with a search box that fades what doesn't match.
        # Click an item for its details in the details panel.
        self.bag_frame = ttk.Frame(self.notebook)
        self.bag_label = "Bags & Mail"
        self.notebook.add(self.bag_frame, text=self.bag_label)
        self.app.help.add(self.bag_frame, "Overview",
                 "Each box is one bag: the number is its slots, brighter = bigger, and a "
                 "gold corner means it is soulbound. Hover a bag for its name. Click a "
                 "character for their bags, bank and mail. A red Mail count means a letter "
                 "may expire within %d days. Click the count to jump to the mailbox." % MAIL_WARN_DAYS)
        self.app.help.add(self.bag_frame, "Inventory",
                 "Search by item or mail sender. Safe marks finished or unavailable quest items. Hover for reasons. Click an item "
                 "for details or right-click for Wowhead. Worth goes by the usual auction prices "
                 "of the items. Mail money is shown separately.")
        self.app.help.add(self.bag_frame, "Mail",
                 "Soonest first unless sorted by quality. Red means under %d days, amber "
                 "under 7. Hover for the sender and return status. Returned mail is deleted "
                 "at expiry. Reopen the mailbox and log out to update "
                 "the estimates. They come from the addon that saw the mailbox last." % MAIL_WARN_DAYS)
        self.bag_split = ttk.PanedWindow(self.bag_frame, orient="horizontal")
        self.bag_split.pack(side="top", fill="both", expand=True)
        over_box = ttk.Frame(self.bag_split)
        self.bag_split.add(over_box, weight=0)
        self.bag_canvas = tk.Canvas(over_box, bg=DOLL_BG, highlightthickness=0, width=dense(470))
        self.bag_ybar = ttk.Scrollbar(over_box, orient="vertical", command=self.bag_canvas.yview)
        self.bag_canvas.configure(yscrollcommand=self.bag_ybar.set)
        self.bag_ybar.pack(side="right", fill="y")
        self.bag_xbar = ttk.Scrollbar(over_box, orient="horizontal", command=self.bag_canvas.xview)
        self.bag_canvas.configure(xscrollcommand=self.bag_xbar.set)
        self.bag_canvas.pack(side="left", fill="both", expand=True)

        self.inv_box = tk.Frame(self.bag_split, bg=theme.BG)
        self.bag_split.add(self.inv_box, weight=1)
        self.app.layout.remember_split("bags", self.bag_split,
                       lambda total: self.bag_state["widen"]())
        self.inv_top = tk.Frame(self.inv_box, bg=theme.BG)
        self.inv_top.pack(fill="x", padx=10, pady=(8, 4))
        self.inv_named, self.inv_find = tk.Frame(self.inv_top, bg=theme.BG), tk.Frame(self.inv_top, bg=theme.BG)
        self.inv_title = tk.Label(self.inv_named, text="", bg=theme.BG, fg=theme.GOLD,
                             font=theme.font(3, True))

    def _build_inventory(self):
        self.inv_title.pack(side="left")
        ttk.Button(self.inv_named, text="Make room", command=lambda: self.make_room(self.bag_state["who"])).pack(
            side="left", padx=(12, 4))
        ttk.Button(self.inv_named, text="Bigger bags", command=self.bigger.open).pack(side="left", padx=4)
        self.bag_query = tk.StringVar()
        self.bag_search = FindBox(self.inv_find, self.bag_query, 12)
        self.bag_search.pack(side="right", fill="x", expand=True)
        tk.Label(self.inv_find, text="Search", bg=theme.BG, fg=theme.DIM).pack(side="right", padx=6)
        self.arrange_top = widgets.drop_when_narrow(self.inv_top, self.inv_named, self.inv_find)
        self.app.layout.reflows.append(self.arrange_top)
        self.fetch_btn = ttk.Button(self.inv_box, text="Fetch icons")
        inv_tools = tk.Frame(self.inv_box, bg=theme.BG)
        inv_tools.pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(inv_tools, text="Highlight", bg=theme.BG, fg=theme.DIM).grid(row=0, column=0)
        inv_tools.columnconfigure(1, weight=1)
        self.BAG_FILTERS = ("Everything", "Junk (grey)", "Uncommon and better", "Rare and better",
                       "Not bound (tradeable)", "Soulbound", "Stacks of 2 or more", "Safe to destroy only")
        self.bag_filter = tk.StringVar(value=self.BAG_FILTERS[0])
        self.bag_filter_box = ttk.Combobox(inv_tools, textvariable=self.bag_filter, values=self.BAG_FILTERS,
                                      state="readonly", width=10)
        self.bag_filter_box.grid(row=0, column=1, sticky="ew", padx=6)
        self.bag_sorted = tk.BooleanVar(value=bool(self.app.settings.get("bags_sorted", False)))
        self.sort_button = ttk.Checkbutton(inv_tools, text="Sort by quality and name", variable=self.bag_sorted,
                                      command=lambda: (self.app.settings.__setitem__("bags_sorted", self.bag_sorted.get()),
                                                       self.app.saving.persist_settings(), self.draw_inventory()))

        inv_tools.bind("<Configure>", self.fit_tools)
        self.bag_worth = tk.Label(self.inv_box, text="", bg=theme.BG, fg=theme.GOLD,
                             font=theme.font(-1), justify="left", anchor="w")
        self.bag_worth.pack(fill="x", padx=10, pady=(0, 4))
        self.inv_body = tk.Frame(self.inv_box, bg=theme.BG)
        self.inv_body.pack(fill="both", expand=True, padx=(6, 0), pady=(0, 4))
        self.inv_canvas = tk.Canvas(self.inv_body, bg=theme.BG, highlightthickness=0)
        inv_ybar = ttk.Scrollbar(self.inv_body, orient="vertical", command=self.inv_canvas.yview)
        self.inv_canvas.configure(yscrollcommand=inv_ybar.set)
        inv_ybar.pack(side="right", fill="y")
        self.inv_canvas.pack(side="left", fill="both", expand=True)
        self.bag_state = {"who": None, "fetched": set(), "width": 0}

        # Bound once: binding at every redraw would leave the old commands behind.
        self.boxes = {}             # tag of a bag in the overview -> the bag
        self.bag_canvas.tag_bind("bag", "<Enter>", self.over_bag)
        self.bag_canvas.tag_bind("bag", "<Leave>", self.app.tooltip.hide)
        for tag, pick in (("mail_count", self.pick_mail), ("row", self.pick_row)):
            self.bag_canvas.tag_bind(tag, "<Button-1>", pick)
            self.bag_canvas.tag_bind(tag, "<Enter>", lambda e: self.bag_canvas.configure(cursor="hand2"), add="+")
            self.bag_canvas.tag_bind(tag, "<Leave>", lambda e: self.bag_canvas.configure(cursor=""), add="+")

        self.bag_canvas.bind("<Configure>", self.overview_resized)
        for change in ("<Configure>", "<Map>"):
            self.bag_split.bind(change, lambda e: self.bag_state["widen"]() if "widen" in self.bag_state else None, add="+")

        inv_ybar.configure(command=self.manual_scroll)
        self.inv_canvas.bind("<Map>", lambda e: self.app.callbacks.after_idle(self.scroll_mail))

        self.bag_photos = {}

    def _build_events(self):
        self.SLOT_PX, self.GAP = dense(41), dense(3)

        # Bind once for the whole grid. Resizing and typing in Search can
        # rebuild hundreds of cells without registering new Tcl callbacks.
        self.hit_cells = {}

        for sequence, action in (("<Enter>", "hover"), ("<ButtonRelease-1>", "open"),
                                 ("<Button-3>", "menu"), ("<Button-2>", "menu")):
            self.inv_canvas.tag_bind("cell", sequence, lambda e, a=action: self.cell_event(e, a))
        self.inv_canvas.tag_bind("cell", "<Leave>", lambda e: (self.inv_canvas.configure(cursor=""), self.app.tooltip.hide()))

        self.inv_canvas.bind("<Configure>", self.inv_resized)
        self.inv_canvas.bind("<Map>", self.draw_inventory)
        self.bag_query.trace_add("write", lambda *_: self.draw_inventory())
        self.bag_filter_box.bind("<<ComboboxSelected>>", lambda e: self.draw_inventory())

        # The same from the keyboard: slots here, and one stop for each character in the overview.
        self.slot_keys = CanvasKeys(
            self.inv_canvas, lambda: [(cell, self.inv_canvas.coords(target)) for target, cell in self.hit_cells.items()],
            lambda cell: self.use_cell(None, "open", cell), menu=lambda event, cell: self.use_cell(event, "menu", cell),
            hover=lambda event, cell: self.use_cell(event, "hover", cell), leave=self.app.tooltip.hide)
        self.row_keys = CanvasKeys(self.bag_canvas, self.overview_rows, self.show_bags)

        self.bag_wheel(self.inv_canvas)
        self.bag_wheel(self.bag_canvas)

    def _build_publish(self):
        self.app.tab(self.notebook, self.bag_frame, self.fill_bags)
        self.app.commands.add("make-room", "Make room in the bags", lambda: self.make_room(self.app.panel.detail_who()),
                              aliases=("full bags", "sell", "vendor"), enabled=lambda: bool(self.app.panel.detail_who()))

    def make_room(self, who):
        """What this character could sell, send or bank."""
        if who:
            self.app.panel.nav["stack"].clear()
            self.room.open(who)

    def fit_tools(self, event):
        if event.width < self.app.layout.px(430):
            self.sort_button.grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 0))
        else:
            self.sort_button.grid(row=0, column=2, columnspan=1, sticky="e", pady=0)

    def unit_price(self, slot):
        """What one of these usually sells for, or None."""
        return self.bag_prices(self.bag_state["who"]).get(endings.of(slot))

    def bag_prices(self, who):
        """{kind of item: its usual price}, for what this character has."""
        if self.bag_state.get("prices_from") is not self.app.items:
            known = defaultdict(dict)
            for row in self.app.items:
                if row.get("unit") is not None:
                    known[row["character"]][endings.of(row)] = row["unit"]
            self.bag_state.update(prices=known, prices_from=self.app.items)
        return self.bag_state["prices"].get(who, {})

    def filter_ok(self, s):
        f = self.bag_filter.get()
        q = s["quality"] or 0
        return {"Junk (grey)": q == 0,
                "Uncommon and better": q >= 2,
                "Rare and better": q >= 3,
                "Not bound (tradeable)": s["bound"] is False,
                "Soulbound": bool(s["bound"]),
                "Stacks of 2 or more": s["count"] > 1}.get(f, True)

    def size_colour(self, slots):
        """Darker for small bags, brighter for big ones."""
        for limit, colour in theme.BAG_SIZES:
            if slots <= limit:
                return colour
        return theme.BAG_BIGGEST

    def bag_lines(self, b):
        if b["kind"] == "empty":
            return ["Empty bag slot", "No bag equipped here"]
        lines = [b["name"] or "Bag", "%d slots, %d free" % (b["slots"], b["free"])]
        if bagsize.special(b):
            lines.append("For one kind of thing, so not counted under Free")
        if "tab_id" in b:
            lines.append("Bank tab %d (%s)" % (b["tab_id"], b["source"]))
        if b["kind"] in ("bag",):
            if b["bound"] is not None:
                lines.append("Soulbound" if b["bound"] else "Not bound - can be traded")
        return lines

    @staticmethod
    def draw_corner(c, right, top, side, tags=()):
        """The gold corner of what is soulbound."""
        c.create_polygon(right - side, top, right, top, right, top + side, fill=theme.GOLD, outline="", tags=tags)

    def draw_bag(self, c, x, y, b, w):
        """One bag box; returns its canvas tag for hover binding."""
        tag, h = "bag%d_%d" % (x, y), dense(30)
        if b["kind"] == "empty":
            c.create_rectangle(x, y, x + w, y + h, outline=theme.EMPTY_TEXT, dash=(3, 3),
                               fill="", tags=tag)
            c.create_text(x + w / 2, y + h / 2, text="-", fill=theme.BAG_DASH,
                          font=theme.font(), tags=tag)
        else:
            c.create_rectangle(x, y, x + w, y + h, fill=self.size_colour(b["slots"]),
                               outline=QUALITY.get(b["quality"], theme.BAG_PLAIN)
                               if b["kind"] == "bag" else theme.BAG_OTHER, tags=tag)
            c.create_text(x + w / 2, y + h / 2, text=str(b["slots"]), fill=theme.WHITE,
                          font=theme.font(2, True), tags=tag)
            if b["bound"]:
                self.draw_corner(c, x + w - 1, y + 1, dense(11), tag)
        c.addtag_withtag("bag", tag)
        self.boxes[tag] = b
        return tag

    def over_bag(self, event):
        for tag in self.bag_canvas.gettags("current"):
            if tag in self.boxes:
                self.app.tooltip.show(event, self.bag_lines(self.boxes[tag]), theme.WHITE)

    def pick_row(self, _event):
        for tag in self.bag_canvas.gettags("current"):
            if tag.startswith("row_"):
                self.show_bags(self.app.who.visible()[int(tag[len("row_"):])])
                break

    def pick_mail(self, _event):
        for tag in self.bag_canvas.gettags("current"):
            if tag.startswith("inbox_"):
                self.open_baganator(tag[len("inbox_"):], to_mail=True)
                break

    def fill_bags(self):
        """The overview: one row per character, their bags as boxes."""
        c = self.bag_canvas
        c.delete("all")
        self.boxes.clear()
        self.app.tooltip.hide()
        names = self.app.who.visible()
        who = self.app.who.current_character()
        if who:
            if who != self.bag_state["who"]:
                self.bag_state.pop("jump", None)
                self.inv_canvas.yview_moveto(0)
            self.bag_state["who"] = who
        elif self.bag_state["who"] not in names:
            self.bag_state["who"] = names[0] if names else None
        fg, dim, bold = theme.TEXT, theme.DIM, theme.font(-1, True)
        row_h = max(dense(40), self.app.layout.px(30) + dense(10))
        box_w = max(dense(28), self.app.layout.measure("20", 2, True) + dense(6))
        x_lvl = dense(20) + max(self.app.layout.measure("Character", -1, True),
                         max((self.app.layout.measure(n, 1, True) for n in names), default=0))
        x_bags = x_lvl + max(self.app.layout.measure("Lvl", -1, True), self.app.layout.measure("60")) + dense(12)
        x_free = x_bags + 5 * (box_w + dense(3)) + self.app.layout.measure("Free", -1, True) + dense(5)
        x_bank = x_free + dense(12)
        x_mail = x_bank + max(self.app.layout.measure("Bank free", -1, True), self.app.layout.measure("120 of 120")) + dense(12)
        x_mail += max(self.app.layout.measure("Mail", -1, True), self.app.layout.measure("100", 1, True))
        x_worth = x_mail + self.app.layout.measure("9999g 99s") + dense(14)
        for x, text in (dense(10), "Character"), (x_lvl, "Lvl"), (x_bags, "Bags"), (x_bank, "Bank free"):
            c.create_text(x, dense(14), text=text, anchor="w", fill=theme.GOLD, font=bold)
        for x, text in (x_free, "Free"), (x_mail, "Mail"), (x_worth, "Worth"):
            c.create_text(x, dense(14), text=text, anchor="e", fill=theme.GOLD, font=bold)
        for r, w in enumerate(names):
            y = dense(30) + r * row_h
            middle = y + dense(15)
            row, b = self.app.by_name[w], self.app.bags.get(w)
            band = "row_%d" % r, "row"
            picked = w == self.bag_state["who"]
            c.create_rectangle(0, y - dense(4), dense(2000), y + row_h - dense(6), width=0, tags=band,
                               fill=theme.SELECT if picked else
                               theme.STRIPE if r % 2 == 0 else DOLL_BG)
            c.create_text(dense(10), middle, text=w, anchor="w",
                          fill=theme.class_colour(row.get("class")),
                          font=theme.font(1, True), tags=band)
            c.create_text(x_lvl, middle, text=str(row["level"]), anchor="w", fill=dim,
                          tags=band)
            cells = self.app.mail.get(w)
            urgent = soon(cells)
            mail_tag = "inbox_" + w
            c.create_text(x_mail, middle, text="–" if cells is None else str(len(cells)),
                          anchor="e", fill=theme.BAD if urgent else theme.LINK,
                          font=theme.font(1, True), tags=(mail_tag, "mail_count"))
            worth = inventory_worth(b, cells, self.bag_prices(w))
            if worth:
                c.create_text(x_worth, middle, anchor="e", fill=theme.GOLD, tags=band,
                              text=theme.money(worth) if worth < 10000 else
                              "%dg %02ds" % (worth // 10000, worth // 100 % 100))
            if not b:
                c.create_text(x_bags, middle, anchor="w", fill=dim, tags=band,
                              text="No bags recorded")
                continue
            for i, bag in enumerate(b["bags"]):
                tag = self.draw_bag(c, x_bags + i * (box_w + dense(3)), y, bag, box_w)
                for part in band:
                    c.addtag_withtag(part, tag)
            free = sum(g["free"] for g in bagsize.ordinary(b["bags"]))
            c.create_text(x_free, middle, text=str(free), anchor="e", tags=band,
                          fill=theme.BAD if free <= 3 else fg, font=theme.font(1, True))
            text, colour = self.bank_room(b["bank"])
            c.create_text(x_bank, middle, anchor="w", fill=colour, text=text, tags=band)
        wide = x_worth + dense(10)
        c.configure(scrollregion=(0, 0, wide, dense(40) + len(names) * row_h), width=wide)

        def widen():
            if not self.bag_split.winfo_ismapped():
                return
            # Leave a usable item grid when a larger font or the drawer
            # constrains the overview. All columns remain reachable.
            room = max(dense(120), self.bag_split.winfo_width() - max(dense(320), self.app.layout.px(214)))
            need = wide + self.bag_ybar.winfo_reqwidth()
            at = self.bag_split.sashpos(0)
            target = min(room, need if at == self.bag_state.get("auto_width") else max(at, need))
            self.bag_state["auto_width"] = min(room, need)
            if at != target:
                self.bag_split.sashpos(0, target)
        self.widen_soon(widen)
        self.draw_inventory()
        self.row_keys.redrawn()

    @staticmethod
    def bank_room(bank):
        """-> (words, colour)"""
        if bank is None:
            return "not opened", theme.DIM
        free, total = (sum(g[k] for g in bagsize.ordinary(bank)) for k in ("free", "slots"))
        return "%d of %d" % (free, total), theme.BAD if free <= 3 else theme.TEXT

    def widen_soon(self, widen):
        self.bag_state["widen"] = widen
        self.app.callbacks.after_idle(widen)

    def overview_rows(self):
        c, rows = self.bag_canvas, []
        for r, who in enumerate(self.app.who.visible()):
            box = c.coords("row_%d" % r)
            if box:
                rows.append((who, (dense(4), box[1] + dense(3), c.winfo_width() - dense(6), box[3] - dense(3))))
        return rows

    def overview_resized(self, event):
        if event.width < self.bag_canvas.winfo_reqwidth():
            self.bag_xbar.pack(side="bottom", fill="x", before=self.bag_canvas)
        else:
            self.bag_xbar.pack_forget()
            self.bag_canvas.xview_moveto(0)

    def show_bags(self, who):
        """Publish a character choice across tabs."""
        self.app.who.choose_character(who)
        for key in ("jump", "found", "found_y"):
            self.bag_state.pop(key, None)
        if self.bag_state["who"] != who:
            self.inv_canvas.yview_moveto(0)
        self.bag_state["who"] = who
        self.fill_bags()

    def open_baganator(self, who, to_mail=False):
        self.notebook.select(self.bag_frame)
        self.show_bags(who)
        if to_mail:
            # Let the notebook restore its parked page and divider first.
            self.bag_state["jump"] = who
            self.app.callbacks.after_idle(self.scroll_mail)
        else:
            self.inv_canvas.yview_moveto(0)

    def find_item(self, who, item_id, place):
        """Frame every stack of an item, and scroll to it in the bags, bank or mail."""
        self.notebook.select(self.bag_frame)
        self.show_bags(who)
        self.bag_state.update(found=item_id, place=place, jump=who)
        self.draw_inventory()
        self.app.callbacks.after_idle(self.scroll_mail)

    def scroll_mail(self):
        if self.bag_state.get("jump") and self.bag_state["jump"] == self.bag_state["who"] and self.inv_canvas.winfo_ismapped():
            y = self.bag_state["mail_y"] if self.bag_state.get("found_y") is None else self.bag_state["found_y"]
            self.inv_canvas.yview_moveto(y / self.bag_state["height"])

    def manual_scroll(self, *args):
        self.bag_state.pop("jump", None)
        self.inv_canvas.yview(*args)

    def bag_icon(self, item_id):
        if item_id not in self.bag_photos:
            self.bag_photos[item_id] = item_icon(item_id, self.app.gear_tab.art["cache"], self.SLOT_PX - dense(4))
        return self.bag_photos[item_id]

    def item_menu(self, event, kind):
        m, item_id = widgets.fresh_menu(self.inv_canvas), endings.number(kind)
        m.add_command(label="Item details", command=lambda: (
            self.app.panel.nav["stack"].clear(), self.app.panel.open_item(item_id)))
        if item_id in self.app.auctions.table():
            m.add_command(label="Show in Market", command=lambda: self.app.item_links.market(kind))
        m.add_command(label="Open on Wowhead", command=lambda: self.app.panel.open_link(
            ("url", weblinks.WOWHEAD_ITEM_PAGE % item_id)))
        widgets.show_menu(m, event.x_root, event.y_root)

    def cell_event(self, event, action):
        current = self.inv_canvas.find_withtag("current")
        if current and current[0] in self.hit_cells:
            self.use_cell(event, action, self.hit_cells[current[0]])

    def use_cell(self, event, action, cell):
        kind, lines, colour = cell
        if action == "hover":
            self.inv_canvas.configure(cursor="hand2" if kind else "")
            self.app.tooltip.show(event, lines, colour)
        elif kind and action == "open":
            self.app.tooltip.hide()
            self.app.panel.nav["stack"].clear()
            self.app.panel.open_item(endings.number(kind))
        elif kind:
            self.item_menu(event, kind)

    def hit_box(self, c, x, y, width, height, kind, lines, colour):
        target = c.create_rectangle(x, y, x + width, y + height, outline="", fill="", tags="cell")
        self.hit_cells[target] = kind, lines, colour

    def draw_coins(self, c, x, y, cash):
        mid = x + self.SLOT_PX / 2
        c.create_oval(x + dense(14), y + dense(3), x + dense(27), y + dense(16),
                      fill=theme.QUEST_MARK, outline=theme.GOLD, width=dense(2))
        c.create_oval(x + dense(17), y + dense(6), x + dense(24), y + dense(13), outline=theme.QUEST_RING)
        amount = theme.money(cash)
        if cash >= 10000:
            amount = amount.replace(" ", "\n", 1)
        c.create_text(mid, y + dense(29), text=amount, fill=theme.GOLD,
                      font=(theme.FAMILY, macos.points(7), "bold"), justify="center")

    def lights_up(self, s, needle):
        """Whether both Highlight and Search leave this one bright. The Search box says how many do."""
        lit = self.filter_ok(s) if s["id"] else self.bag_filter.get() == self.BAG_FILTERS[0]
        match = lit and (not needle or needle in s["name"].lower() or needle in s.get("sender", "").lower())
        if lit:
            self.matching.append(match)
        return match

    def draw_cell(self, c, x, y, s, needle, in_mail=False):
        item = s["id"]
        why = () if in_mail else self.safe.get(item)
        if self.bag_filter.get() == "Safe to destroy only" and not why:
            return
        cash = s.get("money", 0)
        name = s["name"]
        match = self.lights_up(s, needle)
        border = QUALITY.get(s["quality"], theme.WHITE) if (s["quality"] or 0) >= 2 else theme.BORDER
        c.create_rectangle(x, y, x + self.SLOT_PX, y + self.SLOT_PX, fill=theme.SLOT_BG,
                           outline=border, width=dense(2) if border != theme.BORDER else 1)
        photo = self.bag_icon(item) if item else None
        mid = x + self.SLOT_PX / 2
        if not item and cash:
            self.draw_coins(c, x, y, cash)
        elif not item:
            left, right, top = x + dense(6), x + dense(35), y + dense(11)
            c.create_rectangle(left, top, right, y + dense(30), outline=theme.TEXT)
            c.create_line(left, top, mid, y + dense(23), right, top, fill=theme.TEXT)
        elif photo is not None:
            c.create_image(mid, y + self.SLOT_PX / 2, image=photo)
        else:
            c.create_text(mid, y + self.SLOT_PX / 2 - dense(2),
                          text="".join(p[0] for p in name.split()[:2]),
                          fill=QUALITY.get(s["quality"], theme.WHITE),
                          font=(theme.FAMILY, macos.points(10), "bold"))
        if s["bound"]:
            self.draw_corner(c, x + self.SLOT_PX - 1, y + 1, dense(11))
        if item and s["count"] > 1:
            for offset, colour in ((0, theme.BLACK), (1, theme.WHITE)):
                c.create_text(x + self.SLOT_PX - dense(2) - offset, y + self.SLOT_PX - dense(1) - offset, anchor="se",
                              text=str(s["count"]), fill=colour, font=(theme.FAMILY, 8, "bold"))
        lines = [name]
        if why:
            c.create_rectangle(x + dense(2), y + dense(2), x + dense(30), y + dense(15), fill=theme.SAFE_BG, outline="")
            c.create_text(x + dense(16), y + dense(8), text="Safe", fill=theme.SAFE_TEXT, font=(theme.FAMILY, 8, "bold"))
            lines.extend(["Safe to destroy", *why, "Based on saved quests · VoidQuest"])
        if in_mail:
            days = s["left"]
            colour = (theme.DIM if days is None else theme.BAD if days < MAIL_WARN_DAYS
                      else theme.WARN if days < 7 else theme.TEXT)
            if s["returned"]:
                c.create_text(x + dense(2), y, text="R", fill=theme.BAD, anchor="nw",
                              font=(theme.FAMILY, 9, "bold"))
                lines.append("Returned · deleted at expiry")
            if cash:
                lines.append(theme.money(cash))
            lines.append("From " + (s["sender"] or "unknown sender"))
            lines.append("Expiry unknown" if days is None else mail_time(days) + " left")
            c.create_text(mid, y + self.SLOT_PX + dense(3), text=mail_time(days), anchor="n",
                          fill=colour if match else theme.FAINT, font=theme.font(-1, True))
        if item:
            self._item_lines(lines, s)
        self._frame_found(c, x, y, item)
        if not match:
            c.create_rectangle(x, y, x + self.SLOT_PX, y + self.SLOT_PX,
                               fill=theme.BLACK, stipple="gray75", outline="")
        self.hit_box(c, x, y, self.SLOT_PX, self.SLOT_PX, endings.of(s) if item else None, lines, QUALITY.get(s["quality"], theme.WHITE))

    def _frame_found(self, c, x, y, item):
        """Frame the item a link asked for, and note where its first stack in that place is."""
        if not item or item != self.bag_state.get("found"):
            return
        c.create_rectangle(x - 1, y - 1, x + self.SLOT_PX + 1, y + self.SLOT_PX + 1, outline=theme.GOLD, width=dense(3))
        if self.bag_state["place"] == self.drawing and self.bag_state["found_y"] is None:
            self.bag_state["found_y"] = max(0, y - self.SLOT_PX)

    def _item_lines(self, lines, s):
        if s["count"] > 1:
            lines.append("Stack of %d" % s["count"])
        if s["bound"]:
            lines.append("Soulbound")
        price = self.unit_price(s)
        if price is not None:
            lines.append("Usually %s%s each at the auction house" % (
                theme.money(price), self.app.auctions.doubt(endings.of(s), self.bag_state["who"])) +
                         (", %s for the stack" % theme.money(price * s["count"])
                          if s["count"] > 1 else ""))
        else:
            lines.append("No auction price")
        lines.append("Click for details")

    def quality_order(self, s):
        return (not s["id"], -(s["quality"] or 0), s["name"].lower(), -s["count"])

    def mail_panel(self, c, x, y, width, cells, gone):
        self.drawing = "mail"
        cash = sum(s["money"] for s in cells or ())
        title = "Mail" if cells is None else "Mail · %s" % plural(len(cells), "letter")
        edge = dense(10)
        c.create_text(x + edge, y + dense(14), text=title, anchor="w", fill=theme.WHITE, font=theme.font(1, True))
        top = y + dense(34)
        if cells is not None:
            amount = theme.money(cash)
            if self.app.layout.measure(title, 1, True) + self.app.layout.measure(amount) + dense(36) > width:
                top += self.app.layout.px(20)
            c.create_text(x + width - edge, top - dense(20), text=amount, anchor="e", fill=theme.GOLD)
        note = ""
        if cells is None:
            note = "No mail seen yet. Open the mailbox once, and log out."
        elif not cells:
            note = "No mail at the last check." if not gone else "Nothing is left in it."
        if gone:
            lost = ["%s %s" % (s["name"] + (" x%d" % s["count"] if s["count"] > 1 else "") if s["id"] else theme.money(s["money"]),
                               ran_out(s)) for s in gone[:4]]
            note += "%sSince it was last opened: %s%s." % (" " if note else "", ", ".join(lost),
                                                          " and %d more ran out" % (len(gone) - 4) if gone[4:] else "")
        if note:
            msg = c.create_text(x + edge, top, text=note, anchor="nw", fill=theme.DIM,
                                width=width - 2 * edge, font=theme.font(-1))
            top = c.bbox(msg)[3] + dense(8)
        if cells:
            step = max(dense(62), self.app.layout.measure("Unknown", -1, True) + dense(10))
            cols = max(1, (width - dense(12)) // step)
            row_h = self.SLOT_PX + int(self.app.root.tk.call("font", "metrics", theme.font(-1, True), "-linespace")) + dense(12)
            needle = self.bag_query.get().strip().lower()
            if self.bag_sorted.get():
                cells = sorted(cells, key=self.quality_order)
            for i, cell in enumerate(cells):
                left = x + dense(6) + (i % cols) * step + (step - self.SLOT_PX) // 2
                self.draw_cell(c, left, top + (i // cols) * row_h, cell, needle, True)
            top += ((len(cells) + cols - 1) // cols) * row_h
        c.create_rectangle(x, y, x + width, top, outline=theme.BORDER)
        return top - y

    def grid_width(self, columns):
        return columns * (self.SLOT_PX + self.GAP) - self.GAP + dense(20)

    def bag_panel(self, c, x0, y0, title, holders, contents, columns, money_text=None):
        """Draw one Baganator panel; returns its (width, height)."""
        self.drawing = title.lower()
        needle = self.bag_query.get().strip().lower()
        if self.bag_sorted.get():
            # One packed grid: best quality first, then by name, empties last.
            full = [s for slots in contents for s in slots if s]
            empty = sum(1 for slots in contents for s in slots if s is None)
            full.sort(key=self.quality_order)
            contents = [full + [None] * empty]
        worth = slots_worth(contents, self.bag_prices(self.bag_state["who"]))
        edge = dense(10)
        width = self.grid_width(columns)
        c.create_text(x0 + edge, y0 + dense(12), text=title, anchor="w", fill=theme.WHITE,
                      font=theme.font(1, True))
        # The bags along the top, each with its slot count.
        bx, by, w = x0 + edge, y0 + dense(26), dense(30)
        for b in holders:
            c.create_rectangle(bx, by, bx + w, by + w,
                               fill=self.size_colour(b["slots"]) if b["kind"] != "empty"
                               else theme.BAG_NONE,
                               outline=QUALITY.get(b["quality"], theme.EMPTY_TEXT))
            c.create_text(bx + w / 2, by + w / 2,
                          text=str(b["slots"]) if b["kind"] != "empty" else "",
                          fill=theme.WHITE, font=(theme.FAMILY, 8, "bold"))
            if b["bound"]:
                self.draw_corner(c, bx + w - 1, by + 1, dense(8))
            self.hit_box(c, bx, by, w, w, None, self.bag_lines(b), theme.WHITE)
            bx += w + dense(4)
        used = sum(1 for slots in contents for s in slots if s)
        total = sum(len(slots) for slots in contents)
        count = "%d/%d" % (used, total)
        extra = self.app.layout.px(18) if bx + self.app.layout.measure(count, -1) + edge > x0 + width else 0
        c.create_text(x0 + width - edge, y0 + (dense(58) + extra // 2 if extra else dense(41)),
                      anchor="e", fill=theme.DIM, text=count, font=theme.font(-1))
        # The items, bag after bag, in one grid.
        y_grid = y0 + dense(66) + extra
        n = 0
        for slots in contents:
            for s in slots:
                col, line = n % columns, n // columns
                x = x0 + edge + col * (self.SLOT_PX + self.GAP)
                y = y_grid + line * (self.SLOT_PX + self.GAP)
                n += 1
                if s is None:
                    c.create_rectangle(x, y, x + self.SLOT_PX, y + self.SLOT_PX,
                                       fill=theme.SLOT_EMPTY, outline=theme.SLOT_EDGE)
                    continue
                self.draw_cell(c, x, y, s, needle)
        rows_used = (n + columns - 1) // columns
        height = y_grid - y0 + rows_used * (self.SLOT_PX + self.GAP) + dense(6)
        value = "Worth %s at AH prices" % theme.money(worth) if worth else ""
        if worth:
            c.create_text(x0 + edge, y0 + height, anchor="nw", fill=theme.DIM,
                          text=value, font=theme.font(-1))
        if money_text is not None:
            if self.app.layout.measure(value, -1) + self.app.layout.measure(money_text, -1) + dense(30) > width:
                height += self.app.layout.px(18)
            c.create_text(x0 + width - edge, y0 + height, anchor="ne",
                          fill=theme.GOLD, text=money_text, font=theme.font(-1))
        if worth or money_text is not None:
            height += self.app.layout.px(20)
        c.create_rectangle(x0, y0, x0 + width, y0 + height, outline=theme.BORDER)
        return width, height

    def _safe_items(self, who):
        if not self.inv_canvas.winfo_ismapped():
            return {}
        return inventoryfacts.leftovers(self.app, who, self.draw_inventory)

    def _blank(self):
        c = self.inv_canvas
        c.delete("all")
        c.configure(cursor="")
        self.hit_cells.clear()
        self.matching = []              # for each thing Highlight lights up: whether Search does too
        self.app.tooltip.hide()
        return c

    def draw_inventory(self, _event=None):
        """Wrap whole panels first, then reduce the grid columns on narrow panes."""
        c = self._blank()
        who = self.bag_state["who"]
        edge, gap = dense(4), dense(12)
        room = max(dense(210), c.winfo_width() - 2 * edge)
        self.bag_state.update(width=c.winfo_width(), found_y=None)
        self.bag_worth.configure(wraplength=room - gap)
        if not who:
            self.bag_worth.configure(text="")
            self.inv_title.configure(text="")
            self.fetch_btn.pack_forget()
            c.configure(scrollregion=(0, 0, 1, 1))
            return
        row = self.app.by_name.get(who) or {}
        self.safe = self._safe_items(who)
        self.inv_title.configure(text=who, fg=theme.class_colour(row.get("class")))
        b = self.app.bags.get(who)
        cells = self.app.mail.get(who)
        x = y = bottom = edge
        if b:
            for title, holders, slots, limit in (
                    ("Bags", b["bags"], b["bag_slots"], 10),
                    ("Bank", b["bank"], b["bank_slots"], 12)):
                columns = min(limit, max(1, (room - dense(20) + self.GAP) // (self.SLOT_PX + self.GAP)))
                if x + self.grid_width(columns) > room + edge:
                    x, y = edge, bottom + gap
                if holders is None:
                    msg = c.create_text(x + dense(6), y, anchor="nw", fill=theme.DIM, width=room - dense(16),
                                        text="Bank not seen yet: open it once on %s." % who)
                    bottom = max(bottom, c.bbox(msg)[3])
                    x, y = edge, bottom + gap
                    continue
                w, h = self.bag_panel(c, x, y, title, holders, slots, columns,
                                 money(row.get("copper")) if title == "Bags" else None)
                bottom = max(bottom, y + h)
                x += w + gap
        else:
            msg = c.create_text(gap, y, anchor="nw", width=room - dense(16), fill=theme.DIM,
                                text="No bags or bank recorded for %s yet. The companion addon notes them when a character logs out, "
                                     "and the bank once it has been opened. Help > Setup check says whether the addon is there." % who)
            y = c.bbox(msg)[3] + gap
        if room + edge - x < max(dense(240), self.app.layout.px(188)):
            x, y = edge, bottom + gap
        width = min(room + edge - x, dense(620))
        h = self.mail_panel(c, x, y, width, cells, self.app.mail_gone.get(who) or ())
        height = max(bottom, y + h) + dense(10)
        self.bag_state.update(mail_y=y, height=height)
        self.bag_search.found(sum(self.matching), len(self.matching))
        c.configure(scrollregion=(0, 0, room + 2 * edge, height))
        if self.bag_state.get("jump") == who:
            self.scroll_mail()
        total = inventory_worth(b, cells, self.bag_prices(who))
        self.bag_worth.configure(text="Bags, bank and mail worth %s (%s)" % (theme.money(total), self.app.auctions.age(who))
                                 if total else "")
        self._inventory_icons(who, b, cells)

    def _inventory_icons(self, who, b, cells):
        groups = b["bag_slots"] + (b["bank_slots"] or []) if b else []
        ids = [s["id"] for slots in groups + [cells or []] for s in slots if s and s["id"]]
        missing = [i for i in dict.fromkeys(ids) if self.bag_icon(i) is None]
        if missing and ImageTk and who not in self.bag_state["fetched"] \
                and self.app.internet.auto_var.get():
            # Once per character per session: fetch them straight away. They
            # fill in as they arrive, and are cached for next time.
            self.bag_state["fetched"].add(who)
            self.app.downloads.run_fetch(missing, True, False)
        if missing and ImageTk and not self.app.downloads.fetch_busy():
            self.fetch_btn.configure(text="Fetch " + plural(len(missing), "icon"),
                                command=lambda: self.app.downloads.run_fetch(missing, True, False))
            self.fetch_btn.pack(before=self.inv_body, anchor="e", padx=10, pady=(0, 4))
        else:
            self.fetch_btn.pack_forget()
        self.slot_keys.redrawn()

    def redraw_inventory(self):
        self.bag_state["resize"] = None
        self.draw_inventory()

    def inv_resized(self, event):
        if self.bag_state.get("jump"):
            self.app.callbacks.after_idle(self.scroll_mail)
        if event.width != self.bag_state["width"]:
            if self.bag_state.get("resize"):
                self.app.callbacks.after_cancel(self.bag_state["resize"])
            self.bag_state["resize"] = self.app.callbacks.after(45, self.redraw_inventory)

    def bag_wheel(self, canvas):
        def scroll(event):
            if canvas is self.inv_canvas:
                self.bag_state.pop("jump", None)
            canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind(seq, scroll)

    def redraw_bag_windows(self):
        self.bag_photos.clear()
        self.draw_inventory()
