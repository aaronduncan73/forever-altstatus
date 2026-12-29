"""The Reputation & skills tab."""
from forever_app.quests import voidquest
from forever_altstatus.facts import SKILL_NAMES, SKILL_ORDER
from forever_app.window import theme
import tkinter as tk
from forever_altstatus.facts import standing
from forever_ui.canvaskeys import CanvasKeys
from forever_app.window.theme import DOLL_BG, dense
from tkinter import ttk
from forever_altstatus.professions import training
from forever_altstatus.wording import plural


# The game's reputation bar colours, drawn on the dark doll background.
STANDING_COLOUR = {"Hated": "#cc2222", "Hostile": "#ff3333", "Unfriendly": "#ee6622",
                   "Neutral": "#ffff00", "Friendly": "#00ff00", "Honored": "#00ff88",
                   "Revered": "#00ffcc", "Exalted": "#00ffff"}


class ReputationTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.drawn = None           # whose standings are in view, None for everyone's

    def bind_navigation(self, nav):
        self.skill_tab.context_menu()
        nav.on_click(self.skill_tab, lambda iid: self.open_weapon_skills(self.skill_tab.tree.item(iid, "values")[0]))
        nav.visit(self.rep_frame, self.visit)
        self.app.who.compares(self.rep_frame, self.show_one)
        nav.empty(lambda show: show(self.rep_canvas, None if self.app.reps or voidquest.VENDORS else "reputation"))
        nav.empty(lambda show: show(self.skill_tab.body, None if self.app.skills else "skills"))

    def visit(self, who):
        if not self.everyone.get() and who != self.drawn:
            self.fill_reputation()

    def open_weapon_skills(self, who):
        """A character's weapon skills in the details panel, with where to
        learn the ones their class can use but hasn't trained."""
        row = self.app.by_name.get(who)
        if not row:
            return
        text = self.app.panel.detail_window(("weapons", who), "%s's weapon skills" % who,
                             lambda: self.open_weapon_skills(who), who=who)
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
        can = training.class_weapon_skills(row["class"])
        missing = [k for k in SKILL_ORDER if k in can and k not in mine and k != 228]
        if not mine:
            parts.append(("\nNo skills recorded yet: log in with the Forever Alt Status "
                          "addon on.\n", "dim"))
        elif missing:
            parts.append(("\nNot trained yet\n", "sub"))
            for k in missing:
                parts.append((SKILL_NAMES[k] + "\n", ""))
                hint = self.app.routes.weapon_hint(who, k)
                parts.append(("   %s\n" % (hint[len("Learn %s " % SKILL_NAMES[k]):]
                                           if hint else "no trainer known"), "dim"))
        else:
            parts.append(("\nEvery weapon skill %s can use is trained.\n" % row["class"],
                          "gain"))
        parts.append(("\nWho teaches what is from Warcraft Tavern's Forever weapon "
                      "trainer guide; where they stand is from the quest data (Questie, or VoidQuest without it).\n", "dim"))
        self.app.panel.rich_text(text, parts)

    def build(self):
        self._build_controls()
        self._build_events()

    def _build_controls(self):
        # ---- Reputation & skills ----------------------------------------------
        self.rep_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.rep_frame, text="Reputation & skills")
        rep_split = ttk.PanedWindow(self.rep_frame, orient="vertical")
        self.app.layout.remember_split("reputation", rep_split)
        rep_split.pack(fill="both", expand=True)
        # Reputation is drawn on a canvas (a Treeview can't colour single cells):
        # each cell is a dark box with a bar for progress through the standing,
        # and the text in the standing's in-game colour.
        rep_box = ttk.Frame(rep_split)
        rep_bar = ttk.Frame(rep_box)
        rep_bar.pack(side="top", fill="x")
        self.everyone = tk.BooleanVar(value=True)
        self.everyone_box = ttk.Checkbutton(rep_bar, text="Compare everyone shown", variable=self.everyone,
                                            command=self.fill_reputation)
        self.everyone_box.pack(side="left", padx=(4, 14), pady=5)
        self.closest = tk.BooleanVar(value=False)
        self.closest_box = ttk.Checkbutton(rep_bar, text="Closest to the next standing first", variable=self.closest,
                                           command=self.by_closest)
        self.closest_box.pack(side="left", padx=(0, 14), pady=5)
        ttk.Label(rep_bar, text="Click a faction to see what its vendors sell at each standing.").pack(side="left", padx=6)
        rep_body = ttk.Frame(rep_box)
        self.rep_canvas = tk.Canvas(rep_body, bg=DOLL_BG, highlightthickness=0)
        rep_ybar = ttk.Scrollbar(rep_body, orient="vertical", command=self.rep_canvas.yview)
        rep_xbar = ttk.Scrollbar(rep_box, orient="horizontal", command=self.rep_canvas.xview)
        self.rep_canvas.configure(yscrollcommand=rep_ybar.set, xscrollcommand=rep_xbar.set)
        rep_xbar.pack(side="bottom", fill="x")          # first, so a short pane can't squeeze it out
        rep_body.pack(side="top", fill="both", expand=True)
        self.rep_canvas.pack(side="left", fill="both", expand=True)
        rep_ybar.pack(side="right", fill="y")
        self.rows = []                  # [(what open_reputation takes, its box)] of the factions
        self.keys = CanvasKeys(self.rep_canvas, lambda: self.rows, lambda faction: self.open_reputation(*faction))
        self.rep_canvas.bind("<MouseWheel>",
                        lambda e: self.rep_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.skill_tab = self.app.layout.Table("Skills", ("Character", "Lvl"), (130, 45), {"Lvl"}, parent=rep_split)
        self.skill_tab.footer.pack_forget()
        self.app.help.add(self.rep_frame, "Reputation",
                 "Each character's reputations as of their last logout, in "
                 "the game's colours; the bar under each is progress through that standing. "
                 "Untick Compare everyone shown (or click a name at the top) for just one character, "
                 "with how far each faction is from the next standing.")
        self.app.help.add(self.rep_frame, "Skills",
                 "Weapon skills and Defense from the Forever Alt Status addon (or Alts Forever): "
                 "skill / cap; blank = not trained. Missing for a character until they've "
                 "logged in with it on. Click a character for the weapon skills they can "
                 "still learn and the nearest weapon master who teaches each.")
        rep_split.add(rep_box, weight=3)
        rep_split.add(self.skill_tab.frame, weight=2)

    def _build_events(self):
        self.app.tab(self.notebook, self.rep_frame, self.fill_reputation)

    def rep_text(self, value):
        name, into, size = standing(value)
        return name if name == "Exalted" else "%s %d/%d" % (name, into, size)

    def open_reputation(self, name, who, fid):
        key = ("reputation", name, who, fid)
        text = self.app.panel.detail_window(key, name, lambda: self.open_reputation(name, who, fid), who=who)
        if text is None:
            return

        visit = self.app.panel.nav["stack"][-1]

        def render():
            if not self.app.panel.nav["open"] or not self.app.panel.nav["stack"] or self.app.panel.nav["stack"][-1] is not visit:
                return
            top = text.yview()[0]
            parts = [(name + "\n", "head")]
            people = [who] if who else list(self.app.who.visible())
            for person in people:
                value = self.app.reps.get(person, {}).get(fid)
                progress = voidquest.progress(name, value)
                label = self.rep_text(value) + "  ·  " if value is not None else ""
                parts.extend([(person, "sub"), ("   " + label + progress + "\n", "")])
            if not voidquest.REP:
                parts.append(("\nVendor data unavailable.\n", "dim"))
            else:
                parts.append(("Vendor scan " + voidquest.REP["scanned"] + "  ·  "
                              + voidquest.CREDIT + "\n", "dim"))
            if name not in voidquest.VENDORS and voidquest.REP:
                parts.append(("\nNo items listed for this faction.\n", "dim"))
            value = self.app.reps.get(who, {}).get(fid)
            for label, gap, items in voidquest.standings(name, value):
                parts.append(("\n" + label, "sub"))
                if who:
                    mark = "Reached" if gap == 0 else "Locked" if gap else "Unknown"
                    parts.append(("   " + mark, "gain" if gap == 0 else "dim"))
                else:
                    met = [w for w in people if any(
                        rank == label and left == 0
                        for rank, left, _ in voidquest.standings(name, self.app.reps.get(w, {}).get(fid)))]
                    if met:
                        parts.append(("   " + ", ".join(met), "gain"))
                parts.append(("\n" if items else "   ·   No items\n", "dim"))
                for item in items:
                    colour = self.app.panel.item_colour(item)
                    tag = "vendor" + colour
                    text.tag_configure(tag, foreground=colour)
                    parts.extend([("    ", ""), (self.app.panel.item_name(item), tag, ("item", item)), ("\n", "")])
            self.app.panel.rich_text(text, parts)
            text.yview_moveto(top)

        render()
        if self.app.internet.auto_var.get():
            missing = [i for items in voidquest.VENDORS.get(name, {}).values()
                       for i in items if not (self.app.gear_tab.art["cache"] or {}).get(str(i))]
            if missing:
                self.app.downloads.run_fetch(missing, False, True, refresh=render)

    def faction_links(self, ordered, who, width, row_h):
        """Use canvas coordinates so the entire row works after scrolling."""
        c = self.rep_canvas
        targets = {r: (self.app.factions.get(f) or "faction %d" % f, who, f)
                   for r, f in enumerate(ordered, 1)}
        extra = voidquest.unmet(self.app.factions, self.app.reps)
        row = len(ordered) + (1 if ordered or not who else 2)
        if extra:
            c.create_text(dense(6), (row + .5) * row_h, anchor="w", fill=theme.GOLD,
                          font=theme.font(-1, True), text="Not met yet")
            for name in extra:
                row += 1
                targets[row] = (name, who, None)
                c.create_text(dense(6), (row + .5) * row_h, anchor="w", fill=theme.LINK,
                              font=theme.font(-1), text=name)
            row += 1

        def target(event):
            if who or c.canvasx(event.x) < width:
                return targets.get(int(c.canvasy(event.y) // row_h))

        def click(event):
            args = target(event)
            if args:
                self.open_reputation(*args)

        def hover(event):
            header = not who and c.canvasy(event.y) < row_h and c.find_withtag("current")
            if not header:
                c.configure(cursor="hand2" if target(event) else "")

        c.bind("<Button-1>", click)
        c.bind("<Motion>", hover)
        self.rows = [(args, (dense(4), at * row_h + dense(3), width, (at + 1) * row_h - dense(3))) for at, args in targets.items()]
        return row * row_h

    def fill_one_reputation(self, who):
        """One character's reputations, a wide bar each, best first in each group."""
        c = self.rep_canvas
        c.delete("all")
        name_w, group_w, bar_w, row_h = self.app.layout.px(230), self.app.layout.px(140), self.app.layout.px(360), self.app.layout.px(30)
        left_w, whole = self.app.layout.px(130), self.app.layout.px(840) + self.app.layout.px(420)
        font, bold = theme.font(-1), theme.font(-1, True)
        mine = self.app.reps.get(who, {})
        gap = dense(6)
        for x, text in ((gap, "Faction"), (name_w + gap, "Group"),
                        (name_w + group_w + gap, "%s's standing" % who),
                        (name_w + group_w + bar_w + dense(16), "To next standing"),
                        (name_w + group_w + bar_w + left_w, "Vendors sell next")):
            c.create_text(x, row_h / 2, text=text, anchor="w", fill=theme.GOLD, font=bold)
        ordered = self.in_order(mine)
        for r, f in enumerate(ordered, 1):
            y, value = r * row_h, mine[f]
            if r % 2:
                c.create_rectangle(0, y, whole, y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(gap, y + row_h / 2, anchor="w", fill=theme.TEXT, font=font,
                          text=self.app.factions.get(f) or "faction %d" % f)
            c.create_text(name_w + gap, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text=self.app.faction_groups.get(f) or "")
            name, into, size = standing(value)
            colour = STANDING_COLOUR[name]
            left, right = name_w + group_w, name_w + group_w + bar_w
            c.create_rectangle(left, y + dense(3), right, y + row_h - dense(3),
                               fill=theme.ICON_BG, outline=theme.BORDER)
            share = 1.0 if name == "Exalted" else max(0.0, min(1.0, into / size))
            if share > 0:
                c.create_rectangle(left + 1, y + row_h - dense(8), left + 1 + (right - left - 2) * share,
                                   y + row_h - dense(5), fill=colour, width=0)
            c.create_text((left + right) / 2, y + row_h / 2 - dense(2), fill=colour, font=bold,
                          text=self.rep_text(value))
            c.create_text(right + dense(10), y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text="" if name == "Exalted" else "%s more" % format(size - into, ","))
            c.create_text(right + left_w, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text=self.next_goods(self.app.factions.get(f), value))
        if not ordered:
            c.create_text(gap, row_h * 1.5, anchor="w", fill=theme.DIM, font=font,
                          text="No reputations saved for %s yet. Log in and out once with "
                               "the companion addon on." % who)
        c.configure(scrollregion=(0, 0, whole,
                                  self.faction_links(ordered, who, name_w, row_h)))
        self.keys.redrawn()

    def in_order(self, mine):
        """By group, best first, or those closest to their next standing first."""
        names = self.app.factions
        if self.closest.get():
            def left(f):
                name, into, size = standing(mine[f])
                return name == "Exalted", size - into, names.get(f) or ""
            return sorted(mine, key=left)
        return sorted(mine, key=lambda f: (self.app.faction_groups.get(f) or "~", -mine[f], names.get(f) or ""))

    def next_goods(self, name, value):
        """What the faction's vendors sell at the next standing that adds anything: "Friendly: Soggy Boots and 2 more"."""
        for label, gap, items in voidquest.standings(name, value):
            if items and gap:
                named = [n for n in map(self.app.panel.item_name, items[:2]) if not n.startswith("item ")]
                more = len(items) - len(named)
                if not named:
                    return "%s: %s" % (label, plural(more, "item"))
                return label + ": " + ", ".join(named) + (" and %d more" % more if more else "")
        return ""

    def by_closest(self):
        """The order is for one character's list, so show that."""
        if self.closest.get():
            self.everyone.set(False)
        self.fill_reputation()

    def show_one(self, _who=None):
        self.everyone.set(False)

    def fill_reputation(self):
        who_list = self.app.who.visible()
        self.drawn = None if self.everyone.get() else self.app.who.picked()
        c = self.rep_canvas
        c.delete("all")
        if self.drawn:
            self.fill_one_reputation(self.drawn)
            self.fill_skills(who_list)
            return
        name_w, group_w, cell_w, row_h, pad = self.app.layout.px(190), self.app.layout.px(140), self.app.layout.px(140), self.app.layout.px(30), dense(3)
        font, bold = theme.font(-1), theme.font(-1, True)
        fg, dim = theme.TEXT, theme.DIM
        gap = dense(6)
        c.create_text(gap, row_h / 2, text="Faction", anchor="w", fill=theme.GOLD, font=bold)
        c.create_text(name_w + gap, row_h / 2, text="Group", anchor="w", fill=theme.GOLD, font=bold)
        x0 = name_w + group_w
        for col, w in enumerate(who_list):
            head = "rephead_%d" % col
            c.create_text(x0 + col * cell_w + cell_w / 2, row_h / 2, text=w,
                          fill=theme.class_colour(self.app.by_name.get(w, {}).get("class")),
                          font=bold, tags=head)
            c.tag_bind(head, "<Button-1>",
                       lambda e, w=w: self.app.who.pick(w))
            c.tag_bind(head, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(head, "<Leave>", lambda e: c.configure(cursor=""))
        ids = {f for w in who_list for f in self.app.reps.get(w, {})}
        ordered = sorted(ids, key=lambda f: (self.app.faction_groups.get(f) or "~",
                                             self.app.factions.get(f) or ""))
        for r, f in enumerate(ordered, 1):
            y = r * row_h
            if r % 2:
                c.create_rectangle(0, y, x0 + len(who_list) * cell_w, y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(gap, y + row_h / 2, anchor="w", fill=fg, font=font,
                          text=self.app.factions.get(f) or "faction %d" % f)
            c.create_text(name_w + gap, y + row_h / 2, anchor="w", fill=dim, font=font,
                          text=self.app.faction_groups.get(f) or "")
            for col, w in enumerate(who_list):
                value = self.app.reps.get(w, {}).get(f)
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
                    c.create_rectangle(left + 1, y + row_h - pad - dense(4),
                                       left + 1 + (right - left - 2) * share,
                                       y + row_h - pad - dense(2), fill=colour, width=0)
                c.create_text((left + right) / 2, y + row_h / 2 - dense(3), fill=colour,
                              font=font, text=self.rep_text(value))
        height = self.faction_links(ordered, None, name_w, row_h)
        c.configure(scrollregion=(0, 0, x0 + len(who_list) * cell_w, height))
        self.keys.redrawn()
        self.fill_skills(who_list)

    def fill_skills(self, who_list):
        present = [k for k in SKILL_ORDER
                   if any(k in self.app.skills.get(w, {}) for w in who_list)]
        labels = tuple(SKILL_NAMES[k] for k in present)
        self.skill_tab.set_columns(("Character", "Lvl") + labels,
                              (130, 45) + (80,) * len(labels), {"Lvl"} | set(labels))
        self.skill_tab.clear()
        for w in who_list:
            mine = self.app.skills.get(w, {})
            row = self.app.by_name[w]
            values, keys = [w, row["level"]], {"Character": w.lower(), "Lvl": row["level"]}
            for k, label in zip(present, labels):
                rank, top = mine.get(k, (None, None))
                values.append("%d/%d" % (rank, top) if rank is not None else "")
                keys[label] = rank if rank is not None else -1
            self.skill_tab.add(tuple(values), keys)
        self.skill_tab.resort()
