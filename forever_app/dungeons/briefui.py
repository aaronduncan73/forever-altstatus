"""In-window Brief controls. A new boss or scope creates a fresh copy cursor."""
import tkinter as tk
from tkinter import ttk

from forever_app.dungeons import strategies
from forever_app.window import theme, widgets


def show(card, value):
    pieces = list(strategies.chat_pieces(value))
    total = len(pieces)
    index = 0
    text = card.reader()
    text.configure(exportselection=False, selectforeground=theme.TEXT,
                   inactiveselectbackground=theme.SELECT)
    text.insert("1.0", value or "Add a summary, abilities or assignments to brief the group.")
    text.configure(state="disabled")

    def select(first="1.0", last="end-1c"):
        text.tag_remove("sel", "1.0", "end")
        text.tag_add("sel", first, last)
        text.see(first)
        text.focus_set()

    def copy(content):
        try:
            card.clipboard_clear()
            card.clipboard_append(content)
        except tk.TclError:
            status.configure(text="Clipboard unavailable. Try again.")
            return False
        return True

    def copy_all():
        if copy(value):
            select()
            status.configure(text="Copied with assigned names")

    def label():
        return f"Copy line {index + 1} of {total}" if total else "Copy line"

    def copy_next():
        nonlocal index
        number, start, end, content = pieces[index]
        if copy(content):
            select(f"{number}.0 + {start} chars", f"{number}.0 + {end} chars")
            status.configure(text=f"Copied line {index + 1} of {total} · includes assigned names")
            index = (index + 1) % total
            step.configure(text=label())

    bar = ttk.Frame(card.tools)
    bar.pack(fill="x")
    ttk.Checkbutton(bar, text="Whole instance", variable=card.all_bosses,
                    command=card.render).pack(side="left", padx=(0, 8))
    step = ttk.Button(bar, text=label(), command=copy_next, width=0)
    whole = ttk.Button(bar, text="Copy", command=copy_all, width=0)
    pick = ttk.Button(bar, text="Select All", command=select, width=0)
    for button in (step, whole, pick):
        button.pack(side="left", padx=(0, 6))
        if not total:
            button.state(["disabled"])
    widgets.wrap_controls(bar, 1, 1, 1, 1)
    count = "1 line" if total == 1 else f"{total} lines"
    status = ttk.Label(card.tools, text=count + " · includes assigned names", foreground=theme.DIM)
    status.pack(anchor="w")
