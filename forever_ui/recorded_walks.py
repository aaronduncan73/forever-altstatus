"""The window that turns a walk recorded in game into a saved journey and new paths."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_altstatus.journeys import recorded
from forever_altstatus.journeys.edits import Problem
from forever_ui.hazard_edit import HazardEdit, HazardLayer
from forever_ui.journey_share import TICK, table
from forever_ui.visits import Visits

WALKED, SUGGESTED, FRESH = "#39e6ff", "#ffd100", "#ff7a3d"
WAIT = 250          # ms after the last change before the walk is looked at again


def minutes(seconds):
    return "%d:%02d" % divmod(round(seconds), 60)


def yards(value):
    return f"{value:,.0f} yd"


def title(walk):
    return walk.name or "Walk of " + datetime.fromtimestamp(walk.at).strftime("%d %b %Y, %H:%M")


def context(walk):
    """What one trip can show: who could walk it, and how."""
    bits = [f"level {walk.level}" if walk.level else "", {1: "Alliance", 2: "Horde"}.get(walk.side, ""),
            "mounted" if walk.mounted else "on foot", "with some swimming" if walk.swam else "",
            "the recording ran out of room" if walk.full else ""]
    return ", ".join(filter(None, bits))


def closer(image, bounds, points, size):
    """(picture of `size`, its bounds) of the part of a map around a walk."""
    continent, south, east, north, west = bounds
    across, down = image.width/(west-east), image.height/(north-south)
    xs, ys = [(west-p[1])*across for p in points], [(north-p[0])*down for p in points]
    wide = max(size[0]/2, 1.3*(max(xs)-min(xs)), 1.3*(max(ys)-min(ys))*size[0]/size[1])
    wide = min(wide, image.width, image.height*size[0]/size[1])
    high = wide*size[1]/size[0]
    left = min(max(0, (min(xs)+max(xs)-wide)/2), image.width-wide)
    top = min(max(0, (min(ys)+max(ys)-high)/2), image.height-high)
    picture = image.resize(size, box=(left, top, left+wide, top+high))
    return picture, (continent, north-(top+high)/down, west-(left+wide)/across, north-top/down, west-left/across)


class RecordedWalks:
    """`owner` knows the walks, the maps and the paths in use (see recordedwalks.Walks)."""

    def __init__(self, window, owner):
        self.window, self.owner = window, owner
        self.rows, self.visits, self.studies = {}, Visits(), Visits()
        self.stretch = self.walk = self.found = self.place = self.photo = self.timer = None
        self.picked = set()
        pages = ttk.Notebook(window)
        pages.pack(fill="both", expand=True)
        first, second = ttk.Frame(pages, padding=12), ttk.Frame(pages, padding=12)
        pages.add(first, text="Recorded walks")
        pages.add(second, text="Paths in use")
        self.build(first)
        self.paths = PathsInUse(second, owner)
        window.bind("<Destroy>", self.close, add="+")
        self.fill()

    def close(self, event):
        if event.widget is self.window:
            self.visits.end()
            self.studies.end()
            if self.timer:
                self.window.after_cancel(self.timer)

    def build(self, box):
        self.list = table(box, (("#0", "Walk", 300), ("far", "Walked", 80), ("time", "Moving", 70), ("why", "", 200)), 5)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.choose())
        self.size = theme.dense(560), theme.dense(360)
        self.canvas = tk.Canvas(box, width=self.size[0], height=self.size[1], bg=theme.PANEL, highlightthickness=0)
        self.canvas.pack(pady=(6, 0))
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(640))
        self.note.pack(anchor="w", pady=(6, 0))
        self.trimming(box)
        self.fresh = ttk.Treeview(box, show="tree", height=3, selectmode="browse")
        self.fresh.pack(fill="x", pady=(6, 0))
        self.fresh.bind("<Button-1>", self.click)
        self.fresh.bind("<space>", lambda _: self.toggle(self.fresh.focus()))
        form = ttk.Frame(box)
        form.pack(anchor="w", pady=(6, 0))
        self.name = tk.StringVar(self.window)
        ttk.Label(form, text="Name").pack(side="left")
        ttk.Entry(form, textvariable=self.name, width=32).pack(side="left", padx=(4, 10))
        self.buttons = {}
        for text, action in (("Save journey", self.save), ("Add paths only", self.add_paths)):
            self.buttons[text] = ttk.Button(form, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.status = ttk.Label(box, justify="left", wraplength=theme.dense(640))
        self.status.pack(anchor="w", pady=(6, 0))

    def trimming(self, box):
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(6, 0))
        self.begin, self.end = tk.DoubleVar(self.window, 0), tk.DoubleVar(self.window, 1)
        for text, variable in (("Cut from the start", self.begin), ("Cut from the end", self.end)):
            ttk.Label(bar, text=text).pack(side="left", padx=(0, 4))
            ttk.Scale(bar, variable=variable, from_=0, to=1, length=theme.dense(130),
                      command=lambda _: self.later()).pack(side="left", padx=(0, 10))
        self.loops = tk.BooleanVar(self.window, True)
        self.loop_box = ttk.Checkbutton(bar, text="Leave out loops", variable=self.loops, command=self.later)
        self.loop_box.pack(side="left")

    # ---- which walk

    def fill(self):
        for walk in self.owner.walks():
            single = len(walk.stretches) == 1
            parent = self.list.insert("", "end", text=title(walk), open=True, values=(
                yards(walk.yards), minutes(sum(s.seconds for s in walk.stretches)),
                "" if single else f"{len(walk.stretches)} parts"))
            self.rows[parent] = walk, walk.stretches[0]
            for n, part in enumerate(() if single else walk.stretches, 1):
                id = self.list.insert(parent, "end", text=f"Part {n}", values=(
                    yards(part.yards), minutes(part.seconds), f"After {part.gap}" if part.gap else ""))
                self.rows[id] = walk, part
        if self.rows:
            self.list.selection_set(next(iter(self.rows)))
        else:
            self.note.configure(text="Nothing recorded yet. In game, type /fas walk start, walk, then /fas walk stop. "
                                "After /reload, press F5 here in the main window and open this again. It needs the "
                                "companion addon, version 1.15.0 or newer.")
        self.sync()

    def choose(self):
        picked = self.list.selection()
        if not picked or self.rows[picked[0]] == (self.walk, self.stretch):
            return
        self.walk, self.stretch = self.rows[picked[0]]
        self.name.set(title(self.walk))
        self.begin.set(0)
        self.end.set(1)
        self.status.configure(text="")
        self.found = self.place = None
        self.picked = set()
        self.canvas.delete("all")
        self.study()
        self.owner.preview(self.stretch, self.show, self.visits.begin())

    def points(self):
        """The walk as it stands after trimming."""
        low, high = sorted((self.begin.get(), self.end.get()))
        if high - low < .01:
            return None
        points = recorded.trim(self.stretch.points, low, high)
        straight, saved = recorded.straighten(points)
        self.loop_box.state(["!disabled" if saved > 5 else "disabled"])
        self.loop_box.configure(text=f"Leave out {yards(saved)} of loops" if saved > 5 else "No loops to leave out")
        return straight if self.loops.get() and saved > 5 else points

    def later(self):
        if self.timer:
            self.window.after_cancel(self.timer)
        self.timer = self.window.after(WAIT, self.study)

    # ---- what the program makes of it

    def study(self):
        self.timer = None
        if not self.stretch:
            return
        points, self.found = self.points(), None
        self.trimmed = points
        self.fresh.delete(*self.fresh.get_children())
        self.draw()
        self.sync()
        if points is None:
            self.note.configure(text="Nothing is left. Cut less.")
            return
        self.note.configure(text="Comparing it with the directions…")
        self.owner.study(self.walk, self.stretch, points, self.studied, self.studies.begin())

    def studied(self, found):
        self.found = found
        if found is None:
            self.note.configure(text="It couldn't be compared. Install Forever Dungeon Journal for walking directions.")
            return
        self.picked = set(range(len(found.fresh)))
        words = f"You walked {yards(recorded.length(self.trimmed))} ({context(self.walk)}). "
        words += (f"The directions would take {yards(found.suggested[0])} (dashed)." if found.suggested else
                  "The directions know no way between these two places.")
        words += (f"\n{len(found.fresh)} {'parts of it follow' if len(found.fresh) > 1 else 'part of it follows'} no known path (orange). Tick the "
                  "ones worth keeping. They are used in the direction you walked them." if found.fresh else
                  "\nAll of it follows known paths.")
        self.note.configure(text=words)
        for n in range(len(found.fresh)):
            self.fresh.insert("", "end", iid=str(n))
            self.label(n)
        self.draw()
        self.sync()

    def label(self, n):
        path = self.found.fresh[n]
        self.fresh.item(str(n), text=f"{TICK[n in self.picked]}  New path {n+1}: {yards(recorded.length(path))}, "
                        f"from {self.owner.position((self.stretch.continent, *path[0]))}")

    def click(self, event):
        self.toggle(self.fresh.identify_row(event.y))

    def toggle(self, row):
        if row and self.found:
            self.picked ^= {int(row)}
            self.label(int(row))
            self.draw()
            self.sync()

    def sync(self):
        self.buttons["Save journey"].state(["!disabled" if self.found else "disabled"])
        self.buttons["Add paths only"].state(["!disabled" if self.found and self.picked else "disabled"])

    # ---- the map

    def show(self, image, bounds):
        if image is None:
            return
        from PIL import ImageTk
        picture, bounds = closer(image, bounds, self.stretch.points, self.size)
        left, top = (self.size[0]-picture.width)//2, (self.size[1]-picture.height)//2
        self.photo = ImageTk.PhotoImage(picture, master=self.canvas)
        self.place = HazardLayer(self.canvas, HazardEdit(bounds[0], (), None, None, None), bounds,
                                 lambda: (left, top, picture.width, picture.height)).place
        self.canvas.create_image(left, top, anchor="nw", image=self.photo)
        self.draw()

    def line(self, points, colour, **style):
        spots = [v for p in points for v in self.place(p)]
        self.canvas.create_line(*spots, fill=colour, tags="walk", **style)

    def draw(self):
        self.canvas.delete("walk")
        if not self.place or not self.trimmed:
            return
        if self.found and self.found.suggested:
            self.line(self.found.suggested[1], SUGGESTED, width=theme.dense(2), dash=(6, 4))
        self.line(self.trimmed, "black", width=theme.dense(5))
        self.line(self.trimmed, WALKED, width=theme.dense(3), arrow="last")
        for n, path in enumerate(self.found.fresh if self.found else ()):
            self.line(path, FRESH if n in self.picked else theme.DIM, width=theme.dense(4))

    # ---- keeping it

    def chosen(self):
        name = self.name.get().strip()
        if not name:
            self.say("Give it a name.", theme.BAD)
        return name

    def say(self, words, colour=None):
        self.status.configure(text=words, foreground=colour or theme.TEXT)

    def add_paths(self):
        if name := self.chosen():
            count = self.owner.add_paths(name, self.stretch, [self.found.fresh[n] for n in sorted(self.picked)])
            self.added(f"{count} new path{'s' * (count > 1)} added. Directions use them from now on.")

    def save(self):
        name = self.chosen()
        if not name:
            return
        self.say("Fitting the directions to your walk…")
        for button in self.buttons.values():
            button.state(["disabled"])
        self.owner.save(name, self.walk, self.stretch, self.trimmed,
                        [self.found.fresh[n] for n in sorted(self.picked)], self.saved, self.studies.begin())

    def saved(self, result):
        self.sync()
        if isinstance(result, Problem) or result is None:
            self.say(str(result or "Something went wrong, so nothing was saved."), theme.BAD)
        else:
            self.added(f"Saved “{result.name}”. Open it from Saved journeys.")

    def added(self, words):
        self.say(words, theme.GOOD)
        self.paths.fill()
        self.later()            # what was new ground is a known path now


class PathsInUse:
    """The paths you added, were given, or that come with the program."""

    def __init__(self, box, owner):
        self.owner = owner
        ttk.Label(box, justify="left", wraplength=theme.dense(640),
                  text="Directions use these paths as well as the ones the program knows.").pack(anchor="w", pady=(0, 6))
        self.list = table(box, (("#0", "Path", 260), ("where", "Starts at", 180), ("far", "Length", 70), ("state", "", 200)), 14)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.sync())
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(8, 0))
        self.buttons = {}
        for text, action in (("Turn off", self.toggle), ("Both ways", self.turn), ("Delete", self.delete)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.fill()

    @property
    def chosen(self):
        picked = self.list.selection()
        return next((p for p in self.owner.paths() if picked and p.id == picked[0]), None)

    def fill(self):
        picked = self.list.selection()
        self.list.delete(*self.list.get_children())
        for path in self.owner.paths():
            state = ("" if path.on else "Off", "One way" if path.way else "Both ways",
                     "Comes with the program" if self.owner.given(path.id) else "", path.by and f"By {path.by}")
            self.list.insert("", "end", iid=path.id, text=path.name, values=(
                self.owner.position((path.continent, *path.points[0])), yards(path.yards), " · ".join(filter(None, state))))
        if picked and self.list.exists(picked[0]):
            self.list.selection_set(picked[0])
        self.sync()

    def sync(self):
        path = self.chosen
        mine = path and not self.owner.given(path.id)
        for text, ready in (("Turn off", path), ("Both ways", mine), ("Delete", mine)):
            self.buttons[text].state(["!disabled" if ready else "disabled"])
        self.buttons["Turn off"].configure(text="Turn off" if not path or path.on else "Turn on")
        self.buttons["Both ways"].configure(text="Both ways" if not path or path.way else "One way")

    def toggle(self):
        self.owner.switch(self.chosen)
        self.fill()

    def turn(self):
        self.owner.keep_path(self.chosen.turned())
        self.fill()

    def delete(self):
        from tkinter import messagebox
        path = self.chosen
        if messagebox.askyesno("Delete path", f"Delete “{path.name}”?", parent=self.list):
            self.owner.drop_path(path.id)
            self.fill()
