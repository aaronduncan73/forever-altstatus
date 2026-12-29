"""Change a walk by dragging it. One WalkEdit is shared by the zone map and its Large map.

WalkEdit holds the walk, its history and the work under way. WalkLayer draws it on a
canvas and turns the mouse into changes. WalkBar has the buttons.
"""
import math
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_app.window.theme import dense
from forever_altstatus.journeys.edits import Problem, Trip, original

MOVED = 5           # pixels before a press becomes a drag
CYAN, HOT, EDIT = "#38e8ff", "#c4f8ff", "#ffbf31"
HINT = "Drag the cyan walk to go another way."
FIXED = " The rest of the journey stays as planned."
STALE = "The saved files were read again. Open the map again to change the walk."


def spell(seconds):
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds/60:.0f} min"


def compare(old, new):
    change = new.journey["seconds"] - old.journey["seconds"]
    if abs(change) < 1:
        return "same time as before"
    return spell(abs(change)) + (" longer" if change > 0 else " shorter") + " than before"


def attempt(editor, trip):
    """On the worker: the plan, or the reason there is none."""
    try:
        return editor.solve(trip)
    except Problem as problem:
        return problem


class WalkEdit:
    """`submit(work, done)` runs work elsewhere and delivers on the window thread."""

    def __init__(self, editor, submit, active, keep=lambda trip: None):
        self.editor, self.submit, self.active, self.keep = editor, submit, active, keep
        self.plan = original(editor.journey)
        self.before = []
        self.selected = None
        self.busy = self.adding = False
        self.hint = HINT + FIXED * (len(editor.journey["legs"]) > 1)
        self.message = self.hint
        self.star = True        # mark the destination
        self.number = 0
        self.listeners = {}

    def listen(self, widget, changed):
        """Call `changed` after every change until the widget is gone."""
        self.listeners[widget] = changed
        widget.bind("<Destroy>", lambda e: e.widget is widget and self.listeners.pop(widget, None), add="+")

    def tell(self):
        for changed in list(self.listeners.values()):
            changed()

    @property
    def points(self):
        return self.plan.trip.points

    def stops(self):
        walk = self.editor.walk
        return [walk["start"][1:], *self.points, walk["end"][1:]]

    def hold(self):
        """Whatever is still being worked out is no longer wanted."""
        self.number += 1
        self.busy = False

    def change(self, trip, selected=None):
        self.hold()
        self.adding = False
        if not self.active():
            self.message = STALE
            self.tell()
            return
        number, self.busy, self.message = self.number, True, "Finding the way…"
        self.submit(lambda: attempt(self.editor, trip),
                    lambda result: self.settle(number, result, selected))
        self.tell()

    def settle(self, number, result, selected):
        if number != self.number:
            return
        self.busy = False
        if result is None or isinstance(result, Problem):
            self.message = f"{result or 'That walk could not be worked out.'} The walk is unchanged."
        else:
            self.before.append(self.plan)
            self.show(result, selected)
        self.tell()

    def show(self, plan, selected=None):
        walk = plan.journey["legs"][-1]
        self.message = "Walk {:,.0f} yards · whole journey {} · {}.".format(
            walk["yards"], spell(plan.journey["seconds"]), compare(self.plan, plan))
        self.plan, self.selected = plan, selected
        self.keep(plan.trip)

    def restore(self, trip):
        """Carry on with changes made before the map was drawn again."""
        if trip != Trip():
            self.change(trip)

    def undo(self):
        self.hold()
        self.adding = False
        if self.before:
            self.show(self.before.pop())
        self.tell()

    def reset(self):
        self.hold()
        self.adding = False
        if self.plan.trip != Trip():
            self.before.append(self.plan)
            self.show(original(self.editor.journey))
        self.tell()

    def remove(self):
        if self.selected is not None:
            self.change(self.plan.trip.remove(self.selected))

    def prefer(self, roads):
        if roads != self.plan.trip.roads or self.busy:
            self.change(Trip(self.points, roads), self.selected)

    def select(self, index):
        self.selected = index
        self.tell()

    def add(self):
        """The next click on the map places a waypoint."""
        self.adding = not self.adding
        self.message = "Click the map where the walk should go. Escape cancels." if self.adding else self.hint
        self.tell()

    def stop_adding(self):
        if self.adding:
            self.add()
            return True
        return False


def distance(x, y, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = max(0, min(1, ((x-a[0])*dx + (y-a[1])*dy) / max(dx*dx + dy*dy, 1e-9)))
    return math.hypot(x-a[0]-t*dx, y-a[1]-t*dy)


class Placed:
    """Turns world points into pixels and back. `box` is where the picture is on the canvas now."""

    def __init__(self, canvas, edit, bounds, box):
        self.canvas, self.edit, self.bounds, self.box = canvas, edit, bounds, box

    def place(self, point):
        _, south, east, north, west = self.bounds
        left, top, width, height = self.box()
        return (left + (west-point[1])/(west-east)*width, top + (north-point[0])/(north-south)*height)

    def locate(self, x, y):
        """The world point under the pointer, or None off the picture."""
        _, south, east, north, west = self.bounds
        left, top, width, height = self.box()
        u, v = (x-left)/width, (y-top)/height
        return (north - v*(north-south), west - u*(west-east)) if 0 <= u <= 1 and 0 <= v <= 1 else None


class WalkLayer(Placed):
    """The walk and its handles on one canvas."""

    def __init__(self, canvas, edit, bounds, box):
        super().__init__(canvas, edit, bounds, box)
        self.grab = self.hot = None
        edit.listen(canvas, self.draw)

    @property
    def busy(self):
        return self.edit.adding

    def draw(self):
        canvas, edit = self.canvas, self.edit
        canvas.delete("walk")
        if not self.box():
            return
        lines = [[v for p in piece for v in self.place(p)] for piece in edit.plan.pieces]
        for width, colour in ((6, "black"), (3, CYAN)):
            for i, line in enumerate(lines):
                lit = colour == CYAN and self.hot == ("line", i)
                canvas.create_line(*line, width=dense(width + lit), fill=HOT if lit else colour, joinstyle="round",
                                   capstyle="round", tags="walk")
        self.dot(self.place(edit.stops()[0]), 5, CYAN)
        for i, point in enumerate(edit.points):
            chosen = i == edit.selected or self.hot == ("point", i)
            self.dot(self.place(point), 7 if chosen else 6, EDIT if chosen else "white")
        if edit.star:
            x, y = self.place(edit.stops()[-1])
            tips = [(dense(9 if i % 2 == 0 else 4), math.radians(i*36)) for i in range(10)]
            canvas.create_polygon([v for r, a in tips for v in (x + r*math.sin(a), y - r*math.cos(a))],
                                  fill="#ffdc52", outline="black", tags="walk")

    def dot(self, at, r, fill, tags="walk"):
        (x, y), r = at, dense(r)
        self.canvas.create_oval(x-r, y-r, x+r, y+r, fill=fill, outline="black", width=dense(2), tags=tags)

    def hit(self, x, y):
        """("point", index) for a handle, ("line", piece) for the walk, or None."""
        for i, point in enumerate(self.edit.points):
            if math.dist((x, y), self.place(point)) <= dense(10):
                return "point", i
        return self.closest(x, y, dense(7))

    def closest(self, x, y, reach):
        found = [(reach, None)]
        for i, piece in enumerate(self.edit.plan.pieces):
            spots = [self.place(p) for p in piece]
            found.extend((distance(x, y, a, b), i) for a, b in zip(spots, spots[1:]))
        i = min(found, key=lambda pair: pair[0])[1]
        return None if i is None else ("line", i)

    def hover(self, x, y):
        """Light up what a drag would take. True when there is something."""
        hot = self.hit(x, y)
        if hot != self.hot:
            self.hot = hot
            self.draw()
        return hot is not None or self.edit.adding

    def press(self, event):
        """True when this press belongs to the walk."""
        self.canvas.focus_set()
        target = self.closest(event.x, event.y, math.inf) if self.edit.adding else self.hit(event.x, event.y)
        self.grab = target and [target, event.x, event.y, self.edit.adding]
        return target is not None

    def drag(self, event):
        if not self.grab:
            return False
        (kind, i), x, y, moved = self.grab
        if not moved and math.dist((x, y), (event.x, event.y)) < dense(MOVED):
            return True
        if not moved:
            self.grab[3] = True
            self.edit.hold()
        stops = self.edit.stops()
        ends = stops[i], stops[i + (2 if kind == "point" else 1)]
        self.canvas.delete("preview")
        for end in ends:
            self.canvas.create_line(*self.place(end), event.x, event.y, fill=EDIT, width=dense(2), dash=(6, 4), tags="preview")
        self.dot((event.x, event.y), 7, EDIT, "preview")
        return True

    def release(self, event):
        """True when the walk used this click. A plain click on the line is left to the map."""
        if not self.grab:
            return False
        (kind, i), _, _, moved = self.grab
        self.drop()
        if not moved:
            if kind == "point":
                self.edit.select(i)
            return kind == "point"
        point = self.locate(event.x, event.y)
        trip = self.edit.plan.trip
        if point is None:
            self.edit.message = "That is off the map. The walk is unchanged."
            self.edit.tell()
        else:
            self.edit.change(trip.move(i, point) if kind == "point" else trip.insert(i, point), i)
        return True

    def drop(self):
        self.grab = None
        self.canvas.delete("preview")

    def cancel(self):
        """Escape: end a drag or Add waypoint. False when there was neither."""
        busy = self.grab is not None
        self.drop()
        return self.edit.stop_adding() or busy


class Layers:
    """Several layers on one canvas as one. The first that wants the mouse gets it."""

    def __init__(self, *layers):
        self.layers = [layer for layer in layers if layer]

    @property
    def busy(self):
        return any(layer.busy for layer in self.layers)

    def hover(self, x, y):
        busy = next((layer for layer in self.layers if layer.busy), None)
        return busy.hover(x, y) if busy else any([layer.hover(x, y) for layer in self.layers])

    def press(self, event):
        order = sorted(self.layers, key=lambda layer: not layer.busy)
        return any(layer.press(event) for layer in order)

    def drag(self, event):
        return any(layer.drag(event) for layer in self.layers)

    def release(self, event):
        return any(layer.release(event) for layer in self.layers)

    def cancel(self):
        return any([layer.cancel() for layer in self.layers])

    def drop(self):
        for layer in self.layers:
            layer.drop()

    def draw(self):
        for layer in self.layers:
            layer.draw()


class WalkBar(ttk.Frame):
    """Buttons and the latest result, in two short rows or one wide one."""

    def __init__(self, parent, edit, wide=False, save=None):
        super().__init__(parent)
        self.edit = edit
        first = ttk.Frame(self)
        second = first if wide else ttk.Frame(self)
        first.pack(anchor="w")
        if not wide:
            second.pack(anchor="w", pady=(2, 0))
        self.roads = tk.BooleanVar(self)
        for text, value in (("Recommended", False), ("Prefer roads", True)):
            ttk.Radiobutton(first, text=text, value=value, variable=self.roads,
                            command=lambda: edit.prefer(self.roads.get())).pack(side="left", padx=(0, 6))
        self.buttons = {}
        for box, text, action in ((first, "Add waypoint", edit.add), (second, "Undo", edit.undo),
                                  (second, "Remove waypoint", edit.remove), (second, "Reset journey", edit.reset)):
            button = ttk.Button(box, text=text, width=0, command=action, takefocus=False)
            button.pack(side="left", padx=(0, 4))
            self.buttons[text] = button
        if save:
            ttk.Button(self, text="Save journey…", width=0, command=save, takefocus=False).pack(anchor="w", pady=(2, 0))
        self.note = ttk.Label(first if wide else self, foreground=theme.GOLD, justify="left")
        self.note.pack(anchor="w", **(dict(side="left", padx=6) if wide else dict(fill="x", pady=2)))
        if not wide:
            self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=max(160, e.width - theme.dense(4))))
        edit.listen(self, self.sync)
        self.sync()

    def destroy(self):
        self.roads = None       # let go of it on the window thread
        super().destroy()

    def sync(self):
        edit = self.edit
        if not edit.busy:
            self.roads.set(edit.plan.trip.roads)
        self.note.configure(text=edit.message)
        for text, ready in (("Undo", edit.before), ("Remove waypoint", edit.selected is not None),
                            ("Reset journey", edit.plan.trip != Trip())):
            self.buttons[text].state(["!disabled" if ready else "disabled"])
        self.buttons["Add waypoint"].configure(text="Cancel" if edit.adding else "Add waypoint")
