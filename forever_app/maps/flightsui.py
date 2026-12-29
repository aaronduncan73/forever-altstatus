"""Data > Flight times: what to time next, which measured times the planner uses, and other players' times."""
from datetime import date
from functools import partial
from pathlib import Path
from tkinter import ttk

from forever_app.equipment import gearplan
from forever_app.maps import flightlog, flightshare, flightshareui, flighttimes, travel
from forever_app.program import errlog
from forever_app.window import theme

NAMES = {1: "Alliance", 2: "Horde"}


def listing(parent, columns, height=16):
    """A plain list. `columns` are (key, heading, width), the first one the tree column."""
    tree = ttk.Treeview(parent, columns=[key for key, _, _ in columns[1:]], height=height, selectmode="browse")
    for key, text, width in columns:
        tree.heading(key, text=text, anchor="w")
        tree.column(key, width=theme.dense(width))
    tree.pack(fill="both", expand=True)
    return tree


class FlightTimes:
    def __init__(self, app):
        self.app = app
        self.report = None
        self.window = app.layout.child_window("Flight times")
        pages = ttk.Notebook(self.window)
        pages.pack(fill="both", expand=True)
        self.pages = pages
        self.read()
        self.next = NextFlights(self.page("What to time next"), self)
        self.build(self.page("Times to use"))
        self.others = flightshareui.OtherPlayers(self.page("Other players"), self)
        self.compare()

    def page(self, text):
        box = ttk.Frame(self.pages, padding=12)
        self.pages.add(box, text=text)
        return box

    def read(self):
        """Your recorded flights, with those the addon still holds if the file can't be read."""
        self.addons = Path(self.app.game_addons or ".")
        self.om = travel.OpenMap(self.addons)
        fresh = (self.app.loaded.get("flights") or {}).get("flights") or ()
        self.trouble = ""
        try:
            flightlog.keep(fresh)
            fresh = flightlog.stored()
        except (OSError, ValueError, RecursionError):
            errlog.note()
            self.trouble = "Your flight log could not be read or saved, so only the newest flights are shown. "
        self.flights = fresh
        self.flown, self.left_out = flightlog.summarise(self.om, fresh)

    def build(self, box):
        self.note = ttk.Label(box, justify="left", wraplength=theme.dense(780))
        self.note.pack(anchor="w", pady=(0, 6))
        self.list = listing(box, (("#0", "Flight", 250), ("side", "Faction", 70), ("now", "Now", 80),
                                  ("new", "Measured", 75), ("why", "", 270), ("use", "Use it", 60)))
        self.list.bind("<Double-1>", lambda _: self.switch())
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(6, 0))
        self.buttons = {}
        for text, action in (("Use or keep", self.switch), ("Save", self.save), ("Undo last save", self.undo)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.status = ttk.Label(box, foreground=theme.GOLD)
        self.status.pack(anchor="w", pady=(6, 0))

    def compare(self):
        self.choices = dict(flighttimes.stored()["choices"])
        try:
            saved = self.app.sv_dir.anchor if self.app.combined else self.app.sv_dir
            self.report = flighttimes.check(self.om, self.addons / "InFlight", Path(saved) / "InFlight.lua", self.flown,
                                            flightshare.together(self.others.records))
        except (flighttimes.Unsupported, OSError) as err:
            errlog.note()
            self.report = None
            self.note.configure(text=f"No flights of your own or from other players yet, and {err}. "
                                     "The times already stored stay in use.")
        else:
            r = self.report
            sources = ["Your flights"] + ["other players"] * bool(self.others.records) + [f"InFlight {r.version}"] * (not r.missing)
            source = " and ".join(filter(None, (", ".join(sources[:-1]), sources[-1]))) + " agree"
            self.note.configure(text=(
                f"{source} with {r.agree} measured flights. These {len(r.rows)} differ. Times that "
                "replace an estimate at a normal speed are used once you press Save. Check the others on a real "
                "flight first. Double-click a flight to change it."))
        self.fill()

    def name(self, *nodes):
        return " → ".join(self.om.short(self.om.nodes[n][0]) if n in self.om.nodes else "?" for n in nodes)

    def used(self, row):
        return self.choices.get(row.key, row.advice == flighttimes.USE)

    def fill(self):
        chosen = self.list.selection()
        self.list.delete(*self.list.get_children())
        for row in self.report.rows if self.report else ():
            now = f"{row.current:.0f} s" + (" (est.)" if row.estimated else "")
            self.list.insert("", "end", iid=row.key, text=self.name(row.start, row.end), values=(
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
        self.attempt(partial(flighttimes.save, self.report, self.choices), f"Saved. {count} measured times are in use.")

    def undo(self):
        self.attempt(flighttimes.undo, "Back to the times before the last save.")
        self.choices = dict(flighttimes.stored()["choices"])
        self.fill()


class NextFlights:
    """The routes only an estimate covers, and how your own flights are adding up."""

    def __init__(self, box, owner):
        self.owner, app = owner, owner.app
        self.note = ttk.Label(box, justify="left", wraplength=theme.dense(780))
        self.note.pack(anchor="w", pady=(0, 6))
        self.list = listing(box, (("#0", "Flight", 290), ("now", "Now", 80), ("mine", "Yours", 65),
                                  ("detail", "Your flights", 170), ("last", "Last flown", 85), ("next", "", 220)), 18)
        who = app.who.picked()
        row = app.by_name.get(who) or {}
        self.side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        record = app.taxi.get(who)
        known = owner.om.known_ids(record[0]) if record else None
        self.rows = flightlog.coverage(owner.om, self.side, known, owner.flown)
        self.note.configure(text=self.words(who, known))
        for index, route in enumerate(self.rows):
            self.list.insert("", "end", iid=str(index), text=owner.name(route.start, *route.via, route.end),
                             values=self.values(route))

    @staticmethod
    def values(route):
        times = route.times
        now = "" if route.current is None else f"{route.current:.0f} s" + (" (est.)" if route.estimated else "")
        if not times:
            return now, "", "", "", route.advice
        return (now, f"{times.seconds:.0f} s", times.words + (", changed by an update" if times.changed else ""),
                date.fromtimestamp(times.last).strftime("%d %b %Y"), route.advice)

    def words(self, who, known):
        owner = self.owner
        store = owner.app.loaded.get("flights") or {}
        lines = [f"{owner.trouble}{len(owner.flights)} of your flights are recorded. The companion addon times "
                 "every flight you take from start to finish, and they appear here after you log out or /reload."]
        if store.get("off"):
            lines.append("Timing is switched off. Type /fas flights on in game to start it.")
        lines.append(f"Routes for {NAMES[self.side]}" + (
            f" between flight points {who} knows." if known is not None else "."))
        reasons = [f"{count} {why}" for why, count in sorted(owner.left_out.items())]
        if store.get("skipped"):
            reasons.append(f"{store['skipped']} broken off")
        if reasons:
            lines.append("Not counted: " + ", ".join(reasons) + ".")
        return "\n".join(lines)


def open_window(app):
    return FlightTimes(app)
