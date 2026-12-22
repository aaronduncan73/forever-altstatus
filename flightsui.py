"""Data > Flight times: compare with InFlight, choose, and store."""
from functools import partial
from pathlib import Path
from tkinter import ttk

import errlog
import flighttimes
import theme
import travel

NAMES = {1: "Alliance", 2: "Horde"}


class FlightTimes:
    def __init__(self, app):
        self.app = app
        self.report = None
        self.window = app.child_window("Flight times")
        box = ttk.Frame(self.window, padding=12)
        box.pack(fill="both", expand=True)
        self.note = ttk.Label(box, justify="left", wraplength=720)
        self.note.pack(anchor="w", pady=(0, 6))
        self.list = ttk.Treeview(box, columns=("side", "now", "new", "why", "use"), height=16, selectmode="browse")
        for column, text, width in (("#0", "Flight", 250), ("side", "Faction", 70), ("now", "Now", 80),
                                    ("new", "InFlight", 70), ("why", "", 230), ("use", "Use it", 60)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=width)
        self.list.pack(fill="both", expand=True)
        self.list.bind("<Double-1>", lambda _: self.switch())
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(6, 0))
        self.buttons = {}
        for text, action in (("Use or keep", self.switch), ("Save", self.save), ("Undo last save", self.undo)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.status = ttk.Label(box, foreground=theme.GOLD)
        self.status.pack(anchor="w", pady=(6, 0))
        self.compare()

    def compare(self):
        self.choices = dict(flighttimes.stored()["choices"])
        try:
            addons = Path(self.app.game_addons or ".")
            self.om = travel.OpenMap(addons)
            saved = self.app.sv_dir.anchor if self.app.combined else self.app.sv_dir
            self.report = flighttimes.check(self.om, addons / "InFlight", Path(saved) / "InFlight.lua")
        except (flighttimes.Unsupported, OSError) as err:
            errlog.note()
            self.note.configure(text=f"{err}. The times already stored stay in use.")
        else:
            r = self.report
            self.note.configure(text=(
                f"InFlight {r.version} agrees with {r.agree} measured flights. These {len(r.rows)} differ. Times that "
                "replace an estimate at a normal speed are used. Check the others on a real flight before using them. "
                "Double-click a flight to change it."))
        self.fill()

    def used(self, row):
        return self.choices.get(row.key, row.advice == flighttimes.USE)

    def fill(self):
        chosen = self.list.selection()
        self.list.delete(*self.list.get_children())
        for row in self.report.rows if self.report else ():
            a, b = (self.om.short(self.om.nodes[n][0]) for n in (row.start, row.end))
            now = f"{row.current:.0f} s" + (" (est.)" if row.estimated else "")
            self.list.insert("", "end", iid=row.key, text=f"{a} → {b}", values=(
                NAMES[row.side], now, f"{row.seconds:.0f} s", row.reason, "Yes" if self.used(row) else "No"))
        if chosen and self.list.exists(chosen[0]):
            self.list.selection_set(chosen[0])
        for text, ready in (("Use or keep", self.report), ("Save", self.report),
                            ("Undo last save", flighttimes.stamp(Path(str(flighttimes.PATH) + ".bak")))):
            self.buttons[text].state(["!disabled" if ready else "disabled"])

    def switch(self):
        picked = self.list.selection()
        row = next((r for r in self.report.rows if picked and r.key == picked[0]), None) if self.report else None
        if row:
            self.choices[row.key] = not self.used(row)
            self.fill()

    def attempt(self, work, done):
        try:
            text = done if work() is not False else "Nothing had changed."
        except (OSError, ValueError):
            errlog.note()
            text = "Could not write the file. The flight times are as they were."
        self.status.configure(text=text)
        self.fill()

    def save(self):
        count = sum(map(self.used, self.report.rows))
        self.attempt(partial(flighttimes.save, self.report, self.choices), f"Saved. {count} InFlight times are in use.")

    def undo(self):
        self.attempt(flighttimes.undo, "Back to the times before the last save.")
        self.choices = dict(flighttimes.stored()["choices"])
        self.fill()


def open_window(app):
    return FlightTimes(app)
