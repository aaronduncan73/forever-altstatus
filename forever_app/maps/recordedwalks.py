"""Recorded walks for one window's map tab: maps, comparison, and what is kept of them."""
from dataclasses import dataclass

from forever_app.equipment import gearplan
from forever_app.maps import journeyshare, travel
from forever_altstatus.journeys import recorded
from forever_altstatus.journeys.book import MOST, Named, new_id
from forever_altstatus.journeys.edits import Problem
from forever_altstatus.journeys.tracks import Track
from forever_ui.recorded_walks import RecordedWalks


DETAIL = 1500       # pixels across the zone, of which the window shows the part around the walk


@dataclass(frozen=True)
class Study:
    suggested: tuple | None     # (yards, path) the directions would take
    fresh: tuple                # the parts that follow no known path


def tracks(name, continent, lines):
    """One track for each new part of a walk, usable the way it was walked."""
    return tuple(Track(new_id(), (f"{name} ({n})" if len(lines) > 1 else name)[:80], continent, tuple(line))
                 for n, line in enumerate(lines, 1))


class Walks:
    """What the window needs from the map tab."""

    position = staticmethod(journeyshare.position)

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.who = self.app.who.current_character() or tab.zone_picked()
        self.row = dict(self.app.by_name.get(self.who) or {})

    def walks(self):
        return self.app.loaded.get("walks") or ()

    def side(self, walk):
        return walk.side or (2 if self.row.get("race") in gearplan.HORDE_RACES else 1 if self.row.get("race") else 3)

    def nets(self, extra=()):
        return self.tab.walking(self.tab.game_addons, self.row, extra=extra)

    def preview(self, stretch, finished, visit):
        ends = stretch.points[0], stretch.points[-1]
        item = Named("", "", (stretch.continent, *ends[0]), (stretch.continent, *ends[1]),
                     points=recorded.thin(stretch.points))
        journeyshare.Sharing(self.tab).preview(item, finished, visit, layers=frozenset(("zones",)), width=DETAIL)

    def study(self, walk, stretch, points, finished, visit):
        def work():
            net, side = self.nets().get(stretch.continent), self.side(walk)
            if net is None:
                return None
            return Study(net.route(side, points[0], points[-1]), tuple(recorded.new_ground(points, net, side)))
        self.tab.map_task(work, finished, visit)

    def save(self, name, walk, stretch, points, fresh, finished, visit):
        """Keep the walk as a journey whose directions follow it, together with its new paths."""
        added = tracks(name, stretch.continent, fresh)
        start, end = ((stretch.continent, *(round(v, 1) for v in points[i])) for i in (0, -1))

        def work():
            net = self.nets(added).get(stretch.continent)
            if net is None:
                return None
            try:
                stops, _ = recorded.follow((start[1:], *points[1:-1], end[1:]), net, self.side(walk))
            except Problem as problem:
                return problem
            om = travel.OpenMap(self.tab.game_addons)
            names = [(om.place_name(spot) or self.tab.outdoor_name(spot) or "")[:120] for spot in (start, end)]
            return Named(new_id(), name[:80], start, end, *names, points=stops, walked=True)

        def ready(result):
            if isinstance(result, Named):
                try:
                    self.keep(added, result)
                except Problem as problem:
                    result = problem
            finished(result)

        self.tab.map_task(work, ready, visit)

    def add_paths(self, name, stretch, fresh):
        added = tracks(name, stretch.continent, fresh)
        self.keep(added)
        return len(added)

    def keep(self, added, journey=None):
        book = self.tab.book
        if len(book.paths) + len(added) > MOST or journey and len(book.journeys) >= MOST:
            raise Problem(f"There is room for {MOST}. Delete some first.")
        for path in added:
            book = book.put("paths", path)
        self.tab.keep_book(book.put("journeys", journey) if journey else book)

    # ---- the paths in use

    def paths(self):
        return self.tab.shown("paths")

    def given(self, id):
        return self.tab.given("paths", id)

    def switch(self, path):
        self.tab.switch("paths", path)

    def keep_path(self, path):
        self.tab.keep_book(self.tab.book.put("paths", path))

    def drop_path(self, id):
        self.tab.keep_book(self.tab.book.drop("paths", id))


def show(tab):
    return RecordedWalks(tab.app.layout.child_window("Recorded walks"), Walks(tab))
