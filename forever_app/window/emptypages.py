"""What a page says while it has nothing to show: where its contents come from, and a button for whatever is missing."""
import tkinter as tk
from tkinter import ttk
from typing import NamedTuple

from forever_app.start.addonhelp import OWN, fix
from forever_app.window import theme

ONCE = "Log each character in and out once."
FROM_OURS = "They come from the companion addon."


class Need(NamedTuple):
    title: str
    source: str
    addon: str          # its folder
    then: str           # what to do in the game


NEEDS = {
    "professions": Need("No professions yet", FROM_OURS, OWN, ONCE),
    "untrained": Need("No professions yet", "None of your characters has learned one.", OWN, "Learn one from a trainer, and log out."),
    "recipes": Need("No recipes yet", FROM_OURS, OWN, "Open each profession window once, and log out."),
    "reputation": Need("No reputations yet", FROM_OURS, OWN, ONCE),
    "skills": Need("No weapon skills yet", FROM_OURS, OWN, ONCE),
    "gear": Need("No gear yet", "It comes from the companion addon.", OWN, ONCE),
    "bags": Need("No bags yet", FROM_OURS, OWN, ONCE),
    "items": Need("No items yet", "Bags, bank and mail come from the companion addon.", OWN, ONCE),
    "market": Need("No auction prices yet", "They come from the Auctionator addon.", "Auctionator",
                   "Do a full scan at the auction house, and log out or type /reload."),
}


def no_profession(known):
    """Why there is none to show, or None. Without one there is no window to open for recipes either. `known`: {who: theirs}"""
    return None if any(known.values()) else "untrained" if known else "professions"


class EmptyPages:
    """The notes that lie over the empty lists of one window."""

    def __init__(self, app):
        self.app = app
        self.shown = {}                     # widget -> the note over it

    def show(self, widget, page):
        """Lay the note for `page` over `widget`, or take it away (None)."""
        note = self.shown.get(widget)
        if note is not None and page is None:
            note.place_forget()
        if page is None:
            return
        if note is None:
            note = self.shown[widget] = tk.Frame(widget, bg=theme.PANEL, padx=18, pady=14)
            widget.bind("<Configure>", lambda event: self.wrap(note, event.width), add="+")
        for child in note.winfo_children():
            child.destroy()
        self.fill(note, NEEDS[page])
        self.wrap(note, widget.winfo_width())
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()

    def wrap(self, note, room):
        """No wider than what it lies over. A list that wasn't on show yet has no width."""
        px = self.app.layout.px
        for label in note.winfo_children():
            if isinstance(label, tk.Label):
                label.configure(wraplength=min(px(420), max(px(200), room - theme.dense(40))) if room > 1 else px(420))

    def fill(self, note, need):
        help_with = fix(self.app, need.addon)
        then = f"After that, {need.then[0].lower()}{need.then[1:]}" if help_with.button else need.then
        for words, colour, font in ((need.title, theme.TEXT, theme.font(1, True)),
                                    (" ".join(filter(None, (need.source, help_with.words, then))), theme.DIM, theme.font())):
            tk.Label(note, text=words, bg=theme.PANEL, fg=colour, font=font, justify="center").pack(pady=(0, 8))
        row = tk.Frame(note, bg=theme.PANEL)
        row.pack()
        for text, command in ((help_with.button, help_with.run), ("Open Setup check", self.app.open_setup_check)):
            if text:
                ttk.Button(row, text=text, command=command).pack(side="left", padx=4)
