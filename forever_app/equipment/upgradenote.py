"""The line above the upgrades on Equipment, and the page behind it: what the list shows, and what it leaves out."""
from functools import partial
from tkinter import font, ttk
from typing import NamedTuple

from forever_altstatus.equipment import places
from forever_app.equipment import gearprefs, heldgear
from forever_app.panel import panelpages
from forever_app.window import theme, widgets

ALL_SLOTS, AUCTIONS = "All slots", "Auction house"
PER_SLOT, ONE_SLOT = 5, 20          # rows for each slot, and for the one that was picked
STILL = "still looking for more"
SO_FAR = " from saved details, " + STILL        # after the time of an answer that isn't the last one
SOURCES = ("Stats: the item database of foreverbuilds.io, and Wowhead for what it lacks. Loot and quests: the AtlasLoot and Dungeon "
           "Journal addons where you have them, or else this program's own list from AtlasLoot, and the quest data. Stat weights are "
           "rules of thumb from Classic, not measurements.")


class Listed(NamedTuple):
    """What the list was filled with."""
    who: str
    role: str
    ahead: int
    second: str | None = None       # the second role, and whether they were scored for it
    scored: bool = False
    slot: str = ALL_SLOTS
    count: int = 0                  # how many were found
    rows: list = []                 # those in the list

    @property
    def key(self):
        return self.who, self.role, self.ahead


NOTHING = Listed("", "", 0)


class Doubt(NamedTuple):
    """Why the list isn't the whole answer: in a few words when it matters enough for the line, and in full."""
    short: str
    full: str


class UpgradeNote(ttk.Frame):
    """`tab` is the Equipment tab."""

    def __init__(self, parent, tab):
        super().__init__(parent)
        self.tab, self.app = tab, tab.app
        self.listed = NOTHING
        self.checked, self.doubts, self.sale = "", (), 0
        self.link = widgets.clickable(self, "About this list", self.open)
        self.words = ttk.Label(self, anchor="w", padding=(2, 4), justify="left")
        self.words.pack(side="left", fill="x", expand=True)
        widgets.on_width(self.words, self.fit)

    def say(self, text):
        """What is going on, or why there is no list."""
        self.listed = NOTHING
        self.link.pack_forget()
        self.words.configure(text=text)

    def fit(self, width):
        """As much as goes on one line. The page has the rest."""
        room = max(200, width - theme.dense(12))
        self.words.configure(wraplength=room)
        if self.listed is not NOTHING:
            measure = font.Font(font=self.words.cget("font") or theme.font(0)).measure
            lines = ["  ·  ".join(filter(None, line)) for line in self.lines()]
            self.words.configure(text=next((line for line in lines if measure(line) <= room), lines[-1]))

    def show(self, listed):
        self.listed = listed
        self.link.pack(side="right", padx=(10, 2), before=self.words)
        self.again()
        panel = self.app.panel
        if panel.showing() == ("upgrade list", listed.who):
            panelpages.redraw(panel, panel.nav["stack"][-1])

    def again(self):
        """Also when the same list was checked once more."""
        planner, at = self.tab.planner, self.listed
        if at.key in planner.results:
            self.checked, self.doubts = planner.results[at.key][2], planner.doubts.get(at.key, ())
            self.sale = 0 if self.tab.at_auction() else len({
                r["item"] for r in planner.sale.get(at.key, ()) if at.slot in (ALL_SLOTS, r["slot"])})
            self.fit(self.words.winfo_width())

    def lines(self):
        """What to say, the longest first."""
        lead, checked, (beside, matters) = self.lead(), "checked " + self.checked, self.beside()
        yield lead + self.best(), checked, beside
        yield lead, checked, beside
        if self.checked.endswith(STILL):
            yield lead, checked
            yield lead, STILL
            return
        yield lead, beside
        if not matters:
            yield lead,

    def best(self):
        few = self.listed.slot == ALL_SLOTS and len(self.listed.rows) < self.listed.count
        return ", the best %d per slot" % PER_SLOT if few else ""

    def lead(self):
        at, level = self.listed, self.app.by_name[self.listed.who]["level"] + self.listed.ahead
        slot, sale = "" if at.slot == ALL_SLOTS else " for " + at.slot, " for sale" if self.tab.at_auction() else ""
        if not at.rows and at.key in self.tab.planner.blind and not sale:
            return "The items' stats couldn't be downloaded, so better gear for %s can't be looked for yet" % at.who
        if not at.rows:
            return "Nothing%s%s up to level %d beats what %s wears" % (sale, slot, level, at.who)
        many = "%d upgrade%s%s%%s up to level %d%%s" % (at.count, "" if at.count == 1 else "s", sale, level)
        if at.slot in ("Finger", "Trinket"):
            return many % (slot, ", replacing the weaker one")
        worn = (self.app.equipment.get(at.who) or {}).get("slots", {}).get(at.rows[0]["slot_id"])
        if slot and not worn:
            return many % (" for the empty %s slot" % at.slot, "")
        return many % (slot, ", replacing " + worn["name"] if slot else "")

    def beside(self):
        """-> (the one other thing most worth knowing, whether it must be there)"""
        at, row = self.listed, self.app.by_name[self.listed.who]
        hidden = gearprefs.empty_hint(self.tab.preferences(at.who), at.slot, at.rows, row["class"], row["level"]).strip()
        again = "press Find upgrades to score them as %s too" % at.second if at.second and not at.scored else ""
        doubt = next((doubt.short for doubt in self.doubts if doubt.short), "")
        if hidden or again or doubt:
            return hidden or again or doubt, True
        if not self.history():
            return "quests they have done may be listed", False
        return "%d more for sale" % self.sale if self.sale else "", False

    def history(self):
        plan = self.app.reference.plan
        return plan is None or self.listed.who in plan.completed

    # ---- The page ---------------------------------------------------------------------
    def open(self):
        who = self.listed.who
        if who not in self.app.by_name:
            return
        text = self.app.panel.detail_window(("upgrade list", who), "About this list", self.open, who=who,
                                            after=panelpages.check_again("Find upgrades"))
        if text is not None:
            self.app.panel.rich_text(text, self.parts())

    def parts(self):
        at, tab, purse = self.listed, self.tab, theme.money(heldgear.purse(self.app, self.listed.who))
        parts = [("Upgrades for %s\n" % at.who, "head"), ("Checked %s\n" % self.checked, "dim"),
                 ("Role: %s, %s\n" % (at.role, tab.role_reason(at.who, self.app.by_name[at.who]["class"])), ""),
                 ("\nWhat the list shows\n", "sub"), (self.lead() + self.best() + ".\n", "")]
        if self.best():
            parts.append(("Choose a slot to see up to %d for it.\n" % ONE_SLOT, ""))
        if any(places.far_off(r["sources"]) for r in at.rows):
            parts.append(("Rewards with %d or more quests before them come last, whatever their gain. Click Gain to go by that alone.\n"
                          % places.LONG_CHAIN, ""))
        if tab.at_auction():
            parts.append(("They were listed in this week's Auctionator scans, within the %s that %s and the characters who can send "
                          "them gold have.\n" % (purse, at.who), ""))
        elif self.sale:
            parts += [("%d more %s for sale within %s, the gold of %s and of the characters who can send them some.  " % (
                self.sale, "is" if self.sale == 1 else "are", purse, at.who), ""), ("Show those", "", ("call", partial(tab.pick_source, AUCTIONS))), ("\n", "")]
        if at.second:
            parts.append(("2nd role is the gain as %s. A Gain of - means that only %s would want it.\n" % (at.second, at.second)
                          if at.scored else "Press Find upgrades to score them as %s too.\n" % at.second, ""))
        parts += [("\nWhat it leaves out\n", "sub"), *((doubt.full + "\n", "") for doubt in self.doubts)]
        parts.append(("Quests that %s has done. Whether they have done the quests before one isn't checked.\n" % at.who if self.history()
                      else "No quest history is recorded for %s, so quests they have done may be listed.\n" % at.who, ""))
        parts.append(("Random bonuses, of the upgrades and of what is worn. A * marks a worn item that may be better than it scores.\n", ""))
        return [*parts, ("\nWhere it comes from\n", "sub"), (SOURCES + "\n\n", ""),
                ("Preferences", "", ("call", partial(tab.open_preferences, at.who))), ("     ", ""),
                ("Stat weights", "", ("call", tab.open_weights)), ("\n", "")]
