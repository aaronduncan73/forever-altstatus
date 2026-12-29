"""Data > Flight times > Other players: share your own times as a file, and use what others sent."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from forever_app.maps import flightshare, flighttimes, journeyshare
from forever_app.program import errlog
from forever_app.window import theme
from forever_altstatus.journeys import exchange
from forever_ui.journey_share import TICK, table

NAMES = {1: "Alliance", 2: "Horde"}
SENT = ("Only what is ticked is saved: the two flight points, the seconds of each flight without the Frequent Flier perk, "
        "the month and the game version. No character is named. A random number stands for this copy of the program, "
        "so that your flights are never counted twice.")


def span(record):
    low, high = round(record.samples[0]), round(record.samples[-1])
    return f"{low}–{high} s" if high > low else f"{low} s"


class Ticks:
    """A list of flights to tick. `rows` are (record, words for the last column, can be ticked, is ticked)."""

    def __init__(self, box, name, last, changed):
        self.name, self.changed = name, changed
        self.rows, self.picked = [], set()
        self.list = table(box, (("#0", "Flight", 270), ("side", "Faction", 70), ("time", "Time", 90),
                                ("count", "Flights", 60), ("month", "Last flown", 80), ("last", last, 160)), 12)
        self.list.bind("<Button-1>", self.click)
        self.list.bind("<space>", lambda _: self.toggle())

    def fill(self, rows):
        self.rows = rows
        self.picked = {i for i, (_, _, can, ticked) in enumerate(rows) if can and ticked}
        self.list.delete(*self.list.get_children())
        for i, (r, words, _, _) in enumerate(rows):
            self.list.insert("", "end", iid=str(i), values=(NAMES[r.side], span(r), len(r.samples), r.month, words))
            self.label(i)
        self.changed()

    def label(self, i):
        record, _, can, _ = self.rows[i]
        tick = TICK[i in self.picked] if can else "   "
        self.list.item(str(i), text=f"{tick}  {self.name(record.start, record.end)}")

    def click(self, event):
        id = self.list.identify_row(event.y)
        if id:
            self.list.selection_set(id)
            self.list.focus(id)
            self.list.focus_set()
            return self.toggle()
        return None

    def toggle(self):
        for id in self.list.selection():
            if self.rows[int(id)][2]:
                self.picked ^= {int(id)}
                self.label(int(id))
        self.changed()
        return "break"

    @property
    def chosen(self):
        return [self.rows[i][0] for i in sorted(self.picked)]


class ShareFlights:
    """Tick your own times, and save them as a file."""

    def __init__(self, window, owner):
        self.window, self.owner, app = window, owner, owner.app
        self.scrub = journeyshare.scrubber(app)
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=SENT, justify="left", wraplength=theme.dense(700)).pack(anchor="w", pady=(0, 6))
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(700))
        self.ticks = Ticks(box, owner.name, "", self.sync)
        form = ttk.Frame(box)
        form.pack(fill="x", pady=(8, 0))
        self.credit = tk.StringVar(window, app.settings.get("share_credit", ""))
        self.reuse = tk.BooleanVar(window, False)
        ttk.Label(form, text="Credit me as (optional)").pack(side="left")
        ttk.Entry(form, textvariable=self.credit, width=28).pack(side="left", padx=6)
        ttk.Checkbutton(box, text="Others may share these on, with credit to me (CC BY 4.0)",
                        variable=self.reuse).pack(anchor="w", pady=4)
        bar = ttk.Frame(box)
        bar.pack(anchor="w")
        self.button = ttk.Button(bar, text="Save file…", command=self.save)
        self.button.pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Close", command=window.destroy).pack(side="left")
        self.note.pack(anchor="w", pady=(6, 0))
        self.ticks.fill([(r, *(("", True, True) if flightshare.usual(owner.om, r) else ("Unusual speed", True, False)))
                         for r in flightshare.mine(owner.om, owner.flown)])
        if self.scrub is None:
            self.note.configure(text="Can't check for your character names. Check access to SavedVariables.")
        elif not self.ticks.rows:
            self.note.configure(text="Nothing to share yet. The companion addon times your flights as you play. Whole flights "
                                     "from one flight point to the next can be shared.")

    def sync(self):
        if hasattr(self, "button"):
            self.button.state(["!disabled" if self.ticks.picked and self.scrub else "disabled"])

    def save(self):
        try:
            credit = exchange.credit(self.credit.get())
            if self.scrub is None or self.scrub(credit) != credit:
                raise ValueError("That credit holds one of your character, realm or account names. Use another alias.")
            doc = flightshare.pack(self.ticks.chosen, flightshare.sender(), credit, self.reuse.get())
            path = filedialog.asksaveasfilename(parent=self.window, title="Share flight times", filetypes=flightshare.FILES,
                                                initialfile="flights" + flightshare.ENDING,
                                                defaultextension=flightshare.ENDING)
            if not path:
                return
            journeyshare.write(path, doc)
        except (ValueError, OSError) as err:
            self.note.configure(text=str(err), foreground=theme.BAD)
            return
        self.owner.app.settings["share_credit"] = credit
        self.owner.app.saving.persist_settings()
        self.note.configure(text=f"Saved {len(doc['flights'])} in {Path(path).name}. Send that file.", foreground=theme.GOOD)


class ImportFlights:
    """What a file holds beside what is here. Nothing is kept until Import."""

    def __init__(self, window, owner, done):
        self.window, self.owner, self.done = window, owner, done
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        self.head = ttk.Label(box, text="Choose a file another player sent you.", foreground=theme.GOLD)
        self.head.pack(anchor="w", pady=(0, 6))
        self.buttons = {}
        self.ticks = Ticks(box, owner.name, "", self.sync)
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(8, 0))
        for text, action in (("Choose file…", self.choose), ("Import", self.accept), ("Close", window.destroy)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(700))
        self.note.pack(anchor="w", pady=(6, 0))
        self.sync()

    def sync(self):
        if self.buttons:
            self.buttons["Import"].state(["!disabled" if self.ticks.picked else "disabled"])

    def choose(self):
        path = filedialog.askopenfilename(parent=self.window, title="Import flight times", filetypes=flightshare.FILES)
        if not path:
            return
        try:
            offers = flightshare.offers(self.owner.om, flightshare.read(path))
        except (ValueError, OSError) as err:
            self.note.configure(text=f"{err} Nothing was changed.", foreground=theme.BAD)
            return
        self.load(Path(path).name, offers)

    def load(self, name, offers):
        by = offers[0][0].by
        self.head.configure(text=name + (f"  ·  from {by}" if by else ""))
        self.ticks.fill([(record, state, state not in (flightshare.SAME, flightshare.UNKNOWN), state in flightshare.TAKEN)
                         for record, state in offers])
        self.note.configure(foreground=theme.DIM, text=(
            "Tick what to keep. Your own flights always come first." if self.ticks.picked else
            "Nothing is ticked, for the reasons in the last column. Tick a flight to keep it all the same."
            if any(can for _, _, can, _ in self.ticks.rows) else "There is nothing new in this file."))

    def accept(self):
        chosen = self.ticks.chosen
        try:
            flightshare.add(chosen)
        except (ValueError, OSError) as err:
            errlog.note()
            self.note.configure(text=f"{err} Nothing was changed.", foreground=theme.BAD)
            return
        self.ticks.fill([])
        self.done()
        self.note.configure(text=f"Added {len(chosen)}. See Times to use, and press Save there to plan with them.",
                            foreground=theme.GOOD)


class OtherPlayers:
    """The page that lists what others sent."""

    def __init__(self, box, owner):
        self.owner, self.records, self.trouble = owner, (), False
        self.note = ttk.Label(box, justify="left", wraplength=theme.dense(780))
        self.note.pack(anchor="w", pady=(0, 6))
        self.list = table(box, (("#0", "Flight", 270), ("side", "Faction", 70), ("by", "From", 140), ("time", "Time", 90),
                                ("count", "Flights", 60), ("month", "Last flown", 80), ("mine", "Yours", 70)), 16)
        self.list.configure(selectmode="extended")
        self.list.bind("<<TreeviewSelect>>", lambda _: self.sync())
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(6, 0))
        self.buttons = {}
        for text, action in (("Share…", self.share), ("Import…", self.bring), ("Remove", self.remove)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.read()

    def read(self):
        try:
            self.records = flightshare.load()[1]
        except (OSError, ValueError, RecursionError):
            errlog.note()
            self.records, self.trouble = (), True
        self.fill()

    def fill(self):
        self.list.delete(*self.list.get_children())
        for i, r in enumerate(self.records):
            own = self.owner.flown.get((*r.route, ()))
            self.list.insert("", "end", iid=str(i), text=self.owner.name(r.start, r.end), values=(
                NAMES[r.side], r.by or "Another player", span(r), len(r.samples), r.month, f"{own.seconds:.0f} s" if own else ""))
        self.note.configure(text="The file with other players' flights could not be read, so nothing can be added." if self.trouble
                            else "Swap flight times with other players as a file. Theirs fill the gaps that you haven't flown yet: "
                                 "choose them under Times to use. Your own flights always come first.")
        self.sync()

    def sync(self):
        self.buttons["Remove"].state(["!disabled" if self.list.selection() else "disabled"])
        self.buttons["Import…"].state(["disabled" if self.trouble else "!disabled"])
        self.buttons["Share…"].state(["disabled" if self.trouble else "!disabled"])

    def share(self):
        return ShareFlights(self.owner.app.layout.child_window("Share flight times"), self.owner)

    def bring(self):
        return ImportFlights(self.owner.app.layout.child_window("Import flight times"), self.owner, self.changed)

    def changed(self):
        self.read()
        if self.list.winfo_exists():
            self.owner.compare()

    def remove(self):
        keys = {self.records[int(i)].key for i in self.list.selection()}
        try:
            flightshare.remove(keys)
            flighttimes.withdraw(flightshare.together(r for r in self.records if r.key not in keys))
        except (OSError, ValueError):
            errlog.note()
            self.note.configure(text="Could not write the file. Nothing was removed.")
            return
        self.changed()
        self.note.configure(text=f"Removed {len(keys)}. Your directions no longer use them.")
