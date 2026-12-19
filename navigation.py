"""Navigation controls and actions for one Forever Alt Status window."""
import altdata
import theme
import tkinter as tk
import voidquest
from altdata import DIFFICULTY_FG, SKILL_NAMES, SKILL_ORDER, coin
import altgui


class Navigation:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def build(self):
        self._build_events()
        self._build_menus()
        self._build_publish()

    def _build_events(self):
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed, add="+")

        self.SKILL_UP = {0: "always gives a skill point", 1: "usually gives a skill point",
                    2: "sometimes gives a skill point", 3: "no longer gives skill points"}

        self.on_click(self.app.recipe_tab, self.open_recipe)
        self.on_click(self.app.upgrade_tab, self.open_upgrade)
        self.on_click(self.app.places_tab, self.open_place_row)
        self.on_click(self.app.zone_quests, lambda iid: self.app.quest_rows.get(iid) and self.app.open_quest(self.app.quest_rows[iid]))
        self.on_click(self.app.items_tab, lambda iid: self.item_rows.get(iid) and self.app.open_item(self.item_rows[iid]))
        for table, show in self.app.dj_clicks:
            local = table in (self.app.dj_boss_tab, self.app.dj_quest_tab)
            self.on_click(table, show, new_trail=not local)
            if local:
                for self.key in ("Up", "Down", "Prior", "Next"):
                    table.tree.bind("<KeyRelease-%s>" % self.key,
                                    lambda ev, t=table, cb=show: cb(t.tree.focus())
                                    if not self.app.nav["open"] and t.tree.focus() else None, add="+")
            table.tree.bind("<Return>", lambda ev, t=table, cb=show: cb(t.tree.focus())
                            if t.tree.focus() else None, add="+")
        self.on_click(self.app.market_tab, lambda iid: iid in self.app.market_rows and self.app.open_market_item(
            *self.app.market_rows[iid]))

    def _build_menus(self):
        self.app.chars_tab.context_menu(self.char_menu)
        self.on_click(self.app.chars_tab, lambda iid: self.app.open_character(self.app.chars_tab.tree.set(iid, "Character")))

        for self.key in ("Up", "Down", "Prior", "Next", "Home", "End", "space"):
            self.app.chars_tab.tree.bind("<KeyRelease-%s>" % self.key, self.character_keyed, add="+")
        self.app.chars_tab.tree.bind("<Double-1>", lambda e: self.app.chars_tab.tree.identify_row(e.y) and self.go_to(
            self.app.equip_frame, self.app.chars_tab.tree.set(self.app.chars_tab.tree.identify_row(e.y), "Character")), add="+")

        self.app.upgrade_tab.context_menu(self.upgrade_menu)
        self.app.places_tab.context_menu(lambda iid: [("Details", self.app.open_place)]
                                if iid in self.app.place_rows else [])

        self.app.zone_quests.context_menu(self.quest_menu)
        self.app.zone_tab.context_menu()
        self.app.prof_tab.context_menu()
        self.app.recipe_tab.context_menu()
        self.app.skill_tab.context_menu()

        self.on_click(self.app.skill_tab, lambda iid: self.open_weapon_skills(self.app.skill_tab.tree.item(iid, "values")[0]))

        self.item_rows = {}                       # Items tab row -> item id

        self.app.items_tab.context_menu(self.items_menu)

        self.app.market_tab.context_menu(self.market_menu)

        # ---- wire the picker up -----------------------------------------------
        # When a tab has nothing to show, say which addon it needs rather than
        # leave it blank.
        self.empty_notes = {}
        self.EMPTY = {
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

    def _build_publish(self):
        # Interfaces used by the other pages.
        self.app.go_to = self.go_to
        self.app.item_rows = self.item_rows
        self.app.mark_empty_tabs = self.mark_empty_tabs

    def go_to(self, frame, who):
        """Show `who` on a character-aware tab."""
        self.app.choose_character(who)
        if self.notebook.select() == str(frame):
            self.on_tab_changed()
        else:
            self.notebook.select(frame)

    def on_tab_changed(self, _event=None):
        tab = self.notebook.select()
        if self.app.nav.get("alert_tab") and self.app.nav["alert_tab"][0] != tab:
            self.app.clear_alert_return()
        who = self.app.current_character()
        if tab == str(self.app.legacy_page):
            self.app.fill_legacy()
        elif tab == str(self.app.zone_frame):
            if who and who != self.app.zone_picked():
                self.app.select_in(self.app.zone_chooser, who)
            if self.app.zone_picked() != self.app.focus["zones"]:
                self.app.show_zones()
        elif who and tab == str(self.app.equip_frame) and who != self.app.focus["equip"]:
            self.app.select_in(self.app.chooser, who)
            self.app.show_character(who)
        elif who and tab == str(self.app.bag_frame) and who != self.app.bag_state["who"]:
            self.app.fill_bags()
        elif who and tab == str(self.app.chars_tab.frame):
            self.app.select_row(self.app.chars_tab, who)
        elif who and tab == str(self.app.prof_frame):
            self.app.follow_profession(who)
        elif tab == str(self.app.rep_frame) and who and self.app.rep_who.get() not in ("Everyone", who):
            self.app.fill_reputation()
        if tab == str(self.app.bag_frame) and self.app.bag_state.get("widen"):
            self.app.callbacks.after(250, self.app.bag_state["widen"])     # after the saved divider is put back

    # ---- single click opens the details panel ------------------------------
    def on_click(self, table, show, *, new_trail=True):
        """Clicking a row (or moving onto one with the arrow keys while the
        panel is open) starts a new trail unless the selection stays in the tab."""
        tree = table.tree

        def clicked(event):
            if tree.identify_region(event.x, event.y) not in ("cell", "tree"):
                return
            iid = tree.identify_row(event.y)
            if iid:
                if new_trail:
                    self.app.nav["stack"].clear()
                show(iid)

        def keyed(_event):
            iid = tree.focus()
            if iid and self.app.nav["open"]:
                if new_trail:
                    self.app.nav["stack"].clear()
                show(iid)
        tree.bind("<ButtonRelease-1>", clicked, add="+")
        for key in ("<KeyRelease-Up>", "<KeyRelease-Down>", "<KeyRelease-Prior>",
                    "<KeyRelease-Next>"):
            tree.bind(key, keyed, add="+")

    def open_upgrade(self, iid):
        if iid not in self.app.upgrade_details:
            return
        r, _notes, sources, _rep, _pct = self.app.upgrade_details[iid]
        who = self.app.picked_character()
        item = r["item"]
        text = self.app.detail_window(("upgrade", who, iid), self.app.item_name(item),
                             lambda: self.open_upgrade(iid))
        if text is None:
            return
        text.tag_configure("q", foreground=self.app.item_colour(item), font=theme.font(3, True))
        lines = self.app.upgrade_lines(iid)[:-1]          # all but the double-click hint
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
                  ("     ", ""), ("Open on Wowhead", "", ("url", altgui.WOWHEAD_ITEM_PAGE % item)),
                  ("\n(Wowhead's View in 3D button shows what it looks like)", "dim")]
        self.app.rich_text(text, parts)
        self.app.add_item_picture(text, item, ("upgrade", who, iid))

    def open_place_row(self, iid):
        p, who = self.app.place_rows.get(iid), self.app.picked_character()
        if p and who:
            self.app.show_place_details(p, who)

    def open_recipe(self, iid):
        if iid not in self.app.recipe_rows:
            return
        r, who, prof = self.app.recipe_rows[iid]
        text = self.app.detail_window(("recipe", who, prof, r["name"]), r["name"],
                             lambda: self.open_recipe(iid))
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
                self.SKILL_UP[colour][0].upper() + self.SKILL_UP[colour][1:], who,
                " (grey at %d)" % r["grey"] if r.get("grey") else ""), ""))
        if r["item"]:
            parts.append(("Makes: ", "sub"))
            parts.append((("%d x " % r["made"]) if r["made"] > 1 else "", ""))
            parts.append((self.app.item_name(r["item"]), "", ("item", r["item"])))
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
            parts.append((self.app.item_name(item_id), "", ("item", item_id)))
            parts.append(("   have %d" % have, "gain" if have >= qty else "bad"))
            if item_id in self.app.vendor_ids:
                each = self.app.vendor_prices.get(item_id)
                if each is None:
                    known = False
                    parts.append(("   vendor, price not seen yet", "dim"))
                else:
                    total += each * qty
                    parts.append(("   vendor %s each" % coin(each), "dim"))
            parts.append(("\n", ""))
        if any(i in self.app.vendor_ids for i, _q, _h in r["reagents"]):
            parts.append(("\nVendor reagents cost %s per craft\n" %
                          altdata.recipe_vendor_cost(total, known), ""))
        if r["item"]:
            parts += [("\n", ""), ("Open what it makes on Wowhead", "",
                                   ("url", altgui.WOWHEAD_ITEM_PAGE % r["item"]))]
        self.app.rich_text(text, parts)
        if r["item"]:
            self.app.add_item_picture(text, r["item"], ("recipe", who, prof, r["name"]))

    # ---- right-click menus -------------------------------------------------
    def wowhead_link(self, page, value):
        def go():
            import webbrowser
            webbrowser.open(page % value)
        return go

    def char_menu(self, iid):
        who = self.app.chars_tab.tree.set(iid, "Character")
        return [("Summary and quest log", lambda: (self.app.nav["stack"].clear(),
                                                    self.app.open_character(who))),
                ("Equipment and upgrades", lambda: self.go_to(self.app.equip_frame, who)),
                ("Best zones to quest", lambda: self.go_to(self.app.zone_frame, who)),
                (self.app.bag_label, lambda: self.app.open_baganator(who))]

    def character_keyed(self, _event):
        iid = self.app.chars_tab.tree.focus()
        if iid and iid in self.app.chars_tab.tree.selection():
            self.app.choose_character(self.app.chars_tab.tree.set(iid, "Character"))

    def upgrade_menu(self, iid):
        if iid not in self.app.upgrade_details:
            return []
        item = self.app.upgrade_details[iid][0]["item"]
        return [("Item details", lambda: self.app.open_item(item)),
                ("Compare with what is worn", self.app.compare_selected),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_ITEM_PAGE, item))]

    def quest_menu(self, iid):
        qid = self.app.quest_rows.get(iid)
        if not qid:
            return []
        return [("Quest details", lambda: self.app.open_quest(qid)),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_QUEST_PAGE, qid))]

    def open_weapon_skills(self, who):
        """A character's weapon skills in the details panel, with where to
        learn the ones their class can use but hasn't trained."""
        row = self.app.by_name.get(who)
        if not row:
            return
        text = self.app.detail_window(("weapons", who), "%s's weapon skills" % who,
                             lambda: self.open_weapon_skills(who))
        if text is None:
            return
        mine = self.app.skills.get(who) or {}
        parts = [("%s's weapon skills\n" % who, "head"),
                 ("Level %d %s\n" % (row["level"], row["class"]), "dim")]
        known = [k for k in SKILL_ORDER if k in mine]
        if known:
            parts.append(("\nTrained\n", "sub"))
            for k in known:
                rank, top = mine[k]
                parts.append(("%s  %d / %d\n" % (SKILL_NAMES[k], rank, top),
                              "dim" if top and rank >= top else ""))
        can = altgui.gearplan.class_weapon_skills(row["class"]) if altgui.gearplan else set()
        missing = [k for k in SKILL_ORDER if k in can and k not in mine and k != 228]
        if not mine:
            parts.append(("\nNo skills recorded yet: log in with the Forever Alt Status "
                          "addon on.\n", "dim"))
        elif missing:
            parts.append(("\nNot trained yet\n", "sub"))
            for k in missing:
                parts.append((SKILL_NAMES[k] + "\n", ""))
                hint = self.app.weapon_hint(who, k)
                parts.append(("   %s\n" % (hint[len("Learn %s " % SKILL_NAMES[k]):]
                                           if hint else "no trainer known"), "dim"))
        else:
            parts.append(("\nEvery weapon skill %s can use is trained.\n" % row["class"],
                          "gain"))
        parts.append(("\nWho teaches what is from Warcraft Tavern's Forever weapon "
                      "trainer guide; where they stand is from Questie.\n", "dim"))
        self.app.rich_text(text, parts)

    def items_menu(self, iid):
        item = self.item_rows.get(iid)
        if not item:
            return []
        return [("Item details", lambda: self.app.open_item(item)),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_ITEM_PAGE, item))]

    def market_menu(self, iid):
        if iid not in self.app.market_rows:
            return []
        item = self.app.market_rows[iid][0]
        return [("Item details", lambda: (self.app.nav["stack"].clear(),
                                          self.app.open_market_item(*self.app.market_rows[iid]))),
                ("Look it up on wow-forever.gg", self.wowhead_link(altgui.FOREVER_GG_ITEM, item)),
                ("Open on Wowhead", self.wowhead_link(altgui.WOWHEAD_ITEM_PAGE, item))]

    def show_empty(self, widget, key):
        """Lay a note over widget (key into EMPTY), or take it away (None)."""
        note = self.empty_notes.get(widget)
        if key is None:
            if note is not None:
                note.place_forget()
            return
        if note is None:
            note = tk.Label(widget, bg=theme.PANEL, fg=theme.DIM, justify="center",
                            font=theme.font(0, False, True), padx=18, pady=14)
            self.empty_notes[widget] = note
        note.configure(text=self.EMPTY[key] + "\n\nHelp > Setup check shows what was found.",
                       wraplength=self.app.px(420))
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()

    def mark_empty_tabs(self):
        self.show_empty(self.app.prof_tab.body, None if self.app.prof_rows else "professions")
        self.show_empty(self.app.recipe_tab.body, None if any(self.app.recipes.values()) else "recipes")
        self.show_empty(self.app.rep_canvas, None if self.app.reps or voidquest.VENDORS else "reputation")
        self.show_empty(self.app.skill_tab.body, None if self.app.skills else "skills")
        self.show_empty(self.app.bag_canvas, None if self.app.bags or self.app.mail else "bags")
        self.show_empty(self.app.items_tab.body, None if self.app.items else "items")
        self.show_empty(self.app.market_tab.body, None if self.app.market else "market")


def build(app, notebook):
    return Navigation(app, notebook).build()
