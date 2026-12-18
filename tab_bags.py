"""Bags controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import errlog
    import theme
    import tkinter as tk
    from altdata import (
        DOLL_BG, MAIL_WARN_DAYS, QUALITY, inventory_worth, mail_cells, mail_time, money, slots_worth)
    from altgui import Image, ImageTk, WOWHEAD_ITEM_PAGE, wowhead
    from tkinter import ttk

    # ---- Bags, bank and mail -------------------------------------------------------------
    # One tab, two sides: every character's bags at a glance on the left, and
    # the one picked shown Baganator-style on the right - bags, bank and mail as
    # grids of item buttons with a search box that fades what doesn't match.
    # Click an item for its details in the details panel.
    bag_frame = ttk.Frame(notebook)
    bag_label = "Bags & Mail"
    notebook.add(bag_frame, text=bag_label)
    app.add_help(bag_frame, "Overview",
             "Each box is one bag: the number is its slots, brighter = bigger, and a "
             "gold corner means it is soulbound. Hover a bag for its name. Click a "
             "character for their bags, bank and mail. A red Mail count means a letter "
             "may expire within %d days. Click the count to jump to the mailbox." % MAIL_WARN_DAYS)
    app.add_help(bag_frame, "Inventory",
             "Search by item or mail sender. Highlight fades other slots. Click an item "
             "for details or right-click for Wowhead. Worth uses the last auction scan "
             "for items only. Mail money is shown separately.")
    app.add_help(bag_frame, "Mail",
             "Soonest first unless sorted by quality. Red means under %d days, amber "
             "under 7. Hover for the sender and return status. Returned mail is deleted "
             "at expiry. Reopen the mailbox with Altoholic loaded and log out to update "
             "the estimates. Baganator takes priority for attachments." % MAIL_WARN_DAYS)
    bag_split = ttk.PanedWindow(bag_frame, orient="horizontal")
    bag_split.pack(side="top", fill="both", expand=True)
    over_box = ttk.Frame(bag_split)
    bag_split.add(over_box, weight=0)
    bag_canvas = tk.Canvas(over_box, bg=DOLL_BG, highlightthickness=0, width=470)
    bag_ybar = ttk.Scrollbar(over_box, orient="vertical", command=bag_canvas.yview)
    bag_canvas.configure(yscrollcommand=bag_ybar.set)
    bag_ybar.pack(side="right", fill="y")
    bag_xbar = ttk.Scrollbar(over_box, orient="horizontal", command=bag_canvas.xview)
    bag_canvas.configure(xscrollcommand=bag_xbar.set)
    bag_canvas.pack(side="left", fill="both", expand=True)

    inv_box = tk.Frame(bag_split, bg=theme.BG)
    bag_split.add(inv_box, weight=1)
    app.remember_split("bags", bag_split,
                   lambda total: bag_state["widen"]())
    inv_top = tk.Frame(inv_box, bg=theme.BG)
    inv_top.pack(fill="x", padx=10, pady=(8, 4))
    inv_title = tk.Label(inv_top, text="", bg=theme.BG, fg=theme.GOLD,
                         font=theme.font(3, True))
    inv_title.pack(side="left")
    bag_query = tk.StringVar()
    bag_search = tk.Entry(inv_top, textvariable=bag_query, width=8, bg=theme.PANEL,
                          fg=theme.TEXT, insertbackground=theme.TEXT, relief="flat")
    bag_search.pack(side="right", ipady=3, fill="x", expand=True)
    tk.Label(inv_top, text="Search", bg=theme.BG, fg=theme.DIM).pack(side="right", padx=6)
    fetch_btn = tk.Button(inv_box, text="Fetch icons", bg=theme.HEAD, fg=theme.TEXT,
                          relief="flat", activebackground=theme.HEAD_ACTIVE)
    inv_tools = tk.Frame(inv_box, bg=theme.BG)
    inv_tools.pack(fill="x", padx=10, pady=(0, 4))
    tk.Label(inv_tools, text="Highlight", bg=theme.BG, fg=theme.DIM).grid(row=0, column=0)
    inv_tools.columnconfigure(1, weight=1)
    BAG_FILTERS = ("Everything", "Junk (grey)", "Uncommon and better", "Rare and better",
                   "Not bound (tradeable)", "Soulbound", "Stacks of 2 or more")
    bag_filter = tk.StringVar(value=BAG_FILTERS[0])
    bag_filter_box = ttk.Combobox(inv_tools, textvariable=bag_filter, values=BAG_FILTERS,
                                  state="readonly", width=10)
    bag_filter_box.grid(row=0, column=1, sticky="ew", padx=6)
    bag_sorted = tk.BooleanVar(value=bool(app.settings.get("bags_sorted", False)))
    sort_button = ttk.Checkbutton(inv_tools, text="Sort by quality and name", variable=bag_sorted,
                                  command=lambda: (app.settings.__setitem__("bags_sorted", bag_sorted.get()),
                                                   app.persist_settings(), draw_inventory()))

    def fit_tools(event):
        if event.width < app.px(430):
            sort_button.grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 0))
        else:
            sort_button.grid(row=0, column=2, columnspan=1, sticky="e", pady=0)

    inv_tools.bind("<Configure>", fit_tools)
    bag_worth = tk.Label(inv_box, text="", bg=theme.BG, fg=theme.GOLD,
                         font=theme.font(-1), justify="left", anchor="w")
    bag_worth.pack(fill="x", padx=10, pady=(0, 4))
    inv_body = tk.Frame(inv_box, bg=theme.BG)
    inv_body.pack(fill="both", expand=True, padx=(6, 0), pady=(0, 4))
    inv_canvas = tk.Canvas(inv_body, bg=theme.BG, highlightthickness=0)
    inv_ybar = ttk.Scrollbar(inv_body, orient="vertical", command=inv_canvas.yview)
    inv_canvas.configure(yscrollcommand=inv_ybar.set)
    inv_ybar.pack(side="right", fill="y")
    inv_canvas.pack(side="left", fill="both", expand=True)
    bag_state = {"who": None, "fetched": set(), "width": 0}

    def unit_price(item_id):
        """Latest recorded unit price, or None."""
        return bag_prices().get(item_id)

    def bag_prices():
        if bag_state.get("prices_from") is not app.items:
            bag_state["prices"] = {r["id"]: r["unit"] for r in app.items if r.get("unit") is not None}
            bag_state["prices_from"] = app.items
        return bag_state["prices"]

    def mailbox(who):
        return mail_cells(app.mail.get(who), (app.bags.get(who) or {}).get("mail_slots"))

    def filter_ok(s):
        f = bag_filter.get()
        q = s["quality"] or 0
        return {"Junk (grey)": q == 0,
                "Uncommon and better": q >= 2,
                "Rare and better": q >= 3,
                "Not bound (tradeable)": s["bound"] is False,
                "Soulbound": bool(s["bound"]),
                "Stacks of 2 or more": s["count"] > 1}.get(f, True)

    def size_colour(slots):
        """Darker for small bags, brighter for big ones."""
        for limit, colour in ((4, "#4a2c2c"), (6, "#5a4523"), (8, "#3f5a23"),
                              (10, "#235a3c"), (12, "#23505a"), (16, "#2c3a6b")):
            if slots <= limit:
                return colour
        return "#4b2c6b"

    def bag_lines(b):
        if b["kind"] == "empty":
            return ["Empty bag slot", "No bag equipped here"]
        lines = [b["name"] or "Bag", "%d slots, %d free" % (b["slots"], b["free"])]
        if "tab_id" in b:
            lines.append("Bank tab %d (%s)" % (b["tab_id"], b["source"]))
        if b["kind"] in ("bag",):
            if b["bound"] is not None:
                lines.append("Soulbound" if b["bound"] else "Not bound - can be traded")
        return lines

    def draw_bag(c, x, y, b, w=44, h=30):
        """One bag box; returns its canvas tag for hover binding."""
        tag = "bag%d_%d" % (x, y)
        if b["kind"] == "empty":
            c.create_rectangle(x, y, x + w, y + h, outline="#555555", dash=(3, 3),
                               fill="", tags=tag)
            c.create_text(x + w / 2, y + h / 2, text="-", fill="#666666",
                          font=theme.font(), tags=tag)
        else:
            c.create_rectangle(x, y, x + w, y + h, fill=size_colour(b["slots"]),
                               outline=QUALITY.get(b["quality"], "#888888")
                               if b["kind"] == "bag" else "#777777", tags=tag)
            c.create_text(x + w / 2, y + h / 2, text=str(b["slots"]), fill="#ffffff",
                          font=theme.font(2, True), tags=tag)
            if b["bound"]:
                c.create_polygon(x + w - 12, y + 1, x + w - 1, y + 1, x + w - 1, y + 12,
                                 fill=theme.GOLD, outline="", tags=tag)
        c.tag_bind(tag, "<Enter>", lambda e, b=b: app.show_tip(e, bag_lines(b), "#ffffff"))
        c.tag_bind(tag, "<Leave>", app.hide_tip)
        return tag

    def pick_mail(_event):
        for tag in bag_canvas.gettags("current"):
            if tag.startswith("inbox_"):
                open_baganator(tag[len("inbox_"):], to_mail=True)
                break

    bag_canvas.tag_bind("mail_count", "<Button-1>", pick_mail)
    bag_canvas.tag_bind("mail_count", "<Enter>", lambda e: bag_canvas.configure(cursor="hand2"))
    bag_canvas.tag_bind("mail_count", "<Leave>", lambda e: bag_canvas.configure(cursor=""))

    def fill_bags():
        """The overview: one row per character, their bags as boxes."""
        c = bag_canvas
        c.delete("all")
        app.hide_tip()
        names = app.visible()
        who = app.current_character()
        if who:
            if who != bag_state["who"]:
                bag_state.pop("jump", None)
                inv_canvas.yview_moveto(0)
            bag_state["who"] = who
        elif bag_state["who"] not in names:
            bag_state["who"] = names[0] if names else None
        fg, dim, bold = theme.TEXT, theme.DIM, theme.font(-1, True)
        row_h = max(40, app.px(30) + 10)
        box_w = max(28, app.measure("20", 2, True) + 6)
        x_lvl = 20 + max(app.measure("Character", -1, True),
                         max((app.measure(n, 1, True) for n in names), default=0))
        x_bags = x_lvl + max(app.measure("Lvl", -1, True), app.measure("60")) + 12
        x_free = x_bags + 5 * (box_w + 3) + app.measure("Free", -1, True) + 5
        x_bank = x_free + 12
        x_mail = x_bank + max(app.measure("Bank free", -1, True), app.measure("120 of 120")) + 12
        x_mail += max(app.measure("Mail", -1, True), app.measure("100", 1, True))
        x_worth = x_mail + app.measure("9999g 99s") + 14
        for x, text, anchor in ((10, "Character", "w"), (x_lvl, "Lvl", "w"),
                                (x_bags, "Bags", "w"), (x_free, "Free", "e"),
                                (x_bank, "Bank free", "w"), (x_mail, "Mail", "e"),
                                (x_worth, "Worth", "e")):
            c.create_text(x, 14, text=text, anchor=anchor, fill=theme.GOLD, font=bold)
        for r, w in enumerate(names):
            y = 30 + r * row_h
            row, b = app.by_name[w], app.bags.get(w)
            band = "row_%d" % r
            picked = w == bag_state["who"]
            c.create_rectangle(0, y - 4, 2000, y + row_h - 6, width=0, tags=band,
                               fill=theme.SELECT if picked else
                               theme.STRIPE if r % 2 == 0 else DOLL_BG)
            c.create_text(10, y + 15, text=w, anchor="w",
                          fill=theme.class_colour(row.get("class")),
                          font=theme.font(1, True), tags=band)
            c.create_text(x_lvl, y + 15, text=str(row["level"]), anchor="w", fill=dim,
                          tags=band)
            c.tag_bind(band, "<Button-1>", lambda e, w=w: show_bags(w))
            c.tag_bind(band, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(band, "<Leave>", lambda e: c.configure(cursor=""))
            cells = mailbox(w)
            urgent = any(l["left"] <= MAIL_WARN_DAYS for l in app.mail.get(w, ()))
            mail_tag = "inbox_" + w
            c.create_text(x_mail, y + 15, text="–" if cells is None else str(len(cells)),
                          anchor="e", fill=theme.BAD if urgent else theme.LINK,
                          font=theme.font(1, True), tags=(mail_tag, "mail_count"))
            worth = inventory_worth(b, cells, bag_prices())
            if worth:
                c.create_text(x_worth, y + 15, anchor="e", fill=theme.GOLD, tags=band,
                              text=theme.money(worth) if worth < 10000 else
                              "%dg %02ds" % (worth // 10000, worth // 100 % 100))
            if not b:
                c.create_text(x_bags, y + 15, anchor="w", fill=dim, tags=band,
                              text="No bags recorded")
                continue
            for i, bag in enumerate(b["bags"]):
                tag = draw_bag(c, x_bags + i * (box_w + 3), y, bag, box_w)
                c.tag_bind(tag, "<Button-1>", lambda e, w=w: show_bags(w))
            free = sum(g["free"] for g in b["bags"])
            c.create_text(x_free, y + 15, text=str(free), anchor="e", tags=band,
                          fill=theme.BAD if free <= 3 else fg, font=theme.font(1, True))
            if b["bank"] is None:
                text, colour = "not opened", dim
            else:
                total = sum(g["slots"] for g in b["bank"])
                bank_free = sum(g["free"] for g in b["bank"])
                text = "%d of %d" % (bank_free, total)
                colour = theme.BAD if bank_free <= 3 else fg
            c.create_text(x_bank, y + 15, anchor="w", fill=colour, text=text, tags=band)
        c.configure(scrollregion=(0, 0, x_worth + 10, 40 + len(names) * row_h),
                    width=x_worth + 10)

        def widen():
            if not bag_split.winfo_ismapped():
                return
            # Leave a usable item grid when a larger font or the drawer
            # constrains the overview. All columns remain reachable.
            room = max(120, bag_split.winfo_width() - max(320, app.px(214)))
            need = x_worth + 10 + bag_ybar.winfo_reqwidth()
            at = bag_split.sashpos(0)
            target = min(room, need if at == bag_state.get("auto_width") else max(at, need))
            bag_state["auto_width"] = min(room, need)
            if at != target:
                bag_split.sashpos(0, target)
        bag_state["widen"] = widen
        app.callbacks.after_idle(widen)
        draw_inventory()

    def overview_resized(event):
        if event.width < bag_canvas.winfo_reqwidth():
            bag_xbar.pack(side="bottom", fill="x", before=bag_canvas)
        else:
            bag_xbar.pack_forget()
            bag_canvas.xview_moveto(0)

    bag_canvas.bind("<Configure>", overview_resized)
    bag_split.bind("<Configure>", lambda e: bag_state["widen"]() if "widen" in bag_state else None)

    def show_bags(who):
        """Publish a character choice across tabs."""
        app.choose_character(who)
        bag_state.pop("jump", None)
        if bag_state["who"] != who:
            inv_canvas.yview_moveto(0)
        bag_state["who"] = who
        fill_bags()

    def open_baganator(who, to_mail=False):
        notebook.select(bag_frame)
        show_bags(who)
        if to_mail:
            # Let the notebook restore its parked page and divider first.
            bag_state["jump"] = who
            app.callbacks.after_idle(scroll_mail)
        else:
            inv_canvas.yview_moveto(0)

    def scroll_mail():
        if bag_state.get("jump") and bag_state["jump"] == bag_state["who"] and inv_canvas.winfo_ismapped():
            inv_canvas.yview_moveto(bag_state["mail_y"] / bag_state["height"])

    def manual_scroll(*args):
        bag_state.pop("jump", None)
        inv_canvas.yview(*args)

    inv_ybar.configure(command=manual_scroll)
    inv_canvas.bind("<Map>", lambda e: app.callbacks.after_idle(scroll_mail))

    bag_photos = {}
    SLOT_PX, GAP = 41, 3

    def bag_icon(item_id):
        if not (wowhead and ImageTk):
            return None
        if item_id in bag_photos:
            return bag_photos[item_id]
        path = wowhead.icon_file(item_id, app.art["cache"])
        photo = None
        if path:
            try:
                photo = ImageTk.PhotoImage(
                    Image.open(path).resize((SLOT_PX - 4, SLOT_PX - 4), Image.LANCZOS))
            except Exception:
                errlog.note()
                photo = None
        bag_photos[item_id] = photo
        return photo

    def item_menu(event, item_id):
        m = tk.Menu(inv_canvas, tearoff=False)
        m.add_command(label="Item details", command=lambda: (
            app.nav["stack"].clear(), app.open_item(item_id)))
        m.add_command(label="Open on Wowhead", command=lambda: app.open_link(
            ("url", WOWHEAD_ITEM_PAGE % item_id)))
        m.tk_popup(event.x_root, event.y_root)

    # Bind once for the whole grid. Resizing and typing in Search can
    # rebuild hundreds of cells without registering new Tcl callbacks.
    hit_cells = {}

    def cell_event(event, action):
        current = inv_canvas.find_withtag("current")
        if not current or current[0] not in hit_cells:
            return
        item_id, lines, colour = hit_cells[current[0]]
        if action == "hover":
            inv_canvas.configure(cursor="hand2" if item_id else "")
            app.show_tip(event, lines, colour)
        elif item_id and action == "open":
            app.hide_tip()
            app.nav["stack"].clear()
            app.open_item(item_id)
        elif item_id:
            item_menu(event, item_id)

    for sequence, action in (("<Enter>", "hover"), ("<ButtonRelease-1>", "open"),
                             ("<Button-3>", "menu"), ("<Button-2>", "menu")):
        inv_canvas.tag_bind("cell", sequence, lambda e, a=action: cell_event(e, a))
    inv_canvas.tag_bind("cell", "<Leave>", lambda e: (inv_canvas.configure(cursor=""), app.hide_tip()))

    def hit_box(c, x, y, width, height, item_id, lines, colour):
        target = c.create_rectangle(x, y, x + width, y + height, outline="", fill="", tags="cell")
        hit_cells[target] = item_id, lines, colour

    def draw_coins(c, x, y, cash):
        mid = x + SLOT_PX / 2
        c.create_oval(x + 14, y + 3, x + 27, y + 16, fill="#e5a71b", outline=theme.GOLD, width=2)
        c.create_oval(x + 17, y + 6, x + 24, y + 13, outline="#92630a")
        amount = theme.money(cash)
        if cash >= 10000:
            amount = amount.replace(" ", "\n", 1)
        c.create_text(mid, y + 29, text=amount, fill=theme.GOLD,
                      font=(theme.FAMILY, 7, "bold"), justify="center")

    def draw_cell(c, x, y, s, needle, in_mail=False):
        item = s["id"]
        cash = s.get("money", 0)
        name = s["name"]
        match = (not needle or needle in name.lower() or needle in s.get("sender", "").lower())
        match = match and (filter_ok(s) if item else bag_filter.get() == BAG_FILTERS[0])
        border = QUALITY.get(s["quality"], "#ffffff") if (s["quality"] or 0) >= 2 else theme.BORDER
        c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX, fill="#0d0d0d",
                           outline=border, width=2 if border != theme.BORDER else 1)
        photo = bag_icon(item) if item else None
        mid = x + SLOT_PX / 2
        if not item and cash:
            draw_coins(c, x, y, cash)
        elif not item:
            c.create_rectangle(x + 6, y + 11, x + 35, y + 30, outline=theme.TEXT)
            c.create_line(x + 6, y + 11, mid, y + 23, x + 35, y + 11, fill=theme.TEXT)
        elif photo is not None:
            c.create_image(mid, y + SLOT_PX / 2, image=photo)
        else:
            c.create_text(mid, y + SLOT_PX / 2 - 2,
                          text="".join(p[0] for p in name.split()[:2]),
                          fill=QUALITY.get(s["quality"], "#ffffff"),
                          font=(theme.FAMILY, 10, "bold"))
        if s["bound"]:
            c.create_polygon(x + SLOT_PX - 12, y + 1, x + SLOT_PX - 1, y + 1,
                             x + SLOT_PX - 1, y + 12, fill=theme.GOLD, outline="")
        if item and s["count"] > 1:
            for offset, colour in ((0, "#000000"), (1, "#ffffff")):
                c.create_text(x + SLOT_PX - 2 - offset, y + SLOT_PX - 1 - offset, anchor="se",
                              text=str(s["count"]), fill=colour, font=(theme.FAMILY, 8, "bold"))
        lines = [name]
        if in_mail:
            days = s["left"]
            colour = (theme.DIM if days is None else theme.BAD if days < MAIL_WARN_DAYS
                      else theme.WARN if days < 7 else theme.TEXT)
            if s["returned"]:
                c.create_text(x + 2, y, text="R", fill=theme.BAD, anchor="nw",
                              font=(theme.FAMILY, 9, "bold"))
                lines.append("Returned · deleted at expiry")
            if cash:
                lines.append(theme.money(cash))
            lines.append("From " + (s["sender"] or "unknown sender"))
            lines.append("Expiry unknown" if days is None else "May have expired" if days <= 0
                         else mail_time(days) + " left")
            c.create_text(mid, y + SLOT_PX + 3, text=mail_time(days), anchor="n",
                          fill=colour if match else theme.FAINT, font=theme.font(-1, True))
        if item:
            if s["count"] > 1:
                lines.append("Stack of %d" % s["count"])
            if s["bound"]:
                lines.append("Soulbound")
            price = unit_price(item)
            if price is not None:
                lines.append("AH: %s each" % theme.money(price) +
                             (", %s for the stack" % theme.money(price * s["count"])
                              if s["count"] > 1 else ""))
            else:
                lines.append("AH: no price")
            lines.append("Click for details")
        if not match:
            c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX,
                               fill="#000000", stipple="gray75", outline="")
        hit_box(c, x, y, SLOT_PX, SLOT_PX, item, lines, QUALITY.get(s["quality"], "#ffffff"))

    def quality_order(s):
        return (not s["id"], -(s["quality"] or 0), s["name"].lower(), -s["count"])

    def mail_panel(c, x, y, width, cells, letters):
        cash = sum(s["money"] for s in letters or ())
        title = "Mail" if cells is None else "Mail · %d letter%s" % (len(cells), "" if len(cells) == 1 else "s")
        c.create_text(x + 10, y + 14, text=title, anchor="w", fill="#ffffff", font=theme.font(1, True))
        top = y + 34
        if cells is not None:
            amount = theme.money(cash)
            if app.measure(title, 1, True) + app.measure(amount) + 36 > width:
                top += app.px(20)
            c.create_text(x + width - 10, top - 20, text=amount, anchor="e", fill=theme.GOLD)
        note = ""
        if cells is None:
            note = "No mail seen yet: open the mailbox once with Altoholic loaded"
        elif len(letters or ()) > sum(s["left"] is not None for s in cells):
            note = "Mailbox snapshots differ. Recheck in game. Attachments follow Baganator."
        elif not cells:
            note = "No mail at the last check."
        if note:
            msg = c.create_text(x + 10, top, text=note, anchor="nw", fill=theme.DIM,
                                width=width - 20, font=theme.font(-1))
            top = c.bbox(msg)[3] + 8
        if cells:
            step = max(62, app.measure("Unknown", -1, True) + 10)
            cols = max(1, (width - 12) // step)
            row_h = SLOT_PX + int(app.root.tk.call("font", "metrics", theme.font(-1, True), "-linespace")) + 12
            needle = bag_query.get().strip().lower()
            if bag_sorted.get():
                cells = sorted(cells, key=quality_order)
            for i, cell in enumerate(cells):
                left = x + 6 + (i % cols) * step + (step - SLOT_PX) // 2
                draw_cell(c, left, top + (i // cols) * row_h, cell, needle, True)
            top += ((len(cells) + cols - 1) // cols) * row_h
        c.create_rectangle(x, y, x + width, top, outline=theme.BORDER)
        return top - y

    def bag_panel(c, x0, y0, title, holders, contents, columns, money_text=None):
        """Draw one Baganator panel; returns its (width, height)."""
        needle = bag_query.get().strip().lower()
        if bag_sorted.get():
            # One packed grid: best quality first, then by name, empties last.
            full = [s for slots in contents for s in slots if s]
            empty = sum(1 for slots in contents for s in slots if s is None)
            full.sort(key=quality_order)
            contents = [full + [None] * empty]
        worth = slots_worth(contents, bag_prices())
        width = columns * (SLOT_PX + GAP) - GAP + 20
        c.create_text(x0 + 10, y0 + 12, text=title, anchor="w", fill="#ffffff",
                      font=theme.font(1, True))
        # The bags along the top, each with its slot count.
        bx = x0 + 10
        for b in holders:
            w = 30
            c.create_rectangle(bx, y0 + 26, bx + w, y0 + 26 + w,
                               fill=size_colour(b["slots"]) if b["kind"] != "empty"
                               else "#1c1c1c",
                               outline=QUALITY.get(b["quality"], "#555555"))
            c.create_text(bx + w / 2, y0 + 26 + w / 2,
                          text=str(b["slots"]) if b["kind"] != "empty" else "",
                          fill="#ffffff", font=(theme.FAMILY, 8, "bold"))
            if b["bound"]:
                c.create_polygon(bx + w - 9, y0 + 27, bx + w - 1, y0 + 27,
                                 bx + w - 1, y0 + 35, fill=theme.GOLD, outline="")
            hit_box(c, bx, y0 + 26, w, w, None, bag_lines(b), "#ffffff")
            bx += w + 4
        used = sum(1 for slots in contents for s in slots if s)
        total = sum(len(slots) for slots in contents)
        count = "%d/%d" % (used, total)
        extra = app.px(18) if bx + app.measure(count, -1) + 10 > x0 + width else 0
        c.create_text(x0 + width - 10, y0 + (58 + extra // 2 if extra else 41),
                      anchor="e", fill=theme.DIM, text=count, font=theme.font(-1))
        # The items, bag after bag, in one grid.
        y_grid = y0 + 66 + extra
        n = 0
        for slots in contents:
            for s in slots:
                col, line = n % columns, n // columns
                x = x0 + 10 + col * (SLOT_PX + GAP)
                y = y_grid + line * (SLOT_PX + GAP)
                n += 1
                if s is None:
                    c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX,
                                       fill="#1f1b18", outline="#2c2723")
                    continue
                draw_cell(c, x, y, s, needle)
        rows_used = (n + columns - 1) // columns
        height = y_grid - y0 + rows_used * (SLOT_PX + GAP) + 6
        value = "Worth %s at AH prices" % theme.money(worth) if worth else ""
        if worth:
            c.create_text(x0 + 10, y0 + height, anchor="nw", fill=theme.DIM,
                          text=value, font=theme.font(-1))
        if money_text is not None:
            if app.measure(value, -1) + app.measure(money_text, -1) + 30 > width:
                height += app.px(18)
            c.create_text(x0 + width - 10, y0 + height, anchor="ne",
                          fill=theme.GOLD, text=money_text, font=theme.font(-1))
        if worth or money_text is not None:
            height += app.px(20)
        c.create_rectangle(x0, y0, x0 + width, y0 + height, outline=theme.BORDER)
        return width, height

    def draw_inventory(_event=None):
        """Wrap whole panels first, then reduce the grid columns on narrow panes."""
        c = inv_canvas
        c.delete("all")
        c.configure(cursor="")
        hit_cells.clear()
        app.hide_tip()
        who = bag_state["who"]
        room = max(210, c.winfo_width() - 8)
        bag_state["width"] = c.winfo_width()
        bag_worth.configure(wraplength=room - 12)
        if not who:
            bag_worth.configure(text="")
            inv_title.configure(text="")
            fetch_btn.pack_forget()
            c.configure(scrollregion=(0, 0, 1, 1))
            return
        row = app.by_name.get(who) or {}
        inv_title.configure(text=who, fg=theme.class_colour(row.get("class")))
        b = app.bags.get(who)
        cells = mailbox(who)
        x = y = 4
        bottom = 4
        if b:
            for title, holders, slots, limit in (
                    ("Bags", b["bags"], b["bag_slots"], 10),
                    ("Bank", b["bank"], b["bank_slots"], 12)):
                columns = min(limit, max(1, (room - 20 + GAP) // (SLOT_PX + GAP)))
                width = columns * (SLOT_PX + GAP) - GAP + 20
                if x + width > room + 4:
                    x, y = 4, bottom + 12
                if holders is None:
                    msg = c.create_text(x + 6, y, anchor="nw", fill=theme.DIM, width=room - 16,
                                        text="Bank not seen yet: open it once on %s." % who)
                    bottom = max(bottom, c.bbox(msg)[3])
                    x, y = 4, bottom + 12
                    continue
                w, h = bag_panel(c, x, y, title, holders, slots, columns,
                                 money(row.get("copper")) if title == "Bags" else None)
                bottom = max(bottom, y + h)
                x += w + 12
        else:
            msg = c.create_text(12, y, anchor="nw", width=room - 16, fill=theme.DIM,
                                text="No bags or bank recorded for %s yet." % who)
            y = c.bbox(msg)[3] + 12
        if room + 4 - x < max(240, app.px(188)):
            x, y = 4, bottom + 12
        width = min(room + 4 - x, 620)
        h = mail_panel(c, x, y, width, cells, app.mail.get(who))
        height = max(bottom, y + h) + 10
        bag_state.update(mail_y=y, height=height)
        c.configure(scrollregion=(0, 0, room + 8, height))
        if bag_state.get("jump") == who:
            scroll_mail()
        total = inventory_worth(b, cells, bag_prices())
        bag_worth.configure(text="Bags, bank and mail worth %s (last Auctionator scan)"
                            % theme.money(total) if total else "")
        groups = b["bag_slots"] + (b["bank_slots"] or []) if b else []
        ids = [s["id"] for slots in groups + [cells or []] for s in slots if s and s["id"]]
        missing = [i for i in dict.fromkeys(ids) if bag_icon(i) is None]
        if missing and wowhead and ImageTk and who not in bag_state["fetched"] \
                and app.auto_var.get():
            # Once per character per session: fetch them straight away. They
            # fill in as they arrive, and are cached for next time.
            bag_state["fetched"].add(who)
            app.run_fetch(missing, True, False)
        if missing and wowhead and ImageTk and not app.fetching["busy"]:
            fetch_btn.configure(text="Fetch %d icons" % len(missing),
                                command=lambda: app.run_fetch(missing, True, False))
            fetch_btn.pack(before=inv_body, anchor="e", padx=10, pady=(0, 4))
        else:
            fetch_btn.pack_forget()

    def redraw_inventory():
        bag_state["resize"] = None
        draw_inventory()

    def inv_resized(event):
        if bag_state.get("jump"):
            app.callbacks.after_idle(scroll_mail)
        if event.width != bag_state["width"]:
            if bag_state.get("resize"):
                app.callbacks.after_cancel(bag_state["resize"])
            bag_state["resize"] = app.callbacks.after(45, redraw_inventory)

    inv_canvas.bind("<Configure>", inv_resized)
    bag_query.trace_add("write", lambda *_: draw_inventory())
    bag_filter_box.bind("<<ComboboxSelected>>", lambda e: draw_inventory())

    def bag_wheel(canvas):
        def scroll(event):
            if canvas is inv_canvas:
                bag_state.pop("jump", None)
            canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind(seq, scroll)
    bag_wheel(inv_canvas)
    bag_wheel(bag_canvas)

    def redraw_bag_windows():
        bag_photos.clear()
        draw_inventory()

    app.tab(notebook, bag_frame, "bags", fill_bags)

    # Interfaces used by the other pages.
    app.bag_canvas = bag_canvas
    app.bag_frame = bag_frame
    app.bag_label = bag_label
    app.bag_photos = bag_photos
    app.bag_state = bag_state
    app.draw_inventory = draw_inventory
    app.fill_bags = fill_bags
    app.open_baganator = open_baganator
    app.redraw_bag_windows = redraw_bag_windows
