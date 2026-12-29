"""Arrow keys, Enter and the menu key for things drawn on a canvas."""
from types import SimpleNamespace

from forever_app.window import theme
from forever_app.window.listkeys import menu_keys

RING = "keyboard-ring"
STEP = {"Left": -1, "Right": 1}


def beside(boxes, now, key):
    """The place an arrow key leads to from `now`. Left and Right follow the order of `boxes`, so everything can be
    reached. Up and Down go to the nearest box on that side, or along the order where there is none."""
    if key in STEP:
        return max(0, min(len(boxes) - 1, now + STEP[key]))
    sign = -1 if key == "Up" else 1
    x, y = middle(boxes[now])
    height = boxes[now][3] - boxes[now][1]
    found = []
    for i, box in enumerate(boxes):
        bx, by = middle(box)
        if sign * (by - y) > height / 2:
            found.append((sign * (by - y) + 2 * abs(bx - x), i))
    return min(found)[1] if found else now


def middle(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


class CanvasKeys:
    """Move a ring between the places drawn on `canvas`. Tab reaches the canvas like any other control.

    `places()` lists (what it is, its box) in reading order. `open(what)` answers Enter, and `menu(event, what)` the
    menu key. `hover(event, what)` shows what pointing at it would, and `leave()` takes that away. Call `redrawn`
    after each drawing."""

    def __init__(self, canvas, places, open, *, menu=None, hover=None, leave=None):
        self.canvas, self.places, self.open = canvas, places, open
        self.menu, self.hover, self.leave = menu, hover, leave
        self.at, self.shown = 0, False
        canvas.configure(takefocus=True)
        for key in ("Left", "Right", "Up", "Down"):
            canvas.bind("<%s>" % key, self.move)
        canvas.bind("<Alt-Left>", lambda _e: None)      # Back, not the place before
        canvas.bind("<Return>", self.press)
        if menu:
            for key in menu_keys(canvas):
                canvas.bind(key, self.press_menu)
        canvas.bind("<FocusIn>", self.enter, add="+")
        canvas.bind("<FocusOut>", self.blur, add="+")

    def enter(self, _event=None):
        self.shown = True
        self.ring()

    def blur(self, _event=None):
        self.shown = False
        self.canvas.delete(RING)
        if self.leave:
            self.leave()

    def redrawn(self):
        """The drawing is new, and may hold fewer places. The ring stays at the same count."""
        if self.shown:
            self.ring()

    def current(self):
        """(what, box, all the boxes), or None with nothing to land on."""
        places = self.places()
        if not places:
            return None
        self.at = min(self.at, len(places) - 1)
        return (*places[self.at], [box for _, box in places])

    def ring(self, tell=False):
        self.canvas.delete(RING)
        now = self.current()
        if now is None:
            return
        what, (left, top, right, bottom), _ = now
        out, room = theme.dense(3), theme.dense(12)
        self.canvas.create_rectangle(left - out, top - out, right + out, bottom + out, outline=theme.LINK, width=theme.dense(2), tags=RING)
        self.bring_into_view(top - room, bottom + room)
        if tell and self.hover:
            self.hover(self.place(right, bottom), what)

    def bring_into_view(self, top, bottom):
        region = str(self.canvas.cget("scrollregion")).split()
        if len(region) != 4 or float(region[3]) <= self.canvas.winfo_height():
            return
        seen = self.canvas.canvasy(0)
        if top < seen or bottom > seen + self.canvas.winfo_height():
            start = top if top < seen else bottom - self.canvas.winfo_height()
            self.canvas.yview_moveto(max(0, start) / float(region[3]))

    def place(self, x, y):
        """A stand-in for the mouse event, at a spot on the drawing."""
        x, y = int(x - self.canvas.canvasx(0)), int(y - self.canvas.canvasy(0))
        return SimpleNamespace(x=x, y=y, x_root=self.canvas.winfo_rootx() + x, y_root=self.canvas.winfo_rooty() + y)

    def move(self, event):
        now = self.current()
        if now:
            self.at = beside(now[2], self.at, event.keysym)
            self.shown = True
            self.ring(tell=True)        # not on arriving: a tooltip can take the focus for a moment, which would repeat
        return "break"

    def press(self, _event=None):
        now = self.current()
        if now:
            self.open(now[0])
        return "break"

    def press_menu(self, _event=None):
        now = self.current()
        if now:
            self.menu(self.place(*now[1][2:]), now[0])
        return "break"
