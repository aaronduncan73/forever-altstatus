"""What a page says while it has nothing to show: where its contents come from, and a button for whatever is missing."""
import tkinter as tk
from tkinter import ttk
from typing import NamedTuple

from addonhelp import OWN, fix
import theme

ONCE = "Log each character in and out once."


class Need(NamedTuple):
    title: str
    source: str
    addon: str          # its folder
    then: str           # what to do in the game


NEEDS = {
    "professions": Need("No professions yet", "They come from Altoholic.", "Altoholic", ONCE),
    "recipes": Need("No recipes yet", "They come from the companion addon.", OWN, "Open each profession window once, and log out."),
    "reputation": Need("No reputations yet", "They come from Altoholic.", "Altoholic", ONCE),
    "skills": Need("No weapon skills yet", "They come from the companion addon.", OWN, ONCE),
    "bags": Need("No bags yet", "They come from Altoholic.", "Altoholic", ONCE),
    "items": Need("No items yet", "Bags, bank and mail come from Altoholic.", "Altoholic", ONCE),
    "market": Need("No auction prices yet", "They come from the Auctionator addon.", "Auctionator",
                   "Do a full scan at the auction house, and log out or type /reload."),
}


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
        for child in note.winfo_children():
            child.destroy()
        self.fill(note, NEEDS[page])
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()

    def fill(self, note, need):
        help_with = fix(self.app, need.addon)
        then = f"After that, {need.then[0].lower()}{need.then[1:]}" if help_with.button else need.then
        for words, colour, font in ((need.title, theme.TEXT, theme.font(1, True)),
                                    (" ".join(filter(None, (need.source, help_with.words, then))), theme.DIM, theme.font())):
            tk.Label(note, text=words, bg=theme.PANEL, fg=colour, font=font, justify="center",
                     wraplength=self.app.layout.px(420)).pack(pady=(0, 8))
        row = tk.Frame(note, bg=theme.PANEL)
        row.pack()
        for text, command in ((help_with.button, help_with.run), ("Open Setup check", self.app.open_setup_check)):
            if text:
                ttk.Button(row, text=text, command=command).pack(side="left", padx=4)
