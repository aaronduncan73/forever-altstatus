"""The floors of a dungeon and the routes drawn on them."""
from forever_app.dungeons import dungeonshare, journal
from forever_app.maps import gamemaps
from forever_app.program import errlog
import re
from forever_app.dungeons import recommended
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from forever_app.program import ownfiles
from forever_app.dungeons.floorrender import FloorRender, boss_keys

ROUTE_FILES = [("Map route", "*.route.json"), ("JSON", "*.json")]
from forever_app.maps import maplayers
from forever_app.window import theme, widgets
from forever_altstatus.maps.request import ArtworkCache
from forever_ui.jobs import Slot
from forever_ui.visits import Visits


class DungeonRoutes:
    """The Map page."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.map_state = {"box": None, "markers": []}
        self.floor_visits = Visits()
        self.trace = Slot()
        self.floor_photos = ArtworkCache(4)

    def build(self):
        self._build_floor_picker()
        self._build_map_tools()
        self._build_map()
        self._build_events()

    def _build_floor_picker(self):
        self.dj_map_page = ttk.Frame(self.tab.dj_pages)
        self.tab.dj_pages.add(self.dj_map_page, text="Map")
        self.dj_map_bar = ttk.Frame(self.dj_map_page)
        self.dj_map_bar.pack(side="top", fill="x", pady=(2, 2))
        self.dj_floor = tk.StringVar()
        self.dj_floor_pick = ttk.Combobox(self.dj_map_bar, textvariable=self.dj_floor, state="readonly",
                                     width=18)
        self.dj_floor_pick.pack(side="left")
        self.default_source = tk.StringVar(value="Journal or estimated")
        self.default_source_pick = ttk.Combobox(self.dj_map_bar, state="readonly", width=19, textvariable=self.default_source,
                                   values=("Journal or estimated", "Estimated"))
        self.default_source_pick.pack(side="left", padx=4)
        self.default_source_pick.bind("<<ComboboxSelected>>", lambda _: self.draw_map())
        self.route_step = ttk.Combobox(self.dj_map_page, state="readonly")
        self.route_step.pack(fill="x")
        self.variant_bar = ttk.Frame(self.dj_map_page)
        self.variant_bar.pack(fill="x")
        ttk.Label(self.variant_bar, text="Route").pack(side="left")
        self.variant_pick = ttk.Combobox(self.variant_bar, state="readonly", width=26)
        self.variant_pick.pack(side="left")
        self.app.tooltip.bind(self.variant_pick, ["Estimated routes use a reviewed order where available.",
                                "Otherwise they follow list order and may double back."])

    def _build_map_tools(self):
        self.new_route = ttk.Button(self.variant_bar, text="New route", width=0, command=lambda: self.choose_variant(True))
        self.new_route.pack(side="left", padx=6)
        self.variant_pick.bind("<<ComboboxSelected>>", lambda _: self.choose_variant())
        ttk.Button(self.variant_bar, text="Import route…", width=0, command=lambda: self.exchange_route(False)).pack(side="left")
        self.route_export = ttk.Button(self.variant_bar, text="Export route…", width=0, command=lambda: self.exchange_route(True))
        self.route_export.pack(side="left", padx=6)
        self.map_source_pick = ttk.Combobox(self.variant_bar, state="readonly", width=18)
        self.map_source_pick.pack(side="right")
        ttk.Label(self.variant_bar, text="Map").pack(side="right", padx=(12, 4))

        self.map_source_pick.bind("<<ComboboxSelected>>", self.choose_map_source)
        map_info = ttk.Frame(self.dj_map_page)
        map_info.pack(fill="x")
        self.map_status = ttk.Label(map_info, foreground=theme.DIM, font=theme.font(-1))
        self.map_status.pack(side="left")
        self.route_text = ttk.Label(self.dj_map_page, wraplength=theme.dense(650))
        self.route_text.pack(fill="x")
        self.dj_edit = tk.BooleanVar(value=False)
        self.copy_walk = ttk.Button(map_info, text="Copy to my routes", command=self.copy_recommended)
        self.route_smooth = tk.BooleanVar(value=False)
        self.smooth_button = ttk.Checkbutton(map_info, text="Smooth", variable=self.route_smooth,
                                              command=self.toggle_smooth)

        self.edit_button = ttk.Checkbutton(self.dj_map_bar, text="Draw my own route", variable=self.dj_edit, command=self.toggle_drawing)
        self.edit_button.pack(side="left", padx=(12, 0))
        self.dj_reset = ttk.Button(self.dj_map_bar, text="Clear this floor", width=0,
                              command=lambda: self.reset_route())
        self.dj_reset.pack(side="left", padx=(8, 0))
        self.picture_button = ttk.Button(self.dj_map_bar, text="Use a picture…", width=0, command=lambda: self.choose_picture())
        self.unpicture_button = ttk.Button(self.dj_map_bar, text="Remove picture", width=0,
                                      command=lambda: self.choose_picture(remove=True))
        self.dj_map_note = ttk.Label(map_info, anchor="w", padding=(10, 0))
        self.dj_map_note.pack(side="left", fill="x", expand=True)

    def _build_map(self):
        self.dj_map = tk.Canvas(self.dj_map_page, bg=theme.PANEL, highlightthickness=0)
        self.dj_map.pack(side="top", fill="both", expand=True)
        boss_keys(self.dj_map, self.app.tooltip)
        bar = self.app.zones_tab.floor_bar_controls(self.dj_map_page, self.dj_map)
        self.app.zones_tab.map_controls(bar, "instance", lambda: self.draw_map(), beside=True)
        self.dj_legend = tk.Label(self.dj_map_page, bg=theme.BG, fg=theme.TEXT, anchor="w",
                             justify="left", font=theme.font(0))
        self.dj_legend.pack(side="top", fill="x", padx=4, pady=(2, 2))
        widgets.give_way(self.dj_map)
        self.dj_legend.bind("<Configure>", lambda ev: self.dj_legend.configure(wraplength=max(100, ev.width - theme.dense(8))))

    def _build_events(self):
        self.route_step.bind("<<ComboboxSelected>>", self.select_route_step)
        for release in (self.floor_visits.end, self.trace.clear, self.floor_photos.clear):
            self.app.callbacks.on_close(release)
        self.dj_map.bind("<Map>", lambda _: self.app.callbacks.after_idle(self.draw_map))
        self.dj_map.bind("<Button-1>", self.map_click, add="+")
        self.dj_map.bind("<Button-3>", self.map_undo)
        self.dj_map.bind("<Configure>", lambda e: (self.map_state.get("after") and
                                              self.app.callbacks.after_cancel(self.map_state["after"]),
                                              self.map_state.__setitem__(
                                                  "after", self.app.callbacks.after(150, self.draw_map))))
        self.dj_floor_pick.bind("<<ComboboxSelected>>", self.draw_map)

    def stop_route_edit(self):
        self.dj_edit.set(False)

    def reset_floor_source(self):
        j = self.tab.book.the_journal()
        if j:
            self.app.zones_tab.apply_map_prefer(j)
            e = self.tab.index.picked_entry()
            if e:
                self.map_state["personal"] = None
                self.dj_edit.set(False)
                self.dj_floor.set("")
                self.show_map(e)

    def choose_variant(self, new=False):
        from tkinter import simpledialog
        entry = self.tab.index.picked_entry()
        if not entry:
            return
        source = self.tab.book.map_source(entry["name"])
        j = self.tab.book.the_journal()
        pending = (j and entry["name"] in j.game_requests and entry["name"] not in j.game_floors)
        own = self.tab.book.route_entry(entry["name"])
        names = sorted(dungeonshare.variants(own), key=str.casefold)
        if new:
            name = simpledialog.askstring("New route", "Route name", parent=self.app.root)
            if name is None:
                return
            name = name.strip()
            if not name or name.casefold() == "default" or len(name) > 100 or any(
                    name.casefold() == old.casefold() for old in names):
                messagebox.showerror("New route", "Choose a unique name of 1 to 100 characters. "
                                     "Default is reserved.", parent=self.app.root)
                return
        else:
            choice = self.variant_pick.get()
            if choice == "Recommended":
                self.dj_edit.set(False)
                self.map_state["personal"] = (entry["name"], source, None)
                self.draw_map()
                return
            name = choice.removeprefix("Personal: ") if choice.startswith("Personal: ") else None
            if name is not None and name not in names:
                return
        self.dj_edit.set(False)
        if name is not None:
            # A first Game load can complete while the route dialog is open.
            # Keep the edit on the picture on which it was started.
            if source and pending and j.wants_game(entry["name"]):
                self.tab.book.note_entry(entry["name"])["map_source"] = source
                self.show_map(entry)
            dungeonshare.select_route_variant(own, name)
            # An empty, explicitly created My route also needs a saved identity.
            own["active_route"] = name
            self.tab.book.save_notes_soon()
        self.map_state["personal"] = (entry["name"], self.tab.book.map_source(entry["name"]), name) if name else None
        self.draw_map()

    def choose_map_source(self, _event=None):
        """Show another map of this instance (kept per instance in its notes)."""
        e = self.tab.index.picked_entry()
        j = self.tab.book.the_journal()
        if not e or not j:
            return
        have = j.sources(e["name"])
        index = self.map_source_pick.current()
        # Selecting even the visible fallback explicitly pins it during loading.
        if not 0 <= index < len(have):
            return
        before = j.source(e["name"])
        self.tab.book.note_entry(e["name"])["map_source"] = have[index][0]
        self.tab.book.save_notes_soon()
        if before == have[index][0]:
            self.draw_map()
            return
        self.map_state["personal"] = None
        self.dj_edit.set(False)
        self.dj_floor.set("")
        self.show_map(e)

    def toggle_smooth(self):
        entry = self.tab.index.picked_entry()
        if entry and self.selected_personal(entry):
            dungeonshare.set_smooth(self.tab.book.route_entry(entry["name"]), self.route_smooth.get())
            self.tab.book.save_notes_soon()
            self.draw_map()

    def toggle_drawing(self):
        if self.dj_edit.get() and "route" not in maplayers.layers(self.app.settings, "instance"):
            maplayers.set_layer(self.app.settings, "instance", "route", True)
            self.app.saving.persist_settings()
        entry = self.tab.index.picked_entry()
        if entry and self.dj_edit.get() and self.tab.book.map_source(entry["name"]) == "own":
            own = self.tab.book.route_entry(entry["name"])
            if not dungeonshare.variants(own):
                own["active_route"] = "My route"
                self.map_state["personal"] = (entry["name"], "own", "My route")
                self.tab.book.save_notes_soon()
        self.draw_map()

    def choose_picture(self, remove=False):
        """Your own map picture for an instance the Dungeon Journal has no
        (or no good) map of: copied into dungeon-maps beside this program."""
        e = self.tab.index.picked_entry()
        j = self.tab.book.the_journal()
        if not e or not j:
            return
        name = e["name"]
        if remove:
            if not messagebox.askyesno("Remove my picture",
                                       "Stop using your picture for %s? Routes you drew on it "
                                       "stay saved." % name, parent=self.app.root):
                return
            source = None
        else:
            source = filedialog.askopenfilename(
                parent=self.app.root, title="Map picture for %s" % name,
                filetypes=[("Pictures", " ".join("*" + x for x in journal.PICTURE_TYPES)),
                           ("All files", "*.*")])
            if not source:
                return
        try:
            journal.set_own_picture(ownfiles.HERE, name, source)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Map picture", str(exc), parent=self.app.root)
            return
        j.forget_pictures(name)
        if source:
            self.tab.book.note_entry(name)["map_source"] = "own"
        elif self.tab.book.note_entry(name).get("map_source") == "own":
            self.tab.book.note_entry(name).pop("map_source")
        self.tab.book.save_notes_soon()
        self.map_state["personal"] = None
        self.dj_floor.set("")
        self.show_map(e)

    def request_game_floors(self, j, name):
        requests = j.game_requests
        if not self.app.game_addons or name not in gamemaps.FLOORS or name in requests:
            return
        requests.add(name)    # avoid duplicate requests during resize

        def loaded(floors):
            if j is not self.tab.book.the_journal() or requests is not j.game_requests:
                return
            if self.map_source_pick.instate(["pressed"]) or self.variant_pick.instate(["pressed"]):
                self.app.callbacks.after(80, lambda: loaded(floors))
                return
            before = j.source(name)
            j.replace_game_floors(name, floors or [])
            e = self.tab.index.picked_entry()
            if e and e["name"] == name:
                if j.source(name) != before:
                    self.map_state["personal"] = None
                    self.dj_edit.set(False)
                    self.dj_floor.set("")
                self.show_map(e)

        reference = j.source_floors(name, "journal")
        self.app.zones_tab.request_map(lambda maps: maps.floors(name, reference), loaded)

    def show_map(self, e):
        j = self.tab.book.the_journal()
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
        self.tab.strategy.strategy_floor.configure(values=labels, state="readonly" if labels else "disabled")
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
        routes = self.tab.book.route_entry(name).get("routes") or {}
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
            j._routes[key] = j.with_turns(name, floor, suggested, legs or [])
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
        if shown.shows(entry["name"], self.tab.book.map_source(entry["name"]), self.current_floor()):
            return shown.floor
        return None

    def draw_map(self, _event=None):
        FloorRender(self.tab).draw()

    def map_point(self, event):
        box = self.map_state.get("box")
        if not box:
            return None
        point = box.locate(event.x, event.y)
        return point and (round(point[0], 4), round(point[1], 4))

    def map_click(self, event):
        if not self.dj_edit.get():
            return
        e = self.tab.index.picked_entry()
        p = self.map_point(event)
        if not e or not p or not self.selected_personal(e):
            return
        floor = self.shown_floor(e)
        if floor is None:
            return
        routes = self.tab.book.route_entry(e["name"]).setdefault("routes", {})
        routes.setdefault(str(floor), []).append(list(p))
        self.tab.book.save_notes_soon()
        self.draw_map()

    def map_undo(self, _event=None):
        e = self.tab.index.picked_entry()
        if not e or not self.dj_edit.get() or not self.selected_personal(e):
            return
        routes = self.tab.book.route_entry(e["name"]).get("routes") or {}
        stops = routes.get(str(self.shown_floor(e)))
        if stops:
            stops.pop()
            self.tab.book.save_notes_soon()
            self.draw_map()

    def display_routes(self, entry):
        name = entry["name"]
        doc = recommended.selected(self.tab, name)
        if doc:
            return recommended.points(doc)
        return self.tab.book.route_entry(name).get("routes", {}) if self.selected_personal(entry) else None

    def copy_recommended(self):
        entry = self.tab.index.picked_entry()
        if not entry or not self.tab.book.flush_notes():
            return
        name = entry["name"]
        doc = recommended.selected(self.tab, name)
        if not doc:
            return
        reader = self.tab.book.the_journal()
        source = reader.source(name)
        try:
            # Use a distinct label even if an earlier copy still has identical geometry.
            from copy import deepcopy
            data = deepcopy(recommended.exchange(doc))
            taken = {s.casefold() for s in dungeonshare.variants(self.tab.book.route_entry(name))}
            label = "My copy"
            n = 1
            while label.casefold() in taken:
                n += 1
                label = f"My copy ({n})"
            data["name"] = label
            own, label = dungeonshare.import_route(name, self.tab.book.route_entry(name), data, reader.floors(name))
            updated = self.tab.book.with_route_entry(name, source, own)
            if reader.wants_game(name) and name in reader.game_requests and name not in reader.game_floors:
                updated[name]["map_source"] = source
            self.tab.book.store_notes(updated)
        except journal.NotSaved as err:
            self.dj_map_note.configure(text=f"The copy is not saved. {err} Press the button again to retry.")
            return
        except (ValueError, OSError) as err:
            self.dj_map_note.configure(text=f"Could not copy route. {err}")
            return
        self.tab.book.saved_notes = updated
        self.map_state["personal"] = name, source, label
        self.dj_edit.set(False)
        self.draw_map()

    def main_personal(self, e):
        """Is a route of your own picked on the instance's main map (the one
        strategy files carry routes for)?"""
        j = self.tab.book.the_journal()
        return bool(j) and self.map_state.get("personal") == (
            e["name"], j.main_source(e["name"]),
            self.tab.book.note_entry(e["name"]).get("active_route", "My route"))

    def selected_personal(self, e):
        return self.map_state.get("personal") == (e["name"], self.tab.book.map_source(e["name"]),
                                             self.tab.book.route_entry(e["name"]).get("active_route", "My route"))

    def reset_route(self):
        e = self.tab.index.picked_entry()
        if not e or not self.selected_personal(e):
            return
        visit = self.floor_visits.current
        floor = self.shown_floor(e)
        if floor is None or not messagebox.askyesno(
                "Clear this floor", "Remove the drawn stops on this floor of the selected route?", parent=self.app.root):
            return
        if not visit.active() or not self.selected_personal(e):
            return  # a Game map arrived while the question was open
        routes = self.tab.book.route_entry(e["name"]).get("routes") or {}
        routes.pop(str(floor), None)
        self.tab.book.save_notes_soon()
        self.draw_map()

    # ---- Notes ------------------------------------------------------------------
    def strategy_floors(self, entry):
        j = self.tab.book.the_journal()
        return j.floors(entry["name"], j.main_source(entry["name"])) if j else []

    def check_export_path(self, path):
        from pathlib import Path
        if Path(path).resolve() == (Path(ownfiles.HERE) / journal.NOTES_FILE).resolve():
            raise ValueError("Choose an export file other than dungeon-notes.json.")

    def exchange_route(self, export):
        e = self.tab.index.picked_entry()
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
        j = self.tab.book.the_journal()
        doc = dungeonshare.pack_route(name, self.tab.book.route_entry(name), j.floors(name) if j else [])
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
        own = self.tab.book.route_entry(name)
        j = self.tab.book.the_journal()
        source = j.source(name) if j else None
        pending = j and name in j.game_requests and name not in j.game_floors
        floors = j.floors(name) if j else []
        path = filedialog.askopenfilename(parent=self.app.root, title="Import a named map route",
                                          filetypes=ROUTE_FILES)
        if not path:
            return
        if not self.tab.book.flush_notes():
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
            updated = self.tab.book.with_route_entry(name, source, entry)
            if source and pending and j.wants_game(name):
                updated[name]["map_source"] = source
            try:
                self.tab.book.store_notes(updated)
                break
            except journal.NotSaved as err:
                errlog.note()
                if not messagebox.askretrycancel(
                        "Import map route", "%s is not saved yet. %s Your routes and notes are unchanged."
                        % (label, err), parent=self.app.root):
                    return
        self.tab.book.saved_notes = updated
        self.map_state["personal"] = (name, source, label)
        self.dj_edit.set(False)
        self.show_map(e)
