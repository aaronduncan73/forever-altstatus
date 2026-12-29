"""An in-window map lens. Zoom scales the part in view, panning moves canvas items."""
import math
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_ui.hazard_edit import HazardLayer, HazardPanel
from forever_ui.route_edit import Layers, WalkBar, WalkLayer
from forever_ui.visits import Visit


def zone_box(bounds, zone):
    """Zone rectangle in fractions of the rendered frame, including its margins."""
    c, s, e, n, w = bounds
    continent, south, east, north, west = zone
    if continent != c or w <= e or n <= s:
        raise ValueError("Invalid zone frame")
    return (w - west) / (w - e), (n - north) / (n - s), (west - east) / (w - e), (north - south) / (n - s)


def framed(image, zone):
    """What Large map shows: the picture, the zone in it and the route in it, if any."""
    if not image:
        return None
    frame, route = image.info["bounds"], image.info.get("route")
    return image, zone_box(frame, zone), zone_box(frame, route) if route else None


def coordinates(x, y, box, zone=(0, 0, 1, 1)):
    """Game percentages, or image-relative percentages for a floor or diagram."""
    if not box:
        return ""
    left, top, width, height = box
    if width <= 0 or height <= 0:
        return ""
    u, v = (x - left) / width, (y - top) / height
    a, b, w, h = zone
    if not (0 <= u <= 1 and 0 <= v <= 1 and w > 0 and h > 0):
        return ""
    x, y = (u - a) / w, (v - b) / h
    if not (-1e-9 <= x <= 1.000000001 and -1e-9 <= y <= 1.000000001):
        return ""
    return f"{max(0, x) * 100:.1f}, {max(0, y) * 100:.1f}"


class Latest:
    """One pending timer, no trailing coordinate after Leave or widget destruction."""

    def __init__(self, widget, callback):
        self.widget, self.callback = widget, callback
        self.job = None

    def put(self, event):
        self.event = event
        if self.job is None:
            self.job = self.widget.after(33, self.flush)

    def flush(self):
        self.job = None
        self.callback(self.event)

    def cancel(self, _=None):
        if self.job is not None:
            self.widget.after_cancel(self.job)
            self.job = None


def track(widget, label, locate, hover=None):
    def update(event):
        value = locate(event.x, event.y)
        if value != label.cget("text"):
            label.configure(text=value)
        if hover:
            hover(event)

    latest = Latest(widget, update)

    def leave(event):
        latest.cancel()
        label.configure(text="")

    widget.bind("<Motion>", latest.put, add="+")
    widget.bind("<Leave>", leave, add="+")
    widget.bind("<Destroy>", latest.cancel, add="+")
    return latest


def floor_scene(canvas, box):
    """Freeze only the visible vectors, including personalised routes and boss numbers."""
    left, top, w, h = box
    scene = []
    for item in canvas.find_all():
        kind = canvas.type(item)
        if kind not in ("oval", "rectangle", "text", "line", "polygon"):
            continue
        xy = canvas.coords(item)
        points = [(x-left)/w if i % 2 == 0 else (x-top)/h for i, x in enumerate(xy)]
        options = {key: canvas.itemcget(item, key) for key in canvas.itemconfigure(item)
                   if key in ("fill", "outline", "width", "font", "text", "arrow", "arrowshape",
                              "capstyle", "joinstyle", "dash", "anchor")}
        scene.append((kind, points, options))
    return scene


def close(root):
    view = getattr(root, "_large_map", None)
    if view is not None:
        view.close()
        return True
    return False


class LargeMap(ttk.Frame):
    def __init__(self, root, title, load, scene=(), unit="Zone", walk=None, hazards=None):
        close(root)
        super().__init__(root, padding=8)
        root._large_map = self
        self.previous = root.focus_get()
        self.place(relwidth=1, relheight=1)
        self.lift()
        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 6))
        ttk.Button(controls, text="‹ Back", command=self.close).pack(side="left")
        self.fit = ttk.Button(controls, text="Fit", command=self.whole)
        self.fit.pack(side="right")
        self.fit_route = ttk.Button(controls, text="Fit to route", command=lambda: self.show(self.route))
        self.readout = ttk.Label(controls, width=15, foreground=theme.GOLD)
        self.readout.pack(side="right")
        ttk.Label(controls, text=unit + "  ").pack(side="right")
        ttk.Label(controls, text=title, font=theme.font(1, True)).pack(side="left", padx=12)
        self.hazards, self.start_view = hazards, None
        self.walk = walk        # a WalkEdit shared with the map this was opened from
        self.layer = None
        self.panning = False
        if walk:
            WalkBar(self, walk, wide=True).pack(fill="x", pady=(0, 6))
        self.help = ttk.Label(self, text="Loading map…")
        self.help.pack(side="bottom", fill="x", pady=(6, 0))
        if hazards:
            self.panel = HazardPanel(self, hazards, tall=True)
            ttk.Button(controls, text="Hazards", command=self.toggle_hazards).pack(side="left", padx=(0, 12))
        self.canvas = tk.Canvas(self, bg=theme.PANEL, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.focus_set()
        self.box = self.pin = self.press = self.image = self.route = None
        self.refit = None       # the last Fit, until the reader zooms or pans
        self.scene, self.step = scene, 0
        self.photo = self.drawn = self.job = None       # the scaled part of the picture, where it lies in the whole, a wheel's redraw
        self.latest = track(self.canvas, self.readout, self.locate, self.hover)
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Button-4>", self.wheel)
        self.canvas.bind("<Button-5>", self.wheel)
        self.canvas.bind("<Button-1>", self.start)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Button-3>", self.drop)
        self.canvas.bind("<Escape>", self.escape)
        self.canvas.bind("<KeyPress-space>", lambda _: setattr(self, "panning", True))
        self.canvas.bind("<KeyRelease-space>", lambda _: setattr(self, "panning", False))
        self.canvas.bind("<FocusOut>", lambda _: setattr(self, "panning", False))
        self.canvas.bind("<Configure>", self.resize)
        self.visit = Visit(self.winfo_exists)
        load(self.loaded, self.visit)

    def resume(self, view):
        """Carry on where another Large map with its hazards open was looking."""
        self.start_view = view
        self.toggle_hazards()

    def toggle_hazards(self):
        if self.panel.winfo_manager():
            self.panel.pack_forget()
        else:
            self.panel.pack(side="right", fill="y", padx=(8, 0), before=self.canvas)

    def view(self):
        """What is showing now, to open the map there again: (zoom step, middle)."""
        if not self.box:
            return 0, (.5, .5)
        left, top, w, h = self.box
        return self.step, ((self.canvas.winfo_width()/2-left)/w, (self.canvas.winfo_height()/2-top)/h)

    def close(self):
        self.master._large_map = None
        self.visit.end()
        if self.job is not None:
            self.after_cancel(self.job)
        self.destroy()
        if self.previous and self.previous.winfo_exists():
            self.previous.focus_set()

    def escape(self, _event):
        """Give up a drag first. Close the map only when there is none."""
        if not (self.layer and self.layer.cancel()):
            self.close()
        return "break"

    def loaded(self, result):
        if not self.winfo_exists():
            return
        if not result:
            self.help.configure(text="Map unavailable. Use Back to return.")
            return
        self.image, self.zone, *route = result
        if any(route):
            self.route = route[0]
            self.fit.configure(text="Fit to zone", command=lambda: self.show(self.zone))
            self.fit_route.pack(side="right", padx=(0, 4), after=self.fit)
        if self.walk or self.hazards:
            place = self.image.info["bounds"], lambda: self.box
            self.layer = Layers(self.hazards and HazardLayer(self.canvas, self.hazards, *place),
                                self.walk and WalkLayer(self.canvas, self.walk, *place))
        pan = "Drag the walk to change it   ·   Drag elsewhere, or with Space, to pan" if self.walk else "Drag to pan"
        self.help.configure(text=f"Wheel to zoom   ·   {pan}   ·   Click to copy   ·   Right-click to pin   ·   Esc to return")
        self.update_idletasks()
        if self.start_view:
            self.zoom(self.start_view[0], middle=self.start_view[1])
        else:
            self.whole()

    def whole(self):
        self.refit = self.whole
        self.zoom(0)

    def show(self, part):
        """Fill the window with one part of the picture, given in fractions of it."""
        left, top, wide, high = part
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        iw, ih = self.image.size
        whole = min(cw/iw, ch/ih)
        scale = min(cw / (iw*wide), ch / (ih*high))
        self.zoom(max(0, min(7, math.log(scale/whole, 1.35))), middle=(left + wide/2, top + high/2))
        self.refit = lambda: self.show(part)

    def locate(self, x, y):
        return coordinates(x, y, self.box, self.zone) if self.box else ""

    def resize(self, event):
        if self.box and self.refit:
            self.refit()

    def wheel(self, event):
        if self.box:
            self.refit = None
            delta = 1 if event.delta > 0 or event.num == 4 else -1
            self.zoom(max(0, min(7, self.step + delta)), event.x, event.y, later=True)
            self.latest.put(event)
        return "break"

    def zoom(self, step, x=None, y=None, middle=(.5, .5), later=False):
        """`later`: draw once all turns of the wheel that are waiting have been added up."""
        if self.image is None:
            return
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        iw, ih = self.image.size
        scale = min(min(cw/iw, ch/ih) * 1.35**step, (12_000_000 / (iw*ih))**.5)
        w, h = max(1, round(iw * scale)), max(1, round(ih * scale))
        if self.box and x is not None:
            a, b, old_w, old_h = self.box
            if (old_w, old_h) == (w, h):
                return
            left, top = x - (x-a)*w/old_w, y - (y-b)*h/old_h
        else:
            left, top = cw/2 - middle[0]*w, ch/2 - middle[1]*h
        self.box, self.step = (left, top, w, h), step
        if not later:
            self.draw()
        elif self.job is None:
            self.job = self.after_idle(self.draw)

    def draw(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None
        assert self.box
        left, top, w, h = self.box
        self.canvas.delete("all")
        self.drawn = None
        self.cover()
        for kind, points, options in self.scene:
            coords = [left + p*w if i % 2 == 0 else top + p*h for i, p in enumerate(points)]
            getattr(self.canvas, "create_" + kind)(*coords, **options)
        if self.layer:
            self.layer.drop()
            self.layer.draw()
        self.draw_pin()

    def cover(self):
        """Scale the part of the picture in view, with a margin to drag into. The whole of it is up to
        twelve million points, ten times what the window shows."""
        from PIL import Image, ImageTk
        assert self.box and self.image
        left, top, w, h = self.box
        iw, ih = self.image.size
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        across, down = (max(0, math.floor(-left)), min(w, math.ceil(cw-left))), (max(0, math.floor(-top)), min(h, math.ceil(ch-top)))
        if across[0] >= across[1] or down[0] >= down[1]:
            return              # dragged out of the window
        if self.drawn:
            a, b, c, d = self.drawn
            if a <= across[0] and b <= down[0] and across[1] <= c and down[1] <= d:
                return
        a, b = max(0, across[0]-cw//4), max(0, down[0]-ch//4)
        c, d = min(w, across[1]+cw//4), min(h, down[1]+ch//4)
        self.drawn = a, b, c, d
        # Across first, then down, as Pillow does with the whole picture. In one call it takes whichever is quicker for this
        # part, and sharp edges come out a little different.
        edge = math.ceil(3 * max(1, ih/h)) + 1
        first, last = max(0, math.floor(b*ih/h) - edge), min(ih, math.ceil(d*ih/h) + edge)
        rows = self.image.crop((0, first, iw, last)).resize((c-a, last-first), Image.Resampling.LANCZOS, box=(a*iw/w, 0, c*iw/w, last-first))
        self.photo = ImageTk.PhotoImage(rows.resize((c-a, d-b), Image.Resampling.LANCZOS, box=(0, b*ih/h - first, c-a, d*ih/h - first)),
                                        master=self.canvas)
        self.canvas.delete("picture")
        self.canvas.create_image(left+a, top+b, anchor="nw", image=self.photo, tags="picture")
        self.canvas.tag_lower("picture")

    def hover(self, event):
        if self.layer:
            over = self.layer.hover(event.x, event.y)
            self.canvas.configure(cursor="hand2" if over and not self.panning else "crosshair")

    def start(self, event):
        self.canvas.focus_set()
        if self.box:
            self.press = event.x, event.y, self.box
            if self.layer and not self.panning:
                self.layer.press(event)

    def drag(self, event):
        if self.layer and self.layer.drag(event):
            return
        if not self.press:
            return
        x, y, (left, top, w, h) = self.press
        self.refit = None
        a, b = left + event.x-x, top + event.y-y
        self.canvas.move("all", a-self.box[0], b-self.box[1])
        self.box = a, b, w, h
        self.cover()
        self.latest.put(event)

    def release(self, event):
        if self.layer and self.layer.release(event):
            self.press = None
            return
        if self.press and abs(event.x-self.press[0]) + abs(event.y-self.press[1]) < theme.dense(4):
            value = self.locate(event.x, event.y)
            if value:
                self.clipboard_clear()
                self.clipboard_append(value)
                self.help.configure(text="Copied " + value + "   ·   Wheel to zoom   ·   Drag to pan   ·   Right-click to pin")
        self.press = None

    def drop(self, event):
        if self.locate(event.x, event.y):
            a, b, w, h = self.box
            self.pin = (event.x-a)/w, (event.y-b)/h
            self.draw_pin()

    def draw_pin(self):
        self.canvas.delete("pin")
        if self.pin:
            left, top, w, h = self.box
            x, y = left + self.pin[0]*w, top + self.pin[1]*h
            r = theme.dense(7)
            self.canvas.create_oval(x-r, y-r, x+r, y+r, fill="#ffbf31", outline="#241900", width=theme.dense(2), tags="pin")
