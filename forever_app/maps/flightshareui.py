"""Data > Flight times > Other players: share your own times, and use what others sent."""
from tkinter import ttk

from forever_app.maps import flightshare, flighttimes
from forever_app.program import errlog
from forever_app.window import swapui, theme
from forever_ui.journey_share import table

NAMES = {1: "Alliance", 2: "Horde"}


def span(record):
    low, high = round(record.samples[0]), round(record.samples[-1])
    return f"{low}–{high} s" if high > low else f"{low} s"


class Flights(swapui.Kind):
    """`owner` is the window with the flight times."""
    swap = flightshare.SWAP
    sent = ("Only what is ticked is sent: the two flight points, the seconds of each flight without the Frequent Flier perk, "
            "the month and the game version. No character is named. A random number stands for this copy of the program, "
            "so that your flights are never counted twice.")
    nothing = ("Nothing to share yet. The companion addon times your flights as you play. Whole flights from one flight point to "
               "the next can be shared.")
    allow = "Others may share these on, with credit to me (CC BY 4.0)"
    message = ("Flight times for Forever Alt Status. To use them, copy the whole message, then press Paste under "
               "Data, Flight times, Other players, Import.")
    added = "See Times to use, and press Save there to plan with them."
    columns = (("#0", "Flight", 270), ("side", "Faction", 70), ("time", "Time", 90), ("count", "Flights", 60),
               ("month", "Last flown", 80))

    def __init__(self, owner):
        self.owner = owner

    def cells(self, record):
        return self.owner.name(record.start, record.end), NAMES[record.side], span(record), record.count, record.month

    def mine(self):
        return [(r, "" if flightshare.usual(self.owner.om, r) else flightshare.ODD)
                for r in flightshare.mine(self.owner.om, self.owner.flown)]

    def against(self, record):
        return flightshare.against(self.owner.om, record)


class OtherPlayers:
    """The page that lists what others sent."""

    def __init__(self, box, owner):
        self.owner, self.kind, self.trouble = owner, Flights(owner), False
        self.records: tuple = ()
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
            self.records = flightshare.SWAP.load()[1]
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
                            else "Swap flight times with other players, as text for Discord or as a file. Theirs fill the gaps that you "
                                 "haven't flown yet: choose them under Times to use. Your own flights always come first.")
        self.sync()

    def sync(self):
        self.buttons["Remove"].state(["!disabled" if self.list.selection() else "disabled"])
        self.buttons["Import…"].state(["disabled" if self.trouble else "!disabled"])
        self.buttons["Share…"].state(["disabled" if self.trouble else "!disabled"])

    def share(self):
        return swapui.share(self.owner.app, self.kind)

    def bring(self):
        return swapui.bring(self.owner.app, self.kind, self.changed)

    def changed(self):
        self.read()
        if self.list.winfo_exists():
            self.owner.compare()

    def remove(self):
        keys = {self.records[int(i)].key for i in self.list.selection()}
        try:
            flightshare.SWAP.remove(keys)
            flighttimes.withdraw(flightshare.together(r for r in self.records if r.key not in keys))
        except (OSError, ValueError):
            errlog.note()
            self.note.configure(text="Could not write the file. Nothing was removed.")
            return
        self.changed()
        self.note.configure(text=f"Removed {len(keys)}. Your directions no longer use them.")
