"""Floor backgrounds, routes and markers for the instance journal."""

from forever_app.dungeons import dungeonshare, floorpath, instanceref, journal, recommended, routeorder, strategies
from forever_app.maps import gamemaps, maplayers
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_altstatus.maps.request import FloorRequest, Frame
from forever_altstatus.wording import plural
from forever_ui.canvaskeys import CanvasKeys

from forever_app.window.pictures import Image, ImageTk


def boss_keys(canvas, tooltip):
    """Arrow keys go from boss to boss in the order of their numbers, and Enter does what a click would."""
    canvas.bosses_drawn = []

    def places():
        return [(actions, box) for _, actions, box in sorted(canvas.bosses_drawn, key=lambda boss: boss[0])]

    canvas.keys = CanvasKeys(canvas, places, lambda actions: actions[0](None),
                             hover=lambda event, actions: actions[1](event), leave=tooltip.hide)


class FloorRender:
    """Transient state for one repaint, shared by the two instance canvases."""

    def __init__(self, tab):
        self.tab = tab

    def draw(self):
        self.planning = self.tab.dj_pages.select() == str(self.tab.strategy.strategy_page)
        self.canvas = self.tab.strategy.strategy_map if self.planning else self.tab.routes.dj_map
        if (
            not self.planning and self.tab.dj_pages.select() != str(self.tab.routes.dj_map_page)
        ) or not self.canvas.winfo_ismapped():
            return
        self.reset()
        self.entry = self.tab.index.picked_entry()
        self.journal = self.tab.book.the_journal()
        self.source_controls()
        if self.planning and self.entry:
            self.ordered = self.tab.strategy.refresh_strategy_list(self.entry)
            self.tab.strategy.strategy_source.configure(text="No interior map")
        if (
            not self.entry
            or not self.journal
            or (not self.entry["fdj"] and not self.journal.floors(self.entry["name"]))
        ):
            self.missing_map()
            return
        self.route_controls()
        if not self.journal.floors(self.entry["name"]):
            self.missing_floor()
            return
        self.visit()
        self.background()
        self.route_steps()
        self.layers()
        self.path()
        self.draw_transitions()
        self.labels = []
        self.bosses()
        self.legend()
        self.route_note()
        self.canvas.keys.redrawn()

    def reset(self):
        # Deleting canvas items alone leaves Tcl commands and their Python
        # callbacks alive. Retire only the bindings from this canvas's last paint.
        for tag, event, handle in getattr(self.canvas, "boss_bindings", ()):
            self.canvas.tag_unbind(tag, event, handle)
        self.canvas.boss_bindings = []
        self.canvas.bosses_drawn = []
        self.canvas.delete("all")
        self.canvas.floor_box = self.canvas.floor_image = self.canvas.photo = None
        self.canvas.coords_label.configure(text="")
        self.canvas.coords_label.button.state(["disabled"])
        self.tab.routes.smooth_button.pack_forget()
        self.tab.routes.copy_walk.pack_forget()
        self.tab.routes.variant_pick.set("")
        self.tab.routes.variant_pick.configure(values=())
        self.tab.routes.map_state["box"] = None
        self.tab.routes.route_text.configure(text="")
        self.tab.routes.route_step.configure(values=())
        self.tab.routes.route_step.set("")
        self.tab.routes.route_step.pack_forget()
        self.tab.routes.map_state["markers"] = []

    def source_controls(self):
        if self.entry and self.journal:
            self.tab.routes.request_game_floors(self.journal, self.entry["name"])
        own_pic = bool(self.entry and journal.own_picture(ownfiles.HERE, self.entry["name"]))
        self.source = self.journal.source(self.entry["name"]) if self.entry and self.journal else None
        self.source_status()
        if self.source == "journal":
            self.tab.routes.default_source_pick.pack(side="left", after=self.tab.routes.dj_floor_pick)
        else:
            self.tab.routes.default_source_pick.pack_forget()
        if self.entry and self.journal:
            self.tab.routes.picture_button.configure(text="Change picture…" if own_pic else "Use a picture…")
            self.tab.routes.picture_button.pack(side="right")
        else:
            self.tab.routes.picture_button.pack_forget()
        if own_pic and self.source == "own":
            self.tab.routes.unpicture_button.pack(side="right", padx=(0, 4))
        else:
            self.tab.routes.unpicture_button.pack_forget()

    def source_status(self):
        status = ""
        if (
            self.entry
            and self.journal
            and self.source != "game"
            and self.journal.wants_game(self.entry["name"])
        ):
            name = self.entry["name"]
            loading = (
                self.tab.app.game_addons and name in gamemaps.FLOORS and name not in self.journal.game_floors
            )
            status = "Loading Game map…" if loading else "Game map unavailable."
            if self.source:
                status += " Showing %s." % dict(self.journal.SOURCES)[self.source]
        self.tab.routes.map_status.configure(text=status)

    def missing_map(self):
        self.tab.routes.floor_visits.end()
        for control in (self.tab.routes.edit_button, self.tab.routes.dj_reset, self.tab.routes.route_export):
            control.state(["disabled"])
        self.tab.routes.default_source_pick.configure(state="disabled")
        self.tab.routes.dj_edit.set(False)
        self.tab.routes.dj_legend.configure(text="")
        self.tab.routes.dj_map_note.configure(text="")
        self.canvas.create_text(
            theme.dense(20),
            theme.dense(20),
            anchor="nw",
            fill=theme.DIM,
            font=theme.font(1),
            text="There is no map of this dungeon here."
            + ("" if self.journal and self.journal.installed else " The Dungeon Journal addon may have one."),
        )

    def route_controls(self):
        entry_notes = self.tab.book.route_entry(self.entry["name"])
        active = entry_notes.get("active_route", "My route")
        names = sorted(dungeonshare.variants(entry_notes), key=str.casefold)
        self.personal = (
            self.tab.routes.map_state.get("personal")
            == (self.entry["name"], self.tab.book.map_source(self.entry["name"]), active)
            and active in names
        )
        self.active = active
        self.package, self.mismatch = recommended.match(self.journal, self.entry["name"])
        selected = self.tab.routes.map_state.get("personal")
        self.recommended = self.package if selected == (self.entry["name"], self.source, None) else None
        self.floor = self.tab.routes.current_floor()
        self.steps = self.journal.itinerary(self.entry["name"]) if self.source == "journal" else []
        self.authored = [s for s in self.steps if s["floor"] == self.floor]
        self.forced = self.tab.routes.default_source.get() == "Estimated"
        default_label = routeorder.label(self.authored, self.forced)
        if self.planning:
            label = dict(self.journal.SOURCES).get(self.source, "No interior map")
            route = active if self.personal else default_label
            if self.recommended:
                route = "Recommended · " + self.recommended["header"]["author"]
            credit = "  ·  " + journal.ATLAS_CREDIT if self.source == "atlas" else ""
            self.tab.strategy.strategy_source.configure(
                text=f"{label}  ·  {route}{credit}",
                wraplength=max(150, self.tab.strategy.floor_bar.winfo_width() - theme.dense(340)),
            )
        self.variant_controls(entry_notes, names, active, default_label)

    def variant_controls(self, entry_notes, names, active, default_label):
        self.smooth = self.personal and dungeonshare.smooth(entry_notes)
        if self.personal:
            self.tab.routes.route_smooth.set(self.smooth)
            self.tab.routes.smooth_button.pack(side="right", before=self.tab.routes.dj_map_note)
        if self.recommended:
            self.smooth = self.recommended.get("smooth", False)
            self.tab.routes.copy_walk.pack(side="right", before=self.tab.routes.dj_map_note)
        self.empty_picture = self.source == "own" and not names and not self.package
        self.tab.routes.variant_pick.configure(
            values=["Draw your route" if self.empty_picture else default_label]
            + (["Recommended"] if self.package else []) + ["Personal: " + n for n in names],
            state="disabled" if self.empty_picture else "readonly",
        )
        offset = 2 if self.package else 1
        self.tab.routes.variant_pick.current(names.index(active) + offset if self.personal else int(bool(self.recommended)))
        self.tab.routes.route_export.state(
            ["!disabled"] if self.personal and any(entry_notes.get("routes", {}).values()) else ["disabled"]
        )
        self.tab.routes.edit_button.state(["!disabled"] if self.personal or self.empty_picture else ["disabled"])
        self.tab.routes.default_source_pick.configure(
            state="disabled" if self.personal or self.recommended or self.source != "journal" else "readonly"
        )
        if not self.personal:
            self.tab.routes.dj_edit.set(False)

    def missing_floor(self):
        self.tab.routes.floor_visits.end()
        self.tab.routes.edit_button.state(["disabled"])
        self.tab.routes.dj_edit.set(False)
        self.tab.routes.dj_map_note.configure(
            text="Interior floor map unavailable. Use Entrance map, top left, to see the outdoor approach."
        )
        self.tab.routes.dj_reset.state(["disabled"])
        self.tab.routes.dj_legend.configure(text="")
        canvas_text = (
            "There is no interior map of this %s here. If you have a "
            "picture of one (a map from a guide or wiki, saved to your computer), "
            "choose Use a picture… to show it here and draw your own routes on it."
            % ("raid" if self.entry.get("raid") else "dungeon")
        )
        itinerary = instanceref.ITINERARIES.get(self.entry["name"], ())
        if itinerary:
            canvas_text += "\n\n" + "\n\n".join(title + "\n" + guide for title, guide, _ in itinerary)
        self.canvas.create_text(
            theme.dense(12),
            theme.dense(12),
            anchor="nw",
            fill=theme.TEXT,
            width=max(150, self.canvas.winfo_width() - theme.dense(24)),
            font=theme.font(1),
            text=canvas_text,
        )

    def background(self):
        self.image = self.journal.floor_image(self.entry["name"], self.floor) if Image else None
        cw, ch = max(50, self.canvas.winfo_width()), max(50, self.canvas.winfo_height())
        if self.image is None:
            self.canvas.create_text(
                theme.dense(20),
                theme.dense(20),
                anchor="nw",
                fill=theme.DIM,
                font=theme.font(1),
                text="No picture of this floor%s." % ("" if Image else " (needs Pillow)"),
            )
            box = Frame(0, 0, cw, ch)
        else:
            box = Frame.fit((cw, ch), self.image.size)
            self.canvas.create_image(*box[:2], anchor="nw", image=self.photo(box[2:]))
        self.tab.routes.map_state["box"] = box if self.image else None
        if Image:
            # Some Journal floors supply positions without artwork. Preserve
            # that vector view without enabling route editing on a blank floor.
            self.canvas.floor_box = box
            self.canvas.floor_image = self.image or Image.new("RGB", box[2:], theme.PANEL)
            self.canvas.floor_title = f"{self.entry['name']}  ·  Floor {self.floor}"
            self.canvas.coords_label.button.state(["!disabled"])
        self.frame = box

    def visit(self):
        """Name the floor and route now on screen. Late work for any other one is dropped."""
        name = self.entry["name"]
        route = (("personal", self.active) if self.personal else ("recommended",) if self.recommended
                 else ("suggested", self.forced))
        self.request = FloorRequest(name, self.source, self.floor,
                                    self.journal.floor_revision(name, self.floor), route)
        self.tab.routes.open_floor(self.request)

    def photo(self, size):
        """The scaled picture, shared by the Map and Strategy pages and kept without any overlay."""
        key = self.request.artwork, size
        photo = self.tab.routes.floor_photos.get(key)
        if photo is None:
            photo = ImageTk.PhotoImage(self.image.resize(size, Image.LANCZOS), master=self.tab.app.root)
            self.tab.routes.floor_photos.put(key, photo)
        self.canvas.photo = photo       # Tk needs a reference for as long as it is drawn
        return photo

    def at(self, x, y):
        return self.frame.at(x, y)

    @staticmethod
    def step_label(index, step):
        target = step.get("boss") or step.get("spot")
        if not target:
            target = "To floor %s" % step["to"] if step.get("to") else "Waypoint"
        return "%d. Floor %d - %s" % (index, step["floor"], target)

    def route_steps(self):
        self.markers = self.journal.markers(self.entry["name"], self.floor)
        self.own = self.tab.routes.own_route(self.entry["name"], self.floor)
        if self.recommended:
            self.own = recommended.points(self.recommended).get(str(self.floor))
        self.show_own = self.personal or bool(self.recommended)
        self.use_authored = not self.show_own and not self.forced and self.authored
        self.stops = [tuple(p) for p in self.own] if self.own and self.show_own else None
        if self.use_authored and self.steps:
            labels = [self.step_label(i, step) for i, step in enumerate(self.steps, 1)]
            self.tab.routes.route_step.pack(fill="x", before=self.tab.routes.variant_bar)
            self.tab.routes.route_step.configure(values=labels)
            index = self.tab.routes.map_state.get("step", 0)
            if not 0 <= index < len(self.steps) or self.steps[index]["floor"] != self.floor:
                index = next((i for i, s in enumerate(self.steps) if s["floor"] == self.floor), -1)
            if index >= 0:
                self.tab.routes.route_step.current(index)
                self.tab.routes.route_text.configure(text=self.steps[index]["instruction"])
        self.tab.routes.map_state["steps"] = self.steps

    def layers(self):
        if self.stops:
            self.legs = [(self.stops, True)] if len(self.stops) > 1 else []
        elif self.show_own or self.source == "own" or (self.source == "game" and not self.markers):
            self.legs = []
        elif self.use_authored:
            self.legs = [(s["points"], True) for s in self.authored if not s.get("teleport")]
        else:
            self.legs = (
                self.tab.routes.estimate_route(self.journal, self.entry["name"], self.floor) if self.image else []
            )
        self.radius = self.tab.app.layout.px(3)
        self.enabled = maplayers.layers(self.tab.app.settings, "instance")
        self.pins = (
            strategies.map_bosses(self.journal, self.entry["name"], self.floor)
            if self.planning
            else self.markers.get("bosses")
        )
        self.legs, self.transitions, self.ent, self.pins = maplayers.floor_layers(
            self.enabled, self.markers, self.legs, self.pins
        )

    def path(self):
        for pts, ok in self.legs:
            if self.stops:
                bosses = strategies.map_bosses(self.journal, self.entry["name"], self.floor)
                path = list(floorpath.spline([self.at(*p) for p in pts], self.smooth))
                floorpath.draw(self.canvas, path, floorpath.arrivals(pts, bosses), self.tab.app.layout.px(10)/10)
                continue
            flat = [c for p in pts for c in self.at(*p)]
            if len(flat) >= 4:
                self.canvas.create_line(
                    *flat, fill=theme.BLACK, width=self.tab.app.layout.px(6), capstyle="round", joinstyle="round"
                )
                self.canvas.create_line(
                    *flat,
                    fill=theme.ROUTE,
                    width=self.tab.app.layout.px(3),
                    capstyle="round",
                    joinstyle="round",
                    arrow="last",
                    arrowshape=(self.tab.app.layout.px(10), self.tab.app.layout.px(12), self.tab.app.layout.px(5)),
                    dash=() if ok else (self.tab.app.layout.px(6), self.tab.app.layout.px(4)),
                )
        if "route" in self.enabled and self.stops and not self.planning and self.tab.routes.dj_edit.get():
            for x, y in self.stops:
                cx, cy = self.at(x, y)
                self.canvas.create_oval(
                    cx - self.radius,
                    cy - self.radius,
                    cx + self.radius,
                    cy + self.radius,
                    fill=theme.ROUTE,
                    outline=theme.BLACK,
                )

    def draw_transitions(self):
        for t in self.transitions:
            if t["floor"] == self.floor:
                cx, cy = self.at(t["x"], t["y"])
                self.canvas.create_rectangle(
                    cx - self.tab.app.layout.px(7),
                    cy - self.tab.app.layout.px(7),
                    cx + self.tab.app.layout.px(7),
                    cy + self.tab.app.layout.px(7),
                    fill=theme.STAIRS,
                    outline=theme.BLACK,
                )
                self.canvas.create_text(cx, cy, text=str(t["to"]), fill=theme.BLACK, font=theme.font(-1, True))
        if self.ent and self.ent["floor"] == self.floor:
            cx, cy = self.at(self.ent["x"], self.ent["y"])
            self.canvas.create_oval(
                cx - self.tab.app.layout.px(8),
                cy - self.tab.app.layout.px(8),
                cx + self.tab.app.layout.px(8),
                cy + self.tab.app.layout.px(8),
                fill=theme.ENTRANCE,
                outline=theme.BLACK,
                width=theme.dense(2),
            )

    def bosses(self):
        if self.planning:
            bosses = self.ordered
        else:
            cards = self.tab.strategy.encounters(self.entry)
            order = (
                cards
                if self.personal
                else strategies.boss_order(self.journal, self.entry["name"], cards,
                                           recommended.points(self.recommended) if self.recommended else None,
                                           estimated=self.forced)
            )
            bosses = {name: (i, cards[name]) for i, name in enumerate(order, 1)}
        for spot in self.pins:
            if spot["floor"] != self.floor:
                continue
            self.draw_boss(spot, bosses.get(spot.get("name"), (None, None)))

    def marker_radius(self, selected):
        size = self.tab.app.layout.px(12 if selected else 10)
        if self.planning:
            size = min(size, max(6, int(self.frame.height / 28)) + (2 if selected else 0))
        return size

    def draw_boss(self, spot, numbered_card):
        n, b = numbered_card
        cx, cy = self.at(spot["x"], spot["y"])
        alt = bool(spot.get("alt"))
        rare = bool(b and b["rare"])
        useful = bool(b and any(self.tab.loot.gains_for(self.entry, it["id"]) for it in b["loot"]))
        selected = self.planning and spot.get("name") == self.tab.dungeon_state["boss"]
        size = self.marker_radius(selected) * (0.75 if alt else 1)
        tag = "boss%d" % len(self.tab.routes.map_state["markers"])
        self.canvas.create_oval(
            cx - size,
            cy - size,
            cx + size,
            cy + size,
            fill=theme.BOSS_OTHER if alt else theme.BOSS_RARE if rare else theme.BOSS,
            outline=theme.GOLD if selected else theme.GOOD if useful else theme.BLACK,
            width=theme.dense(3 if useful or selected else 2),
            tags=(tag,),
        )
        self.canvas.create_text(
            cx, cy, text=str(n or "?"), fill=theme.WHITE, font=theme.font(-1, True), tags=(tag,)
        )
        self.tab.routes.map_state["markers"].append(spot.get("name"))
        actions = self.bind_marker(tag, spot.get("name"), b, alt)
        self.canvas.bosses_drawn.append((n or 99, actions, (cx - size, cy - size, cx + size, cy + size)))
        label = "%s %s" % (n or "?", spot.get("name") or "?")
        if label not in self.labels:
            self.labels.append(label)

    def bind_marker(self, tag, name, boss, alt=False):
        tab, canvas, entry, planning = self.tab, self.canvas, self.entry, self.planning

        def enter(event):
            canvas.configure(cursor="hand2")
            lines = [name or "?"]
            if alt:
                lines.append("Another spot where this boss can appear")
            if boss and boss.get("level"):
                lines.append("Level %s" % boss["level"])
            if boss:
                people = {who for item in boss["loot"] for who, _ in tab.loot.gains_for(entry, item["id"])}
                if people:
                    lines.append("Upgrades here for " + ", ".join(sorted(people)))
            tab.app.tooltip.show(event, lines)

        def leave(_event):
            canvas.configure(cursor="")
            tab.app.tooltip.hide()

        def select(_event):
            tab.strategy.pick_boss_from_map(name, planning)

        for event, action in (("<Button-1>", select), ("<Enter>", enter), ("<Leave>", leave)):
            handle = canvas.tag_bind(tag, event, action)
            canvas.boss_bindings.append((tag, event, handle))
        return select, enter

    def legend(self):
        floor_info = (
            self.journal.floors(self.entry["name"])[self.floor - 1]
            if 1 <= self.floor <= len(self.journal.floors(self.entry["name"]))
            else {}
        )
        if floor_info.get("atlas"):
            # The numbers are drawn on the Atlas picture itself: name them.
            self.labels = [
                f"{label} {name}".strip()
                for label, name in journal.atlas_rows(floor_info.get("legend") or [])
            ]
            self.tab.routes.dj_legend.configure(text=journal.ATLAS_CREDIT + "\n" + "   ".join(self.labels))
        else:
            self.tab.routes.dj_legend.configure(
                text="   ".join(
                    sorted(
                        self.labels,
                        key=lambda t: (
                            not t.split()[0].isdigit(),
                            int(t.split()[0]) if t.split()[0].isdigit() else 0,
                        ),
                    )
                )
            )

    def route_note(self):
        hint = self.mismatch if not self.personal else ""
        self.tab.routes.dj_map_note.configure(text=(self.route_description() + " " + hint).strip())
        self.tab.routes.dj_reset.state(["!disabled"] if self.personal and self.own else ["disabled"])

    def route_description(self):
        if "route" not in self.enabled:
            return "Route hidden · enable it in Layers."
        if self.use_authored:
            return "Journal route" if self.authored else "No authored path on this floor."
        if self.recommended:
            suffix = "" if self.stops else " · No route on this floor"
            return "Recommended · " + self.recommended["header"]["author"] + suffix
        if self.personal:
            return self.personal_description()
        if self.source == "own":
            if self.empty_picture:
                return "Draw your route. Tick Draw my own route."
            return "Select a personal route or choose New route."
        if self.source == "game":
            if not self.markers:
                return "No matching Journal floor for suggested stops. Choose New route to draw."
            if len(self.journal.stops(self.entry["name"], self.floor)) < 2:
                return "Fewer than two suggested stops on this floor. Choose New route to draw."
        return self.estimate_description()

    def personal_description(self):
        editing = self.tab.routes.dj_edit.get()
        if not self.stops:
            return "Click the map to begin." if editing else "No drawn stops on this floor."
        text = "Your route (%s)." % plural(len(self.own or ()), "stop")
        if editing:
            text += "  Click to add a stop, right-click to take the last off."
        return text

    def estimate_description(self):
        name = self.entry["name"]
        if not self.legs:
            if self.image and (name, self.floor, self.source) not in self.journal._routes:
                return "Tracing suggested route…"
            return "No suggested route on this floor."
        if name == routeorder.SITE and self.package and self.legs:
            return "Estimated loop using the recommended walk."
        if name == routeorder.SITE and routeorder.recorded(
            name, self.source, self.floor, self.journal.stops(name, self.floor)
        ):
            return "Estimated loop using recorded turns."
        suffix = ". Dashed lines mark untraced legs" if any(not ok for _, ok in self.legs) else ""
        return "Suggested route, traced from the picture%s." % suffix
