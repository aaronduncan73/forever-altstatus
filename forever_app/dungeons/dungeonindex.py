"""The dungeon list: who it is for, what fits them, and which one is picked."""
from forever_app.program import errlog
from forever_app.start import capabilities
from forever_app.window.findbox import FindBox
from forever_app.dungeons import instanceref
from forever_app.saved import addonsource
from forever_app.window import theme
import tkinter as tk
from forever_app.window import widgets

from forever_app.equipment import gearplan


from tkinter import ttk


def wing(name):
    """"SM: Library" for "Scarlet Monastery: Library"."""
    place, colon, part = name.partition(": ")
    return "".join(word[0] for word in place.split()) + colon + part if colon else name


class DungeonIndex:
    """The roster, the list and the heading over the pages."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.EVERYONE = "Everyone shown"
        self.dungeon_rows = {}                    # table row -> dungeon entry

    def build(self, split):
        """The search and the list."""
        self.dungeon_only = tk.BooleanVar(value=True)
        dj_index = ttk.Frame(split)
        split.add(dj_index, weight=1)
        self.dj_who = tk.StringVar()
        self.index_label = ttk.Label(dj_index, text="Find a dungeon")
        self.index_label.pack(anchor="w")
        self.dj_search = tk.StringVar()
        self.search_box = FindBox(dj_index, self.dj_search, 8)
        self.search_box.pack(fill="x")
        self.level_filter = ttk.Checkbutton(dj_index, text="In range or can enter",
                        variable=self.dungeon_only, command=self.filter_dungeons)
        self.level_filter.pack(anchor="w")
        self.everyone = tk.BooleanVar()
        self.everyone_box = ttk.Checkbutton(dj_index, text="Compare everyone shown", variable=self.everyone,
                                            command=self.toggle_everyone)
        self.everyone_box.pack(anchor="w")
        self.dungeon_tab = self.app.layout.Table("Dungeons", ("Dungeon", "Levels", "Fit", "Advice"), (150, 55, 82, 92),
                            set(), parent=dj_index, stretch=("Dungeon",))
        self.dungeon_tab.full_names(self.app.tooltip)
        self.dungeon_tab.minimums(Fit="99 can enter", Advice="Quest instead")
        self.dungeon_tab.frame.pack(fill="both", expand=True)
        widgets.on_width(self.dungeon_tab.tree, lambda _width: self.app.callbacks.after_idle(self.fit_names))
        self.connect()

    def connect(self):
        self.dungeon_tab.tree.tag_configure("fit-in", foreground=theme.GOOD)
        self.dungeon_tab.tree.tag_configure("fit-enter", foreground=theme.GOLD)
        self.dungeon_tab.tree.tag_configure("fit-above", foreground=theme.DIM)
        self.dungeon_tab.tree.tag_configure("fit-low", foreground=theme.BAD)

        self.tab.notebook.bind("<<NotebookTabChanged>>", self.dungeon_tab_shown, add="+")
        self.dj_search.trace_add("write", self.filter_dungeons)
        # Mouse, keyboard and programmatic selection share one path. Unlike a
        # detail link, picking an instance must not clear the drawer history.
        self.dungeon_tab.tree.bind("<<TreeviewSelect>>", self.dungeon_picked)

    def fit_names(self):
        """In a narrow list the wings of one place keep the end of their name, which tells them apart."""
        tree = self.dungeon_tab.tree
        room = tree.column("Dungeon", "width") - 8
        for iid, entry in self.dungeon_rows.items():
            name = entry["name"]
            if tree.exists(iid):
                tree.set(iid, "Dungeon", name if self.app.layout.measure(name) <= room else wing(name))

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
        widgets.on_width(self.dj_sub, lambda width: self.dj_sub.configure(wraplength=width))
        self.dj_band = tk.Canvas(dj_head, height=self.app.layout.px(38), bg=theme.BG, highlightthickness=0)
        self.dj_band.pack(fill="x", padx=(0, 8))
        self.dj_band.bind("<Configure>", self.draw_level_band)

    def instance_owner(self):
        return self.dj_who.get()

    def filter_dungeons(self, *_):
        """The search box or level filter changed: a dungeon a link opened no longer stays in the list."""
        self.tab.dungeon_state["linked"] = None
        self.fill_dungeons()

    def choose_person(self, who):
        self.tab.dungeon_state["person_key"] = self.app.who.char_key(who)

    def raid_list(self):
        plan = self.app.reference.loot
        return instanceref.raid_entries(self.tab.book.the_journal(), plan.dungeons if plan else ())

    def dungeon_list(self):
        """[entry] for every dungeon: name, key, levels (enter, low, high),
        forever, al (AtlasLoot's dungeon or None), fdj (the journal's or None)."""
        plan = self.app.reference.loot
        al = [d for d in plan.dungeons if not d["raid"]] if plan else []
        j = self.tab.book.the_journal()
        out, used = [], set()
        for name, rec, match in addonsource.paired(j, al):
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
        """The characters the pages are for: the one picked, or everyone shown."""
        who = self.dj_who.get()
        return [who] if who in self.app.by_name and who in self.app.who.visible() else self.app.who.visible()

    def entrance_text(self, e):
        zx = self.app.reference.zones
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

    def fill_dungeons(self, requested=None):
        self.tab.loot.sync_dungeon_scores()
        people_shown = self.app.who.visible()
        everyone = self.tab.dungeon_state.get("person_key") == self.EVERYONE or not people_shown
        who = self.EVERYONE if everyone else self.app.who.picked()
        self.dj_who.set(who)
        self.everyone.set(everyone)
        self.everyone_box.state(["!disabled" if people_shown else "disabled"])
        if people_shown:
            self.tab.dungeon_state["person_key"] = self.EVERYONE if everyone else self.app.who.char_key(who)
        self.dungeon_tab.clear()
        self.dungeon_rows.clear()
        raids = self.tab.dungeon_state.get("raids", False)
        if raids:
            entries = self.raid_list()
        else:
            entries = self.dungeon_list()
        people = self.dj_people()
        listed, opens = (entries, None) if raids or not self.dungeon_only.get() else self.within_reach(entries, people)
        shown_rows, pick_iid = self._instance_rows(entries, people, raids, requested, {e["name"] for e in listed})

        if not self.dungeon_tab.last_sort:
            self.dungeon_tab.sort("Levels", toggle=False)
        else:
            self.dungeon_tab.resort()
        self.tab.dungeon_note.configure(text="%d %s%s" % (
            shown_rows, "raids" if raids else "dungeons", "   ·   the first ones open at level %d" % opens if opens else ""))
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
            self.dj_title.configure(text="No matching dungeons" if entries else "No dungeons found")
            self.dj_sub.configure(text="Clear the search or widen the level filter." if entries else capabilities.REINSTALL)
            self.dj_band.delete("all")

    def dungeon_tab_shown(self, _event=None, *, again=False):
        """Bring the tab in view up to date. `again`: draw the list even if it is still for the same characters."""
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
                again = True
            everyone = self.tab.dungeon_state.get("person_key") == self.EVERYONE
            who = self.EVERYONE if everyone else self.app.who.picked()
            if self.tab.loot.sync_dungeon_scores() or again or (who and who != self.dj_who.get()):
                self.fill_dungeons()
        except tk.TclError:
            pass

    def dungeon_hook(self, _who):
        self.app.fills.again(self.tab.dungeon_frame)

    def toggle_everyone(self):
        who = self.app.who.picked()
        if self.everyone.get():
            self.tab.dungeon_state["person_key"] = self.EVERYONE
        elif who:
            self.choose_person(who)
        self.fill_dungeons()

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
        tall = self.app.layout.px(38)
        if int(self.dj_band.cget("height")) != tall:            # the text size changed: this draws it again
            self.dj_band.configure(height=tall)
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
            self.dj_band.create_line(x(enter), y, x(low), y, fill=theme.CAN_ENTER, width=self.app.layout.px(7))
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

    def within_reach(self, entries, people):
        """(those that somebody can enter, None). Where everybody is too low for all of them, (the first ones, their level)."""
        reach = [e for e in entries if any(self.standing_for(e, who) in ("in range", "can enter") for who in people)]
        open_to = [e for e in entries if any(self.can_enter(e, who) for who in people)]
        first = min((e["levels"][0] for e in open_to), default=0)
        if reach or max((self.app.by_name[who]["level"] for who in people), default=first) >= first:
            return reach, None
        return [e for e in open_to if e["levels"][0] == first], first

    def _instance_rows(self, entries, people, raids, requested, listed):
        shown_rows, fitting, pick_iid = 0, 0, None
        # One character gets advice, and the row's colour says how it fits. A comparison has only the fit.
        advised = people[0] if len(people) == 1 and not raids else None
        self.dungeon_tab.hide_columns("Fit" if advised else "Advice")
        if advised:
            self.tab.advice.look(advised)
        words = self.dj_search.get().strip().casefold()
        for e in entries:
            linked = e["name"] == self.tab.dungeon_state.get("linked")
            here = [(w, self.standing_for(e, w)) for w in people]
            now = sorted((w for w, st in here if st == "in range"),
                         key=lambda w: -self.app.by_name[w]["level"])
            soon = [w for w, st in here if st == "can enter"]
            if not linked and e["name"] not in listed:
                continue
            fitting += 1
            if not linked and words not in e["name"].casefold():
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
            advice = self.tab.advice.of(e, advised) if advised else None
            iid = self.dungeon_tab.add((e["name"], levels, fit, advice.short if advice else ""),
                                  {"Dungeon": (low, e["name"].lower()),
                                   "Levels": (low, high), "Fit": (len(now), len(soon)),
                                   "Advice": advice.order if advice else (9, 0, 0)},
                                  tags=(colour,))
            self.dungeon_rows[iid] = e
            if e["name"] == (requested or self.tab.dungeon_state["picked"]):
                pick_iid = iid
            shown_rows += 1
        self.fit_names()
        self.search_box.found(shown_rows, fitting)
        return shown_rows, pick_iid
