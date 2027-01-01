"""Journeys between the stops of What next, preparation and the levelling route."""
from copy import copy
import math

from forever_app.maps import outdoor, travel
from forever_altstatus.journeys import casts
from forever_altstatus.maps import towns
from forever_altstatus.turns import rest


class QuestJourneys:
    """One What next calculation, including negative results for missing routes.

    "used" in the character says at which minute of the route each cast is ready again. Astral Recall can come several times.
    Any other cast is used once at most."""

    def __init__(self, om, zone_name, side, level, known, character=None, nets=None):
        self.nets = nets            # the roads, for the stops that are chosen
        self.character = dict(character or {})
        self.character.update(bags=dict(self.character.get("bags", {})), used=dict(self.character.get("used", {})))
        self.now = 0.0              # the minute of the route
        self.om, self.zone_name = om, zone_name
        self.side, self.level, self.known = side, level, known
        self.cache, self.roads = {}, {}
        self.caches = {self.means(): self.cache}        # one for each state of cooldowns and reagents. All forks share them

    def means(self):
        """What the character can cast now, and what for."""
        return self.character.get("careful"), frozenset(self.character["used"]), frozenset(self.character["bags"].items())

    def _spot(self, zone, x, y):
        mid = outdoor.zone_id(self.zone_name(zone))
        return travel.to_world(mid, x / 100, y / 100) if mid else None

    def __call__(self, pos, hub):
        rest()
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
        rest()
        a, b = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
        if not self.om or not a or not b or a[0] != b[0]:
            return None
        return math.dist(a[1:], b[1:]) * travel.DETOUR / travel.ground_speed(self.om, self.character, self.level) / 60

    def refine(self, pos, hub):
        """Follow the roads to a chosen stop, from the exact places. Comparing every stop this
        way would take too long, so those estimates are straight lines, which can cross mountains."""
        if not self.nets or not hub.get("journey"):
            return
        route = self._exact(pos, hub)
        if route:
            hub["journey"], hub["travel"] = route, route["seconds"] / 60
        else:
            del hub["journey"]      # the player's hazards close every way

    def _exact(self, pos, hub):
        """The way from one exact place to the other, along the roads that are known, or None."""
        key = tuple(pos[:3]), hub["zone_id"], hub["x"], hub["y"]
        if key not in self.cache:
            start, goal = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
            self.cache[key] = travel.plan(self.om, start, goal, self.side, self.level, self.nets, self.zone_name(pos[0]),
                                          known=self.known, character=self.character)
        return self.cache[key]

    def again(self, pos, hub):
        """Plan the way to a stop of a finished route once more, with what they can cast by then. Inside a zone it follows the roads
        as well, and is only kept for the directions if it is more than a walk."""
        inside = bool(pos) and pos[0] == hub["zone_id"] and None not in pos[1:3] and tuple(pos[1:3]) != (hub["x"], hub["y"])
        if hub.pop("journey", None) or inside:
            route = self._exact(pos, hub)
            if route:
                hub["travel"] = route["seconds"] / 60
                if not inside or any(leg["kind"] != "walk" for leg in route["legs"]):
                    hub["journey"] = route
        self.accept(hub)

    def by_road(self, pos, hub):
        """Minutes to a stop in the same zone, along its roads. None for one that is refined already, or without them."""
        if not self.nets or pos[0] != hub["zone_id"] or None in pos[1:3]:
            return None
        key = tuple(pos[:3]), hub["zone_id"], hub["x"], hub["y"]
        if key not in self.roads:
            start, goal = self._spot(*pos[:3]), self._spot(hub["zone_id"], hub["x"], hub["y"])
            way = travel.plan(self.om, start, goal, self.side, self.level, self.nets, self.zone_name(pos[0]), known=self.known,
                              character=travel.without_casts(self.om, self.character)) if start and goal and start != goal else None
            self.roads[key] = way and way["seconds"] / 60
        return self.roads[key]

    def fork(self):
        """The same traveller for another route: each spends its own reagents and cooldowns, and what is known of the ways they share."""
        other = copy(self)
        other.character = dict(self.character, bags=dict(self.character["bags"]), used=dict(self.character["used"]))
        return other

    def careful(self):
        """The same traveller while many routes are compared. Astral Recall then has to save as much as a hearthstone: from one minute
        on, the next stop by it looks best so often that the best evening isn't among those that are compared."""
        if casts.RECALL not in (self.character.get("known_spells") or ()):
            return self
        other = self.fork()
        other.character["careful"] = True
        other.cache = other.caches.setdefault(other.means(), {})
        return other

    def accept(self, hub):
        """Spend reagents and cooldowns only for the selected stop, never for competing hubs. The clock goes on to when it is done."""
        used = self.character["used"]
        for leg in (hub.get("journey") or {}).get("legs", ()):
            if leg["kind"] == "teleport":
                for item, count in leg["reagents"]:
                    self.character["bags"][item] -= count
                if leg["cooldown"]:
                    used[leg["spell"]] = self.now + (casts.READY[casts.RECALL] if leg["spell"] == casts.RECALL else math.inf)
        self.now += (hub.get("travel") or 0) + hub.get("minutes", 0)
        self.character["used"] = {spell: ready for spell, ready in used.items() if ready > self.now}
        self.cache = self.caches.setdefault(self.means(), {})

    def let_go(self):
        """The route is made, and only its directions are still asked for. What is known of the ways takes up to 40 MB."""
        self.nets, self.cache, self.caches, self.roads = None, {}, {}, {}

    def at_level(self, level):
        """New speed and cache, same spent cooldowns and remaining reagents."""
        character = dict(self.character, level=level)
        fresh = QuestJourneys(self.om, self.zone_name, self.side, level, self.known, character, self.nets)
        fresh.now = self.now
        return fresh

    def directions(self, hub):
        """Only format the few selected stops, not every scored candidate."""
        route = hub.get("journey")
        return travel.describe(self.om, route, towns.named(hub["zone"], hub["x"], hub["y"]), compact=True) if route else []
