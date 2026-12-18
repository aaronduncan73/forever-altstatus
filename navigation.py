"""Navigation controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altdata
    import theme
    import tkinter as tk
    import voidquest
    from altdata import DIFFICULTY_FG, SKILL_NAMES, SKILL_ORDER, coin
    from altgui import FOREVER_GG_ITEM, WOWHEAD_ITEM_PAGE, WOWHEAD_QUEST_PAGE, gearplan

    def go_to(frame, who):
        """Show `who` on a character-aware tab."""
        app.choose_character(who)
        if notebook.select() == str(frame):
            on_tab_changed()
        else:
            notebook.select(frame)

    def on_tab_changed(_event=None):
        tab = notebook.select()
        if app.nav.get("alert_tab") and app.nav["alert_tab"][0] != tab:
            app.clear_alert_return()
        who = app.current_character()
        if tab == str(app.legacy_page):
            app.fill_legacy()
        elif tab == str(app.zone_frame):
            if who and who != app.zone_picked():
                app.select_in(app.zone_chooser, who)
            if app.zone_picked() != app.focus["zones"]:
                app.show_zones()
        elif who and tab == str(app.equip_frame) and who != app.focus["equip"]:
            app.select_in(app.chooser, who)
            app.show_character(who)
        elif who and tab == str(app.bag_frame) and who != app.bag_state["who"]:
            app.fill_bags()
        elif who and tab == str(app.chars_tab.frame):
            app.select_row(app.chars_tab, who)
        elif who and tab == str(app.prof_frame):
            app.follow_profession(who)
        elif tab == str(app.rep_frame) and who and app.rep_who.get() not in ("Everyone", who):
            app.fill_reputation()
        if tab == str(app.bag_frame) and app.bag_state.get("widen"):
            app.callbacks.after(250, app.bag_state["widen"])     # after the saved divider is put back

    notebook.bind("<<NotebookTabChanged>>", on_tab_changed, add="+")

    # ---- single click opens the details panel ------------------------------
    def on_click(table, show, *, new_trail=True):
        """Clicking a row (or moving onto one with the arrow keys while the
        panel is open) starts a new trail unless the selection stays in the tab."""
        tree = table.tree

        def clicked(event):
            if tree.identify_region(event.x, event.y) not in ("cell", "tree"):
                return
            iid = tree.identify_row(event.y)
            if iid:
                if new_trail:
                    app.nav["stack"].clear()
                show(iid)

        def keyed(_event):
            iid = tree.focus()
            if iid and app.nav["open"]:
                if new_trail:
                    app.nav["stack"].clear()
                show(iid)
        tree.bind("<ButtonRelease-1>", clicked, add="+")
        for key in ("<KeyRelease-Up>", "<KeyRelease-Down>", "<KeyRelease-Prior>",
                    "<KeyRelease-Next>"):
            tree.bind(key, keyed, add="+")

    def open_upgrade(iid):
        if iid not in app.upgrade_details:
            return
        r, _notes, sources, _rep, _pct = app.upgrade_details[iid]
        who = app.picked_character()
        item = r["item"]
        text = app.detail_window(("upgrade", who, iid), app.item_name(item),
                             lambda: open_upgrade(iid))
        if text is None:
            return
        text.tag_configure("q", foreground=app.item_colour(item), font=theme.font(3, True))
        lines = app.upgrade_lines(iid)[:-1]          # all but the double-click hint
        parts = [(lines[0] + "\n", "q")]
        for line in lines[1:]:
            parts.append((line + "\n", "sub" if line == "From:" else ""))
        quests = [s for s in sources if s.get("kind") == "quest" and s.get("id")]
        if quests:
            parts.append(("\nQuest details: ", "dim"))
            for n, s in enumerate(quests):
                parts.append((", " if n else "", ""))
                parts.append((s.get("name") or "quest %d" % s["id"], "", ("quest", s["id"])))
            parts.append(("\n", ""))
        parts += [("\n", ""), ("Compare with what is worn", "", ("compare", iid)),
                  ("     ", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item)),
                  ("\n(Wowhead's View in 3D button shows what it looks like)", "dim")]
        app.rich_text(text, parts)
        app.add_item_picture(text, item, ("upgrade", who, iid))

    def open_place_row(iid):
        p, who = app.place_rows.get(iid), app.picked_character()
        if p and who:
            app.show_place_details(p, who)

    SKILL_UP = {0: "always gives a skill point", 1: "usually gives a skill point",
                2: "sometimes gives a skill point", 3: "no longer gives skill points"}

    def open_recipe(iid):
        if iid not in app.recipe_rows:
            return
        r, who, prof = app.recipe_rows[iid]
        text = app.detail_window(("recipe", who, prof, r["name"]), r["name"],
                             lambda: open_recipe(iid))
        if text is None:
            return
        colour = r["colour"]
        text.tag_configure("q", foreground=DIFFICULTY_FG.get(colour, theme.TEXT),
                           font=theme.font(3, True))
        parts = [(r["name"] + "\n", "q")]
        sub = [x for x in (prof, r["category"]) if x]
        parts.append(("  \u00b7  ".join(sub) + "\n", "dim"))
        if colour is not None:
            parts.append(("%s for %s%s\n" % (
                SKILL_UP[colour][0].upper() + SKILL_UP[colour][1:], who,
                " (grey at %d)" % r["grey"] if r.get("grey") else ""), ""))
        if r["item"]:
            parts.append(("Makes: ", "sub"))
            parts.append((("%d x " % r["made"]) if r["made"] > 1 else "", ""))
            parts.append((app.item_name(r["item"]), "", ("item", r["item"])))
            parts.append(("\n", ""))
        if r["can_make"] is not None:
            parts.append(("%s can make %d now (bags and bank)\n" % (who, r["can_make"]),
                          "gain" if r["can_make"] else "dim"))
        parts.append(("\nReagents\n", "sub"))
        total, known = 0, True
        if not r["reagents"]:
            parts.append(("Not recorded yet: open the profession window in game.\n", "dim"))
        for item_id, qty, have in r["reagents"]:
            parts.append(("\t%d x\t" % qty, ""))
            parts.append((app.item_name(item_id), "", ("item", item_id)))
            parts.append(("   have %d" % have, "gain" if have >= qty else "bad"))
            if item_id in app.vendor_ids:
                each = app.vendor_prices.get(item_id)
                if each is None:
                    known = False
                    parts.append(("   vendor, price not seen yet", "dim"))
                else:
                    total += each * qty
                    parts.append(("   vendor %s each" % coin(each), "dim"))
            parts.append(("\n", ""))
        if any(i in app.vendor_ids for i, _q, _h in r["reagents"]):
            parts.append(("\nVendor reagents cost %s per craft\n" %
                          altdata.recipe_vendor_cost(total, known), ""))
        if r["item"]:
            parts += [("\n", ""), ("Open what it makes on Wowhead", "",
                                   ("url", WOWHEAD_ITEM_PAGE % r["item"]))]
        app.rich_text(text, parts)
        if r["item"]:
            app.add_item_picture(text, r["item"], ("recipe", who, prof, r["name"]))

    on_click(app.recipe_tab, open_recipe)
    on_click(app.upgrade_tab, open_upgrade)
    on_click(app.places_tab, open_place_row)
    on_click(app.zone_quests, lambda iid: app.quest_rows.get(iid) and app.open_quest(app.quest_rows[iid]))
    on_click(app.items_tab, lambda iid: item_rows.get(iid) and app.open_item(item_rows[iid]))
    for table, show in app.dj_clicks:
        local = table in (app.dj_boss_tab, app.dj_quest_tab)
        on_click(table, show, new_trail=not local)
        if local:
            for key in ("Up", "Down", "Prior", "Next"):
                table.tree.bind("<KeyRelease-%s>" % key,
                                lambda ev, t=table, cb=show: cb(t.tree.focus())
                                if not app.nav["open"] and t.tree.focus() else None, add="+")
        table.tree.bind("<Return>", lambda ev, t=table, cb=show: cb(t.tree.focus())
                        if t.tree.focus() else None, add="+")
    on_click(app.market_tab, lambda iid: iid in app.market_rows and app.open_market_item(
        *app.market_rows[iid]))

    # ---- right-click menus -------------------------------------------------
    def wowhead_link(page, value):
        def go():
            import webbrowser
            webbrowser.open(page % value)
        return go

    def char_menu(iid):
        who = app.chars_tab.tree.set(iid, "Character")
        return [("Summary and quest log", lambda: (app.nav["stack"].clear(),
                                                    app.open_character(who))),
                ("Equipment and upgrades", lambda: go_to(app.equip_frame, who)),
                ("Best zones to quest", lambda: go_to(app.zone_frame, who)),
                (app.bag_label, lambda: app.open_baganator(who))]
    app.chars_tab.context_menu(char_menu)
    on_click(app.chars_tab, lambda iid: app.open_character(app.chars_tab.tree.set(iid, "Character")))

    def character_keyed(_event):
        iid = app.chars_tab.tree.focus()
        if iid and iid in app.chars_tab.tree.selection():
            app.choose_character(app.chars_tab.tree.set(iid, "Character"))

    for key in ("Up", "Down", "Prior", "Next", "Home", "End", "space"):
        app.chars_tab.tree.bind("<KeyRelease-%s>" % key, character_keyed, add="+")
    app.chars_tab.tree.bind("<Double-1>", lambda e: app.chars_tab.tree.identify_row(e.y) and go_to(
        app.equip_frame, app.chars_tab.tree.set(app.chars_tab.tree.identify_row(e.y), "Character")), add="+")

    def upgrade_menu(iid):
        if iid not in app.upgrade_details:
            return []
        item = app.upgrade_details[iid][0]["item"]
        return [("Item details", lambda: app.open_item(item)),
                ("Compare with what is worn", app.compare_selected),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    app.upgrade_tab.context_menu(upgrade_menu)
    app.places_tab.context_menu(lambda iid: [("Details", app.open_place)]
                            if iid in app.place_rows else [])

    def quest_menu(iid):
        qid = app.quest_rows.get(iid)
        if not qid:
            return []
        return [("Quest details", lambda: app.open_quest(qid)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_QUEST_PAGE, qid))]
    app.zone_quests.context_menu(quest_menu)
    app.zone_tab.context_menu()
    app.prof_tab.context_menu()
    app.recipe_tab.context_menu()
    app.skill_tab.context_menu()

    def open_weapon_skills(who):
        """A character's weapon skills in the details panel, with where to
        learn the ones their class can use but hasn't trained."""
        row = app.by_name.get(who)
        if not row:
            return
        text = app.detail_window(("weapons", who), "%s's weapon skills" % who,
                             lambda: open_weapon_skills(who))
        if text is None:
            return
        mine = app.skills.get(who) or {}
        parts = [("%s's weapon skills\n" % who, "head"),
                 ("Level %d %s\n" % (row["level"], row["class"]), "dim")]
        known = [k for k in SKILL_ORDER if k in mine]
        if known:
            parts.append(("\nTrained\n", "sub"))
            for k in known:
                rank, top = mine[k]
                parts.append(("%s  %d / %d\n" % (SKILL_NAMES[k], rank, top),
                              "dim" if top and rank >= top else ""))
        can = gearplan.class_weapon_skills(row["class"]) if gearplan else set()
        missing = [k for k in SKILL_ORDER if k in can and k not in mine and k != 228]
        if not mine:
            parts.append(("\nNo skills recorded yet: log in with the Forever Alt Status "
                          "addon on.\n", "dim"))
        elif missing:
            parts.append(("\nNot trained yet\n", "sub"))
            for k in missing:
                parts.append((SKILL_NAMES[k] + "\n", ""))
                hint = app.weapon_hint(who, k)
                parts.append(("   %s\n" % (hint[len("Learn %s " % SKILL_NAMES[k]):]
                                           if hint else "no trainer known"), "dim"))
        else:
            parts.append(("\nEvery weapon skill %s can use is trained.\n" % row["class"],
                          "gain"))
        parts.append(("\nWho teaches what is from Warcraft Tavern's Forever weapon "
                      "trainer guide; where they stand is from Questie.\n", "dim"))
        app.rich_text(text, parts)

    on_click(app.skill_tab, lambda iid: open_weapon_skills(app.skill_tab.tree.item(iid, "values")[0]))

    item_rows = {}                       # Items tab row -> item id

    def items_menu(iid):
        item = item_rows.get(iid)
        if not item:
            return []
        return [("Item details", lambda: app.open_item(item)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    app.items_tab.context_menu(items_menu)

    def market_menu(iid):
        if iid not in app.market_rows:
            return []
        item = app.market_rows[iid][0]
        return [("Item details", lambda: (app.nav["stack"].clear(),
                                          app.open_market_item(*app.market_rows[iid]))),
                ("Look it up on wow-forever.gg", wowhead_link(FOREVER_GG_ITEM, item)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    app.market_tab.context_menu(market_menu)

    # ---- wire the picker up -----------------------------------------------
    # When a tab has nothing to show, say which addon it needs rather than
    # leave it blank.
    empty_notes = {}
    EMPTY = {
        "professions": "No professions yet.\n\nThey come from Altoholic (or AltsForever or "
                       "Skillet). Log each character in and out once after installing it.",
        "recipes": "No recipes yet.\n\nOpen each profession window once in game "
                   "with the Forever Alt Status addon on (it's in the addon folder of "
                   "this download). Altoholic with Skillet works too.",
        "reputation": "No reputations yet.\n\nThey come from Altoholic (or AltsForever). "
                      "Log each character in and out once after installing it.",
        "skills": "No weapon skills yet.\n\nThey come from the Forever Alt Status "
                  "addon (in the addon folder of this download). Log each character "
                  "in and out once after installing it.",
        "bags": "No bags yet.\n\nThey come from Altoholic (or Baganator). Log each "
                "character in and out once after installing it.",
        "items": "No items yet.\n\nBags, bank and mail come from Altoholic (or Baganator). "
                 "Log each character in and out once after installing it.",
        "market": "No auction prices yet.\n\nThey come from Auctionator. Do a full scan "
                  "at the auction house, then log out or /reload.",
    }

    def show_empty(widget, key):
        """Lay a note over widget (key into EMPTY), or take it away (None)."""
        note = empty_notes.get(widget)
        if key is None:
            if note is not None:
                note.place_forget()
            return
        if note is None:
            note = tk.Label(widget, bg=theme.PANEL, fg=theme.DIM, justify="center",
                            font=theme.font(0, False, True), padx=18, pady=14)
            empty_notes[widget] = note
        note.configure(text=EMPTY[key] + "\n\nHelp > Setup check shows what was found.",
                       wraplength=app.px(420))
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()

    def mark_empty_tabs():
        show_empty(app.prof_tab.body, None if app.prof_rows else "professions")
        show_empty(app.recipe_tab.body, None if any(app.recipes.values()) else "recipes")
        show_empty(app.rep_canvas, None if app.reps or voidquest.VENDORS else "reputation")
        show_empty(app.skill_tab.body, None if app.skills else "skills")
        show_empty(app.bag_canvas, None if app.bags or app.mail else "bags")
        show_empty(app.items_tab.body, None if app.items else "items")
        show_empty(app.market_tab.body, None if app.market else "market")

    # Interfaces used by the other pages.
    app.go_to = go_to
    app.item_rows = item_rows
    app.mark_empty_tabs = mark_empty_tabs
