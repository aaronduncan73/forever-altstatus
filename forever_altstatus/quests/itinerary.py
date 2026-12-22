"""Order the remaining visits of one quest by estimated travel time.

Pick up first, hand in last, and every objective in between in the quickest
order found. An objective with several known spots is visited at one of them.
Costs come from the caller, one leg at a time, so an ability used on an earlier
leg can be on cooldown for a later one.
"""
from dataclasses import dataclass, replace

from .destination import Place, combine

STAGES = {"start": 0, "do": 1, "end": 2}
SPOTS = 30          # more places than this are cut to the nearest few per objective
STATES = 4000       # plans kept per round of the search


@dataclass(frozen=True)
class Objective:
    key: tuple
    role: str
    name: str
    places: tuple[Place, ...] = ()
    optional: bool = False       # a note that matches no objective: only visited when chosen


@dataclass(frozen=True)
class Wishes:
    """What the player asked for. Anything no longer outstanding is ignored."""
    order: tuple = ()                    # objective keys to visit first, in this order
    places: tuple = ()                   # (objective key, place key): the spot to use
    excluded: frozenset = frozenset()    # objective keys left out of this trip

    def choose(self, objective, place):
        """Go to this place next."""
        order = (objective.key, *(k for k in self.order if k != objective.key))
        spots = dict(self.places)
        spots[objective.key] = place.key
        return replace(self, order=order, places=tuple(spots.items()),
                       excluded=self.excluded - {objective.key})

    def with_places(self, spots):
        return replace(self, places=tuple(spots.items()))

    def move(self, shown, key, step):
        """Swap a stop with its neighbour and keep every stop up to the pair where it is."""
        keys = list(shown)
        i = keys.index(key)
        j = i + step
        if not 0 <= j < len(keys):
            return self
        keys[i], keys[j] = keys[j], keys[i]
        return replace(self, order=tuple(keys[:max(i, j) + 1]))

    def leave_out(self, key):
        return replace(self, excluded=self.excluded | {key}, order=tuple(k for k in self.order if k != key))

    def put_back(self, key):
        return replace(self, excluded=self.excluded - {key})

    def recommended(self):
        return Wishes(excluded=self.excluded)

    @property
    def automatic(self):
        return not self.order and not self.places


@dataclass(frozen=True)
class Stop:
    objectives: tuple[Objective, ...]
    place: Place
    seconds: float | None         # None when no route was found
    route: object = None
    fixed: bool = False

    @property
    def role(self):
        return self.objectives[0].role

    @property
    def key(self):
        return self.objectives[0].key

    @property
    def name(self):
        return ", ".join(o.name for o in self.objectives)


@dataclass(frozen=True)
class Trip:
    stops: tuple[Stop, ...] = ()
    unresolved: tuple[Objective, ...] = ()      # no known place
    excluded: tuple[Objective, ...] = ()
    approximate: bool = False

    @property
    def missing(self):
        return sum(s.seconds is None for s in self.stops)

    @property
    def seconds(self):
        """Known travel time, or None when no leg could be timed."""
        known = [s.seconds for s in self.stops if s.seconds is not None]
        return sum(known) if known else None

    @property
    def complete(self):
        return bool(self.stops) and not (self.missing or self.unresolved or self.excluded)


@dataclass(frozen=True)
class Itinerary:
    trip: Trip
    recommended: Trip
    nearest: str = ""             # the closest objective, when going there first costs time overall
    saving: float = 0
    objectives: tuple[Objective, ...] = ()

    @property
    def extra(self):
        """Seconds the player's own order adds, or None when the two can't be compared."""
        mine, best = self.trip, self.recommended
        if mine.missing or best.missing or mine.seconds is None or best.seconds is None:
            return None
        if {o.key for s in mine.stops for o in s.objectives} != {o.key for s in best.stops for o in s.objectives}:
            return None
        return mine.seconds - best.seconds


def outstanding(role, places):
    """The visits left, given the next one's role and {role: [Place]}."""
    result = []
    for stage in ("start", "do", "end"):
        if role not in STAGES or STAGES[stage] < STAGES[role]:
            continue
        groups = {}
        for place in combine(places.get(stage, ())):
            if stage != "do":
                key = (stage,)
            elif place.unmatched:
                key = (stage, "note", *place.key)
            else:
                key = (stage, *(place.target or (place.name.casefold(),)))
            groups.setdefault(key, []).append(place)
        if stage != "do" and not groups:
            groups[stage,] = [Place("", None, None, None, "")]
        for key, found in groups.items():
            located = tuple(p for p in found if p.point)
            if found[0].unmatched and not located:
                continue
            result.append(Objective(key, stage, found[0].name, located, found[0].unmatched))
    return tuple(result)


def _spot(place):
    mid, x, y = place.point
    return mid, round(x, 2), round(y, 2)


def _usable(objectives, wishes):
    """Split into visits and leftovers, with a chosen spot replacing the alternatives."""
    chosen = dict(wishes.places)
    visits, unresolved, excluded = [], [], []
    for objective in objectives:
        if objective.optional and (objective.key not in wishes.order or objective.key in wishes.excluded):
            continue
        if objective.key in wishes.excluded:
            excluded.append(objective)
        elif not objective.places:
            unresolved.append(objective)
        else:
            pick = tuple(p for p in objective.places if p.key == chosen.get(objective.key))
            visits.append(replace(objective, places=pick or objective.places))
    return visits, tuple(unresolved), tuple(excluded)


def _trim(visits, legs, origin, state):
    """Keep the search small. Prefer the spots quickest to reach from the start."""
    total = sum(len(v.places) for v in visits)
    if total <= SPOTS:
        return visits, False
    keep = max(1, SPOTS // len(visits))

    def near(place):
        return min((leg[0] for leg in legs(origin, place, state)), default=float("inf"))

    return [v if len(v.places) <= keep else replace(v, places=tuple(sorted(v.places, key=near)[:keep]))
            for v in visits], True


@dataclass(frozen=True)
class _Node:
    missing: int
    seconds: float
    place: Place | None
    state: object
    stop: Stop | None = None
    before: object = None

    @property
    def cost(self):
        return self.missing, self.seconds


def _candidates(visits, seen, order):
    left = [v for v in visits if v.key not in seen]
    stage = min(STAGES[v.role] for v in left)
    left = [v for v in left if STAGES[v.role] == stage]
    for key in order:
        fixed = [v for v in left if v.key == key]
        if fixed:
            return fixed, left, True
    return left, left, False


def _next_stops(node, seen, visits, legs, order):
    """Every way to make one more stop: (objectives done by then, node)."""
    options, together, fixed = _candidates(visits, seen, order)
    for visit, place in ((v, p) for v in options for p in v.places):
        here = _spot(place)
        done = [visit, *(v for v in together if v is not visit and any(_spot(p) == here for p in v.places))]
        after = seen | {v.key for v in done}
        for seconds, state, route in list(legs(node.place, place, node.state)) or [(None, node.state, None)]:
            stop = Stop(tuple(done), place, seconds, route, fixed)
            yield after, _Node(node.missing + (seconds is None), node.seconds + (seconds or 0),
                               place, state, stop, node)


def _search(visits, legs, origin, state, order):
    """Best plan per (visited, place, state). Exact unless a round overflows."""
    rounds = [{} for _ in range(len(visits) + 1)]
    rounds[0][frozenset(), None, state] = _Node(0, 0, origin, state)
    approximate = False
    for count in range(len(visits)):
        nodes = rounds[count]
        if len(nodes) > STATES:
            approximate = True
            nodes = dict(sorted(nodes.items(), key=lambda item: item[1].cost)[:STATES])
        for (seen, _, _), node in nodes.items():
            for after, new in _next_stops(node, seen, visits, legs, order):
                key = after, new.place.point, new.state
                old = rounds[len(after)].get(key)
                if old is None or new.cost < old.cost:
                    rounds[len(after)][key] = new
    node = min(rounds[-1].values(), key=lambda n: n.cost)
    stops = []
    while node.stop:
        stops.append(node.stop)
        node = node.before
    return tuple(reversed(stops)), approximate


def _trip(objectives, legs, origin, state, wishes):
    visits, unresolved, excluded = _usable(objectives, wishes)
    if not visits:
        return Trip((), unresolved, excluded)
    visits, trimmed = _trim(visits, legs, origin, state)
    stops, approximate = _search(visits, legs, origin, state, wishes.order)
    return Trip(stops, unresolved, excluded, trimmed or approximate)


def _nearest(objectives, best, legs, origin, state, wishes):
    """(name, seconds lost) when starting with the closest objective is slower overall."""
    first = best.stops[0] if best.stops else None
    if not first or first.role != "do" or first.seconds is None or best.missing:
        return "", 0
    visits, _, _ = _usable(objectives, wishes)
    options = [(leg[0], v) for v in visits if v.role == "do"
               for p in v.places for leg in legs(origin, p, state)]
    seconds, closest = min(options, key=lambda o: o[0])
    if closest.key in {o.key for o in first.objectives} or seconds >= first.seconds:
        return "", 0
    other = _trip(objectives, legs, origin, state, replace(wishes, order=(closest.key,)))
    return closest.name, other.seconds - best.seconds


def plan(objectives, legs, origin, state=None, wishes=Wishes()):
    """Compare whole trips. `legs(place, place, state)` gives every useful way as
    (seconds, state afterwards, route), or nothing when there's no known way.
    The first call's place is `origin`, whatever the caller uses for it."""
    wanted = wishes.recommended()
    best = _trip(objectives, legs, origin, state, wanted)
    trip = best if wishes.automatic else _trip(objectives, legs, origin, state, wishes)
    nearest, saving = _nearest(objectives, best, legs, origin, state, wanted)
    return Itinerary(trip, best, nearest, saving, tuple(objectives))
