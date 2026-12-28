"""A frame whose contents scroll while they are taller than the room they get."""
import tkinter as tk
from tkinter import ttk

WHEEL = ("<MouseWheel>", "<Button-4>", "<Button-5>")


class ScrollArea(tk.Frame):
    """What is to be scrolled goes into `content`. `fit(width, height)` lays it out for that much room and answers how
    tall it is then. The scroll bar takes some of the width, but only while it is needed."""

    def __init__(self, parent, fit, bg):
        super().__init__(parent, bg=bg)
        self.fit = fit
        self.canvas = tk.Canvas(self, width=1, height=1, bg=bg, highlightthickness=0)
        self.bar = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=bg)
        self.window = self.canvas.create_window(0, 0, anchor="nw", window=self.content)
        self.size = 0, 0
        self.bind("<Configure>", self._resized)
        self.canvas.bind("<Map>", lambda _e: self.settle())     # it doesn't put its contents back by itself
        self.wheel = "Wheel" + str(self)
        for event in WHEEL:
            self.bind_class(self.wheel, event, self._turn)
        self.bind_class(self.wheel, "<FocusIn>", self._reveal)

    def settle(self):
        """Call it when the contents have changed."""
        width, height = self.size
        if width < 2:                   # not on the screen yet
            return
        tall = self.fit(width, height)
        if tall > height:
            width -= self.bar.winfo_reqwidth()
            tall = self.fit(width, height)
            self.bar.pack(side="right", fill="y", before=self.canvas)
        else:
            self.bar.pack_forget()
        self.canvas.itemconfigure(self.window, width=width, height=max(tall, height))
        self.canvas.configure(scrollregion=(0, 0, width, tall))
        self._listen(self.content)

    def _resized(self, event):
        if (event.width, event.height) != self.size:
            self.size = event.width, event.height
            self.settle()

    def _listen(self, widget):
        """The wheel turns for whatever is under the pointer."""
        if self.wheel not in widget.bindtags():
            widget.bindtags((*widget.bindtags(), self.wheel))
        for child in widget.winfo_children():
            self._listen(child)

    def _reveal(self, event):
        """The keyboard went to something in it, which may be out of sight."""
        top = event.widget.winfo_rooty() - self.content.winfo_rooty()
        start, height = self.canvas.canvasy(0), self.canvas.winfo_height()
        if top < start or top + event.widget.winfo_height() > start + height:
            self.canvas.yview_moveto((top - height // 3) / max(1, self.content.winfo_height()))

    def _turn(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 or event.num == 4 else 1, "units")
