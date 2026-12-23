"""Dungeon index for the DungeonTab controller."""
import errlog
import instanceref
import addonsource
import journal
import theme
import tkinter as tk
import ownfiles

try:
    import gearplan
except ImportError:
    gearplan = None


class _MapPicks:
    """Resolve saved choices lazily so a refresh sees the latest notes."""

    def __init__(self, notes):
        self.notes = notes

    def get(self, name, default=None):
        return (self.notes().get(name) or {}).get("map_source", default)


class DungeonIndex:
    """DungeonTab operations on the same window-owned state."""

    def the_journal(self):
        """The Dungeon Journal addon's data, read on first use (None without it)."""
        if not self.dungeon_state["journal_tried"]:
            self.dungeon_state["journal_tried"] = True
            path = journal.find(self.app.sv_dir)
            if path:
                try:
                    self.dungeon_state["journal"] = journal.Journal(path)
                    self.dungeon_state["journal"].pictures = ownfiles.HERE
                    self.dungeon_state["journal"].chosen = _MapPicks(self.notes)
                    self.app.zones_tab.apply_map_prefer(self.dungeon_state["journal"])
                except Exception:
                    errlog.note()
        return self.dungeon_state["journal"]

    def notes(self):
        if self.dungeon_state["notes"] is None:
            try:
                self.dungeon_state["notes"] = journal.load_notes(ownfiles.HERE, strict=True)
            except OSError as err:
                errlog.note()
                self.dungeon_state["notes"] = {}
                self.dungeon_state["notes_blocked"] = str(err)
        return self.dungeon_state["notes"]

    def store_notes(self, data):
        if self.dungeon_state.get("notes_blocked"):
            raise journal.NotSaved(self.dungeon_state["notes_blocked"] + " Reopen after repair.")
        try:
            saved = journal.save_notes(ownfiles.HERE, data)
        except OSError as err:
            raise journal.NotSaved("Could not write dungeon-notes.json (%s)." % (err.strerror or err)) from err
        if saved is False:
            raise journal.NotSaved("The notes writer did not confirm the save.")

    def note_entry(self, name):
        return self.notes().setdefault(name, {})

    def map_source(self, name):
        """Which map source the Map page shows for an instance (None without one)."""
        j = self.the_journal()
        return j.source(name) if j else None

    def route_entry(self, name):
        """Where an instance's drawn routes live for the map source in use: the
        notes themselves for its main map, else notes["maps"][source], so a
        route drawn on one map never shows on another."""
        j = self.the_journal()
        entry = self.note_entry(name)
        source = j.source(name) if j else None
        if not j or not source or source == j.main_source(name):
            return entry
        return entry.setdefault("maps", {}).setdefault(source, {})

    def with_route_entry(self, name, source, routes):
        """Replace routes on the picture whose signature the import checked."""
        updated = dict(self.notes())
        j = self.the_journal()
        if not j or not source or source == j.main_source(name):
            updated[name] = routes
        else:
            entry = dict(updated.get(name) or {})
            entry["maps"] = dict(entry.get("maps") or {})
            entry["maps"][source] = routes
            updated[name] = entry
        return updated

    def save_notes_soon(self):
        if self.dungeon_state.get("saving"):
            self.app.callbacks.after_cancel(self.dungeon_state["saving"])
        self.dungeon_state["saving"] = self.app.callbacks.after(800, self.save_notes_now)

    def save_notes_now(self):
        self.dungeon_state["saving"] = None
        try:
            self.store_notes(self.notes())
        except (OSError, ValueError, TypeError, RecursionError) as err:
            # The edits stay in memory and are tried again on the next change
            # or when the window closes.
            errlog.note()
            self.dungeon_state["unsaved"] = True
            self.app.saving.track_save("dungeon notes", None, lambda _: self.flush_notes(), False)
            self.dungeon_note.configure(text="Could not save your notes (they're kept "
                                        "until it works): %s" % err)
            return False
        if self.dungeon_state.pop("unsaved", False):
            self.dungeon_note.configure(text="Your notes are saved.")
            self.app.saving.track_save("dungeon notes", None, None, True)
        return True

    def flush_notes(self):
        """Save a note being typed straight away (closing, Refresh).
        -> False if it couldn't be saved (the edits are still in memory)."""
        try:
            self.save_strategy()
            self.run_notes.save()
        except tk.TclError:
            errlog.note()
            self.dungeon_state["unsaved"] = True
            self.app.saving.track_save("dungeon notes", None, lambda _: self.flush_notes(), False)
            return False
        pending = self.dungeon_state.get("saving")
        if pending:
            try:
                self.app.callbacks.after_cancel(pending)
            except tk.TclError:
                pass
        if pending or self.dungeon_state.get("unsaved"):
            return self.save_notes_now()
        return True

    def loot_plan(self):
        planner = self.app.gear_tab.planner
        if planner.get("obj") is not None:
            return planner["obj"]
        if "drops" not in planner and gearplan:
            try:
                source = gearplan.loot_planner(self.app.sv_dir, self.app.loaded["completed"],
                                               self.app.loaded.get("lockouts"))
            except (ValueError, OSError):
                errlog.note()
                return None
            planner["obj" if source.db is not None else "drops"] = source
            return source
        return planner.get("drops")

    def raid_list(self):
        plan = self.loot_plan()
        return instanceref.raid_entries(self.the_journal(), plan.dungeons if plan else ())

    def dungeon_list(self):
        """[entry] for every dungeon: name, key, levels (enter, low, high),
        forever, al (AtlasLoot's dungeon or None), fdj (the journal's or None)."""
        plan = self.loot_plan()
        al = [d for d in plan.dungeons if not d["raid"]] if plan else []
        j = self.the_journal()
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
            showing = self.notebook.select() in (str(self.dungeon_frame), str(self.raid_frame))
        except tk.TclError:
            showing = False
        if not showing and not force:
            self.dungeon_state["dirty"] = True
            return
        self.sync_dungeon_scores()
        self.dungeon_state["dirty"] = False
        people_shown = self.app.who.visible()
        names = [self.EVERYONE] + people_shown
        key = self.dungeon_state.get("person_key")
        who = self.app.who.current_character(key, self.EVERYONE) or self.app.who.owner_of(key)
        if key == self.EVERYONE or not people_shown:
            who = self.EVERYONE
        elif who not in people_shown:
            selected = self.app.gear_tab.picked_character()
            who = selected if selected in people_shown else people_shown[0]
        self.dj_who.set(who)
        if people_shown:
            self.dungeon_state["person_key"] = self.EVERYONE if who == self.EVERYONE else self.app.who.char_key(who)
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
        raids = self.dungeon_state.get("raids", False)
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
        j = self.the_journal()
        self.dungeon_note.configure(text="%d %s%s" % (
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
            self.save_strategy()
            self.run_notes.save()
            self.app.zones_tab.map_follow.select("instance", None)
            self.boss_card.clear()
            self.dungeon_state.update(picked=None, boss=None, quest=None)
            self.strategy_bar.cancel()
            self.strategy_bar.pack_forget()
            self.dj_pages.pack_forget()
            self.dj_title.configure(text="No matching dungeons" if entries else "Dungeon data unavailable")
            self.dj_sub.configure(text="Clear the search or widen the level filter." if entries else
                             "Install ForeverDungeonJournal or AtlasLoot.")
            self.dj_band.delete("all")

    def dungeon_tab_shown(self, _event=None):
        try:
            selected = self.notebook.select()
            if selected not in (str(self.dungeon_frame), str(self.raid_frame)):
                return
            raids = selected == str(self.raid_frame)
            if raids != self.dungeon_state.get("raids", False):
                self.save_strategy()
                self.run_notes.save()
                self.dungeon_state["raids"] = raids
                self.dungeon_tab.heading_labels["Dungeon"] = "Raid" if raids else "Dungeon"
                self.dungeon_state["picked"] = None
                self.instance_body.pack_forget()
                self.instance_body.pack(in_=self.raid_frame if raids else self.dungeon_frame, fill="both", expand=True)
                self.instance_body.lift()
                self.level_filter.state(["disabled"] if raids else ["!disabled"])
                self.dj_pages.tab(self.dj_over_box, text="Readiness" if raids else "Overview")
                self.dj_pages.select(self.dj_over_box)
                searches = self.dungeon_state.setdefault("searches", {})      # each tab keeps its own
                searches[not raids] = self.dj_search.get()
                self.dj_search.set(searches.get(raids, ""))
                self.index_label.configure(text="Find a raid" if raids else "Find a dungeon")
                self.dungeon_state["dirty"] = True
            who = self.app.who.current_character(self.dungeon_state.get("person_key"), self.EVERYONE)
            if self.sync_dungeon_scores() or self.dungeon_state["dirty"] or (who and who != self.dj_who.get()):
                self.fill_dungeons(True)
        except tk.TclError:
            pass

    def dungeon_hook(self, _who):
        self.dungeon_state["dirty"] = True
        self.dungeon_tab_shown()

    def on_dj_who(self, _event=None):
        selection = self.dj_roster.curselection()
        if selection and selection[0] < len(self.dj_names):
            who = self.dj_names[selection[0]]
            key = self.EVERYONE if who == self.EVERYONE else self.app.who.char_key(who)
            if who != self.EVERYONE:
                self.app.who.choose_character(who)
            if key != self.dungeon_state.get("person_key"):
                self.dungeon_state["person_key"] = key
                self.fill_dungeons(True)

    def picked_entry(self):
        name = self.dungeon_state["picked"]
        return next((e for e in self.dungeon_rows.values() if e["name"] == name), None)

    def show_dungeon(self, e, keep=False):
        """Fill every page for dungeon entry `e`."""
        if not keep or self.dungeon_state["picked"] != e["name"]:
            self.dungeon_state["boss"] = self.dungeon_state["quest"] = None
        self.run_notes.save()
        if not self.dj_pages.winfo_manager():
            self.dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))
        changed = self.dungeon_state["picked"] != e["name"]
        self.dungeon_state["picked"] = e["name"]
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
        self.load_notes_for(e)
        self.show_overview(e)
        self.show_bosses(e)
        self.show_quests(e)
        if self.dj_pages.select() == str(self.prep_box):
            self.show_preparation(e)
        if changed:
            self.map_state["personal"] = None
            self.dj_edit.set(False)
            self.dj_floor.set("")
        self.show_map(e)
        self.check_loot(e)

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
        elif entry["name"] != self.dungeon_state["picked"]:
            self.show_dungeon(entry)

    def _instance_rows(self, entries, people, raids, requested):
        shown_rows, pick_iid = 0, None
        for e in entries:
            linked = e["name"] == self.dungeon_state.get("linked")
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
            if e["name"] == (requested or self.dungeon_state["picked"]):
                pick_iid = iid
            shown_rows += 1
        return shown_rows, pick_iid
