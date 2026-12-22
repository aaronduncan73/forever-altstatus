"""In-drawer quest visit. Map workers receive snapshots and never touch Tk."""
from threading import Event
from tkinter import ttk

import theme
import travel
from forever_altstatus.quests.destination import resolve
from questjourney import Journey, duration, leg_label, location
from questnotesui import bar, button, embed, fit, line, while_open


def _select(parent, values, index, changed):
    box = ttk.Combobox(parent, width=12, state="readonly", values=values)
    box.current(index)
    box.pack(fill="x", pady=3)
    box.bind("<<ComboboxSelected>>", lambda _: changed(box.current()))
    return box


class QuestCard(ttk.Frame):
    def __init__(self, panel, facts, choice, editor):
        super().__init__(panel.drawer_text)
        self.panel, self.facts, self.choice, self.editor = panel, facts, choice, editor
        self.app = panel.app
        self.cancelled = Event()
        self.image_request = 0
        self.old_width = None
        self.trip = self.route = None
        self.destination = resolve(*facts, choice.preferred)
        self.body = ttk.Frame(self)
        fit(self)
        self.paint()
        if any(p.point for p in self.destination.alternatives):
            self.start()

    def destroy(self):
        self.cancelled.set()
        if self.old_width is not None and self.panel.nav["open"]:
            split = self.app.main_split
            split.sashpos(0, split.winfo_width() - self.old_width)
        super().destroy()

    def start(self):
        self.cancelled.set()
        self.cancelled = token = Event()
        who = self.choice.who
        row = self.app.traveller(who, self.app.by_name.get(who) or {})
        trip = Journey(self.app.game_addons, row, self.app.journey_position(who),
                       self.app.taxi.get(who), self.app.map_style())
        dest, start = self.destination, self.choice.start

        def ready(result):
            if token.is_set():
                return
            self.trip = result
            if result:
                self.destination, self.route = result.select(self.facts, self.choice.preferred)
            self.paint(waiting=False)

        self.app.map_task(lambda: trip.calculate(dest, start, token), ready)

    def paint(self, waiting=True):
        self.image_request += 1
        for widget in self.body.winfo_children():
            widget.destroy()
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

    def choices(self):
        dest = self.destination
        if len(dest.alternatives) > 1:
            labels = [f"{p.name} · {location(p)} · {p.source}" for p in dest.alternatives]
            self.picker = _select(self.body, labels, dest.alternatives.index(dest.place), self.choose)
        if self.choice.preferred:
            button(bar(self.body), "Restore recommendation", lambda: self.choose(None))

    def choose(self, index):
        self.choice.preferred = None if index is None else self.destination.alternatives[index].key
        self.choice.leg = -1
        if self.trip:
            self.destination, self.route = self.trip.select(self.facts, self.choice.preferred)
        else:
            self.destination = resolve(*self.facts, self.choice.preferred)
        self.paint(self.trip is None)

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
            prefix = "Chosen start" if self.choice.start else self.app.origin_label(who, "Last quest position")
            line(self.body, f"{prefix} · {self.trip.label}", theme.DIM)
        if route:
            self.lines = travel.describe(self.trip.om, route, self.destination.place.name)
            line(self.body, f"Total journey · {duration(route['seconds'])}", theme.GOOD)
            line(self.body, self.lines[0] if self.lines else "Already at this stop.")
        else:
            message = "No route found" if self.trip.label else "Last position unknown"
            line(self.body, message + " · time unknown", theme.DIM)
            self.starts()
        self.legs = route["legs"] if route else []
        if self.choice.leg not in range(len(self.legs)):
            self.choice.leg = len(self.legs) - 1
        if len(self.legs) > 1:
            labels = [leg_label(route, i, self.destination.place.name) for i in range(len(self.legs))]
            self.leg_box = _select(self.body, labels, self.choice.leg, self.set_leg)
        controls = bar(self.body)
        self.expand = button(controls, "Expand map", self.toggle)
        if route:
            button(controls, "Full journey planner", self.planner)
        self.caption = line(self.body, "", theme.GOLD)
        self.image = ttk.Label(self.body, anchor="center")
        self.image.pack(fill="x")
        if self.choice.expanded:
            self.resize()
        while_open(self, self.draw)

    def starts(self):
        om = self.trip.om
        names = {om.short(n[0]) for n in om.nodes.values()}
        names.update(name for name, _, _ in om.subzones if name)
        if names:
            options = ["Choose a start…", *sorted(names)]
            _select(self.body, options, 0, lambda i: self.change_start(options[i]) if i else None)

    def change_start(self, name):
        self.choice.start, self.choice.leg = name, -1
        self.trip = self.route = None
        self.paint()
        self.start()

    def set_leg(self, index):
        self.choice.leg = index
        self.draw()

    def resize(self):
        split = self.app.main_split
        if self.old_width is None:
            self.old_width = split.winfo_width() - split.sashpos(0)
        width = max(self.old_width, 790) if self.choice.expanded else self.old_width
        split.sashpos(0, max(320, split.winfo_width() - width))
        self.expand.configure(text="Compact map" if self.choice.expanded else "Expand map")

    def toggle(self):
        self.choice.expanded = not self.choice.expanded
        self.resize()
        while_open(self, self.draw)

    def draw(self):
        if self.cancelled.is_set() or not self.trip or not self.destination.place.point:
            return
        self.image_request += 1
        request, token = self.image_request, self.cancelled
        dest, index, trip = self.destination.place, self.choice.leg, self.trip
        leg = self.legs[index] if self.legs else None
        title = "Destination"
        if leg:
            title = "Selected leg · " + duration(leg["seconds"])
            if leg["kind"] != "walk":
                title += " · arrival pin"
        self.caption.configure(text=title)
        self.image.configure(image="", text="Loading map…")
        expanded = self.choice.expanded
        width = max(170, self.master.winfo_width() - 62)
        if expanded:
            width = max(width, min(720, self.app.main_split.winfo_width() - 390))
        else:
            width = min(365, width)
        height = max(260, self.master.winfo_height() - 342) if expanded else 205

        artwork = self.app.map_artwork

        def render(maps):
            if token.is_set():
                return None
            picture = trip.picture(maps, dest, leg, max(385, width), artwork)
            if picture is not None:
                picture.thumbnail((width, height))
            return picture

        def ready(image):
            if token.is_set() or request != self.image_request:
                return
            if image is None:
                self.image.configure(text="Map unavailable. Use the directions above.")
                return
            from PIL import ImageTk
            self.photo = ImageTk.PhotoImage(image, master=self)
            self.image.configure(image=self.photo, text="")

        if trip.style == "game" and trip.addons:
            self.app.request_map(render, ready)
        else:
            self.app.map_task(lambda: render(None), ready)

    def planner(self):
        self.panel.show_journey(self.destination, self.choice, self.trip.label, self.route, self.lines)


def attach(panel, facts, choice, editor):
    card = QuestCard(panel, facts, choice, editor)
    panel.atlas_widgets.append(card)
    embed(panel.drawer_text, card, "2.0")
