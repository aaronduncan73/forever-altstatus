"""Dungeon routes for the DungeonTab controller."""
import dungeonshare
import errlog
import gamemaps
import journal
import os
import re
import recommended
import strategies
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import ownfiles
from floorrender import FloorRender

ROUTE_FILES = [("Map route", "*.route.json"), ("JSON", "*.json")]


class DungeonRoutes:
    """DungeonTab operations on the same window-owned state."""

    def request_game_floors(self, j, name):
        requests = j.game_requests
        if not self.app.game_addons or name not in gamemaps.FLOORS or name in requests:
            return
        requests.add(name)    # avoid duplicate requests during resize

        def loaded(floors):
            if j is not self.dungeon_state.get("journal") or requests is not j.game_requests:
                return
            if self.map_source_pick.instate(["pressed"]) or self.variant_pick.instate(["pressed"]):
                self.app.callbacks.after(80, lambda: loaded(floors))
                return
            before = j.source(name)
            j.replace_game_floors(name, floors or [])
            e = self.picked_entry()
            if e and e["name"] == name:
                if j.source(name) != before:
                    self.map_state["personal"] = None
                    self.dj_edit.set(False)
                    self.dj_floor.set("")
                self.show_map(e)

        reference = j.source_floors(name, "journal")
        self.app.zones_tab.request_map(lambda maps: maps.floors(name, reference), loaded)

    def show_map(self, e):
        j = self.the_journal()
        have = j.sources(e["name"]) if j else []
        self.map_source_pick.configure(values=[label for _key, label in have])
        used = j.source(e["name"]) if j else None
        keys = [key for key, _label in have]
        if used in keys:
            self.map_source_pick.current(keys.index(used))
        else:
            self.map_source_pick.set("")
        self.map_source_pick.configure(state="readonly" if have else "disabled")
        floors = j.floors(e["name"]) if j else []
        labels = []
        for n, f in enumerate(floors, 1):
            labels.append("Floor %d%s" % (n, ": " + f["label"] if f["label"] else ""))
        self.dj_floor_pick.configure(values=labels)
        self.strategy_floor.configure(values=labels, state="readonly" if labels else "disabled")
        if labels and self.dj_floor.get() not in labels:
            self.dj_floor.set(labels[0])
        if not labels:
            self.dj_floor.set("")
        self.draw_map()

    def current_floor(self):
        values = list(self.dj_floor_pick.cget("values") or ())
        try:
            return values.index(self.dj_floor.get()) + 1
        except ValueError:
            return 1

    def own_route(self, name, floor):
        routes = self.route_entry(name).get("routes") or {}
        return routes.get(str(floor))

    def select_route_step(self, _event):
        steps = self.map_state.get("steps", ())
        index = self.route_step.current()
        if 0 <= index < len(steps):
            leg = steps[index]
            self.map_state["step"] = index
            if leg["floor"] > len(self.dj_floor_pick.cget("values")):
                return
            self.dj_floor_pick.current(leg["floor"] - 1)
            self.draw_map()

    def estimate_route(self, j, name, floor):
        """The suggested path, or nothing yet while this floor visit traces it."""
        key = name, floor, j.source(name)
        if key in j._routes:
            return j._routes[key]
        # Snapshot both inputs on Tk. A late Game load or a source change
        # must not mix one picture's grid with another picture's stops.
        img = j.floor_image(name, floor)
        visit = self.floor_visits.current
        job = visit, key, id(img)
        if self.trace.owner == job:
            return []
        suggested = j.stops(name, floor)
        recorded = recommended.estimate(j, name, floor, suggested)
        points = [(x, y) for x, y, _ in suggested]
        if recorded or len(points) < 2:
            j._routes[key] = recorded or []
            return j._routes[key]
        self.trace.start(job)

        def finished(legs):
            if not self.trace.finish(job) or j._images.get(key) is not img:
                return  # another floor took over, or the picture was rebuilt
            j._routes[key] = legs or []
            self.draw_map()

        self.app.zones_tab.map_task(lambda: journal.trace(journal.build_grid(img), points, lambda: visit.ended),
                          finished, visit)
        return []

    def open_floor(self, request):
        """The visit for this floor and route. Resizing or toggling a layer stays in it."""
        visit = self.floor_visits.current
        if visit is None or not visit.active() or visit.subject != request:
            epoch = self.app.snapshot.epoch
            visit = self.floor_visits.begin(lambda: epoch == self.app.snapshot.epoch, request)
        return visit

    def shown_floor(self, entry):
        """The floor on screen, or None if the selection moved on before the next repaint."""
        visit = self.floor_visits.current
        if visit is None or not visit.active():
            return None
        shown = visit.subject
        if shown.shows(entry["name"], self.map_source(entry["name"]), self.current_floor()):
            return shown.floor
        return None

    def draw_map(self, _event=None):
        FloorRender(self).draw()

    def map_point(self, event):
        box = self.map_state.get("box")
        if not box:
            return None
        point = box.locate(event.x, event.y)
        return point and (round(point[0], 4), round(point[1], 4))

    def map_click(self, event):
        if not self.dj_edit.get():
            return
        e = self.picked_entry()
        p = self.map_point(event)
        if not e or not p or not self.selected_personal(e):
            return
        floor = self.shown_floor(e)
        if floor is None:
            return
        routes = self.route_entry(e["name"]).setdefault("routes", {})
        routes.setdefault(str(floor), []).append(list(p))
        self.save_notes_soon()
        self.draw_map()

    def map_undo(self, _event=None):
        e = self.picked_entry()
        if not e or not self.dj_edit.get() or not self.selected_personal(e):
            return
        routes = self.route_entry(e["name"]).get("routes") or {}
        stops = routes.get(str(self.shown_floor(e)))
        if stops:
            stops.pop()
            self.save_notes_soon()
            self.draw_map()

    def display_routes(self, entry):
        name = entry["name"]
        doc = recommended.selected(self, name)
        if doc:
            return recommended.points(doc)
        return self.route_entry(name).get("routes", {}) if self.selected_personal(entry) else None

    def copy_recommended(self):
        entry = self.picked_entry()
        if not entry or not self.flush_notes():
            return
        name = entry["name"]
        doc = recommended.selected(self, name)
        if not doc:
            return
        reader = self.the_journal()
        source = reader.source(name)
        try:
            # Use a distinct label even if an earlier copy still has identical geometry.
            from copy import deepcopy
            data = deepcopy(recommended.exchange(doc))
            taken = {s.casefold() for s in dungeonshare.variants(self.route_entry(name))}
            label = "My copy"
            n = 1
            while label.casefold() in taken:
                n += 1
                label = f"My copy ({n})"
            data["name"] = label
            own, label = dungeonshare.import_route(name, self.route_entry(name), data, reader.floors(name))
            updated = self.with_route_entry(name, source, own)
            if reader.wants_game(name) and name in reader.game_requests and name not in reader.game_floors:
                updated[name]["map_source"] = source
            self.store_notes(updated)
        except journal.NotSaved as err:
            self.dj_map_note.configure(text=f"The copy is not saved. {err} Press the button again to retry.")
            return
        except (ValueError, OSError) as err:
            self.dj_map_note.configure(text=f"Could not copy route. {err}")
            return
        self.dungeon_state["notes"] = updated
        self.map_state["personal"] = name, source, label
        self.dj_edit.set(False)
        self.draw_map()

    def main_personal(self, e):
        """Is a route of your own picked on the instance's main map (the one
        strategy files carry routes for)?"""
        j = self.the_journal()
        return bool(j) and self.map_state.get("personal") == (
            e["name"], j.main_source(e["name"]),
            self.note_entry(e["name"]).get("active_route", "My route"))

    def selected_personal(self, e):
        return self.map_state.get("personal") == (e["name"], self.map_source(e["name"]),
                                             self.route_entry(e["name"]).get("active_route", "My route"))

    def reset_route(self):
        e = self.picked_entry()
        if not e or not self.selected_personal(e):
            return
        visit = self.floor_visits.current
        floor = self.shown_floor(e)
        if floor is None or not messagebox.askyesno(
                "Clear this floor", "Remove the drawn stops on this floor of the selected route?", parent=self.app.root):
            return
        if not visit.active() or not self.selected_personal(e):
            return  # a Game map arrived while the question was open
        routes = self.route_entry(e["name"]).get("routes") or {}
        routes.pop(str(floor), None)
        self.save_notes_soon()
        self.draw_map()

    def pick_boss_from_map(self, name, strategy=False):
        e = self.picked_entry()
        if not e or not name or (not strategy and self.dj_edit.get()):
            return
        self.dungeon_state["boss"] = name
        self.show_bosses(e)
        if strategy:
            j = self.the_journal()
            if j:
                floors = [i for i in range(1, len(j.floors(e["name"])) + 1)
                          if any(p["name"] == name for p in strategies.map_bosses(j, e["name"], i))]
                if floors and self.current_floor() not in floors:
                    self.strategy_floor.current(floors[0] - 1)
            self.draw_map()
        else:
            self.dj_pages.select(self.dj_boss_page)

    # ---- Notes ------------------------------------------------------------------
    def strategy_floors(self, entry):
        j = self.the_journal()
        return j.floors(entry["name"], j.main_source(entry["name"])) if j else []

    def check_export_path(self, path):
        from pathlib import Path
        if Path(path).resolve() == (Path(ownfiles.HERE) / journal.NOTES_FILE).resolve():
            raise ValueError("Choose an export file other than dungeon-notes.json.")

    def exchange_route(self, export):
        e = self.picked_entry()
        if not e:
            return
        try:
            if export:
                self.export_route(e)
            else:
                self.import_route(e)
        except ValueError as err:
            messagebox.showerror("Map route", str(err), parent=self.app.root)
        except OSError as err:
            messagebox.showerror("Map route", "Could not %s the file. %s" % ("write" if export else "read", err),
                                 parent=self.app.root)

    def export_route(self, e):
        if not self.selected_personal(e):
            return
        name = e["name"]
        j = self.the_journal()
        doc = dungeonshare.pack_route(name, self.route_entry(name), j.floors(name) if j else [])
        # Older readers reject unknown keys. Keep ordinary exports portable.
        doc.pop("smooth", None)
        path = filedialog.asksaveasfilename(
            parent=self.app.root, filetypes=ROUTE_FILES, defaultextension=".route.json",
            initialfile=re.sub(r"[^\w -]", "", name + " " + doc["name"]) + ".route.json")
        if path:
            self.check_export_path(path)
            dungeonshare.write(path, doc, dungeonshare.validate_route)

    def import_route(self, e):
        name = e["name"]
        own = self.route_entry(name)
        j = self.the_journal()
        source = j.source(name) if j else None
        pending = j and name in j.game_requests and name not in j.game_floors
        floors = j.floors(name) if j else []
        path = filedialog.askopenfilename(parent=self.app.root, title="Import a named map route",
                                          filetypes=ROUTE_FILES)
        if not path:
            return
        if not self.flush_notes():
            messagebox.showerror("Import route", "Save your current edits before importing.", parent=self.app.root)
            return
        doc = dungeonshare.read(path, dungeonshare.validate_route)
        _, label = dungeonshare.import_route(name, own, doc, floors)
        if not messagebox.askokcancel("Import map route", "%s: %s (%d floors). Your other routes and notes are kept."
                                      % (name, label, len(doc["routes"])), parent=self.app.root):
            return
        while True:
            # Dialogs run Tk callbacks, which can finish a Game load or another save.
            # Build on the latest notes, on the original, verified picture.
            entry, label = dungeonshare.import_route(name, own, doc, floors)
            updated = self.with_route_entry(name, source, entry)
            if source and pending and j.wants_game(name):
                updated[name]["map_source"] = source
            try:
                self.store_notes(updated)
                break
            except journal.NotSaved as err:
                errlog.note()
                if not messagebox.askretrycancel(
                        "Import map route", "%s is not saved yet. %s Your routes and notes are unchanged."
                        % (label, err), parent=self.app.root):
                    return
        self.dungeon_state["notes"] = updated
        self.map_state["personal"] = (name, source, label)
        self.dj_edit.set(False)
        self.show_map(e)

    def apply_strategy(self, name, key, change):
        """Flush typed edits before staging a set change against the latest instance."""
        from copy import deepcopy
        e = self.picked_entry()
        if not e or e["name"] != name or self.note_entry(name)["active_strategy"] != key:
            raise ValueError("Selection changed. Choose the set again.")
        if not self.flush_notes():
            raise journal.NotSaved("Could not save current edits. They are still open.")
        entry = deepcopy(self.note_entry(name))
        result = change(entry)
        route_label = None
        if result is not None:
            entry, route_label = result
        updated = dict(self.notes())
        updated[name] = entry
        try:
            self.store_notes(updated)
        except OSError:
            errlog.note()
            raise
        self.boss_card.clear()
        self.dungeon_state.update(notes=updated)
        self.load_notes_for(e)
        self.show_bosses(e)
        self.draw_map()
        self.show_overview(e)
        if route_label:
            j = self.the_journal()
            self.map_state["personal"] = (name, j.main_source(name) if j else None, route_label)
            self.dj_edit.set(False)
            self.draw_map()
            self.dungeon_note.configure(text="Route added on the main map: " + route_label)

    def export_strategy(self, notes_only=False):
        e = self.picked_entry()
        if not e:
            self.dungeon_note.configure(text="Select a dungeon or raid to export.")
            return
        self.save_strategy()
        self.run_notes.save()
        name = e["name"]
        own = self.note_entry(name)
        self.dj_pages.select(self.strategy_page)
        self.strategy_bar.cancel()
        try:
            floors = self.strategy_floors(e)
            include = not notes_only and self.main_personal(e)
            try:
                doc = dungeonshare.pack(name, own, floors, include_routes=include)
            except ValueError:
                if not include or not own.get("routes"):
                    raise
                dungeonshare.pack(name, own, floors, include_routes=False)
                self.strategy_bar.begin()
                row = self.strategy_bar.row()
                self.strategy_bar.buttons(row, "Export notes only", lambda: self.export_strategy(True))
                ttk.Label(row, text="The selected route cannot be exported.").pack(side="left")
                return
            title = name + " - " + doc["set"]
            filename = re.sub(r"[^\w -]", "", title) + ".strategy.json"

            compatible = tk.BooleanVar(value=False)

            def write_file(path):
                self.check_export_path(path)
                self.save_strategy()
                self.run_notes.save()
                current = self.picked_entry()
                if (not current or current["name"] != name or own is not self.note_entry(name)
                        or own["active_strategy"] != doc["set"]):
                    raise ValueError("Strategy changed. Start the export again.")
                current_doc = dungeonshare.pack(name, own, self.strategy_floors(current),
                                                include_routes=include and self.main_personal(current))
                dungeonshare.write(path, dungeonshare.without_authors(current_doc)
                                   if compatible.get() else current_doc)
                self.strategy_bar.cancel()
                self.dungeon_note.configure(text="Exported " + title)

            self.strategy_bar.file_row(os.path.join(ownfiles.HERE, filename), write_file, export=True)
            ttk.Checkbutton(self.strategy_bar.row(), variable=compatible,
                            text="For older versions (omit boss authors)").pack(anchor="w")
        except (OSError, ValueError) as err:
            self.strategy_bar.warn(str(err))

    def import_strategy(self):
        e = self.picked_entry()
        if not e:
            self.dungeon_note.configure(text="Select a destination dungeon or raid first.")
            return
        self.dj_pages.select(self.strategy_page)

        def preview(path):
            doc = dungeonshare.read(path)
            if doc["dungeon"] != e["name"]:
                raise ValueError("Select " + doc["dungeon"] + " to import this strategy.")
            self.strategy_bar.preview(doc, self.strategy_floors(e))

        self.strategy_bar.file_row("", preview)
