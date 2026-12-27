"""Links in a text, for the mouse and the keyboard: Tab stops once at the text, the arrows go from link to link."""
from typing import NamedTuple

from forever_app.window import theme, widgets
from forever_app.window.listkeys import go_to

PICKED = "picked"               # the link the keyboard is on
SIDEWAYS = {"Left": -1, "Right": 1}
ROWS = 3                        # how far Up and Down scroll while there is no link to go to


class Place(NamedTuple):
    """Where a link is. In reading order when sorted."""
    line: int
    column: int
    end: str
    tag: str


def beside(lines, now, key):
    """Which link an arrow key leads to, or None. `lines` has the line of each link in reading order, and `now` is the one
    it starts from. Left and Right follow that order. Up and Down go to the same place in the nearest line with links."""
    if key in SIDEWAYS:
        there = now + SIDEWAYS[key]
        return there if 0 <= there < len(lines) else None
    line = max((n for n in lines if n < lines[now]), default=None) if key == "Up" else min(
        (n for n in lines if n > lines[now]), default=None)
    if line is None:
        return None
    return lines.index(line) + min(now - lines.index(lines[now]), lines.count(line) - 1)


def of(text, tooltip=None):
    """The links of this text. Whoever writes in it adds to the same ones, so that the keyboard passes them all."""
    if not hasattr(text, "links"):
        text.links = TextLinks(text, tooltip or widgets.Tooltip(text))
    return text.links


class TextLinks:
    """Call `clear` before each drawing, then give words the tag that `add` returns, or let `insert` do both."""

    def __init__(self, text, tooltip):
        self.text, self.tooltip = text, tooltip
        self.actions = {}               # tag -> what following the link does
        self.tips = {}                  # tag -> gives (lines, colour) to show while the mouse is over it
        self.over = None                # the link under the mouse
        self.at = 0                     # the link the keyboard is on, counted from the first
        self.marked = False             # whether it is marked: only while the keyboard is here
        text.tag_configure("action", underline=True)
        text.tag_configure(PICKED, background=theme.SELECT, foreground=theme.WHITE)
        text.configure(takefocus=self.wanted)
        # Clicks go through the widget, not the tags: a tag binding only fires
        # once Tk's "current" mark is on that tag, which can lag behind the
        # pointer (or be unset before the first Enter) on Windows.
        for event, action in (("<Button-1>", self.click), ("<Motion>", self.point), ("<Leave>", self.leave),
                              ("<Unmap>", self.leave), ("<<TraverseIn>>", self.arrive), ("<FocusOut>", self.depart)):
            text.bind(event, action, add="+")
        for key in ("Left", "Right", "Up", "Down"):
            text.bind("<%s>" % key, self.move)
        text.bind("<Alt-Left>", lambda _e: None)        # Back, not the link before
        for key in ("Home", "End"):
            text.bind("<%s>" % key, self.edge)
        text.bind("<Return>", self.press)
        text.bind("<Shift-Tab>", self.back)

    # ---- drawing ----------------------------------------------------------------------
    def clear(self):
        """The text is about to be drawn again. A keyboard that is here goes on at the same count."""
        self.actions.clear()
        self.tips.clear()
        self.leave()
        if self.marked:
            self.text.after_idle(lambda: widgets.is_open(self.text) and self.mark())

    def add(self, action, tip=None):
        """-> the tag that makes words a link."""
        tag = "link%d" % len(self.actions)
        self.actions[tag] = action
        if tip:
            self.tips[tag] = tip
        return tag

    def insert(self, words, style="", action=None):
        """Put words at the end, underlined when there is something to follow."""
        self.text.insert("end", words, (style, "action", self.add(action)) if action else style)

    # ---- the mouse ----------------------------------------------------------------------
    def under(self, event):
        return next((tag for tag in self.text.tag_names("@%d,%d" % (event.x, event.y)) if tag in self.actions), None)

    def point(self, event):
        tag = self.under(event)
        if tag == self.over:
            return
        self.leave()
        if tag:
            self.over = tag
            self.text.configure(cursor="hand2")
            if tag in self.tips:
                self.tooltip.show(event, *self.tips[tag]())

    def leave(self, _event=None):
        if self.over:
            self.over = None
            self.text.configure(cursor="arrow")
            self.tooltip.hide()

    def click(self, event):
        tag = self.under(event)
        if tag:
            self.at = [place.tag for place in self.places()].index(tag)
            self.follow(tag)

    def follow(self, tag):
        self.tooltip.hide()
        self.actions[tag]()

    # ---- the keyboard -------------------------------------------------------------------
    def wanted(self, _path=None):
        """Whether Tab stops here: with a link to follow, or more text than fits."""
        return int(self.text.winfo_viewable() and (bool(self.actions) or self.text.yview() != (0.0, 1.0)))

    def places(self):
        """Every link in reading order."""
        found = []
        for tag in self.actions:
            ranges = self.text.tag_ranges(tag)
            if ranges:
                line, column = str(ranges[0]).split(".")
                found.append(Place(int(line), int(column), str(ranges[-1]), tag))
        return sorted(found)

    def in_view(self, places):
        """The counts of those that can be seen."""
        corners = "@0,0", "@%d,%d" % (self.text.winfo_width(), self.text.winfo_height())
        first, last = (tuple(map(int, self.text.index(corner).split("."))) for corner in corners)
        return [n for n, place in enumerate(places) if first <= place[:2] <= last]

    def arrive(self, _event=None):
        """The keyboard came here: mark the link it was on, or the first that can be seen."""
        self.marked = True
        places = self.places()
        seen = self.in_view(places)
        if seen:
            now = self.now(places)
            self.at = now if now in seen else seen[0]
            self.mark()

    def depart(self, _event=None):
        """The keyboard went to another control. The mark stays while another program has it."""
        if str(self.text.tk.call("focus")) not in ("", str(self.text)):
            self.marked = False
            self.mark()

    def now(self, places):
        """The count of the link it is on. A page that is still being worked out can have fewer than before."""
        return min(self.at, len(places) - 1)

    def mark(self):
        """Show which link the keyboard is on. -> its place"""
        self.text.tag_remove(PICKED, "1.0", "end")
        places = self.places() if self.marked else ()
        if not places:
            return None
        place = places[self.now(places)]
        self.text.tag_add(PICKED, "%d.%d" % place[:2], place.end)
        self.text.tag_raise(PICKED)
        return place

    def move(self, event):
        """An arrow key. Up and Down scroll while the next link that way is out of sight, so no text is passed by."""
        if not self.marked:
            self.arrive()
            return "break"
        key, places = event.keysym, self.places()
        seen, now = self.in_view(places), self.now(places)
        if places and (now in seen or key in SIDEWAYS):
            there = beside([place.line for place in places], now, key)
        else:                                   # it was scrolled away: go on from what can be seen
            there = seen[-1 if key == "Up" else 0] if seen else None
        if key not in SIDEWAYS and there not in seen:
            self.text.yview_scroll(-ROWS if key == "Up" else ROWS, "units")
            if there not in self.in_view(places):
                return "break"
        if there is not None:
            self.go(there)
        return "break"

    def go(self, there):
        self.at = there
        place = self.mark()
        if place:
            self.text.see(place.end + "-1c")
            self.text.see("%d.%d" % place[:2])

    def edge(self, event):
        """Home and End: the first or the last link, and that end of the text."""
        last = event.keysym == "End"
        self.marked, self.at = True, max(0, len(self.places()) - 1) if last else 0
        self.mark()
        self.text.yview_moveto(1 if last else 0)
        return "break"

    def press(self, _event=None):
        place = self.mark()
        if place:
            self.follow(place.tag)
        return "break"

    def back(self, _event=None):
        """Tk stops Shift+Tab in every text, even where nothing can be typed."""
        go_to(self.text.tk_focusPrev())
        return "break"
