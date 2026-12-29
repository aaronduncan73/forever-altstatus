"""Data > Quest times: swap how long quests took with other players, as text for a chat or as a file."""
from collections.abc import Callable
from tkinter import ttk

from forever_app.program import errlog
from forever_app.quests import bundledtimes, questshare
from forever_app.window import swapui, theme
from forever_altstatus.quests.effort import Others
from forever_altstatus.wording import listed, plural
from forever_ui.journey_share import table

INTRO = ("Swap quest times with other players, as text for Discord or as a file. What next? and Zones go by theirs for the quests "
         "that none of your characters has done yet, and even out your own times with them.")
SHIPPED = "shipped"         # the row of the times that come with the program


def minutes(seconds):
    return "<1 min" if seconds < 60 else "%d min" % round(seconds / 60)


def span(low, high, words: Callable = str):
    """'31', '31–33'; '4 min', '3–12 min'."""
    first, last = words(low), words(high)
    return first if first == last else "%s–%s" % (first.removesuffix(" min"), last)


def took(record):
    return span(record.times[0][1], record.times[-1][1], minutes)


def levels(record):
    found = [level for level, _ in record.times]
    return span(min(found), max(found))


class Quests(swapui.Kind):
    """`zones` is the Zones tab, which knows how long quests took."""
    swap = questshare.SWAP
    sent = ("Only what is ticked is sent: the quest, your character's level and the seconds of each time it was done, and the month "
            "of the last time. No character is named. A random number stands for this copy of the program, so that your times are "
            "never counted twice.")
    nothing = ("Nothing to share yet. The Questie addon notes when each quest is taken and handed in, and the times come from "
               "that.")
    allow = "Others may share these on (CC BY 4.0). Then they can also come with the program"
    message = ("Quest times for Forever Alt Status. To use them, copy the whole message, then press Paste under "
               "Data, Quest times, Import.")
    added = "What next? and Zones count with them now."
    columns = (("#0", "Quest", 270), ("zone", "Zone", 140), ("level", "Level", 60), ("time", "Time", 80), ("count", "Times", 56),
               ("month", "Last done", 75))

    def __init__(self, zones):
        self.zones, self.data = zones, zones.app.reference.zones

    def name(self, quest):
        found = self.data.info(quest)
        return found["name"] if found else "Quest %d" % quest

    def zone(self, quest):
        found = self.data.info(quest)
        return self.data.zone_name(found["zone"]) if found else ""

    def cells(self, record):
        return self.name(record.quest), self.zone(record.quest), levels(record), took(record), record.count, record.month

    def mine(self):
        """In the order of their names."""
        found = questshare.mine(self.zones.zone_pace())
        return sorted(((r, "" if questshare.usual(self.data.db, r) else questshare.ODD) for r in found),
                      key=lambda row: (self.name(row[0].quest), row[0].quest))

    def against(self, record):
        return questshare.against(self.data, record, self.zones.zone_pace())


class QuestTimes:
    """What others sent, by player, and what comes with the program."""

    def __init__(self, app, again):
        self.app, self.again = app, again       # again() works everything out once more
        self.zones, self.kind = app.zones_tab, Quests(app.zones_tab)
        self.records: tuple = ()
        self.trouble = False
        self.window = app.layout.child_window("Quest times")
        box = ttk.Frame(self.window, padding=12)
        box.pack(fill="both", expand=True)
        self.note = ttk.Label(box, justify="left", wraplength=theme.dense(760))
        self.note.pack(anchor="w", pady=(0, 6))
        self.list = table(box, (("#0", "Player and quest", 310), ("zone", "Zone", 150), ("level", "Level", 60),
                                ("time", "Time", 80), ("mine", "Yours", 80), ("month", "Last done", 80)), 16)
        self.list.configure(selectmode="extended")
        self.list.bind("<<TreeviewSelect>>", lambda _: self.sync())
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(6, 0))
        self.buttons = {}
        for text, action in (("Share…", self.share), ("Import…", self.bring), ("Remove", self.remove)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.status = ttk.Label(box, foreground=theme.GOLD)
        self.status.pack(anchor="w", pady=(6, 0))
        self.read()

    def read(self):
        try:
            self.records = questshare.SWAP.load()[1]
        except (OSError, ValueError, RecursionError):
            errlog.note()
            self.records, self.trouble = (), True
        self.fill()

    def fill(self):
        self.list.delete(*self.list.get_children())
        by = bundledtimes.load().by
        self.note.configure(text="The file with other players' quest times could not be read, so nothing can be added." if self.trouble
                            else INTRO + (" Thanks to %s for times that come with the program." % listed(by) if by else ""))
        senders = {}
        for index, record in enumerate(self.records):
            senders.setdefault(record.sender, []).append((self.kind.name(record.quest), index, record))
        for sender, found in sorted(senders.items(), key=lambda item: (item[1][0][2].by or "~", item[0])):
            self.list.insert("", "end", iid=sender, text="%s  ·  %s" % (
                found[0][2].by or "Another player", plural(len(found), "quest")), values=(
                "", "", "", "", max(record.month for _, _, record in found)))
            for name, index, record in sorted(found):
                self.quest(sender, str(index), name, record.quest, levels(record), took(record), record.month)
        self.shipped()
        self.sync()

    def shipped(self):
        """The times that come with the program, in the last row."""
        times = bundledtimes.load().quests
        if times:
            self.list.insert("", "end", iid=SHIPPED, text="Comes with the program  ·  " + plural(len(times), "quest"))
            for name, quest, time in sorted((self.kind.name(quest), quest, time) for quest, time in times.items()):
                self.quest(SHIPPED, "%s:%d" % (SHIPPED, quest), name, quest, "", self.words(time), "")

    def quest(self, parent, iid, name, quest, level, time, month):
        own = self.zones.zone_pace()["quests"].get(quest)
        mine = span(min(t.secs for t in own), max(t.secs for t in own), minutes) if own else ""
        self.list.insert(parent, "end", iid=iid, text=name, values=(self.kind.zone(quest), level, time, mine, month))

    @staticmethod
    def words(time: Others):
        return "%s, %s" % (minutes(time.seconds), plural(time.players, "player"))

    def sync(self):
        chosen = [iid for iid in self.list.selection() if not iid.startswith(SHIPPED)]
        self.buttons["Remove"].state(["!disabled" if chosen else "disabled"])
        for name in "Share…", "Import…":
            self.buttons[name].state(["disabled" if self.trouble else "!disabled"])

    def share(self):
        return swapui.share(self.app, self.kind)

    def bring(self):
        return swapui.bring(self.app, self.kind, self.changed)

    def changed(self):
        self.again()
        if self.list.winfo_exists():
            self.status.configure(text="")
            self.read()

    def remove(self):
        """A player with everything they sent, or single quests."""
        chosen = self.list.selection()
        keys = {r.key for index, r in enumerate(self.records) if r.sender in chosen or str(index) in chosen}
        try:
            questshare.SWAP.remove(keys)
        except (OSError, ValueError):
            errlog.note()
            self.status.configure(text="Could not write the file. Nothing was removed.")
            return
        self.changed()
        self.status.configure(text="Removed %s. What next? no longer counts with them." % plural(len(keys), "quest time"))
