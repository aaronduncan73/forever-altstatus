"""The zone map's page. Each visit keeps its own callbacks."""
from dataclasses import replace
from pathlib import Path
from forever_app.dungeons import instanceref, journal
from forever_app.maps import exploration, gamemaps, gathering, maplayers, maprules, mapview, outdoor
from forever_app.program import errlog
import tkinter as tk
from forever_app.maps import travel, zoneart
from forever_app.window.theme import dense
from forever_app.quests import voidquest
from forever_altstatus.journeys import edits
from forever_altstatus.maps.request import ZoneRequest
from forever_ui.hazard_edit import HazardLayer, HazardPanel
from forever_ui.route_edit import Layers, WalkBar, WalkEdit, WalkLayer
from tkinter import ttk
from forever_app.program import ownfiles

from forever_app.equipment import gearplan


class OutdoorRequest:
    """Resolve the selected location and discard results after navigating away."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, zone=None, instance=None, who=None, pick=None, *, follow=None, stop=None):
        self.zone = zone
        self.instance = instance
        self.who = who
        self.pick = pick
        self.follow = follow
        self.stop = stop

        self.addons = Path(self.tab.game_addons) if self.tab.game_addons else None
        self.title = self.instance or self.zone
        if not self.title:
            return
        if self.instance:
            self.who = self.who or self.tab.app.dungeons_tab.index.instance_owner() or None
            if self.who not in self.tab.app.by_name:
                self.who = None
        map_key = ("outdoor", self.zone, self.instance, self.who, self.pick)
        if self.stop:
            map_key += (self.stop[3] if len(self.stop) > 3 else "quest", *self.stop[:2])
        if self.follow:
            map_key += (self.follow,)
            previous = self.tab.map_follow.top(self.follow)
            if previous and previous[0] != map_key:
                self.tab.app.panel.nav["stack"].pop()  # the whole list visit occupies one Back step
        suffix = " — entrance map" if self.instance else " — outdoor map"
        self.text = self.tab.app.panel.detail_window(map_key, self.title + suffix,
                             lambda: self.tab.open_outdoor(self.zone, self.instance, self.who, self.pick, follow=self.follow, stop=self.stop))
        if self.text is None:
            return
        self.visit = self.tab.app.panel.nav["visit"]
        self.visit.on_end(lambda: setattr(self.text, "outdoor_photo", None))
        self.text.update_idletasks()
        self.width = min(dense(720), max(dense(240), self.text.winfo_width() - dense(35)))
        self.preference = (self.tab.app.dungeons_tab.book.notes().get(self.instance) or {}).get("entrance_source") if self.instance else None

        self.tab.app.panel.rich_text(self.text, [(self.title + "\n", "head"), ("Loading map…", "dim")])
        if self.instance:
            self.tab.map_task(self.lookup, self.ready, self.visit)
        else:
            self.ready(None)

    def active(self):
        return self.visit.active()

    @property
    def named(self):
        """The saved journey this map is for, if any."""
        return self.tab.named(self.stop[5]) if self.stop and len(self.stop) > 5 else None

    def display(self, body, available, selected="outdoor"):
        """Insert the source choice once, below the title, on the Tk thread."""
        self.tab.app.panel.rich_text(self.text, body)
        if not available:
            return
        options = journal.ENTRANCE_SOURCES
        picker = ttk.Combobox(self.text, state="readonly", width=18,
                              values=[label for _, label in options])
        picker.current(next(i for i, (value, _) in enumerate(options) if value == selected))

        def switch(_event):
            if not self.active():
                return
            source = options[picker.current()][0]
            if source == selected and source == (self.preference or "outdoor"):
                return
            journal.set_entrance_source(self.tab.app.dungeons_tab.book.note_entry(self.instance), source)
            self.tab.app.dungeons_tab.book.save_notes_soon()
            self.tab.app.panel.nav["stack"].pop()
            self.tab.open_outdoor(self.zone, self.instance, self.who, self.pick, follow=self.follow)

        picker.bind("<<ComboboxSelected>>", switch)
        self.tab.app.panel.keep_widget(picker)
        self.text.configure(state="normal")
        self.text.insert("2.0", "Map source  \n")
        self.text.window_create("2.end", window=picker, pady=dense(4))
        self.text.configure(state="disabled")

    def ready(self, result):
        if not self.active():
            return
        available, sheet = result or (False, None)
        if sheet:
            from PIL import ImageTk
            image, legend = sheet
            body = [(self.instance + "\n", "head"), (journal.ATLAS_CREDIT + "\n", "dim"),
                    ("\n", None), ("Entrance legend\n", "sub")]
            for label, name in legend:
                body.extend([((str(label) if label else "·") + "   ", "sub"), (name + "\n", None)])
            self.display(body, True, "atlas")
            self.text.tag_remove("hang", "1.0", "end")
            self.text.outdoor_photo = ImageTk.PhotoImage(image, master=self.text)
            self.text.configure(state="normal")
            panel = ttk.Frame(self.text)
            self.tab.app.panel.keep_widget(panel)
            picture = tk.Label(panel, image=self.text.outdoor_photo, bd=0, highlightthickness=0)
            picture.pack()

            def load(done, visit):
                def original():
                    found = journal.atlas_maps(self.instance, entrance=True)[0]
                    return journal.open_floor(journal.atlas_floor(*found))
                self.tab.map_task(original, lambda img: done((img, (0, 0, 1, 1)) if img else None), visit)

            coords = self.tab.map_bar(panel, lambda: mapview.LargeMap(self.tab.app.root, self.instance, load, unit="Diagram %"))
            mapview.track(picture, coords, lambda x, y: mapview.coordinates(
                x, y, (0, 0, image.width, image.height)))
            self.text.window_create("4.0", window=panel)
            self.text.configure(state="disabled")
            self.text.yview_moveto(0)
            return
        # Snapshot account state before computing positions on the worker.
        self.row = row = self.tab.app.routes.traveller(self.who, self.tab.app.by_name.get(self.who) or {})
        note_spot = self.stop and len(self.stop) > 4 and self.stop[4] in (
            "Quest notes", "Quest destination", maprules.SAVED)
        route_to = self.who and (self.instance or note_spot)
        start = self.tab.journey_position(self.who) if route_to else None
        j = self.tab.app.dungeons_tab.book.the_journal() if self.instance else None
        # Whose flight points to show: the instance's character, else the
        # one picked in the Zones tab.
        fp_who = self.who if self.who in self.tab.app.by_name else (self.tab.app.who.current_character() or self.tab.zone_picked())
        fp_row = dict(self.tab.app.by_name.get(fp_who) or {})

        def prepare():
            om = travel.OpenMap(self.addons)
            found = outdoor.entrances(j, self.addons, self.instance) if self.instance else []
            index = self.pick
            origin = self.tab.journey_start(om, row, start) if route_to else (None, "")
            known = self.tab.known_fp(om, fp_who)
            if index is None and len(found) > 1 and self.who:
                index = self.tab.quickest_entrance(om, self.addons, row, origin[0], found, known)
            index = index if index is not None and 0 <= index < len(found) else 0
            mid, spot, source = found[index] if found else (outdoor.zone_id(self.zone), None, "")
            others = [(i, f) for i, f in enumerate(found) if i != index]
            goal = travel.to_world(mid, spot[0], spot[1]) if spot else None
            directions = []
            journey, side = None, 3
            if self.stop and mid:
                x, y, journey = self.stop[:3]
                spot = (x / 100, y / 100, self.stop[3] if len(self.stop) > 3 else "Quest stop")
                goal = self.named.end if self.named else travel.to_world(mid, spot[0], spot[1])
                side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
                if note_spot and self.who and om and goal:
                    journey, side = self.tab.outdoor_journey(om, self.addons, self.who, goal, self.named or spot[2],
                                                    directions, row, origin)
                elif journey:
                    dest = spot[2] if len(self.stop) > 3 else self.zone
                    directions = [(line + "\n", "directions")
                                  for line in travel.describe(om, journey, dest)]
            elif goal and self.who and om:
                try:
                    journey, side = self.tab.outdoor_journey(om, self.addons, self.who, goal, self.instance,
                                                    directions, row, origin)
                except Exception:
                    errlog.note()
            elif goal and not om:
                directions.append(("Flight points and boats are missing (data/openmap).\n", None))
            elif goal:
                directions.append(("\nChoose a character in the Character list for directions.\n",
                                   "dim"))
            if side == 3 and known is not None and fp_row:
                side = 2 if fp_row.get("race") in gearplan.HORDE_RACES else 1
            return (om, mid, spot, source, others, goal, directions, journey, side, index,
                    known, fp_who)

        def prepared(data):
            if not self.active():
                return
            if not data:
                self.display([(self.title + "\n", "head"), ("Outdoor map unavailable.\n", "dim")], available)
                return
            OutdoorView(self, available).run(data)

        self.tab.map_task(prepare, prepared, self.visit)

    def lookup(self):
        found = journal.atlas_maps(self.instance, entrance=True)
        if journal.entrance_source({"entrance_source": self.preference}, found) == "atlas":
            return True, journal.entrance_sheet(found[0], self.width)
        return bool(found), None

class OutdoorView:
    """Draw one outdoor result. A later visit has separate zoom and layer callbacks."""

    def __init__(self, request, available):
        self.request = request
        self.available = available
        self.tab = request.tab
        self.text = request.text
        self.zone = request.zone
        self.instance = request.instance
        self.who = request.who
        self.follow = request.follow
        self.addons = request.addons
        self.width = request.width
        self.stop = request.stop

    def display(self, body):
        self.request.display(body, self.available)

    def active(self):
        return self.request.active()

    def run(self, data):
        (self.om, self.map_id, self.spot, source, others, self.goal, directions, self.journey, self.side, self.pick,
         self.known, self.fp_who) = data
        self.zone_name = outdoor.ZONES.get(self.map_id, (self.zone or self.instance, None))[0]
        parent = self.zone if self.zone in outdoor.PARENT_MAPS else None
        self.parts = [(parent or self.zone_name, "head")]
        self.zone_links()
        self.parts.append(("\n", None))
        if self.request.preference == "atlas":
            self.parts.append(("Atlas entrance unavailable. Showing the outdoor view.\n", "dim"))
        if parent:
            self.parts.append((f"Showing {self.zone_name}. This quest area has no separate map.\n", "dim"))
        elif self.map_id not in outdoor.ZONES and (self.zone or self.spot):
            self.parts.append(("No outdoor map available for this location.\n", "dim"))
        if self.stop and self.spot:
            self.parts.append(("%s • %.1f, %.1f (approximate approach)\n" %
                          (self.spot[2], *self.stop[:2]), "dim"))
            if len(self.stop) > 3:
                credit = self.stop[4] if len(self.stop) > 4 else "Class trainer  ·  " + voidquest.CREDIT
                self.parts.append((credit + "\n", "dim"))
        elif self.spot:
            self.parts.append(("%s entrance • %.1f, %.1f (%s)\n" %
                          (self.instance, self.spot[0] * 100, self.spot[1] * 100, source), None))
        elif self.instance:
            self.parts.append(("No outdoor entrance coordinates found for this instance.\n", None))
        for i, (other_map, other_spot, other_source) in others:
            self.parts.append(("Also: %s %.1f, %.1f (%s)  " % (
                outdoor.ZONES.get(other_map, ("?",))[0], other_spot[0] * 100, other_spot[1] * 100,
                other_source), "dim"))
            self.parts.append(("show this one\n", "link", ("call", lambda i=i: (
                self.tab.app.panel.nav["stack"].pop() if self.tab.app.panel.nav["stack"] else None,
                self.tab.open_outdoor(self.zone, self.instance, self.who, i, follow=self.follow)))))
        self.parts.extend(directions)
        if self.map_id in outdoor.ZONES:
            self.parts.append(("Open interactive world map\n", "link", ("url", outdoor.web_map(self.map_id, self.spot))))
        self.style = self.tab.map_style()

        saved = self.tab.app.loaded.get("gathering", {})
        skills = self.tab.app.prof_rows.get(self.fp_who) if self.fp_who in self.tab.app.by_name else None
        self.kinds = gathering.selection(self.tab.app.settings, "outdoor", skills, gathering.available(saved))
        self.enabled = maplayers.layers(self.tab.app.settings, "outdoor", self.kinds)
        self.pins, self.unexplored = self.tab.chart_characters(self.enabled), self.left_to_explore()
        self.features = maplayers.notes(self.tab.app.panel.quest_book, self.map_id) if "notes" in self.enabled else ()
        if "gathering" in self.enabled:
            nodes = tuple(gathering.features(self.map_id, saved, skills, self.kinds))
            self.features += nodes
            span = gathering.ranges(self.map_id, saved, kinds=self.kinds)
            labels = ", ".join(label for key, label in gathering.FILTERS.items() if key in self.kinds)
            self.parts.append(((labels or "No types selected") + "\n", "dim"))
            self.parts.append((f"VoidGather · {len(nodes)} spots · {span or 'no known requirements'}\n", "sub"))
            if nodes:
                self.parts.append(((self.fp_who if self.fp_who in self.tab.app.by_name else "No character") + "   ", None))
                for key, label in (("red", "too low"), ("orange", "orange"), ("yellow", "yellow"),
                                   ("green", "green"), ("grey", "grey"), ("unknown", "unknown")):
                    self.text.tag_configure("g_" + key, foreground=gathering.COLOURS[key])
                    self.parts.append(("● " + label + "  ", "g_" + key))
                self.parts.append(("\n", None))
        self.target, self.walk = self.goal_layer(), self.walk_edit()

        if self.map_id not in outdoor.ZONES:
            self.display(self.parts)
            return
        request = self.map_request()
        if self.style == "game" and self.tab.game_addons:
            self.tab.app.panel.rich_text(self.text, self.parts + [("Loading game map…\n", "dim")])
            def map_loaded(image):
                if not self.active():
                    return
                if image is None:
                    self.fallback()
                else:
                    self.show(image, image.info.get("map_style") == "game")

            self.tab.request_map(lambda maps: self.render(request, maps), map_loaded, self.request.visit)
        else:
            self.fallback()

    def zone_links(self):
        """Up to the continent, and across to the zone's quests on the Zones tab."""
        from forever_app.maps import worldmap
        if self.map_id in outdoor.ZONES:
            continent = outdoor.ZONES[self.map_id][1][0]
            if continent not in worldmap.NAMES:
                continent = None
            self.parts.append(("   ↑ " + worldmap.NAMES.get(continent, "World map"), "link",
                          ("call", lambda: self.tab.up_to(continent, self.who or self.tab.zone_picked()))))
            who = self.who or self.tab.zone_picked()
            if self.map_id not in worldmap.CITIES:
                self.parts.append(("   Quests in this zone", "link", (
                    "call", lambda: self.tab.app.links.open_zone(self.zone_name, who))))

    def left_to_explore(self):
        """The areas to shade for the character shown, with a line that says how many are done."""
        who = self.fp_who
        if "unexplored" not in self.enabled or not self.om or who not in self.tab.app.by_name:
            return frozenset()
        left = exploration.unexplored(self.om, self.tab.app.routes.legacy_of(who), who)
        line = exploration.summary(self.om, self.map_id, left, who)
        if line:
            self.parts.append((line + "\n", "dim"))
        return left or frozenset()

    def walk_edit(self):
        """The walk to the destination, when it follows known paths and is drawn here."""
        walk = edits.last_walk(self.journey)
        if (walk is None or "route" not in self.enabled or self.map_id not in outdoor.ZONES
                or walk["end"][0] != outdoor.ZONES[self.map_id][1][0]):
            return None
        row = self.request.row
        net = self.tab.walking(self.addons, row, (self.who, self.goal), self.request.named).get(walk["end"][0])
        if net is None:
            return None
        visit = self.request.visit
        kept, key, ends = self.tab.walk_changes, (self.who, self.goal), (walk["start"], walk["end"])

        def keep(trip):
            kept[key] = ends, trip

        def submit(work, done):
            self.tab.map_task(work, done, visit)

        edit = WalkEdit(edits.Editor(self.journey, net, self.side), submit, visit.active, keep)
        edit.star = self.shows_goal()
        before, trip = kept.get(key, (None, None))
        if before == ends:              # a changed start or destination is another walk
            edit.restore(trip)
        return edit

    def retell(self):
        """Keep the written directions in step with the walk on the map."""
        if not self.active():
            return
        name = self.spot[2] if self.stop else self.instance
        journey = self.walk.plan.journey
        lines = travel.describe(self.om, journey, name)
        self.text.configure(state="normal")
        for tag, line in (("last_walk", f"{len(lines)}. {lines[-1]}"),
                          ("journey_total", f"Total {travel.minutes(journey['seconds'])}.")):
            found = self.text.tag_ranges(tag)
            if found:
                start, end = found[0], found[1]
                self.text.replace(start, f"{end} -1c", line, self.text.tag_names(start))
        self.text.configure(state="disabled")

    def picture(self, panel, image):
        """The map on a canvas, with the hazards and the walk over it."""
        self.hazards = None
        if "route" in self.enabled or self.tab.hazards_open:
            self.hazards = self.tab.hazard_edit(image.info["bounds"], self.request.row.get("level") if self.who else None,
                                                self.request.visit, self.text)
        canvas = tk.Canvas(panel, width=image.width, height=image.height, bd=0, highlightthickness=0)
        canvas.create_image(0, 0, anchor="nw", image=self.text.outdoor_photo)
        canvas.pack()
        place = image.info["bounds"], lambda: (0, 0, image.width, image.height)
        layer = Layers(self.hazards and HazardLayer(canvas, self.hazards, *place),
                       self.walk and WalkLayer(canvas, self.walk, *place))
        if not layer.layers:
            return canvas, None
        canvas.bind("<B1-Motion>", layer.drag)
        canvas.bind("<ButtonRelease-1>", layer.release)
        canvas.bind("<Escape>", lambda _: "break" if layer.cancel() else None)
        if self.walk:
            self.walk.listen(panel, self.retell)
        layer.draw()
        return canvas, layer

    def point(self, event, image, layer, redraw, click=False):
        """Characters and quest notes come first. The walk takes what is left."""
        app = self.tab.app
        adding = bool(layer and layer.busy)
        pin = None if adding else maplayers.hit(image, event.x, event.y)
        nearby = () if adding else maplayers.nearby(image, event.x, event.y)
        quest = next((item.quest for item in nearby if item.quest), None)
        door = None if adding or pin or quest else maplayers.entrance(image, event.x, event.y)
        walk = layer and not pin and not quest and not door and layer.hover(event.x, event.y)
        event.widget.configure(cursor="hand2" if pin or quest or door or walk else "arrow")
        if pin and click:
            app.who.choose_character(pin.name, follow=False)
            app.characters_tab.select_character_row(pin.name)
            redraw(pin.name)
        elif pin:
            app.tooltip.show(event, [pin.hint()])
        elif quest and click:
            app.tooltip.hide()
            app.panel.open_quest(quest)
        elif door and click:
            app.tooltip.hide()
            app.links.open_dungeon(*door, who=self.who)
        elif door:
            app.tooltip.show(event, [door[0], "Click to open the " + ("raid" if door[1] else "dungeon")])
        elif walk and click:
            app.tooltip.hide()
            layer.press(event)
        elif nearby:
            app.tooltip.show(event, list(dict.fromkeys(item.label for item in nearby)))
        else:
            app.tooltip.hide()

    def shows_goal(self):
        layer = self.goal_layer()
        return bool(self.goal and (not layer or layer in self.enabled))

    def goal_layer(self):
        """The layer that hides the goal's star, if any."""
        if self.stop and len(self.stop) > 4 and self.stop[4] == "Quest notes":
            return "notes"
        if self.instance:
            return "raids" if any(r[0] == self.instance for r in instanceref.RAIDS.values()) else "dungeons"
        return None

    def map_request(self):
        """Capture every drawing input on Tk. The worker sees only this value."""
        name = self.spot[2] if self.stop and self.spot else self.instance or ""
        return ZoneRequest(self.map_id, self.width, self.style, frozenset(self.enabled), self.goal, name,
                           self.target, self.journey, self.side,
                           None if self.known is None else frozenset(self.known), self.pins, tuple(self.features),
                           self.unexplored, trace=self.walk is None)

    def render(self, request, maps=None):
        return zoneart.draw(request, zoneart.Sources(self.addons, self.om, maps, self.tab.artwork))

    def show(self, image, ready):
        if not self.active():
            return
        if image is None:
            self.display(self.parts + [("No map could be drawn for this zone.\n", "dim")])
            return
        from PIL import ImageTk
        self.text.outdoor_photo = ImageTk.PhotoImage(image, master=self.text)
        actual = self.legend(image)

        for side, tag in enumerate(("fp_a", "fp_h", "fp_n"), 1):
            self.text.tag_configure(tag, foreground=travel.FACTION_COLOUR[side])
        self.text.configure(state="normal")
        self.text.insert("end", "Map style  ")
        styles = [("clean", "Clean (drawn)")]
        if self.tab.terrain_ready(self.addons):
            styles.append(("terrain", "Terrain (painted)"))
        picker = ttk.Combobox(self.text, state="readonly", width=21)

        def update_styles(available):
            if not self.active() or not picker.winfo_exists():
                return
            if available:
                styles.append(("game", "Game (in-game map)"))
            picker.configure(values=[label for _, label in styles])
            picker.current(next((i for i, (value, _) in enumerate(styles) if value == actual), 0))

        def restyle(_event=None):
            chosen = styles[picker.current()][0]
            if self.active() and (chosen != self.style or chosen != actual):
                self.tab.set_map_style(chosen)
                self.tab.app.panel.nav["stack"].pop()
                self.tab.open_outdoor(self.zone, self.instance, self.who, self.pick, follow=self.follow, stop=self.stop)

        update_styles(ready)
        picker.bind("<<ComboboxSelected>>", restyle)
        self.text.window_create("end", window=picker)
        self.text.insert("end", "\n")
        panel = ttk.Frame(self.text)
        self.tab.app.panel.keep_widgets((picker, panel))
        picture, layer = self.picture(panel, image)

        def redraw(person=self.who):
            if self.active():
                self.tab.app.tooltip.hide()
                self.tab.app.panel.nav["stack"].pop()
                self.tab.open_outdoor(self.zone, self.instance, person, self.pick, follow=self.follow, stop=self.stop)

        zone_bounds = outdoor.ZONES[self.map_id][1]

        def large(view=None):
            self.tab.app.tooltip.hide()
            request = self.map_request()

            def load(done, visit):
                def build():
                    maps = gamemaps.local(self.addons, ownfiles.HERE) if actual == "game" else None
                    # Redraw the original layers at source scale, not a stretched drawer bitmap.
                    bounds = image.info["bounds"]
                    span = (bounds[4] - bounds[2]) / (zone_bounds[4] - zone_bounds[2])
                    wide = min(3600, max(1800, round(1024 * span)))
                    result = self.render(replace(request, style=actual, width=wide), maps)
                    return mapview.framed(result, zone_bounds)
                self.tab.map_task(build, done, visit)
            mapview.LargeMap(self.tab.app.root, self.zone_name, load, walk=self.walk, hazards=self.hazards)
            if view:
                self.tab.app.root._large_map.resume(view)

        self.controls(panel, (picture, layer, image), redraw, large)
        self.tab.map_controls(panel, "outdoor", redraw, self.kinds)
        self.text.window_create("end", window=panel)
        self.text.configure(state="disabled")
        if self.style != "game" and self.tab.game_addons:
            self.tab.request_map(lambda maps: maps.available(self.map_id), update_styles,
                                 self.request.visit)
        self.resume(large)

    def controls(self, panel, shown, redraw, large):
        """What the mouse does on the picture, and the buttons below it."""
        picture, layer, image = shown
        coords = self.tab.map_bar(panel, large)
        normalised = mapview.zone_box(image.info["bounds"], outdoor.ZONES[self.map_id][1])
        mapview.track(picture, coords, lambda x, y: mapview.coordinates(
            x, y, (0, 0, image.width, image.height), normalised), lambda e: self.point(e, image, layer, redraw))
        picture.bind("<Leave>", lambda e: self.tab.app.tooltip.hide())
        picture.bind("<Button-1>", lambda e: self.point(e, image, layer, redraw, click=True))
        picture.bind("<MouseWheel>", lambda e: self.text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        if self.walk:
            WalkBar(panel, self.walk, save=self.save_journey).pack(fill="x", pady=2)
        if self.hazards:
            self.hazard_panel(panel, coords.button)

    def resume(self, large):
        """After a hazard was changed: the same place on the page, and Large map again if it was open."""
        if self.tab.hazard_view:
            (_, top, view), self.tab.hazard_view = self.tab.hazard_view, None
            self.text.update_idletasks()
            self.text.yview_moveto(top)
            if view:
                large(view)

    def save_journey(self):
        named = self.request.named
        self.tab.save_journey(self.walk, named.end_name if named else self.spot[2] if self.stop else self.instance,
                              named and named.id)

    def hazard_panel(self, panel, beside):
        """The list and form under the map, behind a button next to Large map."""
        box = HazardPanel(panel, self.hazards)

        def toggle(shown):
            self.tab.hazards_open = shown
            if shown:
                box.pack(fill="x", pady=2)
            else:
                self.hazards.cancel()
                box.pack_forget()

        ttk.Button(beside.master, text="Hazards", width=0,
                   command=lambda: toggle(not self.tab.hazards_open)).pack(side="left", padx=4)
        if self.tab.hazards_open:
            toggle(True)

    def fallback(self):
        self.tab.app.panel.rich_text(self.text, self.parts + [("Drawing map…\n", "dim")])
        request = self.map_request()
        if self.style == "game":
            request = replace(request, style="clean")
        self.tab.map_task(lambda: self.render(request), lambda image: self.show(image, False), self.request.visit)

    def legend(self, image):
        actual = image.info.get("map_style", "clean")
        caption = {"terrain": "Terrain from OpenMap", "game": "Game map from WoW Forever",
                   "clean": "Drawn from OpenMap's open map data"}[actual]
        if image.info.get("schematic"):
            caption = "Airship docks · zone coordinates (%) · no coastline data"
        if actual != self.style:
            caption += f" ({self.style.title()} unavailable, showing Clean)"
        legend = []
        if "flights" in self.enabled:
            legend += [("●", "fp_a"), ("●", "fp_h"), ("●", "fp_n"),
                       (" flight points (Alliance, Horde, both)  ", None)]
        for key, label in (("boats", "■ boats and zeppelins"), ("notes", "■ quest notes")):
            if key in self.enabled and (key != "notes" or any(f.quest for f in self.features)):
                legend.append((label + "  ", "fp_a" if key == "notes" else None))
        if {"dungeons", "raids"} & self.enabled:
            legend.append(("◆ instances (click to open)  ", None))
        if self.shows_goal():
            legend.append(("★ " + (self.spot[2] if self.stop and self.spot else "entrance") + "  ", None))
        if self.journey and "route" in self.enabled:
            legend.append(("cyan walk  ", None))
        if image.info.get("unknown_fp"):
            legend.append((f"○ unlearned by {self.fp_who}", None))
        self.display(self.parts + [(caption + " • north up\n", None)] + legend + [("\n", None)])
        return actual
