"""The full journey planner: every remaining stop of a quest, in an order you can change."""
from forever_app.panel import panelpages
from threading import Event

from forever_app.maps import travel
from forever_altstatus.quests.destination import resolve
from forever_app.quests.questjourney import duration, leg_label, location, summary
from forever_app.panel.questmap import LegMap
from forever_app.quests.questnotesui import embed, while_open
from forever_app.window.theme import dense

ROLES = {"start": "Pick up from ", "do": "", "end": "Hand in to "}


class Planner:
    """One drawer page. Edits plan again in the background; only the newest answer is shown."""

    def __init__(self, panel, facts, choice, journey, checklist=None):
        self.panel, self.facts, self.choice, self.journey = panel, facts, choice, journey
        self.app, self.held = panel.app, checklist.held if checklist else []
        self.token = Event()
        self.view = 0
        self.map = None

    def open(self):
        self.key = "quest_trip", self.facts[0], self.choice.who
        self.text = self.panel.detail_window(self.key, "Journey", self.panel.drawer_back, who=self.choice.who,
                                             after=panelpages.go_back, follow=self.follow)
        if self.text is not None:
            self.visit = self.panel.nav["visit"]
            self.render()

    @property
    def trip(self):
        return self.journey.trip

    def change(self, wishes):
        self.token.set()
        self.token = token = Event()
        self.panel.set_wishes(self.choice, self.facts[0], wishes)
        self.choice.leg, self.choice.preferred = -1, None
        journey, facts = self.journey, self.facts

        def ready(result):
            if token.is_set() or not self.visit.active():
                return
            self.view = 0
            if result:
                self.render()
            else:
                self.render("The new order could not be planned. Showing the last one.")

        self.render("Working out the new order…")
        self.app.zones_tab.map_task(lambda: journey.arrange(facts, wishes, token), ready)

    def link(self, label, action, *args):
        return (label, "link", ("call", lambda: action(*args)))

    def render(self, message=""):
        top = self.text.yview()[0]
        self.panel.clear_atlas()
        self.views = []
        parts = self.heading(message)
        map_line = 1 + sum(part[0].count("\n") for part in parts)
        parts.append(("\n", ""))
        for number, stop in enumerate(self.trip.stops, 1):
            self.stop_parts(parts, number, stop)
        self.leftovers(parts)
        if not self.app.taxi.get(self.choice.who):
            parts.append(("Assumes all faction flight points are known.\n", "dim"))
        parts += [("Times are estimates of travelling only, not of fighting or fishing. A Hearthstone or "
                   "other cooldown is used once at most.\n\n", "dim"),
                  self.link("Back to quest", self.panel.drawer_back)]
        self.panel.rich_text(self.text, parts)
        self.text.tag_remove("hang", "1.0", "end")
        if self.views:
            self.map = LegMap(self.text, self.app, self.journey, self.views, min(self.view, len(self.views) - 1),
                              self.map_size, self.keep_view)
            self.panel.atlas_widgets.append(self.map)
            embed(self.text, self.map, f"{map_line}.0")
            while_open(self.map, self.map.draw)
        self.text.yview_moveto(top)

    def map_size(self):
        return min(dense(480), max(dense(170), self.text.winfo_width() - dense(40))), dense(260)

    def keep_view(self, index):
        self.view = index

    def show_leg(self, index):
        self.map.show(index)
        self.text.yview_moveto(0)

    def heading(self, message):
        dest = resolve(*self.facts)
        start = self.journey.label or "an unknown position"
        parts = [("Full journey planner\n", "head"), (dest.action + "\n", "sub"),
                 (f"{self.choice.who} · from {start}\n", "dim")]
        if self.held:
            parts.append(("Already done: " + ", ".join(self.held) + "\n", "gain"))
        if message:
            parts.append((message + "\n", "dim"))
        lines = summary(self.journey.plan)
        parts += [(text + "\n", "gain" if good else "") for text, good in lines]
        if not self.choice.wishes.automatic:
            parts += [self.link("Use recommended order", self.recommended), ("\n", "")]
        elif len(self.trip.stops) > 1 and not self.trip.approximate:
            parts.append(("This is the quickest order for the stops below.\n" if not self.trip.missing else
                          "Some legs have no known route, so this order is a guess.\n", "dim"))
        return parts

    def recommended(self):
        self.change(self.choice.wishes.recommended())

    def stop_parts(self, parts, number, stop):
        when = duration(stop.seconds)
        parts += [(f"\n{number}. {ROLES[stop.role]}{stop.name}", "sub"), (f"  ·  {when}\n", "gain"),
                  (f"{location(stop.place)} · {stop.place.source}"
                   + (" · your choice" if stop.fixed else "") + "\n", "dim")]
        if stop.role == "do":
            self.controls(parts, stop)
        if stop.route is None:
            parts.append(("No route found. Time unknown.\n", "bad"))
            return
        lines = travel.describe(self.journey.om, stop.route, stop.place.name)
        if not lines:
            parts.append(("Already at this stop.\n", ""))
        for i, (leg, sentence) in enumerate(zip(stop.route["legs"], lines)):
            index = len(self.views)
            self.views.append((f"Stop {number} · {leg_label(stop.route, i, stop.place.name)}", stop.place, leg))
            parts += [(sentence + "  ", ""), self.link("Map", self.show_leg, index), ("\n", "")]

    def follow(self, who):
        """Another character: back to the quest itself, for them."""
        self.panel.nav["stack"].pop()
        self.panel.open_quest(self.facts[0], who=who)

    def controls(self, parts, stop):
        wishes = self.choice.wishes
        order = [s.key for s in self.trip.stops if s.role == "do"]
        at = order.index(stop.key)
        links = []
        if at:
            links.append(self.link("Earlier", self.change, wishes.move(order, stop.key, -1)))
        if at < len(order) - 1:
            links.append(self.link("Later", self.change, wishes.move(order, stop.key, 1)))
        out = wishes
        for objective in stop.objectives:
            out = out.leave_out(objective.key)
        links.append(self.link("Leave out", self.change, out))
        for link in links:
            parts += [link, ("   ", "")]
        parts.append(("\n", ""))
        known = {o.key: o for o in self.journey.plan.objectives}
        for objective in stop.objectives:
            others = [p for p in known[objective.key].places if p.key != stop.place.key]
            for place in others[:4]:
                parts += [("Or at ", "dim"), self.link(location(place), self.use_place, objective, place), ("\n", "")]

    def use_place(self, objective, place):
        """Another spot for one objective. Its turn in the order is left alone."""
        spots = {**dict(self.choice.wishes.places), objective.key: place.key}
        self.change(self.choice.wishes.with_places(spots))

    def leftovers(self, parts):
        for objective in self.trip.excluded:
            parts += [(f"\nLeft out: {objective.name or 'hand-in'}  ", "sub"),
                      self.link("Put back", self.change, self.choice.wishes.put_back(objective.key)),
                      ("\nStill needed before you can hand in.\n", "dim")]
        for objective in self.trip.unresolved:
            what = objective.name or {"start": "the quest giver", "end": "the hand-in"}.get(objective.role, "")
            parts += [(f"\nNo known place for {what}\n", "sub"),
                      ("Not in the time above. Add a spot to the quest's notes to include it.\n", "dim")]
        parts.append(("\n", ""))
