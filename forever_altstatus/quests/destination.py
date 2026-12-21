"""Select the next quest visit from explicit chain states, places and journey times."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Step:
    quest: int
    title: str
    state: str
    lead_for: int | None = None
    ready: bool = False


@dataclass(frozen=True)
class Place:
    name: str
    map_id: int | None
    x: float | None
    y: float | None
    source: str
    target: tuple = ()
    unmatched: bool = False

    @property
    def point(self):
        if self.map_id and self.x is not None and self.y is not None:
            return self.map_id, self.x, self.y
        return None

    @property
    def key(self):
        return self.target, self.point, self.name.casefold() if not self.target else ""


@dataclass(frozen=True)
class Destination:
    quest: int
    kind: str
    role: str
    action: str
    place: Place | None = None
    alternatives: tuple[Place, ...] = ()
    note: str = ""


def combine(places):
    """Merge like targets at the same two-decimal map position. Keep source order."""
    seen = {}
    for place in places:
        point = place.point
        position = (point[0], round(point[1], 2), round(point[2], 2)) if point else None
        key = place.target or place.name.casefold(), position
        if key in seen:
            old = seen[key]
            sources = dict.fromkeys([*old.source.split(" + "), place.source])
            place = replace(old, source=" + ".join(sources), unmatched=old.unmatched and place.unmatched)
        seen[key] = place
    return tuple(seen.values())


def _active(steps):
    for status in ("log", "open"):
        for step in steps:
            if not step.lead_for and step.state == status:
                return step
    return None


def _next(current, chain):
    if current.state in ("log", "open"):
        return current, ""
    index = chain.index(current)
    if current.state == "done":
        return _active(chain[index + 1:]), "Follow-up"
    if current.state == "locked":
        return _active(chain[:index]), "Prerequisite"
    return None, ""


def _choose(options, preferred, seconds):
    override = next((p for p in options if p.key == preferred), None)
    if override:
        return override
    located = [p for p in options if p.point]
    candidates = [p for p in located if not p.unmatched] or located or list(options)
    return min(candidates, key=lambda p: seconds.get(p.point, float("inf")), default=None)


def _same_visit(start, end):
    if not end.point or start.map_id != end.map_id:
        return False
    if start.target and end.target and start.target != end.target:
        return False
    return (round(start.x, 2), round(start.y, 2)) == (round(end.x, 2), round(end.y, 2))


def _lead(chain, step, stop, places):
    for lead in chain:
        if lead.lead_for != step.quest or lead.state != "log":
            continue
        ends = places.get((lead.quest, "end"), ())
        if lead.ready and stop and stop.point and any(_same_visit(stop, end) for end in ends):
            return f"Hand in {lead.title} here, then pick up {step.title}.", ""
        return "", f"{lead.title} is in the log. This lead-in is optional."
    return "", ""


def resolve(quest, chain, places, preferred=None, seconds=None):
    """Resolve once from saved facts, then optionally refine with measured route costs.

    The adapter owns eligibility and removes any confirmed finished objectives.
    A missing log entry never establishes a completion. Optional leads do not block.
    """
    current = next(s for s in chain if s.quest == quest)
    step, relation = _next(current, chain)
    if not step:
        reason = {"done": "Completed. No available follow-up recorded.",
                  "level": "Check the required level before travelling.",
                  "failed": "Quest failed. Check your log before travelling."}
        return Destination(quest, "blocked", "", reason.get(current.state, "Check the quest chain below."))
    role = "start" if step.state == "open" else "end" if step.ready else "do"
    options = combine(places.get((step.quest, role), ()))
    stop = _choose(options, preferred, seconds or {})
    verb = {"start": "Pick up", "do": "Work on", "end": "Hand in"}[role]
    visit, note = _lead(chain, step, stop, places) if role == "start" else ("", "")
    action = visit or f"{verb} {step.title}"
    if relation:
        action = f"{relation} · {action}"
    kind = relation.lower() or {"start": "giver", "do": "objective", "end": "hand-in"}[role]
    return Destination(step.quest, kind, role, action, stop, options, note)
