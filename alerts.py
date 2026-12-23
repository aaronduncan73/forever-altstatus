"""What needs doing for a character: the Alerts column, the strip above it and the summary."""
from collections.abc import Callable, Sequence
from functools import partial
from typing import NamedTuple

from altdata import BAGS_WARN_FREE
from forever_altstatus.saved.mail import MAIL_WARN_DAYS
from forever_altstatus.professions.training import next_rank
import charread
import theme
import voidquest

STALE_SECONDS = 7 * 24 * 3600        # a week since logout: data may be old


class Known(NamedTuple):
    """What the alerts look at for one character."""
    row: dict
    letters: Sequence
    bag: dict | None
    professions: dict


class Actions(NamedTuple):
    """Where the alerts lead."""
    rank_hint: Callable
    open_training: Callable
    open_rank: Callable


def char_alerts(name, known, actions, catalogue=None):
    """-> [(style, short, long[, link])] for one character: "bad" needs doing
    soon, "warn" is worth knowing."""
    row, letters, bag, professions = known
    out = []
    count = len(voidquest.training(row, catalogue)["now"])
    if count:
        out.append(("warn", f"{count} to train", f"Spells to train now · {count}",
                    ("call", partial(actions.open_training, name))))
    soon = [one for one in letters if one["left"] <= MAIL_WARN_DAYS]
    if soon:
        first = soon[0]["left"]
        gone = first <= 0
        out.append(("bad", "mail %s" % ("expired?" if gone else
                                        charread.dur(first * 86400)),
                    "%d mail item%s %s (soonest: %s)" % (
                        len(soon), "" if len(soon) == 1 else "s",
                        "may already have run out" if gone else
                        "run out within %d days" % MAIL_WARN_DAYS,
                        soon[0]["name"]), ("mail", name)))
    if bag:
        free = sum(g["free"] for g in bag["bags"])
        if free <= BAGS_WARN_FREE:
            out.append(("bad" if free == 0 else "warn", "bags %d free" % free,
                        "only %d free bag slot%s" % (free, "" if free == 1 else "s"),
                        ("bags", name)))
    for profession, (rank, maximum) in sorted(professions.items()):
        step = next_rank(profession, rank, maximum, row.get("level") or 0)
        if step and step[0] == "ready":
            hint = actions.rank_hint(name, profession, maximum)
            text = step[1].split(" (")[0] + (" - " + hint[0] if hint else
                                              " (" + step[1].split(" (", 1)[1])
            out.append(("warn", "train %s" % profession, text,
                        ("call", partial(actions.open_rank, name, profession))))
    if row.get("rest_full_seconds") == 0 and (row.get("level") or 0) < 60:
        out.append(("warn", "rested full", "rested XP is full (150%)", ("char", name)))
    return out


class AlertCells:
    """Hit-test the displayed row using its current font and scrolled cell bounds."""

    def __init__(self, tree, tooltip, follow):
        self.tree, self.tooltip, self.follow = tree, tooltip, follow
        self.rows = {}
        self.current = None
        tree.bind("<Motion>", self.hover, add="+")
        tree.bind("<Leave>", self.leave, add="+")
        tree.bind("<ButtonRelease-1>", self.click, add="+")
        tree.bind("<Double-1>", self.double, add="+")

    def clear(self):
        self.leave()
        self.rows.clear()

    def hit(self, event):
        tree = self.tree
        if tree.identify_region(event.x, event.y) != "cell":
            return None
        column = tree.identify_column(event.x)
        if not column or tree.column(column, "id") != "Alerts":
            return None
        iid = tree.identify_row(event.y)
        box = tree.bbox(iid, column) if iid else None
        if not box or not box[0] <= event.x < box[0] + box[2]:
            return None
        who = tree.set(iid, "Character")
        alerts = self.rows.get(who, ())
        # The strip has a character shortcut for rested XP. In this column it
        # is informational, as is any alert without an explicit destination.
        links = [a for a in alerts if len(a) > 3 and a[3] and a[3][0] != "char"]
        offset = event.x - box[0] - 2
        prefix = ""
        for alert in alerts:
            prefix += alert[1]
            if offset < int(tree.tk.call("font", "measure", theme.font(), prefix)):
                return alert[2], (who, alert[3]) if alert in links else None
            prefix += ", "
        if len(links) == 1:
            return links[0][2], (who, links[0][3])
        return "", None

    def leave(self, event=None):
        if self.current:
            self.tooltip.hide()
            self.tree.configure(cursor="")
            self.current = None

    def hover(self, event):
        hit = self.hit(event)
        tree = self.tree
        if not hit and tree.identify_region(event.x, event.y) == "cell":
            col = tree.identify_column(event.x)
            iid = tree.identify_row(event.y)
            if iid and col and tree.column(col, "id") == "Parked":
                label = tree.set(iid, "Parked")
                box = tree.bbox(iid, col)
                if box and (box[0] < 0 or box[0] + box[2] > tree.winfo_width()
                            or int(tree.tk.call("font", "measure", theme.font(), label)) + 10 > box[2]):
                    hit = label, None
        if hit == self.current:
            return
        self.leave()
        if hit and hit[0]:
            self.current = hit
            self.tree.configure(cursor="hand2" if hit[1] else "")
            self.tooltip.show(event, [hit[0]])

    def click(self, event):
        hit = self.hit(event)
        self.leave()
        if hit is not None:
            if hit[1]:
                self.follow(*hit[1])
            return "break"  # do not also open the character summary

    def double(self, event):
        if self.hit(event) is not None:
            return "break"


class AlertLinks:
    """Recycle one tag per position, but always dispatch the current action."""

    def __init__(self, text):
        self.text = text
        self.actions = {}
        self.bound = set()
        text.tag_configure("action", underline=True)
        # A refresh can replace the action under a stationary pointer.
        for event in ("<Enter>", "<Motion>"):
            text.tag_bind("action", event, lambda e: text.configure(cursor="hand2"))
        text.tag_bind("action", "<Leave>", lambda e: text.configure(cursor="arrow"))

    def reset(self):
        self.actions.clear()
        self.text.configure(cursor="arrow")

    def insert(self, label, style, action):
        if not action:
            self.text.insert("end", label, style)
            return
        tag = "alert_%d" % len(self.actions)
        self.actions[tag] = action
        if tag not in self.bound:
            self.text.tag_bind(tag, "<Button-1>", lambda event: self.actions[tag]())
            self.bound.add(tag)
        self.text.insert("end", label, (style, "action", tag))


def summary_alerts(name, alerts, follow):
    """Link just the alert text. A summary is already the rested XP target."""
    parts = []
    for style, _short, label, *link in alerts:
        parts.append(("\t", ""))
        if link and link[0] != ("char", name):
            parts.append((label, style, ("call", partial(follow, name, link[0], summary=True))))
        else:
            parts.append((label, style))
        parts.append(("\n", ""))
    return parts
