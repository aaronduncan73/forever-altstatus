"""Zone maps for the ZonesTab controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
from forever_app.maps.worldview import WorldView
from forever_app.maps.outdoorview import OutdoorRequest
from forever_app.maps import gamemaps, gathering, maplayers, mapview, outdoor
from forever_app.program import background, errlog
from forever_app.saved import addonsource
from forever_app.window import theme
import tkinter as tk
from forever_app.maps import travel
from forever_app.window import widgets
from forever_altstatus.journeys.book import Named
from tkinter import ttk
from forever_app.program import ownfiles

from forever_app.equipment import gearplan

if TYPE_CHECKING:
    from collections.abc import Callable
    from forever_app.start.appcore import App
    from typing import Any


class ZoneMaps:
    """ZonesTab operations on the same window-owned state."""

    # What the Zones tab has, and this uses.
    app: App
    game_addons: str | None
    walking: Any
    map_worker: Any
    unchecked: Any
    edge_of: Callable
    saved_route: Callable
    explain_closed: Callable

    def map_task(self, work, finished, visit=None):
        """Serialise cache maintenance with picture reads and writes.

        Work for a visit is dropped once that visit ends: unstarted work never runs
        and a late result is never delivered."""
        def run():
            if visit is not None and visit.ended:
                return None
            try:
                with background.at_work():
                    return work()
            except Exception:
                errlog.note()
                return None

        future = self.map_worker.submit(run)
        if visit is not None:
            visit.on_end(future.cancel)

        def check():
            if visit is not None and visit.ended:
                return
            if future.done():
                result = future.result()
                if visit is None or visit.active():
                    finished(result)
            else:
                self.app.callbacks.after(25, check)
        self.app.callbacks.after(25, check)

    def request_map(self, work, finished, visit=None):
        self.map_task(lambda: work(gamemaps.local(self.game_addons, ownfiles.HERE)), finished, visit)

    def up_to(self, continent, who):
        stack = self.app.panel.nav["stack"]
        if len(stack) > 1 and stack[-2][0][:2] == ("world", continent):
            self.app.panel.drawer_back()
        else:
            self.open_world(continent, who)

    def chart_characters(self, enabled):
        if "characters" not in enabled:
            return ()
        from pathlib import Path
        addons = Path(self.game_addons) if self.game_addons else None
        om = travel.OpenMap(addons)
        pins = []
        plan = self.app.reference.plan
        zones = plan.zones if plan else {}
        for name in self.app.who.visible():
            row = self.app.by_name[name]

            def estimate():
                place = self.app.routes.where_is(name)
                if place:
                    zone, x, y = place[:3]
                    mid = outdoor.zone_id(zones.get(zone))
                    if mid and x is not None and y is not None:
                        return travel.to_world(mid, x / 100, y / 100)
                return om.find(row["zone"]) or om.find(row.get("parent_zone") or row.get("bind"))

            def entrance(instance):
                doors = outdoor.entrances(self.app.dungeons_tab.book.the_journal(), addons, instance)
                if doors:
                    mid, (x, y, _), _source = doors[0]
                    return travel.to_world(mid, x, y)
                origin = self.app.routes.recorded_origin(name)
                if origin:
                    zone, x, y = origin[0]
                    mid = outdoor.zone_id(zones.get(zone))
                    return travel.to_world(mid, x / 100, y / 100)
                return next((spot for title, spot, *_ in om.instances
                             if addonsource.same_place(title, instance)), None)

            pin = maplayers.character(name, row, self.app.positions.get(name), entrance, estimate)
            if pin:
                pins.append(pin)
        return tuple(pins)

    def map_bar(self, parent, action):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=2)
        button = widgets.map_button(bar, "Enlarge map", action, width=0)
        button.pack(side="left")
        label = ttk.Label(bar, text="", foreground=theme.GOLD, width=14, anchor="e")
        label.pack(side="right")
        label.button = button
        return label

    def floor_bar_controls(self, parent, canvas):
        """The row above a dungeon's floor, for whoever puts more in it."""
        def enlarge():
            image = canvas.floor_image
            if image is None or not canvas.floor_box:
                return
            self.app.tooltip.hide()
            scene = mapview.floor_scene(canvas, canvas.floor_box)
            mapview.LargeMap(self.app.root, canvas.floor_title, lambda done, _visit: done((image, (0, 0, 1, 1))),
                             scene, "Floor %")

        canvas.floor_box = canvas.floor_image = None
        canvas.coords_label = self.map_bar(parent, enlarge)
        canvas.coords_label.button.state(["disabled"])
        mapview.track(canvas, canvas.coords_label,
                      lambda x, y: mapview.coordinates(x, y, canvas.floor_box))
        return canvas.coords_label.master

    def map_controls(self, parent, kind, redraw, resources=None, beside=False):
        button = ttk.Menubutton(parent, text="Layers")
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        options = button.options = {}

        def toggle(key):
            value = options[key].get()
            maplayers.set_layer(self.app.settings, kind, key, value)
            if kind == "instance" and key == "route" and not value:
                self.app.dungeons_tab.routes.stop_route_edit()
            self.app.saving.persist_settings()
            redraw()

        def sync():
            enabled = maplayers.layers(self.app.settings, kind)
            for key, var in options.items():
                var.set(key in enabled)

        def filter_menu():
            sub = tk.Menu(menu, tearoff=False)
            button.filters = {}

            def apply(auto=False):
                selected = None if auto else [k for k, var in button.filters.items() if var.get()]
                gathering.choose(self.app.settings, kind, selected)
                maplayers.set_layer(self.app.settings, kind, "gathering", True)
                self.app.saving.persist_settings()
                redraw()

            for k in gathering.available(self.app.loaded.get("gathering", {})):
                var = button.filters[k] = tk.BooleanVar(master=button, value=k in resources)
                sub.add_checkbutton(label=gathering.FILTERS[k], variable=var, command=apply)
            sub.add_separator()
            sub.add_command(label="Use character professions", command=lambda: apply(True))
            menu.add_cascade(label="    Gathering types", menu=sub)

        menu.configure(postcommand=sync)
        for key in maplayers.KINDS[kind]:
            options[key] = tk.BooleanVar(master=button)
            menu.add_checkbutton(label=maplayers.LABELS[key], variable=options[key],
                                 command=lambda k=key: toggle(k))
            if key == "gathering" and resources is not None:
                filter_menu()
        sync()
        if beside:
            button.pack(side="left", padx=6, pady=2)
        else:
            button.pack(anchor="w", pady=2)

    def open_world(self, continent=None, who=None):
        return WorldView(self).run(continent, who)

    def open_outdoor(self, zone=None, instance=None, who=None, pick=None, *, follow=None, stop=None):
        return OutdoorRequest(self).run(zone, instance, who, pick, follow=follow, stop=stop)

    def map_style(self):
        return gamemaps.outdoor_style(self.app.settings)

    def set_map_style(self, style):
        self.app.settings["map_style"] = style
        self.app.saving.persist_settings()

    def apply_map_prefer(self, j):
        """Tell the journal which dungeon map source to show first."""
        j.prefer = gamemaps.PREFERENCES.get(gamemaps.preference(self.app.settings, j.installed),
                                            gamemaps.PREFERENCES["journal"])

    def set_map_prefer(self, value):
        self.app.settings["map_prefer"] = value
        self.app.saving.persist_settings()
        self.app.dungeons_tab.routes.reset_floor_source()

    def terrain_ready(self, addons):
        from forever_app.maps import outdoor
        return outdoor.terrain_available(addons)

    def known_fp(self, om, who):
        """The flight point IDs `who` has learned (companion addon), or None
        when none are recorded, which plans treat as all known."""
        record = self.app.taxi.get(who) if who else None
        return om.known_ids(record[0]) if record and om else None

    def quickest_entrance(self, om, addons, row, start, found, known=None):
        """The index of the entrance `who` reaches soonest (0 when unknown)."""
        from forever_app.maps import travel
        if not om:
            return 0
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        if start is None:
            return 0
        nets = self.walking(addons, row)
        best, best_time = 0, None
        for i, (map_id, spot, _source) in enumerate(found):
            try:
                goal = travel.to_world(map_id, spot[0], spot[1])
                plan = travel.plan(om, start, goal, side, row.get("level") or 1, nets, "",
                                   known=known, character=row)
            except Exception:
                errlog.note()
                plan = None
            if plan and (best_time is None or plan["seconds"] < best_time):
                best, best_time = i, plan["seconds"]
        return best

    def journey_position(self, who):
        from forever_app.maps import travel
        place = self.app.routes.where_is(who)
        plan = self.app.reference.plan
        if place and place[1] is not None and plan is not None:
            map_id = self.outdoor_zone_id(plan.zones.get(place[0], ""))
            return travel.to_world(map_id, place[1] / 100, place[2] / 100) if map_id else None
        return None

    def journey_start(self, om, row, start):
        start_label = (om.place_name(start) or self.outdoor_name(start)) if start else ""
        if start is None and row.get("zone"):
            start_label = row["zone"]
            # An inn isn't on any map: the zone around it is near enough to choose a trainer by.
            for name in (row["zone"], row.get("parent_zone")):
                start = om.find(name)
                if start:
                    start_label = name
                    break
        return start, start_label

    def outdoor_journey(self, om, addons, who, goal, instance, parts, row, origin):
        """Add the way for `who` to reach goal to parts; returns (journey, side).
        `instance` is its name, or a saved journey that ends there."""
        from forever_app.maps import travel
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        key = who, goal
        named = instance if isinstance(instance, Named) else None
        nets = self.walking(addons, row, key, named)
        start, start_label = origin
        faction = "Horde" if side == 2 else "Alliance"
        parts.append(("\nGetting there: %s (%s, level %s)\n" % (who, faction, level), "head"))
        known = self.known_fp(om, who)

        def plan(begin, end, character=row):
            return travel.plan(om, begin, end, side, level, nets, start_label or "where you are",
                               known=known, character=character)

        parts.extend(self.unchecked(row, named))
        end = self.edge_of(nets, key, goal, side)
        journey = (self.saved_route(om, named, start, plan, nets, side, travel.ground_speed(om, row, level))
                   if named else plan(start, end))
        if journey is None:
            parts.append(("No route found from %s.\n" % (start_label or "where they logged out"), None))
            parts.extend(self.explain_closed(nets, key, named.start if named else start, goal, side))
            return None, side
        if end != goal:
            parts.append(("Stops at the edge of the closed area around the destination.\n", "sub"))
        shown = journey
        if not named and any(leg.get("cooldown") for leg in journey["legs"]):
            # No live cooldown information. Keep a usable alternative.
            alternative = plan(start, end, dict(row, used={8690, 556, 23442, 23453}))
        else:
            alternative = None
        for route in (journey, alternative):
            if route is None:
                continue
            if route is alternative:
                parts.append(("If that is on cooldown:\n", "sub"))
            lines = travel.describe(om, route, named.name if named else instance)
            for i, line in enumerate(lines, 1):
                changes = route is journey and i == len(lines)      # editing the walk rewrites it
                parts.append(("%d. %s\n" % (i, line), "last_walk" if changes else None))
            parts.append(("Total %s.\n" % travel.minutes(route["seconds"]),
                          "journey_total" if route is journey else None))
        source = "recorded abilities" if row.get("known_spells") is not None and om.travel else "level estimate"
        mount = "%.1f yd/s (%s)" % (journey["speed"], source)
        if known is None:
            flights = ("Assumes every %s flight point is known (open a flight master's map "
                       "once with the companion addon to record %s's)" % (faction, who))
        else:
            flights = "Uses the %d flight points %s has learned" % (len(known), who)
        if any(leg["kind"] == "fly" for leg in journey["legs"]):
            flights += {True: ", faster with Frequent Flier", False: "",
                        None: ". Frequent Flier isn't recorded, so flights are timed without it"}[row.get("flier")]
        parts.append(("Starts from %s. %s; ground speed "
                      "is %s. Times are approximate.\n" % (self.app.routes.origin_label(who, f"where {who} last logged out or quested"),
                                                   flights, mount), "dim"))
        return shown, side

    def outdoor_zone_id(self, name):
        from forever_app.maps import outdoor
        return outdoor.zone_id(name or "")

    def outdoor_name(self, spot):
        from forever_app.maps import outdoor, zoneborders
        zid = zoneborders.zone_of(spot)
        return outdoor.ZONES[zid][0] if zid else ""
