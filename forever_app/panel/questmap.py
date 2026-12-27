"""One leg of a quest journey on a small map, with a picker for the others."""
from threading import Event
from tkinter import ttk

from forever_app.window import theme
from forever_app.quests.questjourney import duration
from forever_app.quests.questnotesui import line


def select(parent, values, index, changed):
    box = ttk.Combobox(parent, width=12, state="readonly", values=values)
    box.current(index)
    box.pack(fill="x", pady=3)
    box.bind("<<ComboboxSelected>>", lambda _: changed(box.current()))
    return box


class LegMap(ttk.Frame):
    """Views are (label, place, leg or None). Only the latest request may show its picture."""

    def __init__(self, parent, app, trip, views, index, size, changed):
        super().__init__(parent)
        self.app, self.trip, self.views, self.size, self.changed = app, trip, views, size, changed
        self.index = index
        self.cancelled = Event()
        self.request = 0
        self.photo = self.box = None
        if len(views) > 1:
            self.box = select(self, [label for label, _, _ in views], index, self.show)
        self.caption = line(self, "", theme.GOLD)
        self.image = ttk.Label(self, anchor="center")
        self.image.pack(fill="x")

    def destroy(self):
        self.cancelled.set()
        super().destroy()

    def show(self, index):
        self.index = index
        if self.box:
            self.box.current(index)
        self.changed(index)
        self.draw()

    def draw(self):
        if self.cancelled.is_set():
            return
        self.request += 1
        request, token, trip = self.request, self.cancelled, self.trip
        _, place, leg = self.views[self.index]
        title = "Destination"
        if leg:
            title = "Selected leg · " + duration(leg["seconds"])
            if leg["kind"] != "walk":
                title += " · arrival pin"
        self.caption.configure(text=title)
        self.image.configure(image="", text="Loading map…")
        width, height = self.size()
        artwork = self.app.zones_tab.artwork

        def render(maps):
            if token.is_set():
                return None
            picture = trip.picture(maps, place, leg, max(385, width), artwork)
            if picture is not None:
                picture.thumbnail((width, height))
            return picture

        def ready(image):
            if token.is_set() or request != self.request:
                return
            if image is None:
                self.image.configure(text="Map unavailable. Use the directions instead.")
                return
            from PIL import ImageTk
            self.photo = ImageTk.PhotoImage(image, master=self)
            self.image.configure(image=self.photo, text="")

        if trip.style == "game" and trip.addons:
            self.app.zones_tab.request_map(render, ready)
        else:
            self.app.zones_tab.map_task(lambda: render(None), ready)
