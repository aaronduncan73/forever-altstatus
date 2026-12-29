"""In-drawer quest visit. Map workers receive snapshots and never touch Tk."""
from threading import Event
from tkinter import ttk

from forever_app.maps import travel
from forever_app.quests import questplanner
from forever_app.window import theme
from forever_altstatus.quests.destination import resolve
from forever_app.quests.questjourney import Journey, duration, leg_label, location, objectives, summary
from forever_app.panel.questmap import LegMap, select
from forever_app.quests.questnotesui import bar, button, embed, fit, line, while_open
from forever_app.window.widgets import map_button


class QuestCard(ttk.Frame):
    def __init__(self, panel, facts, choice, editor, checklist=None):
        super().__init__(panel.drawer_text)
        self.panel, self.facts, self.choice, self.editor = panel, facts, choice, editor
        self.app, self.checklist = panel.app, checklist
        self.cancelled = Event()
        self.old_width = None
        self.trip = self.route = self.map = None
        self.destination = resolve(*facts, choice.preferred)
        self.body = ttk.Frame(self)
        fit(self)
        self.paint()
        if any(o.places for o in objectives(facts)):
            self.start()

    def destroy(self):
        self.cancelled.set()
        if self.old_width is not None and self.panel.nav["open"]:
            split = self.app.layout.main_split
            split.sashpos(0, split.winfo_width() - self.old_width)
        super().destroy()

    def start(self):
        self.cancelled.set()
        self.cancelled = token = Event()
        who = self.choice.who
        row = self.app.routes.traveller(who, self.app.by_name.get(who) or {})
        trip = Journey(self.app.game_addons, row, self.app.zones_tab.journey_position(who),
                       self.app.taxi.get(who), self.app.zones_tab.map_style(), self.app.zones_tab.walking,
                       self.app.zones_tab.hazards())
        trip.reuse(self.choice)
        start, wishes = self.choice.start, self.choice.wishes

        def ready(result):
            if token.is_set():
                return
            self.trip = result
            if result:
                self.destination, self.route = result.select(self.facts, self.choice.preferred)
            self.paint(waiting=False)

        self.app.zones_tab.map_task(lambda: trip.calculate(self.facts, start, wishes, token), ready)

    def paint(self, waiting=True):
        for widget in self.body.winfo_children():
            widget.destroy()
        self.progress()
        dest = self.destination
        line(self.body, f"Next step · {self.choice.who or 'Choose a character'}",
             theme.GOLD).configure(font=theme.font(1, True))
        line(self.body, dest.action)
        if dest.note:
            line(self.body, dest.note, theme.GOOD)
        if not dest.role:
            return
        if dest.place:
            line(self.body, dest.place.name, theme.TEXT).configure(font=theme.font(1, True))
            line(self.body, f"{location(dest.place)} · {dest.place.source}", theme.DIM)
        self.choices()
        if not dest.place or not dest.place.point:
            button(bar(self.body), "Add spot", self.add_spot)
        elif waiting:
            line(self.body, "Finding the route…", theme.DIM)
        elif self.trip is None:
            line(self.body, "Travel data unavailable. Time unknown.", theme.DIM)
        else:
            self.directions()

    def progress(self):
        """What is done and what is left, numbered in the order of the trip."""
        self.copied_rows = []
        if not self.checklist:
            return
        title = f"{self.choice.who} · {self.checklist.title}"
        line(self.body, title, theme.GOLD).configure(font=theme.font(1, True))
        self.copied_rows.append((title,))
        for entry in self.checklist.lines(self.trip.trip if self.trip else None):
            line(self.body, f"{entry.mark} {entry.text}", theme.GOOD if entry.met else theme.TEXT)
            if entry.detail:
                line(self.body, entry.detail, theme.DIM).pack_configure(padx=(18, 0), pady=(0, 2))
            self.copied_rows.append((f"{entry.mark} {entry.text}", entry.detail))
        ttk.Separator(self.body).pack(fill="x", pady=6)

    def choices(self):
        dest = self.destination
        if len(dest.alternatives) > 1:
            labels = [f"{p.name} · {location(p)} · {p.source}" for p in dest.alternatives]
            self.picker = select(self.body, labels, dest.alternatives.index(dest.place), self.choose)
        if self.choice.preferred or not self.choice.wishes.automatic:
            button(bar(self.body), "Use recommended order", lambda: self.choose(None))

    def choose(self, index):
        """Go to another place next, or back to the recommended trip. The rest is planned around it."""
        place = None if index is None else self.destination.alternatives[index]
        wishes = self.choice.wishes
        self.choice.leg, self.choice.preferred = -1, None
        if place is None:
            wishes = wishes.recommended()
        elif place.point:
            wishes = wishes.choose(next(o for o in objectives(self.facts) if place in o.places), place)
        else:
            self.choice.preferred = place.key
        self.panel.set_wishes(self.choice, self.facts[0], wishes)
        self.destination = resolve(*self.facts, place.key if place else None)
        self.trip = self.route = None
        self.paint()
        self.start()

    def add_spot(self):
        if self.destination.quest != self.facts[0]:
            self.panel.open_quest(self.destination.quest)
            return
        existing = self.editor.active
        self.editor.edit(True)
        if existing is None and self.editor.active == -1:
            self.editor.kind.set(self.destination.role)
            if self.destination.place:
                self.editor.label.insert(0, self.destination.place.name)

    def directions(self):
        route, who = self.route, self.choice.who
        if self.trip.label:
            prefix = "Chosen start" if self.choice.start else self.app.routes.origin_label(who, "Last quest position")
            line(self.body, f"{prefix} · {self.trip.label}", theme.DIM)
        if route:
            self.lines = travel.describe(self.trip.om, route, self.destination.place.name)
            line(self.body, f"To this stop · {duration(route['seconds'])}", theme.GOOD)
            line(self.body, self.lines[0] if self.lines else "Already at this stop.")
        else:
            message = "No route found" if self.trip.label else "Last position unknown"
            line(self.body, message + " · time unknown", theme.DIM)
            self.starts()
        for text, good in summary(self.trip.plan) if self.trip.plan else ():
            line(self.body, text, theme.GOOD if good else theme.DIM)
        self.legs = route["legs"] if route else []
        if self.choice.leg not in range(len(self.legs)):
            self.choice.leg = len(self.legs) - 1
        controls = bar(self.body)
        self.expand = map_button(controls, "Enlarge map", self.toggle)
        self.expand.pack(side="left", padx=(0, 5))
        if self.trip.trip.stops:
            button(controls, "Full journey planner", self.planner)
        place = self.destination.place
        views = [(leg_label(route, i, place.name), place, leg) for i, leg in enumerate(self.legs)]
        self.map = LegMap(self.body, self.app, self.trip, views or [("", place, None)], max(0, self.choice.leg),
                          self.map_size, self.keep_leg)
        self.map.pack(fill="x")
        if self.choice.expanded:
            self.resize()
        while_open(self, self.draw)

    def starts(self):
        om = self.trip.om
        names = {om.short(n[0]) for n in om.nodes.values()}
        names.update(name for name, _, _ in om.subzones if name)
        if names:
            options = ["Choose a start…", *sorted(names)]
            select(self.body, options, 0, lambda i: self.change_start(options[i]) if i else None)

    def change_start(self, name):
        self.choice.start, self.choice.leg = name, -1
        self.trip = self.route = None
        self.paint()
        self.start()

    def keep_leg(self, index):
        self.choice.leg = index

    def resize(self):
        split = self.app.layout.main_split
        if self.old_width is None:
            self.old_width = split.winfo_width() - split.sashpos(0)
        width = max(self.old_width, theme.dense(790)) if self.choice.expanded else self.old_width
        split.sashpos(0, max(theme.dense(320), split.winfo_width() - width))
        self.expand.configure(text=" Shrink map" if self.choice.expanded else " Enlarge map")

    def toggle(self):
        self.choice.expanded = not self.choice.expanded
        self.resize()
        while_open(self, self.draw)

    def map_size(self):
        dense = theme.dense
        width = max(dense(170), self.master.winfo_width() - dense(62))
        if self.choice.expanded:
            return (max(width, min(dense(720), self.app.layout.main_split.winfo_width() - dense(390))),
                    max(dense(260), self.master.winfo_height() - dense(342)))
        return min(dense(365), width), dense(205)

    def draw(self):
        if not self.cancelled.is_set() and self.map and self.map.winfo_exists():
            self.map.draw()

    def planner(self):
        questplanner.Planner(self.panel, self.facts, self.choice, self.trip, self.checklist).open()


def attach(panel, facts, choice, editor, checklist=None, index="2.0"):
    card = QuestCard(panel, facts, choice, editor, checklist)
    panel.atlas_widgets.append(card)
    embed(panel.drawer_text, card, index)
