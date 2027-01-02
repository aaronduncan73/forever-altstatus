"""The two windows in which players swap recordings: one shares what is ticked, as text for a chat such as Discord or as a
file, and one brings in what others sent."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from forever_app.maps import journeyshare
from forever_app.program import errlog, folders
from forever_app.saved import swaps
from forever_app.window import theme
from forever_altstatus import messages
from forever_altstatus.journeys import exchange
from forever_ui.journey_share import TICK, table

WIDE = 740
NAMED = "That credit holds the name of one of your characters, guilds, realms or accounts. Use another alias."


def credited(app, text, scrub):
    """The credit in this text. ValueError when it names a character, a guild or an account of this computer."""
    credit = exchange.credit(text)
    guilds = {gear.get("guild") for gear in app.equipment.values()}
    if scrub is None or scrub(credit) != credit or any(g and g.casefold() in credit.casefold() for g in guilds):
        raise ValueError(NAMED)
    return credit


class Kind:
    """What these windows need to know of one kind of recording. Flights and quests each fill it in."""
    swap: swaps.Swap
    sent = ""           # what exactly leaves
    nothing = ""        # why there is nothing to share yet
    allow = ""          # the tick that lets others pass it on
    message = ""        # what each message in the chat says of itself
    added = ""          # what happens with it after an import
    columns = ()        # (key, heading, width), the first one for the name

    def cells(self, record):
        """The words of a record in those columns, the name first."""
        raise NotImplementedError

    def mine(self):
        """[(record, what is unusual about it)] of your own."""
        raise NotImplementedError

    def against(self, record):
        """What speaks against one that another player sent, or nothing."""
        raise NotImplementedError


class Ticks:
    """A list to tick. Its rows are (record, words for the last column, can be ticked, is ticked)."""

    def __init__(self, box, columns, cells, changed):
        self.cells, self.changed = cells, changed
        self.rows, self.picked = [], set()
        self.list = table(box, columns, 12)
        self.list.bind("<Button-1>", self.click)
        self.list.bind("<space>", lambda _: self.toggle())

    def fill(self, rows):
        self.rows = rows
        self.picked = {i for i, (_, _, can, ticked) in enumerate(rows) if can and ticked}
        self.list.delete(*self.list.get_children())
        for i, (record, words, _, _) in enumerate(rows):
            self.list.insert("", "end", iid=str(i), values=(*self.cells(record)[1:], words))
            self.label(i)
        self.changed()

    def label(self, i):
        record, _, can, _ = self.rows[i]
        self.list.item(str(i), text=f"{TICK[i in self.picked] if can else '   '}  {self.cells(record)[0]}")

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

    def all_or_none(self):
        """Tick everything that can be ticked, or nothing when all of it is."""
        can = {i for i, row in enumerate(self.rows) if row[2]}
        self.picked = set() if self.picked == can else can
        for i in can:
            self.label(i)
        self.changed()

    @property
    def chosen(self):
        return [self.rows[i][0] for i in sorted(self.picked)]


class Window:
    """What both have: words on top, the list, a line of buttons and a line that says how it went."""

    def __init__(self, window, app, kind, head, columns, cells):
        self.window, self.app, self.kind = window, app, kind
        self.buttons = {}
        self.box = ttk.Frame(window, padding=12)
        self.box.pack(fill="both", expand=True)
        self.head = ttk.Label(self.box, text=head, justify="left", wraplength=theme.dense(WIDE))
        self.head.pack(anchor="w", pady=(0, 6))
        self.ticks = Ticks(self.box, (*columns, ("last", "", 160)), cells, self.sync)

    def finish(self, *actions):
        bar = ttk.Frame(self.box)
        bar.pack(anchor="w", pady=(8, 0))
        for text, action in (*actions, ("All or none", self.ticks.all_or_none), ("Close", self.window.destroy)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.note = ttk.Label(self.box, foreground=theme.DIM, justify="left", wraplength=theme.dense(WIDE))
        self.note.pack(anchor="w", pady=(6, 0))

    def sync(self):
        raise NotImplementedError

    def enable(self, ready, *names):
        for name in names:
            if name in self.buttons:
                self.buttons[name].state(["!disabled" if ready else "disabled"])

    def say(self, text, colour=theme.DIM):
        self.note.configure(text=text, foreground=colour)


class Share(Window):
    """Tick your own, and send them."""

    def __init__(self, window, app, kind):
        super().__init__(window, app, kind, kind.sent, kind.columns, kind.cells)
        self.scrub = journeyshare.scrubber(app)
        self.doc, self.parts, self.at = None, [], 0         # the messages of what was ticked last, and which one is next
        form = ttk.Frame(self.box)
        form.pack(fill="x", pady=(8, 0))
        self.credit = tk.StringVar(window, app.settings.get("share_credit", ""))
        self.reuse = tk.BooleanVar(window, False)
        ttk.Label(form, text="Credit me as (optional)").pack(side="left")
        ttk.Entry(form, textvariable=self.credit, width=28).pack(side="left", padx=6)
        ttk.Checkbutton(self.box, text=kind.allow, variable=self.reuse).pack(anchor="w", pady=(4, 0))
        self.finish(("Copy text", self.copy), ("Save file…", self.save))
        self.ticks.fill([(record, odd, True, not odd) for record, odd in (() if folders.EXAMPLE else kind.mine())])
        if folders.EXAMPLE:
            self.say("These characters are made up, so there is nothing to share.")
        elif self.scrub is None:
            self.say("Can't check for your character names. Check access to SavedVariables.")
        elif not self.ticks.rows:
            self.say(kind.nothing)

    def sync(self):
        self.doc = None
        if self.buttons:
            self.buttons["Copy text"].configure(text="Copy text")
        self.enable(self.ticks.picked and self.scrub, "Copy text", "Save file…")

    def document(self):
        """What is ticked, ready to send. ValueError says why it isn't."""
        credit = credited(self.app, self.credit.get(), self.scrub)
        return self.kind.swap.pack(self.ticks.chosen, self.kind.swap.sender(), credit, self.reuse.get())

    def copy(self):
        """Put it on the clipboard, one message after another."""
        try:
            doc = self.document()
            if doc != self.doc:
                self.doc, self.parts, self.at = doc, messages.write(doc, self.kind.message), 0
        except (ValueError, OSError) as err:
            self.say(str(err), theme.BAD)
            return
        self.window.clipboard_clear()
        self.window.clipboard_append(self.parts[self.at])
        self.at, every = self.at + 1, len(self.parts)
        if self.at < every:
            words = f"Copied part {self.at} of {every}. Paste it into Discord, then copy the next part here."
        else:
            words = "Copied. Paste it into Discord." if every == 1 else f"Copied part {every} of {every}, the last one."
        if every > 3:
            words += " A file is quicker: save it, and drop it into the chat."
        self.at %= every
        self.buttons["Copy text"].configure(text=f"Copy part {self.at + 1} of {every}" if every > 1 else "Copy text")
        self.sent(doc, words)

    def save(self):
        swap = self.kind.swap
        try:
            doc = self.document()
            path = filedialog.asksaveasfilename(parent=self.window, title="Share " + swap.what, filetypes=swap.files[:2],
                                                initialfile=swap.things + swap.ending, defaultextension=swap.ending)
            if not path:
                return
            journeyshare.write(path, doc)
        except (ValueError, OSError) as err:
            self.say(str(err), theme.BAD)
            return
        self.sent(doc, f"Saved {len(doc[swap.things])} in {Path(path).name}. Send that file.")

    def sent(self, doc, words):
        if self.app.settings.get("share_credit", "") != doc["by"]:
            self.app.settings["share_credit"] = doc["by"]
            self.app.saving.persist_settings()
        self.say(words, theme.GOOD)


class Import(Window):
    """What others sent beside what is here. Nothing is kept until Import."""

    def __init__(self, window, app, kind, done):
        super().__init__(window, app, kind, "Copy the whole message in Discord and press Paste, or choose the file that you were sent. "
                         "Several messages can be copied together.", (*kind.columns, ("by", "From", 110)),
                         lambda record: (*kind.cells(record), record.by or "Another player"))
        self.done, self.records = done, []
        self.inbox = messages.Inbox(f"a text of {kind.swap.what}")
        self.finish(("Paste", self.paste), ("Choose file…", self.choose), ("Import", self.accept))
        window.bind("<<Paste>>", lambda _: self.paste())
        self.sync()

    def sync(self):
        self.enable(self.ticks.picked, "Import")

    def paste(self):
        try:
            text = self.window.clipboard_get()
        except tk.TclError:                     # nothing there, or a picture
            text = ""
        if messages.holds(text) or text.lstrip().startswith("{"):
            self.take(text.encode("utf-8", "replace"))
        else:
            self.say(f"There is no text of {self.kind.swap.what} on the clipboard. Copy the whole message first.", theme.BAD)

    def choose(self):
        swap = self.kind.swap
        path = filedialog.askopenfilename(parent=self.window, title="Import " + swap.what, filetypes=swap.files)
        if path:
            try:
                with open(path, "rb") as stream:
                    data = stream.read(swaps.LIMIT + 1)
            except OSError as err:
                self.say(f"{err} Nothing was changed.", theme.BAD)
            else:
                self.take(data)

    def take(self, data):
        """Add what the clipboard or a file holds to the list."""
        try:
            records, wrong = self.kind.swap.bring(data, self.inbox)
            offers = self.kind.swap.offers([*self.records, *records], self.kind.against) if records else None
        except (ValueError, OSError) as err:
            self.say(f"{err} Nothing was changed.", theme.BAD)
            return
        if offers is not None:
            self.records += records
            self.ticks.fill([(record, state, self.kind.swap.can_take(state), state in swaps.TAKEN) for record, state in offers])
        said = [*wrong, *self.inbox.missing]
        if said:
            self.say(" ".join(said), theme.BAD if wrong else theme.GOLD)
        elif self.ticks.picked:
            self.say(f"{len(self.ticks.picked)} of {len(self.ticks.rows)} are ticked. Press Import to keep them.")
        elif any(can for _, _, can, _ in self.ticks.rows):
            self.say("Nothing is ticked, for the reasons in the last column. Tick one to keep it all the same.")
        else:
            self.say("There is nothing new in it.")

    def accept(self):
        chosen = self.ticks.chosen
        try:
            self.kind.swap.add(chosen)
        except (ValueError, OSError) as err:
            errlog.note()
            self.say(f"{err} Nothing was changed.", theme.BAD)
            return
        self.records = []
        self.ticks.fill([])
        self.done()
        self.say(f"Added {len(chosen)}. {self.kind.added}", theme.GOOD)


def share(app, kind):
    return Share(app.layout.child_window("Share " + kind.swap.what), app, kind)


def bring(app, kind, done):
    return Import(app.layout.child_window("Import " + kind.swap.what), app, kind, done)
