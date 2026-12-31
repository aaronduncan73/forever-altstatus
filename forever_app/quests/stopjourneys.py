"""Journeys between the stops of What next, preparation and the levelling route."""
from copy import copy
import math

from forever_app.maps import outdoor, travel
from forever_altstatus.maps import towns


class QuestJourneys:
    """One What next calculation, including negative results for missing routes."""

    def __init__(self, om, zone_name, side, level, known, character=None, nets=None):
        self.nets = nets            # the roads, for the stops that are chosen
        self.character = dict(character or {})
        self.character.update(bags=dict(self.character.get("bags", {})), used=set())
        self.om, self.zone_name = om, zone_name
        self.side, self.level, self.known = side, level, known
        self.cache, self.roads = {}, {}
        self.caches = {self.means(): self.cache}        # one for each state of cooldowns and reagents. All forks share them

    def means(self):
        """What the character can still cast."""
        return frozenset(self.character["used"]), frozenset(self.character["bags"].items())

    def _spot(self, zone, x, y):
        mid = outdoor.zone_id(self.zone_name(zone))
        return travel.to_world(mid, x / 100, y / 100) if mid else None

    def __call__(self, pos, hub):
        if not pos or pos[0] == hub["zone_id"] or None in pos[1:3]:
            return None
        # Preserve the 20% grid used for scoring. Keep the same plan (and
        # learned-flight flags) for the explanation, without another search.
        key = (pos[0], round(pos[1] / 20), round(pos[2] / 20), hub["zone_id"],
               round(hub["x"] / 20), round(hub["y"] / 20))
        if key not in self.cache:
            a = self._spot(*pos[:3])
            b = self._spot(hub["zone_id"], hub["x"], hub["y"])
            self.cache[key] = travel.plan(self.om, a, b, self.side, self.level, None,
                                          self.zone_name(pos[0]), known=self.known,
                                          character=self.character) if a and b else None
        return self.cache[key]

    def within(self, pos, hub):
        """Minutes to walk or ride across one zone, by its real size: The Barrens is three times as wide as Westfall. Or None."""
        a, b = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
        if not self.om or not a or not b or a[0] != b[0]:
            return None
        return math.dist(a[1:], b[1:]) * travel.DETOUR / travel.ground_speed(self.om, self.character, self.level) / 60

    def refine(self, pos, hub):
        """Follow the roads to a chosen stop, from the exact places. Comparing every stop this
        way would take too long, so those estimates are straight lines, which can cross mountains."""
        if not self.nets or not hub.get("journey"):
            return
        key = tuple(pos[:3]), hub["zone_id"], hub["x"], hub["y"]
        if key not in self.cache:
            start, goal = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
            self.cache[key] = travel.plan(self.om, start, goal, self.side, self.level, self.nets,
                                          self.zone_name(pos[0]), known=self.known, character=self.character)
        route = self.cache[key]
        if route:
            hub["journey"], hub["travel"] = route, route["seconds"] / 60
        else:
            del hub["journey"]      # the player's hazards close every way

    def by_road(self, pos, hub):
        """Minutes to a stop in the same zone, along its roads. None for one that is refined already, or without them."""
        if not self.nets or pos[0] != hub["zone_id"] or None in pos[1:3]:
            return None
        key = tuple(pos[:3]), hub["zone_id"], hub["x"], hub["y"]
        if key not in self.roads:
            start, goal = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
            way = travel.plan(self.om, start, goal, self.side, self.level, self.nets, self.zone_name(pos[0]),
                              known=self.known) if start and goal and start != goal else None
            self.roads[key] = way and way["seconds"] / 60
        return self.roads[key]

    def fork(self):
        """The same traveller for another route: each spends its own reagents and cooldowns, and what is known of the ways they share."""
        other = copy(self)
        other.character = dict(self.character, bags=dict(self.character["bags"]), used=set(self.character["used"]))
        return other

    def accept(self, hub):
        """Spend reagents only for the selected stop, never for competing hubs."""
        for leg in (hub.get("journey") or {}).get("legs", ()):
            if leg["kind"] == "teleport":
                for item, count in leg["reagents"]:
                    self.character["bags"][item] -= count
                if leg["cooldown"]:
                    self.character["used"].add(leg["spell"])
                self.cache = self.caches.setdefault(self.means(), {})

    def let_go(self):
        """The route is made, and only its directions are still asked for. What is known of the ways takes up to 40 MB."""
        self.nets, self.cache, self.caches, self.roads = None, {}, {}, {}

    def at_level(self, level):
        """New speed and cache, same spent cooldowns and remaining reagents."""
        character = dict(self.character, level=level)
        fresh = QuestJourneys(self.om, self.zone_name, self.side, level, self.known, character, self.nets)
        fresh.character["used"].update(self.character["used"])
        return fresh

    def directions(self, hub):
        """Only format the few selected stops, not every scored candidate."""
        route = hub.get("journey")
        return travel.describe(self.om, route, towns.named(hub["zone"], hub["x"], hub["y"]), compact=True) if route else []
