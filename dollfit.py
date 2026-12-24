"""The worn gear beside the character's picture: names in full, in whatever room there is."""
import tkinter as tk

NAME_ROOM = 118             # the narrowest a name column may be, in 96 dpi pixels, before the picture gives way
AROUND = 24                 # beside each weapon under the picture


class DollFit:
    """Wraps the names to their columns, and takes the picture away while they need its room."""

    def __init__(self, grid, px):
        self.grid, self.px = grid, px
        self.names, self.weapons, self.boxes = [], [], []
        self.picture, self.picture_room, self.natural = None, 0, 0
        grid.bind("<Configure>", lambda event: self.fit(event.width), add="+")

    def clear(self):
        self.names, self.weapons, self.boxes = [], [], []
        self.picture, self.picture_room = None, 0

    def add(self, box, text, weapon=False):
        labels = [child for child in text.winfo_children() if isinstance(child, tk.Label)]
        (self.weapons if weapon else self.names).extend(labels)
        if not weapon:
            self.boxes.append(box)

    def show(self, picture, room):
        """`picture` stands in the middle column, which is `room` wide."""
        self.picture, self.picture_room = picture, room

    def fit(self, width):
        if width < 50 or not self.names:
            return
        free = width - 2 * max(box.winfo_reqwidth() for box in self.boxes) - 40
        side = (free - self.picture_room) // 2
        if self.picture is not None:
            wanted = side >= self.px(NAME_ROOM)
            if wanted:
                self.picture.grid()
            else:
                self.picture.grid_remove()
                side = free // 2
            self.grid.columnconfigure(2, minsize=self.picture_room if wanted else 0)
        self.wrap(self.names, side)
        self.wrap(self.weapons, width // 3 - AROUND)

    @staticmethod
    def wrap(labels, room):
        for label in labels:
            justify = {"e": "right", "w": "left"}.get(str(label.cget("anchor")), "center")
            label.configure(wraplength=max(40, room), justify=justify)
