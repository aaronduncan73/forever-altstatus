"""The worn gear beside the character's picture: names in full, in whatever room there is."""
import tkinter as tk

from forever_app.window.theme import dense

NAME_ROOM = 118             # the narrowest a name column may be at text size 9, before the picture gives way
AROUND = 24                 # beside each weapon under the picture
ROW = 52                    # so that the two sides stay level, though only some pieces have a line for an enchant
APART = 1                   # above and below each piece, when the rows are as close as they get
BETWEEN = 40                # what the spaces between the columns come to
# Tried in turn until everything fits: the weapons' names beside their icons instead of below, and the picture.
WAYS = ((False, True), (True, True), (True, False))


def _labels(text):
    return [child for child in text.winfo_children() if isinstance(child, tk.Label)]


def _height(labels):
    return sum(label.winfo_reqheight() for label in labels)


def _longest(text):
    return max(label.winfo_reqwidth() for label in _labels(text))


def _shares(width, wants):
    """The room for each: an equal part, and what the others can spare."""
    return [max(width // len(wants), width - sum(wants) + want) for want in wants]


class DollFit:
    """Wraps the names to their columns. In a low window the rows move together, and the picture gives way when that
    isn't enough, or when the names need its room."""

    def __init__(self, grid, px):
        self.grid, self.px = grid, px
        self.clear()

    def clear(self):
        self.rows, self.weapons = {}, []
        self.icon, self.names = 0, [0, 0]               # how wide an icon and the longest name on each side are
        self.strip: tk.Frame | None = None              # where the weapons are
        self.picture: tk.Label | None = None
        self.picture_room = 0

    def add(self, line, box, text):
        """A piece in this row of the grid: the left one first, then the right one."""
        row = self.rows.setdefault(line, [])
        self.icon, self.names[len(row)] = max(self.icon, box.winfo_reqwidth()), max(self.names[len(row)], _longest(text))
        row.append((box, text))

    def add_weapon(self, box, text):
        """A piece in `strip`, below the rows."""
        self.weapons.append((box, text, _longest(text)))

    def natural(self):
        """The width that has every name on one line, with the picture between them."""
        return max(2 * self.icon + dense(BETWEEN) + self.picture_room + sum(self.names),
                   sum(name + dense(AROUND) for _box, _text, name in self.weapons))

    def show(self, picture, room):
        """`picture` stands in the middle column, which is `room` wide."""
        self.picture, self.picture_room = picture, room

    def fit(self, width, height):
        """Lay everything out for this much room. -> how tall it is then"""
        if width < 50 or not self.rows:
            return 0
        rows, drawn, below = [], 0, 0

        def tall(least):
            return max(drawn, sum(max(least, row) for row in rows)) + below
        for beside, pictured in WAYS:
            rows, drawn = self._sides(width, pictured)
            below = self._weapons(width, beside)
            if tall(0) <= height:
                break
        least = next((size for size in range(dense(ROW), 0, -1) if tall(size) <= height), 0)
        for line in self.rows:
            self.grid.rowconfigure(line, minsize=least)
        return tall(least)

    def _sides(self, width, pictured):
        """The columns with the picture between them. -> how tall each row has to be, and the picture"""
        free, drawn, taken = width - 2 * self.icon - dense(BETWEEN), 0, 0
        if self.picture and pictured and free - self.picture_room >= 2 * self.px(NAME_ROOM):
            self.picture.grid()
            drawn, taken = self.picture.winfo_reqheight(), self.picture_room
        elif self.picture:
            self.picture.grid_remove()
        self.grid.columnconfigure(2, minsize=taken)
        rooms = _shares(free - taken, self.names)
        for row in self.rows.values():
            for (_box, text), room in zip(row, rooms):
                self.wrap(_labels(text), room)
        needs = [max(max(box.winfo_reqheight(), _height(_labels(text))) for box, text in row) + 2 * dense(APART)
                 for row in self.rows.values()]
        return needs, drawn

    def _weapons(self, width, beside):
        """Their names go below the icons, or `beside` them. -> how tall that is"""
        if not self.strip:
            return 0
        above, below = (8, 0) if beside else (18, 4)
        self.strip.grid_configure(pady=(above, below))
        gap = 6 if beside else 0
        around = dense(AROUND) + (self.icon + dense(gap) if beside else 0)
        rooms = _shares(width, [name + around for _box, _text, name in self.weapons])
        tall = 0
        for (box, text, _name), room in zip(self.weapons, rooms):
            labels = _labels(text)
            self.wrap(labels, room - around, "w" if beside else "center")
            box.pack_configure(side="left" if beside else "top", padx=(0, gap))
            text.pack_configure(side="left" if beside else "top")
            sizes = box.winfo_reqheight(), _height(labels)
            tall = max(tall, max(sizes) if beside else sum(sizes))
        return dense(above) + tall + dense(below)

    @staticmethod
    def wrap(labels, room, anchor=None):
        for label in labels:
            side = anchor or str(label.cget("anchor"))
            label.configure(wraplength=max(dense(40), room), anchor=side, justify={"e": "right", "w": "left"}.get(side, "center"))
