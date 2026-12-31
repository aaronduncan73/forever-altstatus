"""Join a Fast level path to the existing character, zone and journey readers."""
from dataclasses import dataclass

from forever_app.equipment import gearplan
from forever_app.maps import outdoor
from forever_app.quests import voidquest
from forever_altstatus.maps import towns
from forever_altstatus.quests import levelling, routes
from forever_altstatus.quests.groups import hubs
from forever_altstatus.quests import experience
from forever_app.saved.questheadway import Progress


def selection(app, who):
    row = app.by_name[who]
    raw = app.gear_tab.load_raw_roles()
    saved = (raw.get("_route_roles") or {}).get(app.who.char_key(who))
    override = saved if saved in ("tank", "damage") else ""
    role = app.gear_tab.role_for(who, row["class"])
    choice = levelling.choose(voidquest.fast_paths(app.game_addons), row["race"], row["class"],
                              gearplan.group_role(role), override)
    return choice, override, role


def why_not(app, who):
    """Why `who` has no levelling route, or "" when they have one."""
    row = app.by_name.get(who)
    if not row:
        return "Choose a character first."
    if row["level"] >= experience.MAX_LEVEL:
        return "%s is level %d, so there is nothing left to level." % (who, row["level"])
    choice, _, _ = selection(app, who)
    return "" if choice.steps else choice.note


def save_role(app, who, role):
    raw = app.gear_tab.load_raw_roles()
    roles = raw.setdefault("_route_roles", {})
    owner = app.who.char_key(who)
    if role:
        roles[owner] = role
    else:
        roles.pop(owner, None)
    return app.gear_tab.write_roles(raw)


def progress(app, who, row):
    active = frozenset(app.quest_logs.get(who) or ())
    ready = Progress(app, who).ready(sure=True)
    done = frozenset(app.reference.plan.completed.get(who) or ())
    return levelling.Progress(row["level"], row.get("xp"), row.get("max_xp") or 0, done, active, ready)


@dataclass
class Stop:
    zone: str
    hub: dict
    quest: int | None = None

    def pin(self):
        h = self.hub
        if h.get("journey"):
            return h["x"], h["y"], h["journey"]
        return h["x"], h["y"], None, "Levelling route", self.zone


class Guide:
    """One drawer or Zones refresh. The shared ZoneXP reader stays unchanged."""

    def __init__(self, app, who, choice):
        self.choice = choice
        self.row = app.by_name[who]
        self.progress = progress(app, who, self.row)
        self.reader = app.reference.zones
        self.context = (app.prof_rows.get(who), app.reps.get(who), self.row.get("known_spells"), app.factions)
        self.view = self.reader.route_view(self.progress.active, *self.context)
        self.zones = {outdoor.zone_id(name): key for key, name in self.view.zones.items()
                      if outdoor.zone_id(name) and key not in self.view.instances}

    def evaluate(self, view, snapshot, full=False):
        fits = view.applies(self.row["class"], self.row["race"])
        return levelling.Evaluation(self.choice, snapshot, view.records, fits).resolve(full)

    def resolve(self, full=False):
        return self.evaluate(self.view, self.progress, full)

    def stop(self, visit, view=None):
        view = view or self.view
        step = visit.step
        if step.point and not any(a == "hand in" for _, a, _ in visit.actions):
            mid, x, y = step.point
            if mid not in outdoor.ZONES:
                return None
            return Stop(towns.named(outdoor.ZONES[mid][0], x, y), dict(zone_id=self.zones.get(mid), x=x, y=y))
        entries = []
        for qid, action, allowed in visit.actions:
            if not allowed:
                continue
            places = view.quest_places(qid)
            # Never spend a hearth or simulate a hand-in at the objective marker.
            point = places["end"] if action == "hand in" else routes.destination(places, False, action == "in log")
            if point and point[0] not in view.instances:
                entries.append(dict(id=qid, zone_id=point[0], where=point[1:3], xp=int(action == "hand in")))
        if not entries:
            return None
        # Group nearby actions but keep a real marker as the destination.
        group = hubs(entries, view.HUB_RADIUS)[0]
        first = group["quests"][0]
        x, y = first["where"]
        return Stop(towns.named(view.zone_name(group["zone_id"]), x, y), dict(zone_id=group["zone_id"], x=x, y=y), first["id"])

    def next_zones(self, visits):
        names = []
        for visit in visits:
            if visit.state in ("Done", "Skippable"):
                continue
            stop = self.stop(visit)
            if stop:
                zone = stop.zone
            else:
                zone = next((self.view.zone_name(q["zone"]) for i in visit.step.quests
                             if (q := self.view.records.get(i)) and q["zone"] in self.view.zones), None)
            if zone and zone not in names:
                names.append(zone)
        return names

    def estimate(self, stop, origin, planner):
        if not stop or not stop.hub["zone_id"] or not origin or None in origin[:3]:
            return None
        journey = routes.Journey.bind(self.view.travel_minutes, planner)
        stop.hub["travel"] = journey.estimate(origin, stop.hub)
        if stop.hub["travel"] is None:
            return None
        journey.refine(origin, stop.hub)
        return journey

    def forecast(self, stop, journey):
        """Only a known ready hand-in can trigger this single level-up preview."""
        if not journey or not stop or stop.quest not in self.progress.ready:
            return None
        xp = self.view.xp_at(stop.quest, self.progress.level)
        after = self.progress.hand_in(stop.quest, xp, experience.XP_TO_LEVEL)
        if not after or after.level == self.progress.level or after.level >= 60:
            return None
        origin = journey.accept(stop.hub)
        view = self.reader.route_view(after.active, *self.context)
        current, visits = self.evaluate(view, after)
        if current is None:
            return None
        following = self.stop(visits[0], view)
        if following and following.hub["zone_id"]:
            planner = journey.planner.at_level(after.level) if journey.planner else None
            onward = routes.Journey.bind(view.travel_minutes, planner)
            following.hub["travel"] = onward.estimate(origin, following.hub)
            if following.hub["travel"] is None:
                return None
            onward.refine(origin, following.hub)
            return after.level, visits[0], following
        return None
