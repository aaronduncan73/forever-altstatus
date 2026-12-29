"""The list of saved journeys, and the form that names one."""
from dataclasses import replace
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_altstatus.journeys.book import LONGEST


class SaveJourney:
    """Name the walk on the map. `fresh` is that walk; `old` is the saved journey it came from."""

    def __init__(self, window, fresh, old, rules, save):
        self.window, self.fresh, self.old, self.rules, self.save = window, fresh, old, rules, save
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        shown = old or fresh
        self.name = tk.StringVar(window, shown.name)
        self.quest = tk.StringVar(window, shown.quest or "")
        self.keep = tk.BooleanVar(window, bool(shown.rules))
        ttk.Label(box, text=f"{fresh.start_name or 'Start'} → {fresh.end_name or 'Destination'}",
                  foreground=theme.GOLD).pack(anchor="w", pady=(0, 6))
        for text, variable, width in (("Name", self.name, 40), ("Quest number (optional)", self.quest, 10)):
            ttk.Label(box, text=text).pack(anchor="w")
            ttk.Entry(box, textvariable=variable, width=width).pack(anchor="w", pady=(0, 6))
        ttk.Label(box, text="Notes").pack(anchor="w")
        self.notes = tk.Text(box, width=46, height=5, wrap="word", bg=theme.PANEL, fg=theme.TEXT,
                             insertbackground=theme.TEXT, relief="flat")
        self.notes.insert("1.0", shown.notes)
        self.notes.pack(anchor="w", pady=(0, 6))
        ttk.Checkbutton(box, text=f"Keep today's hazards with it ({len(rules)})", variable=self.keep).pack(anchor="w")
        ttk.Label(box, text="Otherwise it always follows the hazards on the map.", foreground=theme.DIM).pack(anchor="w")
        self.note = ttk.Label(box, foreground=theme.BAD)
        self.note.pack(anchor="w", pady=4)
        bar = ttk.Frame(box)
        bar.pack(anchor="w")
        if old:
            ttk.Button(bar, text="Update", style="Accent.TButton", command=lambda: self.finish(old.id)).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Save as new" if old else "Save", style="TButton" if old else "Accent.TButton",
                   command=lambda: self.finish(fresh.id)).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Cancel", command=window.destroy).pack(side="left")

    def finish(self, id):
        name, quest = self.name.get().strip(), self.quest.get().strip()
        if not name:
            self.note.configure(text="Give it a name.")
        elif quest and not (quest.isdecimal() and 0 < int(quest) < 10**7):
            self.note.configure(text="A quest number has digits only.")
        else:
            self.save(replace(self.fresh, id=id, name=name[:LONGEST["name"]], quest=int(quest) if quest else None,
                              notes=self.notes.get("1.0", "end-1c")[:LONGEST["notes"]],
                              rules=self.rules if self.keep.get() else None))
            self.window.destroy()


class SavedJourneys:
    """`owner` stores the book: book, store_journey, drop_journey, show_journey and app."""

    def __init__(self, window, owner):
        self.window, self.owner = window, owner
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        self.list = ttk.Treeview(box, columns=("from", "to", "state"), height=10, selectmode="browse")
        for column, text, width in (("#0", "Journey", 190), ("from", "From", 160), ("to", "To", 160), ("state", "", 170)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=theme.dense(width))
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.sync())
        self.list.bind("<Double-1>", lambda _: self.open())
        form = ttk.Frame(box)
        form.pack(fill="x", pady=6)
        self.name = tk.StringVar(window)
        ttk.Label(form, text="Name").pack(side="left")
        ttk.Entry(form, textvariable=self.name, width=30).pack(side="left", padx=4)
        bar = ttk.Frame(box)
        bar.pack(fill="x")
        self.buttons = {}
        for parent, text, action in (
                (form, "Save name and notes", self.rename), (bar, "Open", self.open), (bar, "Reverse", self.reverse),
                (bar, "Duplicate", self.duplicate), (bar, "Turn off", self.toggle), (bar, "Quest", self.quest),
                (bar, "Delete", self.delete)):
            button = self.buttons[text] = ttk.Button(parent, text=text, width=0, command=action)
            button.pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Share…", width=0, command=lambda: self.leave(owner.share_journeys)).pack(side="left", padx=(12, 6))
        ttk.Button(bar, text="Import…", width=0, command=lambda: self.leave(owner.import_journeys)).pack(side="left")
        ttk.Button(bar, text="Recorded walks…", width=0,
                   command=lambda: self.leave(owner.open_walks)).pack(side="left", padx=(6, 0))
        self.notes = tk.Text(box, width=60, height=4, wrap="word", bg=theme.PANEL, fg=theme.TEXT,
                             insertbackground=theme.TEXT, relief="flat")
        self.notes.pack(fill="x", pady=(6, 0))
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(640))
        self.note.pack(fill="x", pady=(6, 0))
        self.fill()

    @property
    def chosen(self):
        picked = self.list.selection()
        return next((j for j in self.owner.shown("journeys") if picked and j.id == picked[0]), None)

    def fill(self, select=None):
        journeys = self.owner.shown("journeys")
        self.list.delete(*self.list.get_children())
        for j in journeys:
            state = "Off" if not j.on else f"With its own {len(j.rules)} hazards" if j.rules is not None else ""
            given = "Comes with the program" if self.owner.given("journeys", j.id) else ""
            state = " · ".join(filter(None, (state, given, "Walked" if j.walked else "", j.by and f"By {j.by}")))
            self.list.insert("", "end", iid=j.id, text=j.name, values=(j.start_name, j.end_name, state))
        if select and self.list.exists(select):
            self.list.selection_set(select)
        self.sync()

    def sync(self):
        j = self.chosen
        given = j and self.owner.given("journeys", j.id)
        for text, button in self.buttons.items():
            ready = j and (text != "Open" or j.on) and (text != "Quest" or j.quest) and not (
                given and text in ("Delete", "Save name and notes"))
            button.state(["!disabled" if ready else "disabled"])
        self.buttons["Turn off"].configure(text="Turn off" if not j or j.on else "Turn on")
        self.name.set(j.name if j else "")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", j.notes if j else "")
        self.note.configure(text="Open works it out again for the character in use. The saved journey stays as it is."
                            if self.owner.shown("journeys") else
                            "Nothing saved yet. Open a map with directions and press Save journey below it, "
                            "or record a walk in game.")

    def leave(self, action):
        self.window.destroy()
        action()

    def store(self, journey):
        self.owner.store_journey(journey)
        self.fill(journey.id)

    def rename(self):
        name = self.name.get().strip()
        if self.chosen and name:
            self.store(replace(self.chosen, name=name[:LONGEST["name"]],
                               notes=self.notes.get("1.0", "end-1c")[:LONGEST["notes"]]))

    def open(self):
        j = self.chosen
        if j and j.on:
            self.window.destroy()
            self.owner.show_journey(j)

    def reverse(self):
        self.store(self.chosen.back())

    def duplicate(self):
        self.store(self.chosen.copy())

    def toggle(self):
        j = self.chosen
        self.owner.switch("journeys", j)
        self.fill(j.id)

    def quest(self):
        self.owner.app.panel.open_quest(self.chosen.quest)

    def delete(self):
        from tkinter import messagebox
        j = self.chosen
        if messagebox.askyesno("Delete journey", f"Delete “{j.name}”?", parent=self.window):
            self.owner.drop_journey(j.id)
            self.fill()
