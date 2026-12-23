"""The dungeon list: who it is for, what fits them, and which one is picked."""
import errlog
import instanceref
import addonsource
import theme
import tkinter as tk

try:
    import gearplan
except ImportError:
    gearplan = None


from tkinter import ttk


class DungeonIndex:
    """The roster, the list and the heading over the pages."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.EVERYONE = "Everyone shown"
        self.CAN_ENTER = "#6a5a24"          # the band from the entry level up to the recommended
        self.dungeon_rows = {}                    # table row -> dungeon entry

    def build(self, split):
        """The roster, the search and the list."""
        self.dungeon_only = tk.BooleanVar(value=True)
        dj_index = ttk.Frame(split)
        split.add(dj_index, weight=1)
        ttk.Label(dj_index, text="Character", font=theme.font(1, True)).pack(anchor="w")
        dj_roster_box = ttk.Frame(dj_index)
        dj_roster_box.pack(fill="x")
        self.dj_roster = tk.Listbox(dj_roster_box, height=5, exportselection=False,
                               bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                               font=theme.font(0), activestyle="dotbox")
        dj_roster_scroll = ttk.Scrollbar(dj_roster_box, command=self.dj_roster.yview)
        self.dj_roster.configure(yscrollcommand=dj_roster_scroll.set)
        dj_roster_scroll.pack(side="right", fill="y")
        self.dj_roster.pack(fill="x", expand=True)
        self.dj_who = tk.StringVar()
        self.dj_names = []
        self.index_label = ttk.Label(dj_index, text="Find a dungeon")
        self.index_label.pack(anchor="w", pady=(5, 0))
        self.dj_search = tk.StringVar()
        ttk.Entry(dj_index, textvariable=self.dj_search).pack(fill="x")
        self.level_filter = ttk.Checkbutton(dj_index, text="In range or can enter",
                        variable=self.dungeon_only, command=self.filter_dungeons)
        self.level_filter.pack(anchor="w")
        self.dungeon_tab = self.app.layout.Table("Dungeons", ("Dungeon", "Levels", "Fit"), (170, 55, 82),
                            set(), parent=dj_index, stretch=("Dungeon",))
        self.dungeon_tab.full_names(self.app.tooltip)
        self.dungeon_tab.minimums(Fit="99 can enter")
        self.dungeon_tab.frame.pack(fill="both", expand=True)
        self.connect()

    def connect(self):
        self.dungeon_tab.tree.tag_configure("fit-in", foreground=theme.GOOD)
        self.dungeon_tab.tree.tag_configure("fit-enter", foreground=theme.GOLD)
        self.dungeon_tab.tree.tag_configure("fit-above", foreground=theme.DIM)
        self.dungeon_tab.tree.tag_configure("fit-low", foreground=theme.BAD)

        self.tab.notebook.bind("<<NotebookTabChanged>>", self.dungeon_tab_shown, add="+")
        self.dj_roster.bind("<<ListboxSelect>>", self.on_dj_who)
        self.dj_search.trace_add("write", self.filter_dungeons)
        # Mouse, keyboard and programmatic selection share one path. Unlike a
        # detail link, picking an instance must not clear the drawer history.
        self.dungeon_tab.tree.bind("<<TreeviewSelect>>", self.dungeon_picked)

    def build_heading(self, parent):
        """What is picked, and its levels against everyone's."""
        dj_head = tk.Frame(parent, bg=theme.BG)
        dj_head.pack(side="top", fill="x", padx=(8, 0))
        self.dj_title = tk.Label(dj_head, bg=theme.BG, fg=theme.GOLD, anchor="w",
                            font=theme.font(4, True), text="Pick a dungeon")
        self.dj_title.pack(side="top", fill="x")
        self.dj_sub = tk.Label(dj_head, bg=theme.BG, fg=theme.DIM, anchor="w", justify="left",
                          font=theme.font(0))
        self.dj_sub.pack(side="top", fill="x")
        self.dj_band = tk.Canvas(dj_head, height=self.app.layout.px(38), bg=theme.BG, highlightthickness=0)
        self.dj_band.pack(fill="x", padx=(0, 8))
        self.dj_band.bind("<Configure>", self.draw_level_band)

    def instance_owner(self):
        return self.dj_who.get()

    def filter_dungeons(self, *_):
        """The search box or level filter changed: a dungeon a link opened no longer stays in the list."""
        self.tab.dungeon_state["linked"] = None
        self.fill_dungeons(True)

    def choose_person(self, who):
        self.tab.dungeon_state["person_key"] = self.app.who.char_key(who)

    def raid_list(self):
        plan = self.tab.loot.loot_plan()
        return instanceref.raid_entries(self.tab.book.the_journal(), plan.dungeons if plan else ())

    def dungeon_list(self):
        """[entry] for every dungeon: name, key, levels (enter, low, high),
        forever, al (AtlasLoot's dungeon or None), fdj (the journal's or None)."""
        plan = self.tab.loot.loot_plan()
        al = [d for d in plan.dungeons if not d["raid"]] if plan else []
        j = self.tab.book.the_journal()
        out, used = [], set()
        for name in (j.order if j else ()):
            rec = j.dungeons[name]
            match = next((d for d in al if addonsource.same_place(d["name"], name) and
                          d["key"] not in used), None)
            if match:
                used.add(match["key"])
            low, high = rec["levels"] or (match["levels"][1:] if match else (1, 60))
            enter = min(match["levels"][0], low) if match else low
            out.append({"name": name, "key": match["key"] if match else
                        addonsource.place_key(name), "levels": (enter, low, high),
                        "forever": match["forever"] if match else False,
                        "al": match, "fdj": rec})
        for d in al:
            if d["key"] not in used:
                out.append({"name": d["name"], "key": d["key"], "levels": d["levels"],
                            "forever": d["forever"], "al": d, "fdj": None})
        return out

    def faction_of(self, who):
        return "H" if (self.app.by_name.get(who) or {}).get("race") in gearplan.HORDE_RACES else "A"

    def can_enter(self, e, who):
        blocked = gearplan.ALLIANCE_ONLY if self.faction_of(who) == "H" else gearplan.HORDE_ONLY
        return e["key"] not in blocked

    def standing_for(self, e, who):
        row = self.app.by_name.get(who) or {}
        if not row or not self.can_enter(e, who):
            return None
        return gearplan.in_range(e["levels"], row["level"])

    def dj_people(self):
        """The characters the pages are for: the one picked in For:, or
        everyone shown."""
        who = self.dj_who.get()
        return [who] if who in self.app.by_name and who in self.app.who.visible() else self.app.who.visible()

    def entrance_text(self, e):
        zx = self.app.zones_tab.quest_zone_xp()
        if zx is None:
            return ""
        try:
            doors = zx.entrance(e["al"]["name"] if e["al"] else e["name"], e["key"])
        except Exception:
            errlog.note()
            doors = []
        if not doors:
            return ""
        zone, x, y = doors[0]
        return "%s %.1f, %.1f" % (zx.zones.get(zone) or "zone %d" % zone, x, y)

    def fill_dungeons(self, force=False, requested=None):
        try:
            showing = self.tab.notebook.select() in (str(self.tab.dungeon_frame), str(self.tab.raid_frame))
        except tk.TclError:
            showing = False
        if not showing and not force:
            self.tab.dungeon_state["dirty"] = True
            return
        self.tab.loot.sync_dungeon_scores()
        self.tab.dungeon_state["dirty"] = False
        people_shown = self.app.who.visible()
        names = [self.EVERYONE] + people_shown
        key = self.tab.dungeon_state.get("person_key")
        who = self.app.who.current_character(key, self.EVERYONE) or self.app.who.owner_of(key)
        if key == self.EVERYONE or not people_shown:
            who = self.EVERYONE
        elif who not in people_shown:
            selected = self.app.gear_tab.picked_character()
            who = selected if selected in people_shown else people_shown[0]
        self.dj_who.set(who)
        if people_shown:
            self.tab.dungeon_state["person_key"] = self.EVERYONE if who == self.EVERYONE else self.app.who.char_key(who)
        self.dj_names[:] = names
        self.dj_roster.delete(0, "end")
        for name in names:
            row = self.app.by_name.get(name)
            self.dj_roster.insert("end", "%s   %d" % (name, row["level"]) if row else name)
            if row:
                self.dj_roster.itemconfigure("end", foreground=theme.class_colour(row["class"]))
        idx = names.index(who)
        self.dj_roster.selection_set(idx)
        self.dj_roster.activate(idx)
        self.dj_roster.see(idx)
        self.dungeon_tab.clear()
        self.dungeon_rows.clear()
        raids = self.tab.dungeon_state.get("raids", False)
        if raids:
            entries = self.raid_list()
        else:
            entries = self.dungeon_list()
        people = self.dj_people()
        shown_rows, pick_iid = self._instance_rows(entries, people, raids, requested)

        if not self.dungeon_tab.last_sort:
            self.dungeon_tab.sort("Levels", toggle=False)
        else:
            self.dungeon_tab.resort()
        j = self.tab.book.the_journal()
        self.tab.dungeon_note.configure(text="%d %s%s" % (
            shown_rows, "raids" if raids else "dungeons", "" if j else "   ·   install the Dungeon Journal addon for "
            "bosses, quests and maps"))
        if pick_iid:
            self.dungeon_tab.tree.selection_set(pick_iid)
            self.show_dungeon(self.dungeon_rows[pick_iid], keep=True)
        elif self.dungeon_rows:
            first = self.dungeon_tab.tree.get_children()[0]
            self.dungeon_tab.tree.selection_set(first)
            self.show_dungeon(self.dungeon_rows[first])
        else:
            self.tab.strategy.save_strategy()
            self.tab.strategy.run_notes.save()
            self.app.zones_tab.map_follow.select("instance", None)
            self.tab.strategy.boss_card.clear()
            self.tab.dungeon_state.update(picked=None, boss=None, quest=None)
            self.tab.strategy.strategy_bar.cancel()
            self.tab.strategy.strategy_bar.pack_forget()
            self.tab.dj_pages.pack_forget()
            self.dj_title.configure(text="No matching dungeons" if entries else "Dungeon data unavailable")
            self.dj_sub.configure(text="Clear the search or widen the level filter." if entries else
                             "Install ForeverDungeonJournal or AtlasLoot.")
            self.dj_band.delete("all")

    def dungeon_tab_shown(self, _event=None):
        try:
            selected = self.tab.notebook.select()
            if selected not in (str(self.tab.dungeon_frame), str(self.tab.raid_frame)):
                return
            raids = selected == str(self.tab.raid_frame)
            if raids != self.tab.dungeon_state.get("raids", False):
                self.tab.strategy.save_strategy()
                self.tab.strategy.run_notes.save()
                self.tab.dungeon_state["raids"] = raids
                self.dungeon_tab.heading_labels["Dungeon"] = "Raid" if raids else "Dungeon"
                self.tab.dungeon_state["picked"] = None
                self.tab.instance_body.pack_forget()
                self.tab.instance_body.pack(in_=self.tab.raid_frame if raids else self.tab.dungeon_frame, fill="both", expand=True)
                self.tab.instance_body.lift()
                self.level_filter.state(["disabled"] if raids else ["!disabled"])
                self.tab.dj_pages.tab(self.tab.loot.dj_over_box, text="Readiness" if raids else "Overview")
                self.tab.dj_pages.select(self.tab.loot.dj_over_box)
                searches = self.tab.dungeon_state.setdefault("searches", {})      # each tab keeps its own
                searches[not raids] = self.dj_search.get()
                self.dj_search.set(searches.get(raids, ""))
                self.index_label.configure(text="Find a raid" if raids else "Find a dungeon")
                self.tab.dungeon_state["dirty"] = True
            who = self.app.who.current_character(self.tab.dungeon_state.get("person_key"), self.EVERYONE)
            if self.tab.loot.sync_dungeon_scores() or self.tab.dungeon_state["dirty"] or (who and who != self.dj_who.get()):
                self.fill_dungeons(True)
        except tk.TclError:
            pass

    def dungeon_hook(self, _who):
        self.tab.dungeon_state["dirty"] = True
        self.dungeon_tab_shown()

    def on_dj_who(self, _event=None):
        selection = self.dj_roster.curselection()
        if selection and selection[0] < len(self.dj_names):
            who = self.dj_names[selection[0]]
            key = self.EVERYONE if who == self.EVERYONE else self.app.who.char_key(who)
            if who != self.EVERYONE:
                self.app.who.choose_character(who)
            if key != self.tab.dungeon_state.get("person_key"):
                self.tab.dungeon_state["person_key"] = key
                self.fill_dungeons(True)

    def picked_entry(self):
        name = self.tab.dungeon_state["picked"]
        return next((e for e in self.dungeon_rows.values() if e["name"] == name), None)

    def show_dungeon(self, e, keep=False):
        """Fill every page for dungeon entry `e`."""
        if not keep or self.tab.dungeon_state["picked"] != e["name"]:
            self.tab.dungeon_state["boss"] = self.tab.dungeon_state["quest"] = None
        self.tab.strategy.run_notes.save()
        if not self.tab.dj_pages.winfo_manager():
            self.tab.dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))
        changed = self.tab.dungeon_state["picked"] != e["name"]
        self.tab.dungeon_state["picked"] = e["name"]
        self.app.zones_tab.map_follow.select("instance", e["name"])
        enter, low, high = e["levels"]
        self.dj_title.configure(text=e["name"])
        sub = ("Level %d" % low) if low == high else "Recommended %d–%d" % (low, high)
        if enter < low:
            sub += ", can enter from %d" % enter
        if e["fdj"] and e["fdj"]["location"]:
            sub += "   ·   " + e["fdj"]["location"]
        if e.get("raid"):
            sub += "   ·   %d players" % e["size"]
        if e["forever"]:
            sub += "   ·   a Forever dungeon"
        who = self.dj_who.get()
        if who in self.app.by_name:
            sub += "   ·   %s, level %d" % (who, self.app.by_name[who]["level"])
        self.dj_sub.configure(text=sub)
        self.draw_level_band()
        self.tab.strategy.load_notes_for(e)
        self.tab.loot.show_overview(e)
        self.tab.loot.show_bosses(e)
        self.tab.quests.show_quests(e)
        if self.tab.dj_pages.select() == str(self.tab.quests.prep_box):
            self.tab.quests.show_preparation(e)
        if changed:
            self.tab.routes.map_state["personal"] = None
            self.tab.routes.dj_edit.set(False)
            self.tab.routes.dj_floor.set("")
        self.tab.routes.show_map(e)
        self.tab.loot.check_loot(e)

    def draw_level_band(self, _event=None):
        self.dj_band.delete("all")
        entry = self.picked_entry()
        if not entry:
            return
        enter, low, high = entry["levels"]
        who = self.dj_who.get()
        level = self.app.by_name.get(who, {}).get("level")
        end = max(60, high, level or 1)
        left, right = self.app.layout.px(14), max(self.app.layout.px(90), self.dj_band.winfo_width() - self.app.layout.px(16))
        y = self.app.layout.px(19)
        def x(n):
            return left + (right - left) * (n - 1) / (end - 1)
        self.dj_band.create_line(left, y, right, y, fill=theme.BORDER, width=self.app.layout.px(3))
        entry_shown = bool(enter and enter < low)
        if entry_shown:
            # Can enter from here, but it's below the recommended range.
            self.dj_band.create_line(x(enter), y, x(low), y, fill=self.CAN_ENTER, width=self.app.layout.px(7))
            self.dj_band.create_line(x(enter), y - self.app.layout.px(5), x(enter), y + self.app.layout.px(5),
                                fill=theme.WARN, width=self.app.layout.px(2))
        self.dj_band.create_line(x(low), y, max(x(low) + 2, x(high)), y,
                            fill=theme.GOOD, width=self.app.layout.px(7))
        if level:
            self.dj_band.create_line(x(level), y - self.app.layout.px(7), x(level), y + self.app.layout.px(6),
                                fill=theme.GOLD, width=self.app.layout.px(2))
        # Labels, most important first; one that would overlap a label
        # already placed tries the other side of the line, else is left out.
        labels = []
        if level:
            labels.append((level, "%s %d" % (who, level), theme.GOLD, "above"))
        if entry_shown:
            labels.append((enter, "enter %d" % enter, theme.WARN, "below"))
        labels.append((low, "min %d" % low, theme.GOOD, "below"))
        if high != low:
            labels.append((high, "max %d" % high, theme.GOOD, "below"))
        labels += [(1, "1", theme.DIM, "below"), (end, str(end), theme.DIM, "below")]
        placed = []
        for n, text, colour, side in labels:
            for where in (side, "below" if side == "above" else "above"):
                ty, anchor = (y + self.app.layout.px(6), "n") if where == "below" else (y - self.app.layout.px(6), "s")
                item = self.dj_band.create_text(x(n), ty, anchor=anchor, text=text,
                                           fill=colour, font=theme.font(-1))
                x1, y1, x2, y2 = self.dj_band.bbox(item)
                if x1 < 0:
                    self.dj_band.move(item, -x1, 0)
                elif x2 > self.dj_band.winfo_width():
                    self.dj_band.move(item, self.dj_band.winfo_width() - x2, 0)
                x1, y1, x2, y2 = self.dj_band.bbox(item)
                if any(x1 < b[2] + self.app.layout.px(4) and b[0] < x2 + self.app.layout.px(4) and y1 < b[3] and b[1] < y2
                       for b in placed):
                    self.dj_band.delete(item)
                    continue
                placed.append((x1, y1, x2, y2))
                break

    def dungeon_picked(self, _event):
        selected = self.dungeon_tab.tree.selection()
        entry = self.dungeon_rows.get(selected[0]) if selected else None
        if not entry:
            self.app.zones_tab.map_follow.select("instance", None)
        elif entry["name"] != self.tab.dungeon_state["picked"]:
            self.show_dungeon(entry)

    def _instance_rows(self, entries, people, raids, requested):
        shown_rows, pick_iid = 0, None
        for e in entries:
            linked = e["name"] == self.tab.dungeon_state.get("linked")
            if not linked and self.dj_search.get().strip().casefold() not in e["name"].casefold():
                continue
            here = [(w, self.standing_for(e, w)) for w in people]
            now = sorted((w for w, st in here if st == "in range"),
                         key=lambda w: -self.app.by_name[w]["level"])
            soon = [w for w, st in here if st == "can enter"]
            if not linked and not raids and self.dungeon_only.get() and not now and not soon:
                continue
            enter, low, high = e["levels"]
            levels = str(low) if low == high else "%d–%d" % (low, high)
            # Colour: green in the recommended levels, yellow able to enter
            # below them, grey above them, red too low (or barred).
            if now:
                colour = "fit-in"
            elif soon:
                colour = "fit-enter"
            elif any(st == "above" for _w, st in here):
                colour = "fit-above"
            else:
                colour = "fit-low"
            if len(people) == 1:
                fit = (here[0][1] or ("too low" if self.can_enter(e, people[0]) else "restricted"))
            else:
                fit = ("%d in range" % len(now) if now else
                       "%d can enter" % len(soon) if soon else "—")
            iid = self.dungeon_tab.add((e["name"], levels, fit),
                                  {"Dungeon": (low, e["name"].lower()),
                                   "Levels": (low, high), "Fit": (len(now), len(soon))},
                                  tags=(colour,))
            self.dungeon_rows[iid] = e
            if e["name"] == (requested or self.tab.dungeon_state["picked"]):
                pick_iid = iid
            shown_rows += 1
        return shown_rows, pick_iid
