"""Share, at the top of the window: one file with everything that helps other players, and one way to bring theirs in."""
from functools import partial
from pathlib import Path
from tkinter import filedialog, ttk

from forever_app.maps import flightlog, flightshare, flighttimes, journeyshare, travel
from forever_app.program import errlog, folders
from forever_app.quests import questshare, referencedata
from forever_app.saved import bundle, playshare, swaps
from forever_app.window import swapui, theme, widgets
from forever_altstatus.wording import plural

KINDS = questshare.SWAP, flightshare.SWAP, playshare.SWAP
WIDE = 560
WHY = ("One file with what the companion addon recorded while you played. It shows how long quests and flights really take, "
       "what kills give and where things drop, so that the advice gets better.")
NOT_IN = ("Not in it: names of characters, guilds and accounts, gear, bags, bank, mail, the gold you have, and the day or hour. "
          "Each character is only a number and a class.")
CHOICES = (("Save for everybody", True, "Others may pass it on, and it may come with the program (CC BY 4.0)."),
           ("Save for one person", False, "Only for whoever you send it to."))
NOTHING = "Nothing to share yet. Play with the companion addon on, then log out or type /reload."
SPARE = 200_000                 # bytes of the file for what isn't a character's play


def hours(seconds):
    return "%.0f hours" % (seconds / 3600) if seconds >= 5400 else plural(round(seconds / 60), "minute")


def amounts(found):
    """What a file holds, in lines. `found` is {a Swap: its records}."""
    quests, flights, play = (found.get(kind, ()) for kind in KINDS)
    if quests:
        yield "Times of " + plural(len(quests), "quest")
    if flights:
        yield "Times of " + plural(len(flights), "flight")
    if play:
        kills, runs = sum(r.kills for r in play), sum(len(r.lists["runs"]) for r in play)
        yield "%s of play by %s, with %s%s" % (hours(sum(r.count for r in play)), plural(len(play), "character"), plural(kills, "kill"),
                                               " and " + plural(runs, "dungeon run") if runs else "")


class Yours:
    """What this copy of the program can share, each kind without what looks unusual."""

    def __init__(self, app):
        self.app, self.scrub = app, journeyshare.scrubber(app)
        self.left_out = 0
        self.found = {} if folders.EXAMPLE or self.scrub is None else {
            kind: records for kind, records in zip(KINDS, (self.quests(), self.flights(), self.play())) if records}

    def quests(self):
        zones = self.app.reference.zones
        return [r for r in questshare.mine(self.app.zones_tab.zone_pace()) if questshare.usual(zones.db, r)][:questshare.SWAP.most] if zones else []

    def flights(self):
        yours = flightlog.yours(self.app.loaded, Path(self.app.game_addons or "."))
        return [r for r in flightshare.mine(yours.om, yours.flown) if flightshare.usual(yours.om, r)][:flightshare.SWAP.most]

    def play(self):
        report = next(iter(self.app.loaded.get("diagnostics") or ()), None)
        records = playshare.mine(self.app.loaded.get("ledgers") or {}, {who: row["class"] for who, row in self.app.by_name.items()},
                                 self.scrub, report)
        kept = playshare.fitting(records, swaps.LIMIT // 2 - SPARE)
        self.left_out = len(records) - len(kept)
        return kept

    @property
    def trouble(self):
        """Why nothing can be shared, or nothing."""
        if folders.EXAMPLE:
            return "These characters are made up, so there is nothing to share."
        if self.scrub is None:
            return "Can't check for your character names. Check access to SavedVariables."
        return "" if self.found else NOTHING

    def credit(self):
        """The credit that was typed in one of the other windows, unless it names somebody now."""
        try:
            return swapui.credited(self.app, self.app.settings.get("share_credit", ""), self.scrub)
        except ValueError:
            return ""

    def document(self, reuse):
        return bundle.pack(self.found.items(), self.credit(), reuse)


class ShareAll:
    def __init__(self, app, again):
        self.app, self.again = app, again
        self.yours = Yours(app)
        self.window = app.layout.child_window("Share recordings")
        self.window.resizable(False, False)
        box = ttk.Frame(self.window, padding=16)
        box.pack()
        self.buttons = {}
        self.text(box, WHY)
        self.holds = self.text(box, "\n".join("•  " + line for line in amounts(self.yours.found)) or self.yours.trouble, theme.GOLD)
        if self.yours.left_out:
            self.text(box, "%s with less play didn't fit." % plural(self.yours.left_out, "character"), theme.DIM)
        self.text(box, NOT_IN, theme.DIM)
        for name, reuse, words in CHOICES:
            row = ttk.Frame(box)
            row.pack(fill="x", pady=(0, 8))
            self.button(row, name, partial(self.save, reuse), width=22)
            ttk.Label(row, text=words, foreground=theme.DIM, justify="left", wraplength=theme.dense(WIDE - 190)).pack(side="left", padx=(10, 0))
        self.note = self.text(box, "", theme.DIM)
        bar = ttk.Frame(box)
        bar.pack(fill="x")
        self.button(bar, "See everything", self.see)
        self.button(bar, "Import a file…", self.bring)
        ttk.Button(bar, text="Close", command=self.window.destroy).pack(side="right")
        for name in (*(name for name, _, _ in CHOICES), "See everything"):
            self.buttons[name].state(["disabled" if self.yours.trouble else "!disabled"])

    @staticmethod
    def text(box, words, colour=theme.TEXT):
        label = ttk.Label(box, text=words, foreground=colour, justify="left", wraplength=theme.dense(WIDE))
        label.pack(anchor="w", pady=(0, 10))
        return label

    def button(self, box, text, action, width=0):
        self.buttons[text] = ttk.Button(box, text=text, width=width, command=action)
        self.buttons[text].pack(side="left", padx=(0, 6))

    def say(self, text, colour=theme.DIM):
        self.note.configure(text=text, foreground=colour)

    def save(self, reuse):
        """Into Downloads, and its folder opens with the file selected. Another place is asked for only when that fails."""
        try:
            doc, folder = self.yours.document(reuse), folders.downloads()
            path = self.into(doc, folder) or self.elsewhere(doc)
        except (ValueError, OSError) as err:
            errlog.note()
            self.say(f"{err} Nothing was saved.", theme.BAD)
            return
        if path:
            self.say(f"Saved {path.name} in {path.parent.name}. Drop it into a chat such as Discord.", theme.GOOD)
            try:
                folders.reveal(str(path))
            except OSError:
                errlog.note()

    @staticmethod
    def into(doc, folder):
        try:
            return bundle.save(doc, folder) if folder else None
        except OSError:
            errlog.note()
            return None

    def elsewhere(self, doc):
        path = filedialog.asksaveasfilename(parent=self.window, title="Share recordings", filetypes=bundle.FILES[:2],
                                            initialfile="forever-altstatus" + bundle.ENDING, defaultextension=bundle.ENDING)
        if not path:
            return None
        try:
            bundle.write(path, bundle.encode(doc))
        except FileExistsError:
            raise ValueError("That file exists already. Choose a new name.") from None
        return Path(path)

    def see(self):
        """The file itself, one line for each record."""
        try:
            doc = self.yours.document(False)
        except (ValueError, OSError) as err:
            errlog.note()
            self.say(str(err), theme.BAD)
            return None
        window = self.app.layout.child_window("What the file holds")
        text = widgets.text_area(window, 110, 32)
        text.configure(wrap="none")
        for line, heading in bundle.lines(doc):
            text.insert("end", line + "\n", "h" if heading else "")
        text.configure(state="disabled")
        return text

    def bring(self):
        path = filedialog.askopenfilename(parent=self.window, title="Import recordings", filetypes=bundle.FILES)
        if not path:
            return None
        try:
            return ImportAll(self.app, self.again, Path(path).name, Theirs(self.app, bundle.read(path, KINDS)))
        except (ValueError, OSError) as err:
            self.say(f"{err} Nothing was changed.", theme.BAD)
            return None


class Theirs:
    """What another player's file brings, beside what is here."""

    def __init__(self, app, found):
        self.app = app
        self.by = next((r.by for records in found.values() for r in records if r.by), "")
        self.reuse = all(r.reuse for records in found.values() for r in records)
        self.take, self.lines = {}, []
        for kind, records in found.items():
            if kind is playshare.SWAP:
                self.characters(records)
            else:
                self.times(kind, records)

    def times(self, kind, records):
        """Quest or flight times: one by one, and the unusual ones stay out."""
        against = self.against(kind)
        if against is None:
            self.lines.append("Times of %s: can't be checked. %s" % (plural(len(records), "quest"), referencedata.NO_QUESTS))
            return
        offers = kind.offers(records, against)
        chosen = [record for record, state in offers if state in swaps.TAKEN]
        known = sum(state in (swaps.SAME, swaps.OLDER) for _, state in offers)
        if chosen:
            self.take[kind] = chosen
        said = ["%d new" % len(chosen)] + ["%d here already" % known] * bool(known)
        odd = len(offers) - len(chosen) - known
        self.lines.append("Times of %s: %s" % (plural(len(records), "quest" if kind is questshare.SWAP else "flight"), ", ".join(
            said + ["%d left out as unusual" % odd] * bool(odd))))

    def against(self, kind):
        if kind is flightshare.SWAP:
            return partial(flightshare.against, travel.OpenMap(Path(self.app.game_addons or ".")))
        zones = self.app.reference.zones
        return zones and (lambda record: questshare.against(zones, record, self.app.zones_tab.zone_pace()))

    def characters(self, records):
        swap = playshare.SWAP
        if records[0].sender == swap.load()[0]:
            raise ValueError("You made this yourself, so there is nothing new in it.")
        state = swap.state(records)
        if state in swaps.TAKEN:
            self.take[swap] = records
        what, = amounts({swap: records})
        self.lines.append(f"{what}: {state[0].lower() + state[1:]}")

    def keep(self):
        """Every part into its own private file."""
        for kind, records in self.take.items():
            kind.add(records)
        if flightshare.SWAP in self.take:
            self.fill()

    def fill(self):
        """Their flights count at once where there was only an estimate."""
        addons = Path(self.app.game_addons or ".")
        yours = flightlog.yours(self.app.loaded, addons)
        report = flighttimes.check(yours.om, addons / "InFlight", None, yours.flown, flightshare.together(flightshare.SWAP.load()[1]))
        flighttimes.fill(report)


class ImportAll:
    def __init__(self, app, again, name, theirs):
        self.again, self.theirs = again, theirs
        self.window = app.layout.child_window("Import recordings")
        self.window.resizable(False, False)
        box = ttk.Frame(self.window, padding=16)
        box.pack()
        allowed = "Others may pass it on." if theirs.reuse else "It was made for you, so please don't pass it on."
        ShareAll.text(box, "%s, from %s. %s" % (name, theirs.by or "another player", allowed))
        self.holds = ShareAll.text(box, "\n".join("•  " + line for line in theirs.lines), theme.GOLD)
        ShareAll.text(box, "Quest times count in What next? and Zones, and flight times where there was only an estimate. Your own always come "
                           "first. Play is kept for advice that is still to come.", theme.DIM)
        self.note = ShareAll.text(box, "" if theirs.take else "There is nothing new in it.", theme.DIM)
        bar = ttk.Frame(box)
        bar.pack(fill="x")
        self.accept = ttk.Button(bar, text="Import", width=0, command=self.keep)
        self.accept.pack(side="left")
        self.accept.state(["!disabled" if theirs.take else "disabled"])
        ttk.Button(bar, text="Close", command=self.window.destroy).pack(side="right")

    def keep(self):
        try:
            self.theirs.keep()
        except (OSError, ValueError) as err:
            errlog.note()
            self.note.configure(text=f"{err} Not everything was kept. Import the file again to keep the rest.", foreground=theme.BAD)
            return
        self.accept.state(["disabled"])
        self.note.configure(text="Kept. Thank whoever sent it.", foreground=theme.GOOD)
        self.again()


def open_window(app, again):
    return ShareAll(app, again)
