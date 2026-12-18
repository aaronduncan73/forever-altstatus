"""Reputation controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import theme
    import tkinter as tk
    import voidquest
    from altdata import DOLL_BG, SKILL_NAMES, SKILL_ORDER, STANDING_COLOUR, standing
    from altgui import wowhead
    from tkinter import ttk

    # ---- Reputation & skills ----------------------------------------------
    rep_frame = ttk.Frame(notebook)
    notebook.add(rep_frame, text="Reputation & skills")
    rep_split = ttk.PanedWindow(rep_frame, orient="vertical")
    app.remember_split("reputation", rep_split)
    rep_split.pack(fill="both", expand=True)
    # Reputation is drawn on a canvas (a Treeview can't colour single cells):
    # each cell is a dark box with a bar for progress through the standing,
    # and the text in the standing's in-game colour.
    rep_box = ttk.Frame(rep_split)
    rep_bar = ttk.Frame(rep_box)
    rep_bar.pack(side="top", fill="x")
    ttk.Label(rep_bar, text="Show:", padding=(4, 6)).pack(side="left")
    rep_who = tk.StringVar(value="Everyone")
    rep_pick = ttk.Combobox(rep_bar, textvariable=rep_who, state="readonly", width=18)
    rep_pick.pack(side="left", padx=4)
    ttk.Label(rep_bar, text="Select a faction for vendor unlocks  ·  " +
              voidquest.CREDIT).pack(side="left", padx=6)
    rep_body = ttk.Frame(rep_box)
    rep_body.pack(side="top", fill="both", expand=True)
    rep_canvas = tk.Canvas(rep_body, bg=DOLL_BG, highlightthickness=0)
    rep_ybar = ttk.Scrollbar(rep_body, orient="vertical", command=rep_canvas.yview)
    rep_xbar = ttk.Scrollbar(rep_box, orient="horizontal", command=rep_canvas.xview)
    rep_canvas.configure(yscrollcommand=rep_ybar.set, xscrollcommand=rep_xbar.set)
    rep_canvas.pack(side="left", fill="both", expand=True)
    rep_ybar.pack(side="right", fill="y")
    rep_xbar.pack(side="top", fill="x")
    rep_canvas.bind("<MouseWheel>",
                    lambda e: rep_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    skill_tab = app.Table("Skills", ("Character", "Lvl"), (130, 45), {"Lvl"}, parent=rep_split)
    skill_tab.footer.pack_forget()
    app.add_help(rep_frame, "Reputation",
             "Reputation from Altoholic (each character as of their last logout), in "
             "the game's colours; the bar under each is progress through that standing. "
             "Pick one character in Show (or click a name at the top) for just theirs, "
             "with how far each faction is from the next standing.")
    app.add_help(rep_frame, "Skills",
             "Weapon skills and Defense from the Forever Alt Status addon (or AltsForever): "
             "skill / cap; blank = not trained. Missing for a character until they've "
             "logged in with it on. Click a character for the weapon skills they can "
             "still learn and the nearest weapon master who teaches each.")
    rep_split.add(rep_box, weight=3)
    rep_split.add(skill_tab.frame, weight=2)

    def rep_text(value):
        name, into, size = standing(value)
        return name if name == "Exalted" else "%s %d/%d" % (name, into, size)

    def open_reputation(name, who, fid):
        key = ("reputation", name, who, fid)
        text = app.detail_window(key, name, lambda: open_reputation(name, who, fid))
        if text is None:
            return

        visit = app.nav["stack"][-1]

        def render():
            if not app.nav["open"] or not app.nav["stack"] or app.nav["stack"][-1] is not visit:
                return
            top = text.yview()[0]
            parts = [(name + "\n", "head")]
            people = [who] if who else list(app.visible())
            for person in people:
                value = app.reps.get(person, {}).get(fid)
                progress = voidquest.progress(name, value)
                label = rep_text(value) + "  ·  " if value is not None else ""
                parts.extend([(person, "sub"), ("   " + label + progress + "\n", "")])
            if not voidquest.REP:
                parts.append(("\nVendor data unavailable.\n", "dim"))
            else:
                parts.append(("Vendor scan " + voidquest.REP["scanned"] + "  ·  "
                              + voidquest.CREDIT + "\n", "dim"))
            if name not in voidquest.VENDORS and voidquest.REP:
                parts.append(("\nNo items listed for this faction.\n", "dim"))
            value = app.reps.get(who, {}).get(fid)
            for label, gap, items in voidquest.standings(name, value):
                parts.append(("\n" + label, "sub"))
                if who:
                    mark = "Reached" if gap == 0 else "Locked" if gap else "Unknown"
                    parts.append(("   " + mark, "gain" if gap == 0 else "dim"))
                else:
                    met = [w for w in people if any(
                        rank == label and left == 0
                        for rank, left, _ in voidquest.standings(name, app.reps.get(w, {}).get(fid)))]
                    if met:
                        parts.append(("   " + ", ".join(met), "gain"))
                parts.append(("\n" if items else "   ·   No items\n", "dim"))
                for item in items:
                    colour = app.item_colour(item)
                    tag = "vendor" + colour
                    text.tag_configure(tag, foreground=colour)
                    parts.extend([("    ", ""), (app.item_name(item), tag, ("item", item)), ("\n", "")])
            app.rich_text(text, parts)
            text.yview_moveto(top)

        render()
        if wowhead and app.auto_var.get():
            missing = [i for items in voidquest.VENDORS.get(name, {}).values()
                       for i in items if not (app.art["cache"] or {}).get(str(i))]
            if missing:
                app.run_fetch(missing, False, True, refresh=render)

    def faction_links(ordered, who, width, row_h):
        """Use canvas coordinates so the entire row works after scrolling."""
        c = rep_canvas
        targets = {r: (app.factions.get(f) or "faction %d" % f, who, f)
                   for r, f in enumerate(ordered, 1)}
        extra = voidquest.unmet(app.factions, app.reps)
        row = len(ordered) + (1 if ordered or not who else 2)
        if extra:
            c.create_text(6, (row + .5) * row_h, anchor="w", fill=theme.GOLD,
                          font=theme.font(-1, True), text="Not met yet")
            for name in extra:
                row += 1
                targets[row] = (name, who, None)
                c.create_text(6, (row + .5) * row_h, anchor="w", fill=theme.LINK,
                              font=theme.font(-1), text=name)
            row += 1

        def target(event):
            if who or c.canvasx(event.x) < width:
                return targets.get(int(c.canvasy(event.y) // row_h))

        def click(event):
            args = target(event)
            if args:
                open_reputation(*args)

        def hover(event):
            header = not who and c.canvasy(event.y) < row_h and c.find_withtag("current")
            if not header:
                c.configure(cursor="hand2" if target(event) else "")

        c.bind("<Button-1>", click)
        c.bind("<Motion>", hover)
        return row * row_h

    def fill_one_reputation(who):
        """One character's reputations, a wide bar each, best first in each group."""
        c = rep_canvas
        c.delete("all")
        name_w, group_w, bar_w, row_h = app.px(230), app.px(140), app.px(360), app.px(30)
        font, bold = theme.font(-1), theme.font(-1, True)
        mine = app.reps.get(who, {})
        for x, text in ((6, "Faction"), (name_w + 6, "Group"),
                        (name_w + group_w + 6, "%s's standing" % who),
                        (name_w + group_w + bar_w + 16, "To next standing")):
            c.create_text(x, row_h / 2, text=text, anchor="w", fill=theme.GOLD, font=bold)
        ordered = sorted(mine, key=lambda f: (app.faction_groups.get(f) or "~", -mine[f],
                                              app.factions.get(f) or ""))
        for r, f in enumerate(ordered, 1):
            y, value = r * row_h, mine[f]
            if r % 2:
                c.create_rectangle(0, y, name_w + group_w + bar_w + app.px(200), y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(6, y + row_h / 2, anchor="w", fill=theme.TEXT, font=font,
                          text=app.factions.get(f) or "faction %d" % f)
            c.create_text(name_w + 6, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text=app.faction_groups.get(f) or "")
            name, into, size = standing(value)
            colour = STANDING_COLOUR[name]
            left, right = name_w + group_w, name_w + group_w + bar_w
            c.create_rectangle(left, y + 3, right, y + row_h - 3,
                               fill=theme.ICON_BG, outline=theme.BORDER)
            share = 1.0 if name == "Exalted" else max(0.0, min(1.0, into / size))
            if share > 0:
                c.create_rectangle(left + 1, y + row_h - 8, left + 1 + (right - left - 2) * share,
                                   y + row_h - 5, fill=colour, width=0)
            c.create_text((left + right) / 2, y + row_h / 2 - 2, fill=colour, font=bold,
                          text=rep_text(value))
            c.create_text(right + 10, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text="" if name == "Exalted" else "%s more" % format(size - into, ","))
        if not ordered:
            c.create_text(6, row_h * 1.5, anchor="w", fill=theme.DIM, font=font,
                          text="No reputations saved for %s yet: log in once with "
                               "Altoholic on." % who)
        c.configure(scrollregion=(0, 0, name_w + group_w + bar_w + app.px(200),
                                  faction_links(ordered, who, name_w, row_h)))

    def on_rep_pick(_event=None):
        if rep_who.get() != "Everyone":
            app.choose_character(rep_who.get())
        fill_reputation()
    rep_pick.bind("<<ComboboxSelected>>", on_rep_pick)

    def fill_reputation():
        who_list = [w for w in app.visible()]
        rep_pick.configure(values=["Everyone"] + who_list)
        who = app.current_character(rep_who.get(), "Everyone")
        if who:
            rep_who.set(who)
        elif rep_who.get() not in who_list:
            rep_who.set("Everyone")
        c = rep_canvas
        c.delete("all")
        if rep_who.get() != "Everyone":
            fill_one_reputation(rep_who.get())
            fill_skills(who_list)
            return
        name_w, group_w, cell_w, row_h, pad = app.px(190), app.px(140), app.px(140), app.px(30), 3
        font, bold = theme.font(-1), theme.font(-1, True)
        fg, dim = theme.TEXT, theme.DIM
        c.create_text(6, row_h / 2, text="Faction", anchor="w", fill=theme.GOLD, font=bold)
        c.create_text(name_w + 6, row_h / 2, text="Group", anchor="w", fill=theme.GOLD, font=bold)
        x0 = name_w + group_w
        for col, w in enumerate(who_list):
            head = "rephead_%d" % col
            c.create_text(x0 + col * cell_w + cell_w / 2, row_h / 2, text=w,
                          fill=theme.class_colour(app.by_name.get(w, {}).get("class")),
                          font=bold, tags=head)
            c.tag_bind(head, "<Button-1>",
                       lambda e, w=w: (rep_who.set(w), on_rep_pick()))
            c.tag_bind(head, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(head, "<Leave>", lambda e: c.configure(cursor=""))
        ids = {f for w in who_list for f in app.reps.get(w, {})}
        ordered = sorted(ids, key=lambda f: (app.faction_groups.get(f) or "~",
                                             app.factions.get(f) or ""))
        for r, f in enumerate(ordered, 1):
            y = r * row_h
            if r % 2:
                c.create_rectangle(0, y, x0 + len(who_list) * cell_w, y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(6, y + row_h / 2, anchor="w", fill=fg, font=font,
                          text=app.factions.get(f) or "faction %d" % f)
            c.create_text(name_w + 6, y + row_h / 2, anchor="w", fill=dim, font=font,
                          text=app.faction_groups.get(f) or "")
            for col, w in enumerate(who_list):
                value = app.reps.get(w, {}).get(f)
                left = x0 + col * cell_w + pad
                right = left + cell_w - 2 * pad
                if value is None:
                    c.create_text((left + right) / 2, y + row_h / 2, text="\u00b7",
                                  fill=theme.FAINT, font=font)
                    continue
                name, into, size = standing(value)
                colour = STANDING_COLOUR[name]
                c.create_rectangle(left, y + pad, right, y + row_h - pad,
                                   fill=theme.ICON_BG, outline=theme.BORDER)
                share = 1.0 if name == "Exalted" else max(0.0, min(1.0, into / size))
                if share > 0:
                    c.create_rectangle(left + 1, y + row_h - pad - 4,
                                       left + 1 + (right - left - 2) * share,
                                       y + row_h - pad - 2, fill=colour, width=0)
                c.create_text((left + right) / 2, y + row_h / 2 - 3, fill=colour,
                              font=font, text=rep_text(value))
        height = faction_links(ordered, None, name_w, row_h)
        c.configure(scrollregion=(0, 0, x0 + len(who_list) * cell_w, height))
        fill_skills(who_list)

    def fill_skills(who_list):
        present = [k for k in SKILL_ORDER
                   if any(k in app.skills.get(w, {}) for w in who_list)]
        labels = tuple(SKILL_NAMES[k] for k in present)
        skill_tab.set_columns(("Character", "Lvl") + labels,
                              (130, 45) + (80,) * len(labels), {"Lvl"} | set(labels))
        skill_tab.clear()
        for w in who_list:
            mine = app.skills.get(w, {})
            row = app.by_name[w]
            values, keys = [w, row["level"]], {"Character": w.lower(), "Lvl": row["level"]}
            for k, label in zip(present, labels):
                rank, top = mine.get(k, (None, None))
                values.append("%d/%d" % (rank, top) if rank is not None else "")
                keys[label] = rank if rank is not None else -1
            skill_tab.add(tuple(values), keys)
        skill_tab.resort()

    app.tab(notebook, rep_frame, "reputation", fill_reputation)

    # Interfaces used by the other pages.
    app.fill_reputation = fill_reputation
    app.open_reputation = open_reputation
    app.rep_canvas = rep_canvas
    app.rep_frame = rep_frame
    app.rep_who = rep_who
    app.skill_tab = skill_tab
