"""Hazards and saved journeys for the outdoor maps of one window (a part of ZonesTab)."""
from __future__ import annotations
from typing import TYPE_CHECKING
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
import shutil

from forever_app.equipment import gearplan
from forever_app.maps import bundledjourneys, creatures, outdoor, travel, walknet, zoneborders
from forever_app.program import errlog, ownfiles, safefile
from forever_altstatus.journeys import book, edits
from forever_altstatus.journeys.hazards import BLOCK, Guard
from forever_ui.hazard_edit import HazardEdit
from forever_ui.saved_journeys import SavedJourneys, SaveJourney

if TYPE_CHECKING:
    from collections.abc import Callable
    from forever_app.start.appcore import App
    from typing import Any

HERE = 60           # yards from a saved journey's start that count as being there
SAVED = "Saved journey"


def read(path):
    data = safefile.read_object(Path(path))
    book.parse(data)
    return data


def load(folder):
    """The stored book. A file that can't be read is set aside, never saved over."""
    path = Path(folder) / book.FILE
    try:
        return book.parse(safefile.read_json(path, read))
    except FileNotFoundError:
        return book.Book()
    except (OSError, ValueError, RecursionError):
        errlog.note()
        try:
            shutil.copy2(path, path.with_suffix(".damaged.json"))
        except OSError:
            errlog.note()
        return book.Book()


@dataclass(frozen=True)
class Allowed:
    """Exceptions the player chose for one trip, until the program closes."""
    leaving: frozenset = frozenset()
    edge: bool = False


class MapRules:
    """Uses the tab's app, open_outdoor and walk_changes."""

    # What the zone maps has, and this uses.
    app: App
    outdoor_name: Any
    zone_picked: Callable
    walk_changes: Any
    open_outdoor: Callable

    def load_rules(self):
        self.book = load(ownfiles.HERE)
        self.allowed = {}           # (character, destination) -> Allowed
        self.hazards_open = False
        self.hazard_view = None     # (message, scroll position, Large map view) while a map is drawn again
        self.app.commands.add("saved-journeys", "Saved journeys", self.open_journeys,
                              aliases=("named journeys", "saved routes", "walks"))
        self.app.commands.add("share-journeys", "Share journeys and hazards", self.share_journeys,
                              aliases=("export journeys", "send a route"))
        self.app.commands.add("import-journeys", "Import journeys and hazards", self.import_journeys,
                              aliases=("shared journeys",))

        self.app.commands.add("recorded-walks", "Recorded walks", self.open_walks,
                              aliases=("record a walk", "new paths"))

    # ---- your own records, and the ones that come with the program

    def shown(self, kind):
        """Your own, then what comes with the program. Yours takes the place of one with the same ID."""
        mine = getattr(self.book, kind)
        ids, off = {item.id for item in mine}, self.app.settings.get("journeys_off", ())
        return (*mine, *(replace(item, on=item.id not in off) for item in getattr(bundledjourneys.load(), kind)
                         if item.id not in ids))

    def given(self, kind, id):
        """Whether this one comes with the program, so it can be switched off but not changed."""
        return all(item.id != id for item in getattr(self.book, kind))

    def switch(self, kind, item):
        if not self.given(kind, item.id):
            self.keep_book(self.book.put(kind, replace(item, on=not item.on)))
            return
        off = set(self.app.settings.get("journeys_off", ())) ^ {item.id}
        self.app.settings["journeys_off"] = sorted(off)
        self.app.saving.persist_settings()

    def keep_book(self, changed):
        self.book = changed
        return self.app.saving.persist("hazards and journeys", book.document(changed),
                                lambda data: safefile.write_json(Path(ownfiles.HERE) / book.FILE, data, read))

    # ---- planning, also used on the map worker

    def guards(self, level, key=None, rules=None):
        """{continent: Guard} for a character of this level. `rules` replaces today's hazards."""
        rules = self.book.hazards if rules is None else rules
        found = {}
        for rule in rules:
            if rule.state(level)[0]:
                found.setdefault(rule.continent, []).append(rule)
        leaving = self.allowed.get(key, Allowed()).leaving
        return {c: Guard(tuple(some), leaving & {r.id for r in some}) for c, some in found.items()}

    def walking(self, addons, row, key=None, named=None, extra=()):
        """The walking networks with the walked paths, under the hazards that apply to this trip, for a character of this level."""
        level, race = row.get("level"), row.get("race")
        guards = self.guards(level, key, named.rules if named else None)
        paths = (*(p for p in self.shown("paths") if p.on), *extra)
        side = 2 if race in gearplan.HORDE_RACES else 1 if race else 3
        return creatures.wary(walknet.guarded(travel.walknets(addons, paths), guards), side, level)

    def edge_of(self, nets, key, goal, side):
        """Where to stop beside a closed destination, when the player chose that."""
        net = nets.get(goal[0])
        if not self.allowed.get(key, Allowed()).edge or not getattr(net, "guard", None):
            return goal
        spot = edits.approach(net, side, goal[1:])
        return (goal[0], *spot) if spot else goal

    def unchecked(self, row, named=None):
        """Name the hazards that depend on a level nobody knows."""
        rules = named.rules if named and named.rules is not None else self.book.hazards
        names = [f"“{r.name}”" for r in rules if r.state(row.get("level"))[0] is None]
        if not names:
            return []
        return [("Level unknown, so these hazards were not checked: " + ", ".join(names) + ".\n", "low")]

    def explain_closed(self, nets, key, start, goal, side):
        """Why no way was found, and what the player can choose. Nothing is relaxed without that."""
        parts = []

        def closing(spot):
            guard = getattr(nets.get(spot[0]), "guard", None) if spot else None
            return guard.closing(spot[1:]) if guard else []

        for rule in closing(start):
            parts += [(f"The start is inside “{rule.name}”, marked Do not cross. ", None),
                      ("Allow walking out of it this time\n", "link", ("call", partial(self.allow, key, rule.id)))]
        for rule in closing(goal):
            parts += [(f"The destination is inside “{rule.name}”, marked Do not cross. ", None),
                      ("Go to its edge instead\n", "link", ("call", partial(self.allow, key)))]
        if not parts and start and start[0] == goal[0] and getattr(nets.get(goal[0]), "guard", None):
            net = nets[goal[0]]
            free = net.free.route(side, start[1:], goal[1:])
            names = [f"“{r.name}”" for r in net.guard.met(free[1]) if r.strength == BLOCK] if free else ()
            if names:
                parts.append((f"The way on foot is closed by {' and '.join(names)}. "
                              "Open Hazards below the map to change or switch off a rule.\n", None))
        return parts

    def allow(self, key, leaving=None):
        old = self.allowed.get(key, Allowed())
        self.allowed[key] = (replace(old, edge=True) if leaving is None else
                             replace(old, leaving=old.leaving | {leaving}))
        self.reopen()

    def reopen(self):
        """Draw the current drawer page again."""
        stack = self.app.panel.nav["stack"]
        if stack:
            stack.pop().reopen()

    # ---- hazards on the map

    def hazard_edit(self, bounds, level, visit, text):
        """The rules on one map. `bounds` is the ground its picture shows."""
        continent, south, east, north, west = bounds
        shown = [r for r in self.book.hazards if r.continent == continent and r.near((south, east), (north, west))]

        def changed(field):
            def store(rule):
                self.keep_book(self.book.put("hazards", rule) if field == "save" else
                               self.book.drop("hazards", rule.id))
                self.app.callbacks.after(1, redraw)
            return store

        def redraw():
            if visit.active():
                large = getattr(self.app.root, "_large_map", None)
                self.hazard_view = edit.message, text.yview()[0], large and large.view()
                self.reopen()

        edit = HazardEdit(continent, shown, level, changed("save"), changed("delete"))
        if self.hazard_view:
            edit.message = self.hazard_view[0]
        return edit

    # ---- saved journeys

    def named(self, id):
        return next((j for j in self.shown("journeys") if j.id == id), None)

    def open_journeys(self):
        return SavedJourneys(self.app.layout.child_window(SAVED + "s"), self)

    def open_walks(self):
        from forever_app.maps import recordedwalks
        return recordedwalks.show(self)

    def share_journeys(self):
        from forever_app.maps import journeyshare
        return journeyshare.share(self)

    def import_journeys(self):
        from forever_app.maps import journeyshare
        return journeyshare.bring(self)

    def save_journey(self, walk, end_name, id=None):
        """Ask for a name, then keep the walk that is on the map now."""
        leg = walk.editor.walk
        start = tuple(leg["start"])
        fresh = book.Named(book.new_id(), end_name[:80], start, tuple(leg["end"]),
                           (leg["from"] or self.outdoor_name(start))[:120], end_name[:120],
                           walk.plan.trip.points, walk.plan.trip.roads)
        old = self.named(id) if id else None
        rules = tuple(r for r in self.book.hazards if r.continent == start[0] and r.on)
        return SaveJourney(self.app.layout.child_window("Save journey"), fresh, old, rules, self.store_journey)

    def store_journey(self, named):
        self.keep_book(self.book.put("journeys", named))

    def drop_journey(self, id):
        self.keep_book(self.book.drop("journeys", id))

    def show_journey(self, named):
        """Open the map of a saved journey for the character in use. The saved one stays as it is."""
        who = self.app.who.current_character() or self.zone_picked()
        mid = zoneborders.zone_of(named.end)
        if not mid:
            return
        x, y = travel.to_zone(mid, *named.end)
        self.walk_changes[who, named.end] = (named.start, named.end), named.trip
        self.app.panel.nav["stack"].clear()
        self.open_outdoor(outdoor.ZONES[mid][0], who=who,
                          stop=(round(x*100, 2), round(y*100, 2), None, named.name, SAVED, named.id))

    def saved_route(self, om, named, start, plan, nets, side, speed):
        """The way to a saved journey's start, then its walk. None when the walk is closed."""
        net = nets.get(named.start[0])
        found = net and net.route(side, named.start[1:], named.end[1:])
        if not found:
            return None
        there = named.start_name or om.place_name(named.start)
        walk = dict(kind="walk", src=("a", 0), dst="G", start=named.start, end=named.end, yards=found[0],
                    path=found[1], seconds=found[0]/speed, to=named.name, **{"from": there})
        before = None
        if start and travel.yards(start, named.start) + 1e6*(start[0] != named.start[0]) > HERE:
            before = plan(start, named.start)
            if before is None:
                return None
        legs = list(before["legs"]) if before else []
        if legs and legs[-1]["dst"] == "G":         # only the saved walk ends at the destination
            legs[-1] = dict(legs[-1], to=there, dst=("a", 0))
        return dict(legs=[*legs, walk], seconds=sum(leg["seconds"] for leg in (*legs, walk)), speed=speed,
                    kinds=before["kinds"] if before else {})
