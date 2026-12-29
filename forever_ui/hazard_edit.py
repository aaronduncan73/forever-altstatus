"""Draw and change hazards on a map. One HazardEdit is shared by the zone map and its Large map.

HazardEdit holds the rules and what is being drawn. HazardLayer draws them on a canvas and
turns the mouse into shapes. HazardPanel is the list and the form.
"""
from dataclasses import replace
import math
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_app.window.theme import dense
from forever_altstatus.journeys import hazards
from forever_altstatus.journeys.book import LONGEST, POINTS, new_id
from forever_ui.route_edit import Placed
from forever_altstatus.journeys.hazards import AREA, BLOCK, CIRCLE, LINE, PREFER, STRENGTHS, STRONG, Rule

COLOURS = {PREFER: "#ffd84a", STRONG: "#ff9330", BLOCK: "#ff4747"}
QUIET = "#8d8778"
REACH = 9           # pixels around a corner that take hold of it
SMALL = 5           # yards; anything smaller was a slip of the hand
HELP = {AREA: "Click each corner. Double-click or press Enter to finish, Escape to cancel.",
        CIRCLE: "Press on the middle and drag outwards. Escape cancels.",
        LINE: "Click along the barrier. Double-click or press Enter to finish, Escape to cancel. "
              "Leave a gap by drawing two barriers."}
NAMES = {AREA: "New area", CIRCLE: "New circle", LINE: "New barrier"}
START = "Mark a camp to stay away from, or a cliff that can't be crossed."
WAYS = ("Both ways", "One way (see arrows)")


class HazardEdit:
    """`save(rule)` and `delete(rule)` store a change and have the journey worked out again."""

    def __init__(self, continent, rules, level, save, delete):
        self.continent, self.level, self.save, self.delete = continent, level, save, delete
        self.rules = tuple(rules)
        self.draft = None           # the rule in the form, not stored yet
        self.drawing, self.points = None, []
        self.message = START
        self.listeners = {}

    def listen(self, widget, changed):
        self.listeners[widget] = changed
        widget.bind("<Destroy>", lambda e: e.widget is widget and self.listeners.pop(widget, None), add="+")

    def tell(self):
        for changed in list(self.listeners.values()):
            changed()

    @property
    def shown(self):
        """The stored rules with the one being changed in its new shape."""
        others = [r for r in self.rules if not self.draft or r.id != self.draft.id]
        return others + [self.draft] if self.draft else others

    def why(self, rule):
        return rule.state(self.level)[1]

    def begin(self, kind):
        self.drawing, self.points, self.draft = kind, [], None
        self.message = HELP[kind]
        self.tell()

    def cancel(self):
        """Give up the shape or the form. False when there was neither."""
        busy = bool(self.drawing or self.draft)
        self.drawing, self.points, self.draft = None, [], None
        self.message = START
        if busy:
            self.tell()
        return busy

    def place(self, point):
        if not self.points or math.dist(self.points[-1], point) >= 1:
            self.points.append(point)
        self.tell()

    def finish(self, radius=0):
        kind, points = self.drawing, tuple((round(x, 1), round(y, 1)) for x, y in self.points)
        least, most = POINTS[kind]
        if kind == CIRCLE and radius < SMALL or not least <= len(points) <= most:
            self.message = {CIRCLE: "Drag further out from the middle.",
                            LINE: "A barrier needs at least two points."}.get(kind, "An area needs at least three corners.")
            if kind == CIRCLE:
                self.points = []
            self.tell()
            return
        self.drawing, self.points = None, []
        self.draft = Rule(new_id(), NAMES[kind], kind, self.continent, points, round(radius, 1),
                          BLOCK if kind == LINE else STRONG)
        self.message = "Name it, choose the rule and press Save."
        self.tell()

    def select(self, id):
        self.drawing, self.points = None, []
        self.draft = next((r for r in self.rules if r.id == id), None)
        self.message = "Drag its corners to change the shape." if self.draft else START
        self.tell()

    def reshape(self, i, point):
        """Move a corner. A circle's only point is its middle; -1 is its edge."""
        rule = self.draft
        if i < 0:
            self.draft = replace(rule, radius=round(max(SMALL, min(5000, math.dist(rule.points[0], point))), 1))
        else:
            spot = round(point[0], 1), round(point[1], 1)
            self.draft = replace(rule, points=(*rule.points[:i], spot, *rule.points[i+1:]))
        self.tell()

    def store(self, **changes):
        rule = replace(self.draft, **changes)
        self.draft, self.message = None, f"Saved “{rule.name}”."
        self.rules = tuple(r for r in self.rules if r.id != rule.id) + (rule,)
        self.save(rule)
        self.tell()

    def remove(self):
        rule, self.draft = self.draft, None
        self.rules = tuple(r for r in self.rules if r.id != rule.id)
        self.message = f"Deleted “{rule.name}”."
        self.delete(rule)
        self.tell()


class HazardLayer(Placed):
    """The hazards on one canvas."""

    def __init__(self, canvas, edit, bounds, box):
        super().__init__(canvas, edit, bounds, box)
        self.grab = self.centre = None
        self.used = False
        edit.listen(canvas, self.draw)
        canvas.bind("<Double-Button-1>", self.double)
        canvas.bind("<Return>", self.double)

    def draw(self):
        canvas = self.canvas
        canvas.delete("hazard")
        if not self.box():
            return
        for rule in self.edit.shown:
            chosen = self.edit.draft is not None and rule.id == self.edit.draft.id
            self.shape(rule, COLOURS[rule.strength] if chosen or rule.state(self.edit.level)[0] else QUIET, chosen)
        spots = [self.place(p) for p in self.edit.points]
        if len(spots) > 1:
            canvas.create_line(*[v for s in spots for v in s], fill="white", width=dense(2), dash=(5, 3), tags="hazard")
        r = dense(4)
        for x, y in spots:
            canvas.create_oval(x-r, y-r, x+r, y+r, fill="white", outline="black", tags="hazard")
        if canvas.find_withtag("walk"):
            canvas.tag_lower("hazard", "walk")

    def shape(self, rule, colour, chosen):
        canvas, width = self.canvas, dense(3 if chosen else 2)
        spots = [self.place(p) for p in rule.points]
        style = dict(outline=colour, width=width, fill=colour, stipple="gray25", tags="hazard")
        if rule.kind == CIRCLE:
            (x, y), r = spots[0], self.span(rule)
            canvas.create_oval(x-r, y-r, x+r, y+r, **style)
            spots.append((x+r, y))
        elif rule.kind == AREA:
            canvas.create_polygon(*[v for s in spots for v in s], **style)
        else:
            flat = [v for s in spots for v in s]
            canvas.create_line(*flat, fill="black", width=width+dense(3), tags="hazard")
            canvas.create_line(*flat, fill=colour, width=width+dense(1), tags="hazard",
                               dash=() if rule.strength == BLOCK else (8, 4))
            for a, b in zip(spots, spots[1:]) if rule.way else ():
                self.arrow(a, b, rule.way, colour)
        if chosen:
            r = dense(5)
            for x, y in spots:
                canvas.create_rectangle(x-r, y-r, x+r, y+r, fill="white", outline="black", tags="hazard")

    def span(self, rule):
        """A circle's radius in pixels."""
        x, y = rule.points[0]
        return math.dist(self.place((x, y)), self.place((x, y - rule.radius)))

    def arrow(self, a, b, way, colour):
        """Across the barrier, in the direction that is closed."""
        length = math.dist(a, b)
        if length < dense(12):
            return
        # On screen, right of a to b is (-dy, dx).
        x, y = (a[0]+b[0])/2, (a[1]+b[1])/2
        out = dense(11)*way/length
        dx, dy = -(b[1]-a[1])*out, (b[0]-a[0])*out
        for fill, wide in (("black", dense(5)), (colour, dense(2))):
            self.canvas.create_line(x-dx, y-dy, x+dx, y+dy, fill=fill, width=wide, arrow="last", tags="hazard")

    def corner(self, x, y):
        rule = self.edit.draft
        if not rule:
            return None
        spots = list(enumerate(map(self.place, rule.points)))
        if rule.kind == CIRCLE:
            middle = spots[0][1]
            spots.insert(0, (-1, (middle[0] + self.span(rule), middle[1])))
        return next((i for i, spot in spots if math.dist(spot, (x, y)) <= dense(REACH)), None)

    @property
    def busy(self):
        return bool(self.edit.drawing)

    def hover(self, x, y):
        return self.busy or self.corner(x, y) is not None

    def press(self, event):
        """True when this press draws or changes a hazard."""
        self.used = True
        point = self.locate(event.x, event.y)
        if self.busy:
            self.canvas.focus_set()
            if point is None:
                return True
            if self.edit.drawing == CIRCLE:
                self.edit.points = []
                self.centre = point
            self.edit.place(point)
            return True
        self.grab = self.corner(event.x, event.y)
        self.used = self.grab is not None
        return self.used

    def drag(self, event):
        if not self.used:
            return False
        point = self.locate(event.x, event.y)
        if self.centre and point:
            x, y = self.place(self.centre)
            r = math.dist((x, y), (event.x, event.y))
            self.canvas.delete("circle")
            self.canvas.create_oval(x-r, y-r, x+r, y+r, outline="white", width=dense(2), dash=(5, 3), tags=("hazard", "circle"))
        elif self.grab is not None and point:
            self.edit.reshape(self.grab, point)
        return True

    def release(self, event):
        if not self.used:
            return False
        centre, self.centre, self.grab, self.used = self.centre, None, None, False
        if centre and self.busy:
            point = self.locate(event.x, event.y)
            self.edit.finish(math.dist(centre, point) if point else 0)
        return True

    def double(self, _event):
        # The two clicks have already placed their point.
        if self.busy and self.edit.drawing != CIRCLE:
            self.edit.finish()
            return "break"
        return None

    def drop(self):
        self.centre = self.grab = None
        self.used = False

    def cancel(self):
        self.drop()
        return self.edit.cancel()


class HazardPanel(ttk.Frame):
    """The rules on this map, with a form for the chosen one."""

    def __init__(self, parent, edit, tall=False):
        super().__init__(parent, padding=(0, 4))
        self.edit = edit
        self.filled = None
        bar = ttk.Frame(self)
        bar.pack(anchor="w")
        for text, kind in (("Draw area", AREA), ("Draw circle", CIRCLE), ("Draw barrier", LINE)):
            ttk.Button(bar, text=text, width=0, takefocus=False,
                       command=lambda k=kind: edit.begin(k)).pack(side="left", padx=(0, 4))
        self.note = ttk.Label(self, foreground=theme.GOLD, justify="left")
        self.note.pack(fill="x", pady=2)
        self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=max(160, e.width - theme.dense(4))))
        self.list = ttk.Treeview(self, columns=("rule", "now"), height=12 if tall else 4, selectmode="browse")
        for column, text, width in (("#0", "Hazard", 130), ("rule", "Rule", 110), ("now", "For this character", 190)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=dense(width), minwidth=dense(60))
        self.list.pack(fill="both", expand=tall)
        self.list.bind("<<TreeviewSelect>>", self.pick)
        self.form = ttk.Frame(self)
        self.build()
        edit.listen(self, self.sync)
        self.sync()

    def build(self):
        self.name, self.low, self.high = (tk.StringVar(self) for _ in range(3))
        self.on = tk.BooleanVar(self)
        first, second, third, last = (ttk.Frame(self.form) for _ in range(4))
        for row in (first, second, third, last):
            row.pack(anchor="w", pady=2)
        ttk.Label(first, text="Name").pack(side="left")
        ttk.Entry(first, textvariable=self.name, width=22).pack(side="left", padx=4)
        ttk.Checkbutton(first, text="On", variable=self.on).pack(side="left")
        self.rule = ttk.Combobox(second, state="readonly", width=15, values=list(STRENGTHS.values()))
        self.rule.pack(side="left")
        self.way = ttk.Combobox(second, state="readonly", width=19, values=WAYS)
        self.way.bind("<<ComboboxSelected>>", lambda _: self.turn(self.way.current()))
        self.reverse = ttk.Button(second, text="Reverse", width=0, command=lambda: self.turn(-self.edit.draft.way))
        ttk.Label(third, text="Levels").pack(side="left")
        ttk.Entry(third, textvariable=self.low, width=4).pack(side="left", padx=4)
        ttk.Label(third, text="to").pack(side="left")
        ttk.Entry(third, textvariable=self.high, width=4).pack(side="left", padx=4)
        ttk.Label(third, text="(empty: all)", foreground=theme.DIM).pack(side="left", padx=(0, 8))
        for text, action in (("Save", self.save), ("Cancel", self.edit.cancel), ("Delete", self.edit.remove)):
            ttk.Button(last, text=text, width=0, command=action).pack(side="left", padx=(0, 4))

    def destroy(self):
        self.name = self.low = self.high = self.on = None       # let go of them on the window thread
        super().destroy()

    def turn(self, way):
        self.edit.draft = replace(self.edit.draft, way=way)
        self.edit.tell()

    def pick(self, _event):
        chosen = self.list.selection()
        if chosen and (not self.edit.draft or self.edit.draft.id != chosen[0]):
            self.edit.select(chosen[0])

    def save(self):
        try:
            span = hazards.levels(self.low.get(), self.high.get())
        except ValueError as err:
            self.note.configure(text=str(err))
            return
        name = self.name.get().strip()[:LONGEST["name"]] or NAMES[self.edit.draft.kind]
        self.edit.store(name=name, on=self.on.get(), levels=span, strength=list(STRENGTHS)[self.rule.current()])

    def sync(self):
        edit, draft = self.edit, self.edit.draft
        self.note.configure(text=edit.message)
        rows = [(r.id, r.name, STRENGTHS[r.strength], edit.why(r) + (f" · by {r.by}" if r.by else "")) for r in edit.rules]
        if rows != getattr(self, "rows", None):
            self.rows = rows
            self.list.delete(*self.list.get_children())
            for id, name, rule, now in rows:
                self.list.insert("", "end", iid=id, text=name, values=(rule, now))
        wanted = (draft.id,) if draft and self.list.exists(draft.id) else ()
        if self.list.selection() != wanted:
            self.list.selection_set(wanted)
        self.fill(draft)

    def fill(self, draft):
        if not draft:
            self.filled = None
            self.form.pack_forget()
            return
        if self.filled != draft.id:         # keep what was typed while the shape changes
            self.filled = draft.id
            self.name.set(draft.name)
            self.on.set(draft.on)
            self.low.set(draft.levels[0] if draft.levels else "")
            self.high.set(draft.levels[1] if draft.levels else "")
            self.rule.current(list(STRENGTHS).index(draft.strength))
            self.form.pack(anchor="w", fill="x")
        for widget, wanted in ((self.way, draft.kind == LINE), (self.reverse, draft.kind == LINE and draft.way)):
            if wanted:
                widget.pack(side="left", padx=(4, 0))
            else:
                widget.pack_forget()
        self.way.current(1 if draft.way else 0)
