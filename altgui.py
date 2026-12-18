#!/usr/bin/env python3
"""An Altoholic-style window over the same offline saved-variable data.

Launched by `altstatus.py --gui` (or `Get-AltStatus.ps1 -Gui`). Nothing here
needs the game running: every figure comes from the files the addons wrote at
the last logout.

    Characters   level, XP, rested, gold, played, where they are parked
    Equipment    an armory-style paper doll for any character
    Professions  every character's profession ranks in one grid; click a
                 profession to list that character's recipes underneath
    Items        search every bag, bank and mailbox at once, valued at
                 Auctionator's last scan prices where it has one

The Characters menu chooses which characters appear, on every tab at once.
Refresh (the button, F5, or Data > Refresh) re-reads every file, so the window
can stay open while you play: log a character out and refresh to see it.
Click any column heading to sort by it; click again to reverse. Sorting uses a
value kept alongside each row, not the displayed text, so "1g 75s 77c" and
"50/75" order properly.

The data layer (the collect_* functions) lives in altdata.py, apart from the
window, so it can be tested without a display; its docstring lists the
saved files each tab reads.
"""
import json
import os
import re
import sys
import threading
import time
from collections import defaultdict
from functools import partial

# Beside the scripts, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)

import safefile  # noqa: E402
import whatstraining                                    # noqa: E402
import questnotes                                       # noqa: E402
import voidquest                                        # noqa: E402
import gathering                                        # noqa: E402
import levelling                                   # noqa: E402
import maplayers                                    # noqa: E402
import accounts                                     # noqa: E402
import altdata                                          # noqa: E402
import altstatus                                        # noqa: E402
import theme                                            # noqa: E402
import widgets                                          # noqa: E402
import errlog                                           # noqa: E402
import journal                                          # noqa: E402
import gearsets                                         # noqa: E402
import companion                                        # noqa: E402
import instanceref
import identity                                         # noqa: E402
import tabpark                                          # noqa: E402
import skillup                                          # noqa: E402
import profplan                                         # noqa: E402
import search as finder                                 # noqa: E402
from altdata import (                                  # noqa: E402
    BAGS_WARN_FREE, BOTTOM_SLOTS, BUCKETS, DIFFICULTY, DIFFICULTY_FG, DOLL_BG,
    DOLL_DIM, DUNGEON_HUBS, LEFT_SLOTS, MAIL_WARN_DAYS, QUALITY, RIGHT_SLOTS,
    SECONDARY, SKILL_NAMES, SKILL_ORDER, SLOT_NAMES, STANDING_COLOUR, WEAPON_SKILL,
    _game_dir, coin, inventory_worth, load_all, mail_cells, mail_time, money, newest_logout,
    next_rank, slots_worth, standing)

# Both optional. Without them the paper doll still works, just with coloured
# boxes instead of icons and no stat lines.
try:
    import wowhead                                      # icon + tooltip cache
except ImportError:
    wowhead = None
try:
    from PIL import Image, ImageTk                      # tkinter cannot do jpg
except ImportError:
    Image = ImageTk = None
try:
    import armory                                       # character pictures
except ImportError:
    armory = None
try:
    import gearplan                                     # upgrade finder
except ImportError:
    gearplan = None
ROLES_FILE = os.path.join(HERE, "gear-roles.json")       # role picked per character
SETTINGS_FILE = os.path.join(HERE, "altstatus-settings.json")
WOWHEAD_ITEM_PAGE = "https://www.wowhead.com/forever/item=%d"
# wow-forever.gg's item finder (it shows where an item or its recipe comes from).
FOREVER_GG_ITEM = "https://wow-forever.gg/db/find/?item=%d"
WOWHEAD_QUEST_PAGE = "https://www.wowhead.com/forever/quest=%d"
# auto_download: look up missing icons and item names on Wowhead without being
# asked (when a bags window opens, a character is picked on the Equipment tab,
# and at startup). Off means only the Data menu and Fetch buttons download.
# portraits: show each character's armory picture on the Equipment tab.
DEFAULT_SETTINGS = {"auto_download": True, "portraits": True}

# What the Setup check lists: (name, AddOns folder, saved file or None,
# how much it matters, what it gives the window). The first is required;
# "Older" rows are listed only when that addon is installed.
ADDONS = (
    ("Altoholic", "Altoholic", "DataStore_Characters.lua", "Required",
     "Characters, gear, quests, mail, professions, reputations, bags and bank"),
    ("Forever Alt Status", "ForeverAltStatus", "ForeverAltStatus.lua", "Recommended",
     "Completed quests, weapon skills, recipe names and reagents, and what vendors charge "
     "(the addon folder of this download)"),
    ("Questie", "Questie", "Questie.lua", "For upgrades and Zones",
     "QuestieDB quest details and rewards, journey times and fallback completion history"),
    ("QuestieDB", "QuestieDB", None, "For planning", "Quest definitions and rewards"),
    ("AtlasLoot Classic", "AtlasLootClassic", None, "For upgrades",
     "Dungeon and raid drops"),
    ("Dungeon Journal", "ForeverDungeonJournal", None, "For Dungeons",
     "Each dungeon's bosses, loot, quests and maps"),
    ("SkillUp Forever", "SkillUpForever", None, "Optional",
     "When Forever's recipes can be learned, from a trainer or a recipe item"),
    ("Skillet", "Skillet", "Skillet.lua", "Optional",
     "Which reagents vendors sell, and recipe names for characters the companion "
     "addon hasn't seen yet"),
    ("AltsForever", "AltsForever", "AltsForever.lua", "Optional",
     "Another source of professions, recipes, reputations and weapon skills"),
    ("Baganator", "Baganator", "Syndicator.lua", "Optional",
     "Which bag items are soulbound, and more item names"),
    ("Auctionator", "Auctionator", "Auctionator.lua", "Optional",
     "Auction house prices"),
    ("VendorPrices", "VendorPrices", "VendorPrices.lua", "Older",
     "Replaced by the Forever Alt Status addon (its prices are still read; "
     "you can remove it)"),
)


def load_settings():
    return {**DEFAULT_SETTINGS, **safefile.load(SETTINGS_FILE)}


def save_settings(settings):
    return safefile.write_json(SETTINGS_FILE, settings)


def pick_account(parent, folders):
    """Choose one folder, a Combined anchor or cancellation."""
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent)
    win.title("Which account?")
    win.configure(bg=theme.BG)
    win.transient(parent)
    theme.window_chrome(win)
    ttk.Label(win, text="This folder has more than one WoW account.\nWhich one should the window show?",
              padding=(16, 14, 16, 8), justify="left").pack(anchor="w")
    names = [os.path.basename(os.path.dirname(f)) for f in folders]
    chooser = tk.Listbox(win, height=min(8, len(names)), activestyle="none", exportselection=False,
                         bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                         highlightthickness=0, borderwidth=0, font=theme.font())
    for name in names:
        chooser.insert("end", name)
    chooser.selection_set(0)
    chooser.pack(fill="both", expand=True, padx=16)
    picked = {"path": None}

    def ok(_event=None):
        sel = chooser.curselection()
        if sel:
            picked["path"] = folders[sel[0]]
        win.destroy()
    def combined():
        picked["path"] = accounts.Combined(folders[0])
        win.destroy()

    buttons = ttk.Frame(win, padding=(16, 10))
    buttons.pack(fill="x")
    if len(folders) > 1 and len(accounts.siblings(folders[0])) > 1:
        ttk.Button(buttons, text="Combined", command=combined).pack(side="left", padx=(0, 10))
    ttk.Button(buttons, text="Show this account", command=ok).pack(side="right")
    ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    chooser.bind("<Double-Button-1>", ok)
    win.bind("<Return>", ok)
    win.bind("<Escape>", lambda e: win.destroy())
    win.grab_set()
    parent.wait_window(win)
    return picked["path"]


def choose_sv(parent, start=None, missing=None):
    """Folder picker for the WoW install. Any folder from the WoW folder down
    to SavedVariables works. -> SavedVariables folder, or None if cancelled.
    Says so (and returns None) when the folder has no Altoholic data."""
    from tkinter import filedialog, messagebox
    while True:
        folder = filedialog.askdirectory(
            parent=parent, mustexist=True, initialdir=start or None,
            title="Choose your World of Warcraft folder")
        if not folder:
            return None
        found = [p for p in altstatus.resolve_sv(folder) if sv_usable(p)]
        if len(found) == 1:
            return found[0]
        if found:
            return pick_account(parent, found)
        if missing:
            missing(folder)
            return None
        again = messagebox.askretrycancel(
            "No WoW Forever data there", parent=parent,
            message="There's no Altoholic data in\n%s\n\n"
                    "Choose your World of Warcraft folder (the one with _forever_ in it). "
                    "If that's what you chose, install Altoholic, then log each character "
                    "in and out once." % folder)
        if not again:
            return None
        start = folder


def sv_usable(sv_dir):
    if not sv_dir:
        return False
    try:
        return os.path.getsize(os.path.join(sv_dir, "DataStore_Characters.lua")) > 0
    except OSError:
        return False


def remember_sv(sv_dir):
    """Keep the chosen folder for next time (altstatus-settings.json)."""
    settings = load_settings()
    path = accounts.remember(settings, sv_dir)
    save_settings(settings)
    return path


def set_windows_app_id():
    """Identify the process before Tk creates the setup or main window."""
    if sys.platform == "win32":
        try:
            import ctypes
            app_id = (theme.APP_USER_MODEL_ID if getattr(sys, "frozen", False)
                      else theme.SOURCE_APP_USER_MODEL_ID)
            ctypes.OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID(app_id)
        except OSError:
            errlog.note()


def altoholic_page():
    import webbrowser
    webbrowser.open(companion.ALTOHOLIC_PAGE)


def first_run(sv_dir=None):
    """A small window for when WoW's saved data can't be found. -> folder or None."""
    import tkinter as tk
    from tkinter import ttk
    set_windows_app_id()
    root = tk.Tk()
    root.title(theme.APP_NAME)
    theme.apply(root, load_settings().get("text_size"))
    try:
        root.app_icon = theme.icon_image(root)
        root.iconphoto(True, root.app_icon)
    except tk.TclError:
        pass
    theme.window_chrome(root)
    frame = ttk.Frame(root, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=theme.APP_NAME, style="Title.TLabel").pack(anchor="w")
    ttk.Label(frame, text="Connect your characters", padding=(0, 10, 0, 0)).pack(anchor="w")
    status = ttk.Label(frame, wraplength=530, justify="left", foreground=theme.GOLD)
    status.pack(anchor="w", pady=(10, 0))
    picked = {"path": None}

    def choose():
        found = choose_sv(root, missing=show_install)
        if found:
            picked["path"] = found
            root.destroy()
    guidance = ttk.Label(frame, wraplength=540, justify="left")
    guidance.pack(anchor="w", pady=6)
    location = [sv_dir]

    def show_install(folder):
        game = os.path.join(folder, "_forever_")
        if not os.path.isdir(game):
            game = folder
            # The chooser also accepts WTF, Account and a SavedVariables path.
            for _ in range(4):
                if os.path.basename(game).casefold() == "_forever_" or os.path.isdir(os.path.join(game, "Interface")):
                    break
                game = os.path.dirname(game)
            else:
                game = folder
        # Use a valid placeholder path on Windows. check() searches its
        # Account parent and still offers all actual accounts.
        location[0] = os.path.join(game, "WTF", "Account", "_pending_", "SavedVariables")
        check()

    def check(event=None):
        path = location[0] or altstatus._default_sv()
        if path:
            found = [p for p in altstatus.resolve_sv(os.path.dirname(os.path.dirname(path))) if sv_usable(p)]
            if found:
                picked["path"] = found[0] if len(found) == 1 else pick_account(root, found)
                if picked["path"]:
                    root.destroy()
                return
        explain(path)

    def explain(path):
        if not path:
            status.configure(text="Choose the World of Warcraft folder containing _forever_.")
            guidance.configure(text="Choose folder checks for Altoholic and saved characters.")
            return
        info = companion.altoholic(path)
        state = info["state"]
        status.configure(text={"empty": "Altoholic installed \u00b7 no saves yet",
                               "partial": "Altoholic partly installed",
                               "missing": "Altoholic missing"}.get(state, info["message"]))
        if state == "empty":
            hint = ("Enable Altoholic at character selection. Log each character in and out "
                    "once. A /reload also writes the file. Then select Check again or press F5.")
        else:
            issue = info["message"].partition(" \u00b7 ")[2]
            if state == "partial":
                issue = "Missing modules: " + issue.removeprefix("missing ")
            elif issue == "missing Altoholic":
                issue = ""
            hint = (issue + "\n" if issue else "") + info["hint"]
        guidance.configure(text=hint.replace(str(info["target"]), "_forever_/Interface/AddOns")
                           if info["target"] else hint)

    explain(sv_dir)
    root.bind("<F5>", check)
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Open download page", command=altoholic_page).pack(side="left", padx=4)
    ttk.Button(buttons, text="Check again", command=check).pack(side="left", padx=4)
    ttk.Button(buttons, text="Choose folder...", command=choose).pack(side="left")
    ttk.Button(buttons, text="Quit", command=root.destroy).pack(side="right")
    root.update_idletasks()
    root.geometry("+%d+%d" % ((root.winfo_screenwidth() - root.winfo_reqwidth()) // 2,
                              (root.winfo_screenheight() - root.winfo_reqheight()) // 3))
    root.mainloop()
    return picked["path"]


def run(sv_dir=None):
    """Open the window, asking for the WoW folder first if it can't be found,
    and reopen it when another folder or account is chosen in it."""
    session = {}  # Shared by windows reopened for another folder or account.
    sv_dir = sv_dir or altstatus.DEFAULT_SV
    while True:
        if not sv_usable(sv_dir):
            sv_dir = first_run(sv_dir)
            if not sv_dir:
                return
            sv_dir = remember_sv(sv_dir)
        sv_dir = launch(sv_dir, session)
        if not sv_dir:
            return


def _point_on_screen(root, x, y):
    """Is (x, y) on some monitor? On Windows ask the system (it knows every
    monitor, which Tk does not); elsewhere check the screen Tk reports."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            point = wintypes.POINT(int(x), int(y))
            return bool(ctypes.windll.user32.MonitorFromPoint(point, 0))
        except Exception:
            pass
    return 0 <= x < root.winfo_screenwidth() and 0 <= y < root.winfo_screenheight()


def restore_window(root, saved):
    """Put the window back where it was last time (altstatus-settings.json),
    as long as its title bar would still be on a screen - a monitor may have
    been unplugged since."""
    if not isinstance(saved, dict):
        return
    match = re.match(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$", saved.get("geometry") or "")
    if match:
        width, height, x, y = (int(v.replace("+", "")) for v in match.groups())
        if width >= 600 and height >= 400 and _point_on_screen(root, x + 60, y + 10) \
                and _point_on_screen(root, x + width - 60, y + 10):
            root.geometry("%dx%d+%d+%d" % (width, height, x, y))
    if saved.get("zoomed"):
        try:
            root.state("zoomed")
        except Exception:                 # not every window manager has it
            pass


def char_alerts(name, row, letters, bag, professions, rank_hint, open_training, open_rank,
                catalogue=None):
    """-> [(style, short, long[, link])] for one character: "bad" needs doing
    soon, "warn" is worth knowing."""
    out = []
    count = len(voidquest.training(row, catalogue)["now"])
    if count:
        out.append(("warn", f"{count} to train", f"Spells to train now · {count}",
                    ("call", partial(open_training, name))))
    soon = [l for l in letters if l["left"] <= MAIL_WARN_DAYS]
    if soon:
        first = soon[0]["left"]
        gone = first <= 0
        out.append(("bad", "mail %s" % ("expired?" if gone else
                                        altstatus.dur(first * 86400)),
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
            hint = rank_hint(name, profession, maximum)
            text = step[1].split(" (")[0] + (" - " + hint[0] if hint else
                                              " (" + step[1].split(" (", 1)[1])
            out.append(("warn", "train %s" % profession, text,
                        ("call", partial(open_rank, name, profession))))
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


def follow_character(nav, who, text, open_next, open_character):
    """Replace only a visible character-dependent page, preserving prior history."""
    stack = nav["stack"]
    if not nav["open"] or not stack:
        return
    key = stack[-1][0]
    if key[0] not in ("next", "char") or key[1] == who:
        return
    log = key[0] == "char" and "quest_log" in text.mark_names() and (
        nav.get("show_log", False) or
        text.compare("@0,0", ">=", "quest_log") or
        (text.yview()[0] > 0 and text.dlineinfo("quest_log") is not None))
    stack.pop()
    if stack and stack[-1][0] == (key[0], who):
        stack.pop()  # Repaint even if the entry below already points there.
    if key[0] == "next":
        open_next(who)
    else:
        open_character(who, show_log=log)


class RichLinks:
    """Bind each Text link slot once. Redrawing replaces only its destination."""

    def __init__(self, widget, open_link, hide_tip, item_tip):
        self.widget = widget
        self.open_link, self.hide_tip, self.item_tip = open_link, hide_tip, item_tip
        self.bound = set()
        self.targets = {}
        # Clicks go through the widget, not the tags: a tag binding only fires
        # once Tk's "current" mark is on that tag, which can lag behind the
        # pointer (or be unset before the first Enter) on Windows.
        widget.bind("<Button-1>", self.click_at, add="+")

    def enter(self, tag, event):
        target = self.targets.get(tag)
        if target:
            self.widget.configure(cursor="hand2")
            if target[0] == "item":
                self.item_tip(event, target[1])

    def leave(self, _event):
        self.widget.configure(cursor="arrow")
        self.hide_tip()

    def click_at(self, event):
        """Open the link under the click, if any."""
        try:
            here = self.widget.tag_names("@%d,%d" % (event.x, event.y))
        except Exception:
            return
        target = next((self.targets[t] for t in here if t in self.targets), None)
        if target:
            self.hide_tip()
            self.open_link(target)

    def fill(self, parts, note_writer=None):
        widget = self.widget
        widget.configure(state="normal", cursor="arrow")
        widget.delete("1.0", "end")
        self.targets.clear()
        writer = None
        for part in parts:
            text, style = part[:2]
            if style in ("note", "note_head"):
                if writer is None:
                    writer = note_writer(widget)
                writer.insert(text, head=style == "note_head")
                continue
            tags = (style,) if style else ()
            if len(part) > 2 and part[2]:
                tag = "L%d" % len(self.targets)
                self.targets[tag] = part[2]
                if tag not in self.bound:
                    widget.tag_bind(tag, "<Enter>", partial(self.enter, tag))
                    widget.tag_bind(tag, "<Leave>", self.leave)
                    self.bound.add(tag)
                tags += ("link", tag)
            if len(part) > 3:
                tags += (part[3],)
            widget.insert("end", text, tags)
        widget.tag_add("hang", "1.0", "end")
        widget.configure(state="disabled")


def chain_rewards(upgrades, steps, states, current_step, item_name):
    """Use the same character/role results as Zones. Never rescore items on a click."""
    gains = {qid: {} for qid, _ in steps}
    for zone in (upgrades or {}).values():
        for qid, rows in zone["quests"].items():
            if qid in gains:
                for item, gain, _source in rows:
                    if gain > gains[qid].get(item, 0):
                        gains[qid][item] = gain

    inline, best = {}, None
    for qid, step in steps:
        if not gains[qid]:
            continue
        parts = [("      ", "")]
        for index, (item, gain) in enumerate(sorted(gains[qid].items(), key=lambda pair: -pair[1])[:3]):
            if index:
                parts.append((", ", "dim"))
            link = ("%s (+%.1f)" % (item_name(item), gain), "", ("item", item))
            parts.append(link)
            if states[qid] not in ("done", "skipped") and (best is None or gain > best[0]):
                best = gain, step, link
        parts.append(("\n", ""))
        inline[qid] = parts
    if best and current_step and best[1] > current_step:
        return inline, [("\nBest reward: step %d, " % best[1], "gain"), best[2], (".\n", "")]
    return inline, []


def quest_record(quest_id, plan, zx):
    """Full details or a short record using the independently indexed chain and rewards."""
    if plan:
        try:
            details = plan.db.quest_details(quest_id, plan.zones)
            if details:
                return details
        except Exception:
            errlog.note()
    info, zone, rewards = {}, "", []
    if zx:
        try:
            info = zx.info(quest_id) or {}
            if (info.get("zone") or 0) > 0:
                zone = zx.zone_name(info["zone"])
        except Exception:
            errlog.note()
    db = plan.db if plan else getattr(zx, "db", None)
    if db:
        try:
            rewards = db.rewards_of(quest_id)
        except Exception:
            errlog.note()
    return dict(name=info.get("name") or "Quest %d" % quest_id, level=info.get("level") or 0,
                req=info.get("req") or 0, zone=zone, rewards=rewards, partial=True,
                starts=[], ends=[], text=[], targets=[], rep=[], pre=[], next=[])


class CompanionNotice:
    """The local addon check is independent of GitHub and the app's skip setting."""

    def __init__(self, bar, sv_dir, say, session):
        self.bar, self.sv_dir, self.say, self.session = bar, sv_dir, say, session
        self.installed = None

    def close(self):
        self.installed = None
        self.bar.clear(self.bar.ADDON)

    def later(self):
        self.session["addon_later"] = True
        self.close()

    def refresh(self):
        if self.session.get("addon_later"):
            return
        try:
            info = companion.status(self.sv_dir)
        except (OSError, ValueError):
            self.close()
            return
        state = info["state"]
        if state == "same" and self.installed and self.installed == info["installed"]:
            return  # Leave the /reload reminder until Close.
        self.installed = None
        if state == "missing":
            message = ("The companion addon isn't installed. It records weapon skills, recipes, "
                       "vendor prices, quest progress and Legacy.")
            action = "Install addon"
        elif state == "older":
            message = "Companion addon %s is ready (you have %s)." % (info["bundled"], info["installed"])
            action = "Update addon"
        else:
            self.close()
            return
        self.bar.show(self.bar.ADDON, message, [(action, self.install), ("Not now", self.later)])

    def install(self, *, menu=False):
        """Only a button or the existing Data menu command can copy files."""
        try:
            # The user might have updated the addon elsewhere since startup.
            if not menu and companion.status(self.sv_dir)["state"] not in ("older", "missing"):
                self.refresh()
                return
            done = companion.install(self.sv_dir)
            if done["state"] != "same":
                raise ValueError("Couldn't verify the installed version. Check the AddOns folder.")
        except (ValueError, OSError) as err:
            message = "Companion addon: %s" % err
            if menu:
                self.say(message)
            else:
                self.bar.show(self.bar.ADDON, message, [("Retry", self.install), ("Not now", self.later)],
                              colour=theme.WARN)
            return
        self.installed = done["installed"]
        message = ("Companion addon %s installed. Type /reload in game, or log in, to start using it."
                   % self.installed)
        if menu:
            self.say(message)
            self.close()
        else:
            self.bar.show(self.bar.ADDON, message, [("Close", self.close)], colour=theme.GOOD)


def launch(sv_dir, session=None):
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        raise SystemExit(
            "--gui needs tkinter, which is missing from this Python install.\n"
            "On Windows, re-run the python.org installer and tick 'tcl/tk and IDLE'.\n"
            "Everything else in altstatus.py works without it.")

    import datetime as dt
    import mapview

    # Everything read from disk lives in these names. Refresh rebinds them
    # (nonlocal), and the fill_* functions look them up each time they run.
    settings = load_settings()
    folders = accounts.folders_for(sv_dir, settings)
    combined = len(folders) > 1
    # Settings can show the account even when this install has only one.
    show_account = combined or bool(settings.get("show_account"))
    loaded = accounts.load(folders, load_all)
    characters = loaded["characters"]
    equipment = loaded["equipment"]
    prof_names, prof_rows = loaded["prof_names"], loaded["prof_rows"]
    prof_from_skillet = loaded["prof_from_skillet"]
    recipes, item_names = loaded["recipes"], loaded["item_names"]
    vendor_ids, vendor_prices = loaded["vendor"]
    vendor_seen = loaded.get("vendor_seen") or {}
    market = loaded["market"]
    catalog = loaded["catalog"]
    items = loaded["items"]
    factions, reps, faction_groups = loaded["reputation"]
    skills = loaded["skills"]
    bags = loaded["bags"]
    quest_logs = loaded["quest_logs"]
    quest_progress = loaded.get("quest_progress") or {}
    quest_spots = loaded.get("quest_spots") or {}
    positions = loaded.get("positions") or {}
    taxi = loaded.get("taxi") or {}
    legacy_state = loaded.get("legacy") or {}
    journeys = loaded.get("journeys") or {}
    mail = loaded["mail"]

    def ordered_names():
        return sorted(by_name, key=lambda n: (-by_name[n]["level"], n.lower()))

    by_name = {accounts.display(r): r for r in characters}
    order = ordered_names()

    # ---- who a saved setting belongs to (identity.py) -------------------
    def char_key(who):
        return identity.key(by_name, who)

    def owner_of(saved):
        return identity.owner(by_name, saved)

    def by_label(mapping):
        return identity.by_label(by_name, mapping)

    def by_key(mine, rest):
        return identity.by_key(by_name, mine, rest)

    set_windows_app_id()
    root = tk.Tk()
    scope = "Combined" if combined else accounts.account(sv_dir)
    root.title(f"{theme.APP_NAME}  ·  {scope}")
    theme.apply(root, settings.get("text_size"))
    try:
        root.app_icon = theme.icon_image(root)
        root.iconphoto(True, root.app_icon)
    except tk.TclError:
        pass
    # Big enough for the Equipment tab, but never larger than the screen.
    width = min(1360, root.winfo_screenwidth() - 40)
    height = min(820, root.winfo_screenheight() - 80)
    root.geometry("%dx%d+%d+%d" % (width, height,
                                   max(0, (root.winfo_screenwidth() - width) // 2),
                                   max(0, (root.winfo_screenheight() - height) // 3)))
    root.minsize(900, 560)
    restore_window(root, settings.get("window"))
    auto_var = tk.BooleanVar(value=bool(settings.get("auto_download", True)))

    # ---- which characters are shown, on every tab at once -----------------
    shown = {name: tk.BooleanVar(value=True) for name in order}

    menubar = widgets.MenuBar(root)          # dark, unlike Windows' own menu bar
    menubar.pack(side="top", fill="x")
    picker = tk.Menu(menubar, tearoff=False)
    menubar.add_cascade(label="Characters", menu=picker)

    toolbar = ttk.Frame(root, name="toolbar")
    toolbar.pack(fill="x", padx=12, pady=(10, 0))
    ttk.Label(toolbar, text=theme.APP_NAME, style="Title.TLabel").pack(side="left")
    loaded_label = ttk.Label(toolbar, padding=(14, 4, 0, 0), style="Dim.TLabel")
    loaded_label.pack(side="left")
    refresh_button = ttk.Button(toolbar, text="Refresh (F5)")
    refresh_button.pack(side="right")
    update_bar = widgets.UpdateBar(root, toolbar)

    # The status line is packed first, at the bottom, so a tall tab can
    # never push it out of the window.
    status = ttk.Label(root, anchor="w", padding=(12, 4), style="Dim.TLabel")
    status.pack(side="bottom", fill="x")
    status_detail = {"lines": None}

    def say(text, detail=None):
        """One short line at the bottom; anything longer shows on hover."""
        status.configure(text=text)
        status_detail["lines"] = detail
    # Pending values use disk keys (GUIDs), so F5 can relabel them safely.
    pending_writes = {}
    save_bar = ttk.Frame(root)
    save_warning = ttk.Label(save_bar, foreground=theme.BAD, padding=(12, 3))
    save_warning.pack(side="left")
    discard_button = ttk.Button(save_bar, text="Discard and close",
                                command=lambda: on_close(discard=True))
    ttk.Button(save_bar, text="Retry save", command=lambda: retry_writes()).pack(side="right")

    def track_save(label, data, writer, ok):
        if ok is False:
            pending_writes[label] = (data, writer)
        else:
            pending_writes.pop(label, None)
        if pending_writes:
            save_warning.configure(text="Couldn’t save " + ", ".join(pending_writes) +
                                   ". Changes kept until you close the app.")
            save_bar.pack(side="bottom", fill="x", before=main_split)
        else:
            discard_button.pack_forget()
            save_bar.pack_forget()
        return ok is not False

    def persist(label, data, writer):
        try:
            result = writer(data)
        except OSError:
            errlog.note()
            result = False
        return track_save(label, data, writer, result)

    def retry_writes(*, closing=False):
        for label, (data, writer) in list(pending_writes.items()):
            if closing and label == "dungeon notes":  # already flushed
                continue
            persist(label, data, writer)
        return not pending_writes

    def persist_settings():
        return persist("settings", settings, save_settings)

    # The tabs on the left; the details panel (items, quests, places) opens
    # on the right of the same window rather than in windows of its own.
    main_split = ttk.PanedWindow(root, orient="horizontal")
    main_split.pack(fill="both", expand=True, padx=8, pady=(6, 0))
    notebook = ttk.Notebook(main_split, style="Main.TNotebook")

    # Keep all top-level labels readable without compressing nested tabs.
    tab_style = ttk.Style(root)
    tab_padding = None

    def measure(text, size=0, bold=False):
        return int(root.tk.call("font", "measure", theme.font(size, bold), text))

    def fit_tabs(_event=None):
        nonlocal tab_padding
        labels = [notebook.tab(t, "text") for t in notebook.tabs()]
        if not labels:
            return
        width = notebook.winfo_width() - 16
        offset = 0
        used = sum(measure(label, offset, True) for label in labels)
        while used + 8 * len(labels) > width and theme.SIZE + offset > 9:
            offset -= 1
            used = sum(measure(label, offset, True) for label in labels)
        padding = max(1, min(16, (width - used) // (2 * len(labels)) - 3))
        if (padding, offset) != tab_padding:
            tab_padding = padding, offset
            tab_style.configure("Main.TNotebook.Tab", padding=(padding, 6), font=theme.font(offset, True))

    notebook.bind("<Configure>", fit_tabs)
    main_split.add(notebook, weight=1)
    theme.window_chrome(root)

    def child_window(title, key=None):
        """A window that belongs to this one: same icon, same dark frame,
        kept above the main window and opened over it, Escape to close."""
        win = tk.Toplevel(root)
        win.title("%s  ·  %s" % (title, theme.APP_NAME))
        win.configure(bg=theme.BG)
        win.transient(root)
        try:
            win.iconphoto(False, root.app_icon)
        except (AttributeError, tk.TclError):
            pass
        win.geometry("+%d+%d" % (root.winfo_rootx() + 60, root.winfo_rooty() + 70))
        win.bind("<Escape>", lambda e: win.destroy())
        theme.window_chrome(win)
        return win
    tooltip = widgets.Tooltip(root)
    hide_tip, show_tip, bind_tip = tooltip.hide, tooltip.show, tooltip.bind
    status.bind("<Enter>", lambda e: status_detail["lines"] and show_tip(
        e, [status.cget("text")] + list(status_detail["lines"])))
    status.bind("<Leave>", hide_tip)

    # How each tab works, shown by hovering the gold "?" in the toolbar
    # rather than written under every table.
    tab_help = {}

    def add_help(frame, section, text):
        lines = tab_help.setdefault(str(frame), [])
        if lines:
            lines.append("")
        if section:
            lines.append(section)
        lines += widgets.wrap(text, 78)

    KEYS_HELP = ["", "Keys", "F5 re-read the saved files  ·  Ctrl+1 to Ctrl+9 switch tabs",
                 "Ctrl+K search everything  ·  Ctrl+F search items  ·  Ctrl+C copy rows",
                 "Escape close the details panel  ·  Alt+Left back in it"]

    def current_help():
        lines = tab_help.get(notebook.select(), [])
        return lines + KEYS_HELP if lines else []

    def current_title():
        try:
            return "How the %s tab works" % notebook.tab(notebook.select(), "text")
        except tk.TclError:
            return "How this tab works"

    widgets.help_button(toolbar, tooltip, current_help, current_title).pack(
        side="right", padx=(0, 10), ipady=3)

    STALE_SECONDS = 7 * 24 * 3600        # a week since logout: data may be old

    def visible():
        return [n for n in order if shown[n].get()]

    # The dividers inside tabs come back where they were left (saved with
    # the window in altstatus-settings.json), once each tab is first shown.
    splits = {}                          # name -> [pane, shown yet]
    saved_sashes = dict((settings.get("window") or {}).get("sashes") or {})

    def remember_split(name, pane, default=None):
        splits[name] = [pane, False]

        def first_show(_event=None):
            size = pane.winfo_width() if str(pane.cget("orient")) == "horizontal" \
                else pane.winfo_height()
            if size < 100:
                pane.after(50, first_show)
                return
            pane.unbind("<Map>")
            splits[name][1] = True
            positions = saved_sashes.get(name)
            if isinstance(positions, list) and positions:
                for i, at in enumerate(positions[:len(pane.panes()) - 1]):
                    try:
                        pane.sashpos(i, max(40, min(int(at), size - 40)))
                    except (tk.TclError, ValueError, TypeError):
                        pass
            elif default:
                default(size)
        pane.bind("<Map>", lambda e: pane.after(50, first_show))

    def sash_positions():
        out = dict(saved_sashes)
        for name, (pane, shown) in splits.items():
            if shown:
                try:
                    out[name] = [pane.sashpos(i) for i in range(len(pane.panes()) - 1)]
                except tk.TclError:
                    pass
        return out

    # Only user choices publish a key. Rebuilding a hidden tab must not
    # turn its temporary first-row fallback into a new shared selection.
    focus = {"key": settings.get("current_character"), "equip": None, "zones": None}

    def choose_character(who, *, follow=True):
        if who in visible():
            focus["key"] = char_key(who)
            if follow:
                follow_character(nav, who, drawer_text, open_next, open_character)

    def current_character(current=None, everyone=None):
        return identity.shared_pick(by_name, focus["key"], visible(), current, everyone)

    def select_row(table, who):
        tree = table.tree
        for iid in tree.get_children():
            if tree.set(iid, "Character") == who:
                if tree.selection() != (iid,):
                    tree.selection_set(iid)
                    tree.focus(iid)
                    tree.see(iid)
                break

    def select_in(listbox, name):
        names = listbox.get(0, "end")
        if name in names:
            at = names.index(name)
            listbox.selection_clear(0, "end")
            listbox.selection_set(at)
            listbox.see(at)

    def px(n):
        """A canvas distance scaled to the text size (as drawn at size 9)."""
        return int(round(n * theme.SIZE / 9.0))

    def Table(*args, **kwargs):
        """A sortable, striped table: a notebook tab of its own, or inside
        another tab when given a parent (widgets.Table)."""
        table = widgets.Table(notebook, *args, **kwargs)
        all_tables.append(table)
        return table

    all_tables = []

    # ---- Characters -------------------------------------------------------
    account_columns = ("Account",) if show_account else ()
    account_widths = (105,) if show_account else ()
    chars_tab = Table("Characters",
                      ("Character",) + account_columns + ("Lvl", "Class", "Race", "iLvl", "XP", "To level",
                       "Rested", "Full in", "Gold", "Played", "Offline", "Parked",
                       "Alerts"),
                      (120,) + account_widths + (40, 75, 80, 45, 50, 75, 60, 70, 105, 70, 70, 150, 150),
                      {"Lvl", "iLvl", "XP", "To level", "Rested", "Full in", "Gold",
                       "Played", "Offline"},
                      stretch=("Parked", "Alerts"))
    add_help(chars_tab.frame, None,
             "Every character as of their last logout. Click one for a summary in the "
             "details panel: XP, professions, bags, mail and their quest log. Rested is "
             "projected forward from logout at vanilla rates, and Full in is how long "
             "until it reaches the 150%% cap. iLvl is the average item level of what they "
             "wear. Parked is where they logged out (or their hearthstone). Alerts: mail "
             "running out within %d days, %d or fewer free bag slots, a profession rank "
             "ready to learn, and rested XP that is full. Click an alert in the strip or Alerts column to see "
             "its details. Use Back or Alt+Left to return. Double-click a character for "
             "their equipment, or right-click for more. Characters greyed out haven't "
             "logged out for over a week." % (MAIL_WARN_DAYS, BAGS_WARN_FREE))
    for cls, colour in theme.CLASS.items():
        chars_tab.tree.tag_configure("cls_" + cls, foreground=colour)

    account_filter = tk.StringVar(value="All accounts")
    if show_account:
        filters = ttk.Frame(chars_tab.frame)
        filters.pack(fill="x", before=chars_tab.body, pady=(0, 5))
        ttk.Label(filters, text="Account").pack(side="left", padx=(0, 7))
        account_box = ttk.Combobox(filters, state="readonly", textvariable=account_filter,
                                   values=["All accounts", *(n for n, _ in folders)], width=20)
        account_box.pack(side="left")
        account_box.bind("<<ComboboxSelected>>", lambda e: fill_characters())
        ttk.Label(filters, text="Characters tab only", foreground=theme.DIM).pack(side="left", padx=10)

    # The alerts for every shown character, in a strip above the table.
    alert_text = tk.Text(chars_tab.frame, height=1, bg=theme.PANEL, fg=theme.TEXT,
                         relief="flat", wrap="word", padx=8, pady=6, cursor="arrow",
                         font=theme.font(-1))
    alert_text.tag_configure("warn", foreground=theme.WARN)
    alert_text.tag_configure("bad", foreground=theme.BAD)
    alert_text.tag_configure("dim", foreground=theme.DIM)
    alert_text.tag_configure("who", font=theme.font(-1, True))
    alert_links = AlertLinks(alert_text)

    def fit_alerts(_event=None):
        # One character can have several lines of wrapped alerts.
        if alert_text.winfo_ismapped():
            rows = alert_text.count("1.0", "end", "displaylines")
            height = max(1, min(6, rows[0] if rows else 1))
            if height != int(alert_text.cget("height")):
                alert_text.configure(height=height)

    alert_text.bind("<Configure>", fit_alerts)

    def alerts_for(name):
        return char_alerts(name, by_name.get(name) or {}, mail.get(name) or (),
                           bags.get(name), prof_rows.get(name) or {}, rank_hint,
                           open_training, open_rank, trainer_data)

    if session is None:
        session = {}
    addon_notice = CompanionNotice(update_bar, sv_dir, say, session)

    def defer_required():
        session["altoholic_later"] = True
        update_bar.clear(update_bar.REQUIRED)

    def check_required(manual=False):
        if manual:
            session.pop("altoholic_later", None)
        elif session.get("altoholic_later"):
            return
        info = companion.altoholic(sv_dir)
        if info["state"] == "installed":
            update_bar.clear(update_bar.REQUIRED)
            if manual:
                say(info["message"])
            return
        actions = [("Open download page", altoholic_page), ("Check again", partial(check_required, True)),
                   ("Not now", defer_required)]
        update_bar.show(update_bar.REQUIRED, info["message"], actions, hint=info["hint"])

    def install_companion():
        addon_notice.install(menu=True)

    def fill_alerts(names):
        alert_text.configure(state="normal")
        alert_text.delete("1.0", "end")
        alert_links.reset()
        lines = 0
        for name in names:
            found = alerts_for(name)
            if not found:
                continue
            if lines:
                alert_text.insert("end", "\n")
            alert_links.insert(name, "who", partial(follow_alert, name, ("char", name)))
            alert_text.insert("end", ":  ", "dim")
            for n, (style, _short, text, *link) in enumerate(found):
                alert_text.insert("end", ("   ·   " if n else ""), "dim")
                action = partial(follow_alert, name, link[0]) if link else None
                alert_links.insert(text, style, action)
            lines += 1
        alert_text.configure(state="disabled", height=min(max(lines, 1), 6))
        if lines:
            alert_text.pack(side="top", fill="x", before=chars_tab.body, pady=(0, 4))
            root.after_idle(fit_alerts)
        else:
            alert_text.pack_forget()

    alert_cells = AlertCells(chars_tab.tree, tooltip, lambda who, link: follow_alert(who, link))

    import travel
    parked_places = travel.OpenMap(companion.addons_dir(sv_dir)).subzones

    def fill_characters():
        alert_cells.clear()
        chars_tab.clear()
        # Keep every alert reachable via the table's existing horizontal scrollbar.
        widths = {col: chars_tab._heading_width(col + " ▲") for col in ("Parked", "Alerts")}
        rows = [by_name[n] for n in visible()]
        if show_account:
            if account_filter.get() != "All accounts":
                rows = [r for r in rows if r["account"] == account_filter.get()]
            for col, labels in (("Character", order), ("Account", [n for n, _ in folders])):
                widths[col] = max([chars_tab._heading_width(col + " ▲")] + [
                    int(chars_tab.tree.tk.call("font", "measure", theme.font(), v)) + 16 for v in labels])
        for row in rows:
            name = accounts.display(row)
            gear = equipment.get(name) or {}
            stale = not row.get("online") and row["offline_seconds"] > STALE_SECONDS
            to_level = (row["max_xp"] - row["xp"]) if row.get("max_xp") else None
            full = row.get("rest_full_seconds")
            alerts = alerts_for(name)
            alert_cells.rows[name] = alerts
            short_alerts = ", ".join(a[1] for a in alerts)
            parked, parked_key = travel.parked(row, positions.get(name), parked_places)
            for col, label in (("Parked", parked), ("Alerts", short_alerts)):
                width = int(chars_tab.tree.tk.call("font", "measure", theme.font(), label))
                widths[col] = max(widths[col], width + 12)
            chars_tab.add(
                (name,) + ((row["account"],) if show_account else ()) + (
                 row["level"], row["class"], row["race"],
                 "%.1f" % gear["ail"] if gear.get("ail") else "-",
                 "%.0f%%" % row["xp_pct"] if row["xp_pct"] is not None else "-",
                 format(to_level, ",") if to_level is not None else "-",
                 "%.0f%%" % row["rest_pct_est"] if row["rest_pct_est"] is not None else "-",
                 "-" if full is None else "full" if full == 0 else altstatus.dur(full),
                 money(row["copper"]), altstatus.dur(row["played"]),
                 "online" if row.get("online") else altstatus.dur(row["offline_seconds"]),
                 parked, short_alerts),
                {"Character": name.lower(), "Account": row["account"].lower(), "Lvl": row["level"],
                 "Class": row["class"].lower(), "Race": row["race"].lower(),
                 "iLvl": gear.get("ail") or 0,
                 "XP": row["xp_pct"] or 0, "To level": to_level or 0,
                 "Rested": row["rest_pct_est"] or 0,
                 "Full in": -1 if full is None else full,
                 "Gold": row["copper"], "Played": row["played"],
                 "Offline": row["offline_seconds"],
                 "Parked": parked_key,
                 "Alerts": -len(alerts)},
                tags=("dim",) if stale else ("cls_" + row["class"],))
        widths["Parked"] = min(widths["Parked"], px(250))
        for col, width in widths.items():
            chars_tab.tree.column(col, minwidth=width)
        chars_tab.footer.configure(
            text="%d of %d characters   ·   %s in total   ·   %s played"
                 % (len(rows), len(characters),
                    theme.money(sum(r["copper"] for r in rows)),
                    altstatus.dur(sum(r["played"] for r in rows))))
        chars_tab.resort()
        fill_alerts([accounts.display(r) for r in rows])

    # ---- Equipment --------------------------------------------------------
    equip_frame = ttk.Frame(notebook)
    add_help(equip_frame, "Gear",
             "The character's worn gear, in quality colours; hover an item for its "
             "tooltip, click it for its details and better choices for that slot. "
             "The picture in the middle is the character as Blizzard's armory last "
             "drew them (it needs the internet, and updates after they log out); "
             "click it for their armory page. Find upgrades checks loot and quest rewards up to the levels "
             "ahead you choose, for the role picked for this character.")
    notebook.add(equip_frame, text="Equipment")

    gear_people = ttk.Frame(equip_frame)
    gear_people.pack(side="left", fill="y", padx=(0, 10), pady=4)
    ttk.Button(gear_people, text="Gear sets", command=lambda: open_sets(picked_character())).pack(
        fill="x", pady=(0, 4))
    chooser = tk.Listbox(gear_people, width=18, exportselection=False,
                         activestyle="none")
    chooser.pack(fill="y", expand=True)

    # The paper doll gets a dark backdrop, like the armory: Blizzard's quality
    # colours are chosen for a dark background, and common (white) items are
    # invisible on the default grey.
    # The doll and the upgrade lists share a split: drag the divider to give
    # the upgrade tables more room.
    equip_split = ttk.PanedWindow(equip_frame, orient="horizontal")
    equip_split.pack(side="left", fill="both", expand=True)
    doll = tk.Frame(equip_split, bg=DOLL_BG)
    equip_split.add(doll, weight=0)

    # ---- Upgrades: quest rewards and dungeon drops worth having -----------
    upgrade_box = ttk.Frame(equip_split, padding=(10, 0, 0, 0))
    equip_split.add(upgrade_box, weight=1)

    def place_divider(total):
        """Give larger text more space without overriding a saved sash."""
        room = max(600, min(800, theme.SIZE * 56))
        equip_split.sashpos(0, max(360, min(doll.winfo_reqwidth(), total - room)))
    remember_split("equipment", equip_split, place_divider)
    upgrade_bar = ttk.Frame(upgrade_box, name="upgrade_bar")
    upgrade_bar.pack(side="top", fill="x", pady=(4, 2))
    ttk.Label(upgrade_bar, text="Upgrades for role:").pack(side="left")
    role_var = tk.StringVar()
    role_pick = ttk.Combobox(upgrade_bar, textvariable=role_var, state="readonly", width=12)
    role_pick.pack(side="left", padx=(6, 4))
    ttk.Label(upgrade_bar, text="and").pack(side="left")
    NO_ROLE = "(none)"
    role2_var = tk.StringVar(value=NO_ROLE)
    role2_pick = ttk.Combobox(upgrade_bar, textvariable=role2_var, state="readonly", width=12)
    role2_pick.pack(side="left", padx=(4, 8))
    ttk.Button(upgrade_bar, text="Preferences", command=lambda: open_preferences(
        picked_character())).pack(side="left", padx=(0, 6))
    upgrade_button = ttk.Button(upgrade_bar, text="Find upgrades")
    upgrade_button.pack(side="left")
    compare_button = ttk.Button(upgrade_bar, text="Compare")
    compare_button.pack(side="left", padx=(6, 0))
    weights_button = ttk.Button(upgrade_bar, text="Weights...")
    weights_button.pack(side="left", padx=(6, 0))
    # A second row, so the Equipment tab fits a narrower window.
    upgrade_bar2 = ttk.Frame(upgrade_box, name="upgrade_bar2")
    upgrade_bar2.pack(side="top", fill="x", pady=(2, 2))
    ttk.Label(upgrade_bar2, text="Slot:").pack(side="left")
    UPGRADE_SLOTS = ["All slots", "Head", "Neck", "Shoulder", "Back", "Chest", "Wrist",
                     "Hands", "Waist", "Legs", "Feet", "Finger", "Trinket", "Main Hand",
                     "Off Hand", "Ranged"]
    slot_var = tk.StringVar(value="All slots")
    slot_pick = ttk.Combobox(upgrade_bar2, textvariable=slot_var, state="readonly",
                             width=11, values=UPGRADE_SLOTS)
    slot_pick.pack(side="left", padx=(6, 0))
    ttk.Label(upgrade_bar2, text="Levels ahead:").pack(side="left", padx=(14, 0))
    ahead_var = tk.IntVar(value=5)
    ahead_pick = ttk.Spinbox(upgrade_bar2, from_=0, to=15, width=4, textvariable=ahead_var)
    ahead_pick.pack(side="left", padx=(6, 0))
    ttk.Label(upgrade_bar2, text="Source:").pack(side="left", padx=(8, 0))
    SOURCE_KINDS = {"All sources": None, "Quests (outdoors)": "quest",
                    "Dungeon quests": "dquest", "Dungeons": "dungeon",
                    "Raids": "raid", "Crafted by my alts": "crafted",
                    "Crafted (recipes to learn)": "learn"}
    source_var = tk.StringVar(value="All sources")
    source_pick = ttk.Combobox(upgrade_bar2, textvariable=source_var, state="readonly",
                               width=17, values=list(SOURCE_KINDS))
    source_pick.pack(side="left", padx=(6, 0))
    by_zone_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(upgrade_bar, text="By zone", variable=by_zone_var,
                    command=lambda: picked_character() and show_upgrades(picked_character())
                    ).pack(side="left", padx=(14, 0))
    wrap_roles = widgets.wrap_controls(upgrade_bar, 2, 2, 1, 1, 1, 1, 1)
    wrap_sources = widgets.wrap_controls(upgrade_bar2, 2, 2, 2)
    upgrade_note = ttk.Label(upgrade_box, anchor="w", padding=(2, 4), wraplength=480,
                             justify="left")
    upgrade_note.pack(side="top", fill="x")
    upgrade_split = ttk.PanedWindow(upgrade_box, orient="vertical")
    upgrade_split.pack(side="top", fill="both", expand=True)
    remember_split("upgrades", upgrade_split)
    heading = tk.Label(doll, anchor="w", bg=DOLL_BG, fg=theme.TEXT,
                       font=theme.font(5, True), padx=12, pady=(0))
    heading.pack(fill="x", pady=(10, 0))
    subheading = tk.Label(doll, anchor="w", justify="left", bg=DOLL_BG, fg=DOLL_DIM, padx=12,
                          font=theme.font(-1))
    subheading.pack(fill="x", pady=(2, 10))
    grid = tk.Frame(doll, bg=DOLL_BG)
    grid.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ---- icons and tooltips, if the cache has been filled -----------------
    art = {"cache": wowhead.load_cache() if wowhead else {}}
    fetching = {"busy": False}       # one Wowhead fetch at a time
    photos = {}                      # item_id -> PhotoImage, kept from the GC

    def icon_for(item_id):
        if not (wowhead and ImageTk):
            return None
        if item_id in photos:
            return photos[item_id]
        path = wowhead.icon_file(item_id, art["cache"])
        photo = None
        if path:
            try:
                photo = ImageTk.PhotoImage(
                    Image.open(path).resize((30, 30), Image.LANCZOS))
            except Exception:
                errlog.note()
                photo = None
        photos[item_id] = photo
        return photo


    def slot_tile(parent, slot_id, item, anchor):
        """One equipment slot: the icon (or a bordered box) plus the slot's
        caption, the item name in its quality colour, and any enchant."""
        colour = QUALITY.get(item["quality"], "#ffffff") if item else "#4a4a4a"
        photo = icon_for(item["item_id"]) if item else None
        if photo is not None:
            box = tk.Label(parent, image=photo, bg=theme.ICON_BG, bd=0,
                           highlightbackground=colour, highlightthickness=2)
            box.image = photo
        else:
            box = tk.Frame(parent, bg=theme.ICON_BG, highlightbackground=colour,
                           highlightthickness=2, width=30, height=30)
            box.pack_propagate(False)

        text = tk.Frame(parent, bg=DOLL_BG)
        # Caption first, so filled and empty slots read the same way down the
        # column and the two sides stay aligned.
        tk.Label(text, text=SLOT_NAMES[slot_id], anchor=anchor, bg=DOLL_BG,
                 fg=DOLL_DIM, font=theme.font(-1)).pack(fill="x")
        tk.Label(text, text=item["name"] if item else "empty",
                 fg=colour if item else "#555555", bg=DOLL_BG, anchor=anchor,
                 font=theme.font(1, True) if item else theme.font(0, False, True)
                 ).pack(fill="x")
        if item and item["enchant"]:
            tk.Label(text, anchor=anchor, bg=DOLL_BG, fg="#4ad24a",
                     font=theme.font(-1),
                     text="Enchanted: %s" % (item["enchant_name"]
                                             or "enchant %d" % item["enchant"])
                     ).pack(fill="x")

        if item:
            info = art["cache"].get(str(item["item_id"])) or {}
            lines = list(info.get("lines") or [])
            if not lines:
                lines = [item["name"], SLOT_NAMES[slot_id]]
            if item["enchant"]:
                lines.append("Enchanted: %s" % (item["enchant_name"]
                                                or "enchant %d" % item["enchant"]))
            if not info:
                lines.append("(no Wowhead data cached - use Data > Fetch)")
            bind_tip(box, lines, colour)
            bind_tip(text, lines, colour)
            # A click shows the worn item in the details panel.
            who = doll_shown["name"]
            for widget in [box, text] + text.winfo_children():
                widget.configure(cursor="hand2")
                widget.bind("<ButtonRelease-1>",
                            lambda e, w=who, s=slot_id: (hide_tip(), open_worn(w, s)))
        return box, text

    # ---- the character's picture, from Blizzard's armory ------------------
    portraits = {"photo": {}, "busy": set(), "tried": set(), "failed": {}}
    portrait_var = tk.BooleanVar(value=bool(settings.get("portraits", True)))
    region = armory.region_from_config(_game_dir(sv_dir)) if armory else "us"

    def logout_time(name):
        row = by_name.get(name) or {}
        if row.get("online"):
            return time.time()
        return time.time() - (row.get("offline_seconds") or 0)

    def full_name(name):
        return (equipment.get(name) or {}).get("full")

    PORTRAIT_FILL = 0.82
    ARMORY_MIN_LEVEL = 10                # Blizzard's armory skips lower levels

    def portrait_photo(name, height, width=300):
        """The character's armory picture, trimmed to the figure and scaled
        to `height`, on the doll's background. None if there isn't one."""
        full = (equipment.get(name) or {}).get("full")
        path = armory.cached(full) if (armory and full) else None
        if not path:
            return None
        key = (path, os.path.getmtime(path), height, width)
        if key in portraits["photo"]:
            return portraits["photo"][key]
        photo = None
        try:
            if Image and ImageTk:
                img = Image.open(path).convert("RGBA")
                # One scale for everyone, from the armory's canvas (the same
                # size for every character), so a gnome stands shorter than
                # a human and nobody grows or shrinks with their gear's names.
                # A human fills about 80% of the canvas's height.
                scale = height / (img.height * PORTRAIT_FILL)
                box = img.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
                if box:
                    img = img.crop(box)
                # Only an unusually tall or wide figure is shrunk to fit.
                scale = min(scale, height / img.height, width / img.width)
                img = img.resize((max(1, int(img.width * scale)),
                                  max(1, int(img.height * scale))), Image.LANCZOS)
                back = Image.new("RGBA", img.size, DOLL_BG)
                photo = ImageTk.PhotoImage(Image.alpha_composite(back, img).convert("RGB"))
            else:
                photo = tk.PhotoImage(file=path)
                step = max(1, -(-photo.height() // height), -(-photo.width() // width))
                if step > 1:
                    photo = photo.subsample(step, step)
        except Exception:
            errlog.note()
            photo = None
        portraits["photo"][key] = photo
        return photo

    def fetch_portrait(name, force=False):
        """Download the picture on a worker thread if the character has
        logged out since the saved one (or there is none); redraw the doll
        when it arrives."""
        full = (equipment.get(name) or {}).get("full")
        if not (armory and full and portrait_var.get()) or name in portraits["busy"]:
            return
        if not force and (name in portraits["tried"]
                          or not armory.stale(full, logout_time(name))):
            return
        portraits["busy"].add(name)
        portraits["tried"].add(name)

        def work():
            try:
                armory.fetch(full, region)
                err = None
            except LookupError as problem:          # no page or picture
                err = problem
            except Exception as problem:            # offline, ...
                errlog.note()
                err = problem
            root.after(0, lambda: done(err))

        def done(err):
            portraits["busy"].discard(name)
            if err is None:
                portraits["failed"].pop(name, None)
                if doll_shown["name"] == name:
                    draw_doll(name)
            else:
                portraits["failed"][name] = str(err)
                if doll_shown["name"] == name:
                    draw_doll(name)
                if force:
                    say("No armory picture for %s." % name, [str(err)])
        threading.Thread(target=work, daemon=True).start()

    def portrait_tile(parent, name, width):
        height = len(LEFT_SLOTS) * 52 - 8
        photo = portrait_photo(name, height, width) if portrait_var.get() else None
        if photo is None:
            return None
        full = equipment[name]["full"]
        label = tk.Label(parent, image=photo, bg=DOLL_BG, bd=0, cursor="hand2")
        label.image = photo
        drawn = os.path.getmtime(armory.cached(full))
        bind_tip(label, [name, "As the armory drew them %s ago"
                         % altstatus.dur(max(0, time.time() - drawn)),
                         "Click to open their armory page",
                         "Right-click to download it again"], theme.class_colour(
                             by_name[name]["class"]))
        url = armory.page_url(full, region)
        label.bind("<ButtonRelease-1>", lambda e: (hide_tip(), open_link(("url", url))))

        def menu(event):
            m = tk.Menu(label, tearoff=False)
            m.add_command(label="Open armory page", command=lambda: open_link(("url", url)))
            m.add_command(label="Download the picture again",
                          command=lambda: fetch_portrait(name, force=True))
            m.add_separator()
            m.add_command(label="Hide character pictures",
                          command=lambda: (portrait_var.set(False), toggle_portraits()))
            m.tk_popup(event.x_root, event.y_root)
        label.bind("<Button-3>", menu)
        label.bind("<Button-2>", menu)
        return label

    def toggle_portraits():
        settings["portraits"] = bool(portrait_var.get())
        persist_settings()
        if doll_shown["name"]:
            show_character(doll_shown["name"])

    doll_shown = {"name": None, "fetched": set()}

    def show_character(name):
        focus["equip"] = name
        draw_doll(name)
        if by_name.get(name):
            show_upgrades(name)
        # Fetch this character's missing icons straight away, once per
        # character per session; they appear as they arrive.
        gear = equipment.get(name) or {"slots": {}}
        missing = [item["item_id"] for item in gear["slots"].values()
                   if item and icon_for(item["item_id"]) is None]
        if missing and wowhead and ImageTk and auto_var.get() \
                and name not in doll_shown["fetched"]:
            doll_shown["fetched"].add(name)
            run_fetch(missing, True, False)
        if auto_var.get() and (by_name.get(name) or {}).get("level", 0) >= ARMORY_MIN_LEVEL:
            fetch_portrait(name)

    def draw_doll(name):
        for child in grid.winfo_children():
            child.destroy()
        hide_tip()
        row = by_name.get(name)
        gear = equipment.get(name) or {"slots": {}, "ail": 0, "guild": None}
        doll_shown["name"] = name if row else None
        if not row:
            return
        heading.configure(text=name, fg=theme.class_colour(row["class"]))
        bits = ["%d %s %s" % (row["level"], row["race"], row["class"])]
        if gear.get("guild"):
            bits.append("<%s>" % gear["guild"])
        if gear.get("ail"):
            bits.append("item level %.1f" % gear["ail"])
        stale = not row.get("online") and row["offline_seconds"] > STALE_SECONDS
        when = ("online now" if row.get("online") else
                "as of their logout %s ago" % altstatus.dur(row["offline_seconds"]))
        summary = ""
        if gearplan:
            import gearprefs
            summary = gearprefs.summary(preferences(name), row["class"], row["level"])
        subheading.configure(text="   ".join(bits) + ("\n" + summary if summary else "") + "\n" + when,
                             fg=theme.WARN if stale else DOLL_DIM)

        # Only the two text columns stretch. Giving the right-hand box column
        # weight pushes the boxes out to the window edge, away from their items.
        # The picture, if there is one, stands between them as on the armory.
        grid.columnconfigure(0, weight=0)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(2, weight=0)
        grid.columnconfigure(3, weight=1)
        grid.columnconfigure(4, weight=0)
        # The picture is fitted in last, to whatever room the gear leaves.
        picture = full_name(name) and portrait_var.get() and armory and \
            armory.cached(full_name(name))
        # A fixed row height keeps the two columns level even though only some
        # rows carry an enchant line.
        for line in range(len(LEFT_SLOTS)):
            grid.rowconfigure(line, minsize=52)

        for line, slot_id in enumerate(LEFT_SLOTS):
            box, text = slot_tile(grid, slot_id, gear["slots"].get(slot_id), "w")
            box.grid(row=line, column=0, padx=(0, 8), pady=2, sticky="nw")
            text.grid(row=line, column=1, sticky="nwe", pady=2)
        for line, slot_id in enumerate(RIGHT_SLOTS):
            box, text = slot_tile(grid, slot_id, gear["slots"].get(slot_id), "e")
            text.grid(row=line, column=3, sticky="nwe", pady=2,
                      padx=(8 if picture else 24, 8))
            box.grid(row=line, column=4, padx=(0, 0), pady=2, sticky="ne")

        weapons = tk.Frame(grid, bg=DOLL_BG)
        weapons.grid(row=len(LEFT_SLOTS), column=0, columnspan=5, pady=(18, 4))
        for slot_id in BOTTOM_SLOTS:
            cell = tk.Frame(weapons, bg=DOLL_BG)
            cell.pack(side="left", padx=18)
            box, text = slot_tile(cell, slot_id, gear["slots"].get(slot_id), "center")
            box.pack()
            text.pack()

        def make_room():
            # Move the divider so the gear names beside the middle column
            # aren't cut short.
            doll.update_idletasks()
            want = doll.winfo_reqwidth()
            total = equip_split.winfo_width()
            if total >= 100 and equip_split.sashpos(0) < want:
                equip_split.sashpos(0, max(360, min(want, total - 600)))

        if picture:
            # Widen the doll's side of the divider for it if the upgrade
            # lists can spare the room (they keep 600 pixels); otherwise
            # draw the picture narrower.
            doll.update_idletasks()
            base = doll.winfo_reqwidth()
            total = equip_split.winfo_width()
            room = 300 if total < 100 else min(300, total - 600 - base)
            # The same size on every character unless the window is too
            # narrow for it; the divider moves to make room.
            tile = portrait_tile(grid, name, max(220, room))
            if tile is not None:
                # A fixed column, so the right-hand gear doesn't move about
                # with each figure's width.
                grid.columnconfigure(2, minsize=max(220, room) // 2 + 8)
                tile.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=4, sticky="s")
                make_room()
        elif portrait_var.get() and armory and full_name(name):
            # Say why there's no picture rather than leave a silent gap.
            if row["level"] < ARMORY_MIN_LEVEL:
                why = "No armory picture yet:\nthe armory shows\ncharacters from\nlevel %d" \
                    % ARMORY_MIN_LEVEL
            elif name in portraits["busy"]:
                why = "Fetching the\narmory picture..."
            elif name in portraits["failed"]:
                why = "No armory picture.\nRight-click to\ntry again"
            else:
                why = None
            if why:
                note = tk.Label(grid, text=why, bg=DOLL_BG, fg=DOLL_DIM,
                                font=theme.font(-1, False, True), justify="center")
                note.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=12)
                make_room()
                if name in portraits["failed"]:
                    bind_tip(note, ["No armory picture for %s" % name,
                                    portraits["failed"][name],
                                    "Right-click to try again"])
                    note.bind("<Button-3>", lambda e: fetch_portrait(name, force=True))

    def on_pick(_event=None):
        picked = chooser.curselection()
        if picked:
            name = chooser.get(picked[0])
            choose_character(name)
            if focus["equip"] != name:
                show_character(name)
                if nav["open"] and nav["stack"] and nav["stack"][-1][0][0] == "sets":
                    open_sets(name, replace=True)

    chooser.bind("<<ListboxSelect>>", on_pick)

    def fill_equipment():
        picked = chooser.curselection()
        current = current_character() or (chooser.get(picked[0]) if picked else None)
        chooser.delete(0, "end")
        names = visible()
        for name in names:
            chooser.insert("end", name)
            chooser.itemconfig("end", foreground=theme.class_colour(by_name[name]["class"]))
        if names:
            at = names.index(current) if current in names else 0
            chooser.selection_set(at)
            chooser.see(at)
            show_character(names[at])
        else:
            for child in grid.winfo_children():
                child.destroy()
            heading.configure(text="")
            subheading.configure(text="No characters selected.")

    # Two tables under the role picker: each upgrade, and where to go for them.
    upgrade_tab = Table("Upgrades", ("Slot", "Upgrade", "Req", "Gain", "2nd role", "Source",
                                     "Replaces"),
                        (62, 120, 34, 46, 56, 130, 90), {"Req", "Gain", "2nd role"},
                        parent=upgrade_split,
                        stretch=("Upgrade", "Source", "Replaces"))
    places_tab = Table("Where to go", ("Where to go", "Type", "Levels", "Upgrades",
                                       "Total gain"),
                       (160, 60, 75, 62, 70), {"Upgrades", "Total gain"},
                       parent=upgrade_split)
    upgrade_split.add(upgrade_tab.frame, weight=3)
    upgrade_split.add(places_tab.frame, weight=2)
    # Pick a place and this says why it's worth going: each upgrade there,
    # what drops it or which quest gives it, and the quest XP on offer.
    place_box = ttk.Frame(upgrade_split)
    place_text = tk.Text(place_box, height=7, wrap="word", relief="flat",
                         padx=6, pady=4, font=theme.font(-1), cursor="arrow",
                         tabs=("12p", "70p"))
    place_bar = ttk.Scrollbar(place_box, orient="vertical", command=place_text.yview)
    place_text.configure(yscrollcommand=place_bar.set)
    place_text.pack(side="left", fill="both", expand=True)
    place_bar.pack(side="right", fill="y")
    # (no longer shown: a place's details open in the details panel instead)
    place_rows = {}                      # Where to go row -> place
    upgrade_tab.footer.pack_forget()
    add_help(equip_frame, "Upgrades",
             "Gain is in points from the role's stat weights, compared with what is worn now "
             "(the weaker ring or trinket). Click a row for its details in the panel on the "
             "right (hover for a quick look), double-click for its Wowhead page, Ctrl-click several and press Compare to compare them "
             "with what is worn. Click a heading to sort. Right-click a row for more. Pick a "
             "second role beside the first (Elemental and Restoration, say) and Find "
             "upgrades scores both: 2nd role shows each item's gain for it, and items only "
             "the second role wants are listed with Gain -. Where to go follows the first "
             "role.")
    add_help(equip_frame, "Where to go",
             "Places ranked by the total gain of the upgrades there. Click one to see "
             "every upgrade and quest there in the details panel on the right, with "
             "clickable links.")
    places_tab.footer.pack_forget()
    DATA_NOTE = ("Stats: foreverbuilds item database (Wowhead if missing). Loot and quests: "
                 "your AtlasLoot and Questie addons. Stat weights and class proficiencies "
                 "are vanilla rules of thumb (see gearplan.py), not data.")

    planner = {"obj": None, "results": {}}      # results[(who, role)] = (rows, places)

    def load_raw_roles():
        if "roles" in pending_writes:
            return pending_writes["roles"][0]
        return safefile.load(ROLES_FILE)

    def write_roles(data):
        return persist("roles", data, lambda raw: safefile.write_json(ROLES_FILE, raw))

    def load_roles():
        """{name shown: role, "_second": {name shown: role}} from the file,
        which keeps them by character GUID."""
        raw = load_raw_roles()
        mine, _rest = by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        second, _rest2 = by_label(raw.get("_second") or {})
        mine["_second"] = {who: role for who, role in second.items() if role is not None}
        return mine

    def save_role(who, role, second=False):
        """The role picked for a character; second=True for the second role
        (kept under "_second", so older files still read)."""
        raw = load_raw_roles()
        firsts, rest = by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        seconds, rest2 = by_label(raw.get("_second") or {})
        if second:
            if role and role != NO_ROLE:
                seconds[who] = role
            else:
                seconds[who] = None  # An explicit clear outranks a retained legacy alias.
        else:
            firsts[who] = role
        roles = {k: v for k, v in raw.items() if k.startswith("_")}
        roles.update(by_key(firsts, rest))
        roles["_second"] = by_key(seconds, rest2)
        return write_roles(roles)

    def preferences(who):
        rules = (load_raw_roles().get("_prefs") or {}).get(char_key(who))
        return rules if isinstance(rules, dict) else {}

    def save_preferences(who, rules):
        raw = load_raw_roles()
        raw.setdefault("_prefs", {})[char_key(who)] = rules
        return write_roles(raw)

    def open_preferences(who):
        if not gearplan or who not in by_name:
            return
        import gearprefs
        owner = char_key(who)
        text = detail_window(("preferences", owner), "Preferences", lambda: open_preferences(who))
        if text is None:
            return

        def apply_rules(rules):
            if who not in by_name or char_key(who) != owner:
                close_drawer()
                return
            save_preferences(who, rules)
            checked = [key for key in planner["results"] if key[0] == who]
            for key in checked:
                del planner["results"][key]
            sync_dungeon_scores()
            close_drawer()
            if picked_character() == who:
                show_character(who)
            if checked and not fetching["busy"]:
                find_upgrades(who)

        row = by_name[who]
        rich_text(text, [("Preferences for %s\n" % who, "head"),
                         ("Prefer keeps %.0f%% of the gain for other items. Strict hides them. "
                          "Leave types unticked for any type. Off hand applies with a one-hander.\n"
                          % (100 * gearplan.PREFERENCE_FACTOR), "dim")])
        atlas_widgets.extend(gearprefs.panel(text, preferences(who), row["class"], row["level"],
                                            apply_rules))

    def picked_character():
        picked = chooser.curselection()
        return chooser.get(picked[0]) if picked else None

    def skill_note(who, info):
        """' (Maces not trained)' / ' (Axes 1/65)' for a weapon upgrade."""
        mine = skills.get(who)
        key = (info.get("type"), info.get("slot") == "twohand")
        skill = WEAPON_SKILL.get(key)
        if not mine or skill is None:
            return ""
        if skill not in mine:
            return " (%s not trained)" % SKILL_NAMES[skill]
        rank, top = mine[skill]
        if top and rank < top - 25:
            return " (%s %d/%d)" % (SKILL_NAMES[skill], rank, top)
        return ""

    def places_from(rows, by_zone=False, both_hands=False):
        """Where to go: each quest, dungeon, raid or craft (or, by_zone, each
        zone's quests together), with the best gain per slot it offers."""
        found = {}
        for r in rows:
            if not r.get("best", True) and not both_hands:
                continue                      # one item can't fill both hands
            for s in r["sources"]:
                if s["kind"] == "worn":
                    continue                  # already owned: nowhere to go
                if by_zone and s["kind"] == "quest" and s.get("zone"):
                    key = ("zone", s["zone"])
                    p = found.setdefault(key, {"kind": "zone", "name": s["zone"],
                                               "detail": {"levels": set(), "quests": set()},
                                               "slots": {}})
                    p["detail"]["levels"].add(s["level"])
                    p["detail"]["quests"].add(s["name"])
                else:
                    key = (s["kind"], s["name"])
                    p = found.setdefault(key, {"kind": s["kind"], "name": s["name"],
                                               "detail": s, "slots": {}})
                    if s.get("skill"):
                        p.setdefault("skills", set()).add(s["skill"])
                p["slots"][r["slot_id"]] = max(p["slots"].get(r["slot_id"], 0), r["gain"])
                p.setdefault("hits", []).append((r, s))      # for the details pane
        if by_zone:
            # Routes: a dungeon, the quests for it (Questie files them under
            # the dungeon itself) and the questing zone where they start, as
            # one trip - one item per slot across all three.
            for (kind, name), p in list(found.items()):
                if kind not in ("dungeon", "raid"):
                    continue
                parts = [p]
                if ("zone", name) in found:
                    parts.append(found[("zone", name)])
                hubs = [h for h in DUNGEON_HUBS.get(name, ()) if ("zone", h) in found]
                parts += [found[("zone", h)] for h in hubs]
                if len(parts) == 1:
                    continue
                slots = {}
                for part in parts:
                    for sid, gain in part["slots"].items():
                        slots[sid] = max(slots.get(sid, 0), gain)
                label = " + ".join(hubs + [name]) if hubs else name + " + its quests"
                found[("route", name)] = {"kind": "route", "name": label,
                                          "detail": p["detail"], "slots": slots,
                                          "hits": [h for part in parts
                                                   for h in part.get("hits", [])],
                                          "zones": hubs}
        for p in found.values():
            p["total"], p["count"] = sum(p["slots"].values()), len(p["slots"])
        return sorted(found.values(), key=lambda p: -p["total"])

    def source_text(s):
        if s["kind"] == "worn":
            return "Worn now"
        if s["kind"] == "crafted":
            if s.get("known", True):
                return "Crafted: %s (%s)" % (s["prof"], s["who"])
            return "Learn: %s %d (%s has %d)" % (s["prof"], s["skill"], s["who"], s["have"])
        if s["kind"] in ("dungeon", "raid"):
            text = "%s - %s" % (s["name"], s["boss"])
            if s.get("chance"):
                text += " (%.0f%%)" % s["chance"]
            return text
        where = " - %s" % s["zone"] if s.get("zone") else ""
        return "%s: %s [%d]%s" % ("Dungeon quest" if s.get("dungeon") else "Quest",
                                  s["name"], s["level"], where)

    def role_for(who, cls):
        """The role picked for this character, else the class default."""
        roles = gearplan.roles_for(cls)
        role = load_roles().get(who)
        return role if role in roles else gearplan.DEFAULT_ROLE.get(cls, roles[0])

    def role2_for(who, cls):
        """The second role picked for this character (e.g. Restoration next to
        Elemental), or None."""
        role = (load_roles().get("_second") or {}).get(who)
        return role if role in gearplan.roles_for(cls) and role != role_for(who, cls) \
            else None

    # ---- item details for an upgrade row: hover for a tooltip, double-click
    # (or Enter) for the item's Wowhead page ---------------------------------
    upgrade_details = {}                 # tree row -> (row, name, sources, replaces, pct)
    hover = {"row": None}
    STAT_NAMES = {"str": "Strength", "agi": "Agility", "sta": "Stamina",
                  "int": "Intellect", "spi": "Spirit", "armor": "Armor",
                  "ap": "Attack Power", "rap": "Ranged Attack Power",
                  "feral": "Feral Attack Power", "sp": "Spell Power",
                  "heal": "Healing", "school": "School Spell Power",
                  "sd_arcane": "Arcane Damage", "sd_fire": "Fire Damage",
                  "sd_frost": "Frost Damage", "sd_holy": "Holy Damage",
                  "sd_nature": "Nature Damage", "sd_shadow": "Shadow Damage",
                  "hit": "Hit %", "crit": "Crit %", "shit": "Spell Hit %",
                  "scrit": "Spell Crit %", "mp5": "Mana per 5 sec",
                  "def": "Defense", "dodge": "Dodge %", "parry": "Parry %",
                  "block": "Block %", "blockval": "Block Value"}
    STAT_ORDER = ["armor", "str", "agi", "sta", "int", "spi", "ap", "rap", "feral",
                  "sp", "heal", "sd_fire", "sd_frost", "sd_arcane", "sd_shadow", "sd_nature",
                  "sd_holy", "hit", "crit", "shit", "scrit", "mp5",
                  "def", "dodge", "parry", "block", "blockval"]

    def upgrade_lines(iid):
        r, notes, sources, rep_text, pct = upgrade_details[iid]
        info = r["info"]
        cached = (art["cache"] or {}).get(str(r["item"])) or {}
        lines = [item_name(r["item"])]
        if len(cached.get("lines") or []) > 1:
            lines += tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        else:
            kind = " ".join(x for x in (info.get("type"), r["slot"]) if x)
            if kind:
                lines.append(kind)
            if info.get("dps"):
                lines.append("%.1f damage per second%s" % (
                    info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
            for stat, value in sorted((info.get("stats") or {}).items()):
                if value and stat != "school":      # shown per school instead
                    lines.append("+%g %s" % (value, STAT_NAMES.get(stat, stat)))
            if info.get("req"):
                lines.append("Requires level %d" % info["req"])
        lines.append("")
        lines.append("Upgrade: +%.1f points%s over %s" % (r["gain"], pct, rep_text))
        lines += notes
        who = picked_character()
        skill = WEAPON_SKILL.get((info.get("type"), info.get("slot") == "twohand"))
        if who and skill and skill not in (skills.get(who) or {}) and skills.get(who):
            hint = weapon_hint(who, skill)
            if hint:
                lines.append(hint)
        lines.append("From:")
        lines += ["  " + source_text(s) for s in sources]
        lines.append("Double-click for the item's Wowhead page")
        return lines

    def upgrade_hover(event):
        iid = upgrade_tab.tree.identify_row(event.y)
        if iid == hover["row"]:
            return
        hover["row"] = iid
        hide_tip()
        if iid in upgrade_details:
            r = upgrade_details[iid][0]
            show_tip(event, upgrade_lines(iid),
                     QUALITY.get((art["cache"].get(str(r["item"])) or {}).get("quality"),
                                 "#ffffff"))

    def upgrade_leave(_event=None):
        hover["row"] = None
        hide_tip()

    def upgrade_open(_event=None):
        picked = upgrade_tab.tree.focus()
        if picked in upgrade_details:
            import webbrowser
            webbrowser.open(WOWHEAD_ITEM_PAGE % upgrade_details[picked][0]["item"])

    upgrade_tab.tree.configure(selectmode="extended")   # Ctrl/Shift-click several
    compare_windows = []

    def compare_selected(_event=None, picked=None):
        """Compare the selected upgrades with what each would replace: one
        column per item, equipped first, stat by stat. One or two upgrades
        for one slot fit in the details panel; more get a window."""
        if picked is None:              # from the button: a fresh start in the panel
            picked = [i for i in upgrade_tab.tree.selection() if i in upgrade_details]
            nav["stack"].clear()
        picked = [i for i in picked if i in upgrade_details]
        if not picked:
            upgrade_note.configure(text="Select one or more upgrades first (Ctrl-click or "
                                        "Shift-click for several), then Compare.")
            return
        who = picked_character()
        gear = (equipment.get(who) or {}).get("slots", {})
        columns = []                     # (heading, info, points, gain or None, source, sid)
        seen_slots = []
        for iid in picked:
            r = upgrade_details[iid][0]
            if r["slot_id"] not in seen_slots:
                seen_slots.append(r["slot_id"])
        for sid in seen_slots:
            worn = gear.get(sid)
            sample = next(upgrade_details[i][0] for i in picked
                          if upgrade_details[i][0]["slot_id"] == sid)
            columns.append(("Worn: %s" % (worn["name"] if worn else "(empty)"),
                            sample.get("replaces_info"), sample.get("base", 0), None,
                            "Worn now", sid, worn["item_id"] if worn else None,
                            worn["quality"] if worn else None))
            for iid in picked:
                r, name, sources, rep_text, pct = upgrade_details[iid]
                if r["slot_id"] != sid:
                    continue
                label = item_name(r["item"]) + (" (not your preference)" if r.get("not_preferred") else "")
                cached = (art["cache"] or {}).get(str(r["item"])) or {}
                columns.append((label, r["info"],
                                r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"],
                                source_text(sources[0]) if sources else "", sid,
                                r["item"], cached.get("quality")))

        compare_view(who, columns, ("compare", who, tuple(picked)),
                     lambda: compare_selected(picked=list(picked)), role_var.get())

    def compare_view(who, columns, key, reopen, role, intro=None, panel_max=3):
        """The stat-by-stat grid for `columns` (worn item first in each slot):
        in the details panel for up to three, else in a window. `intro` is
        rich text shown above the grid in the panel."""
        in_panel = len(columns) <= panel_max
        LEGEND = ("Green is more than the worn item it would replace, red is less, "
                  "yellow is the same. Role weights give the "
                  "raw item score. Ranked gain includes hand moves and preferences. "
                  "Stats: foreverbuilds item database, or Wowhead's "
                  "tooltip.")
        if in_panel:
            text = detail_window(key, "Compare", reopen)
            if text is None:
                return
            rich_text(text, intro or [("Compare for %s\n" % who, "head")])
        else:
            win = child_window("Compare - %s" % who)
            win.configure(bg=DOLL_BG)
            compare_windows.append(win)
        UP, DOWN, SAME = theme.GOOD, theme.BAD, theme.GOLD     # increase / decrease / same
        TEXT, DIM = theme.TEXT, DOLL_DIM

        def info_of(c):
            return c[1] or {}

        def stat(info, key):
            if key == "dps":
                return info.get("dps") or 0
            if key == "speed":
                return info.get("speed") or 0
            return (info.get("stats") or {}).get(key) or 0

        def fmt(v):
            return ("%.2f" % v).rstrip("0").rstrip(".") if v else "0"

        keys = [k for k in ["dps", "speed"] + STAT_ORDER
                if any(stat(info_of(c), k) for c in columns)]
        keys += sorted({k for c in columns for k in (info_of(c).get("stats") or {})
                        if k not in keys and k != "school" and stat(info_of(c), k)})

        # A grid of labels rather than a table, so every cell can have its own
        # colour: each upgrade's figure is green above, red below and yellow
        # level with the worn item it would replace.
        if in_panel:
            canvas = None
            grid = tk.Frame(text, bg=DOLL_BG, pady=4)
            text.configure(state="normal")
            text.window_create("end", window=grid)
            text.insert("end", "\n\n" + LEGEND + "\n", ("dim",))
            text.configure(state="disabled")
        else:
            outer = tk.Frame(win, bg=DOLL_BG)
            outer.pack(fill="both", expand=True)
            canvas = tk.Canvas(outer, bg=DOLL_BG, highlightthickness=0)
            xbar = ttk.Scrollbar(outer, orient="horizontal", command=canvas.xview)
            canvas.configure(xscrollcommand=xbar.set)
            canvas.pack(side="top", fill="both", expand=True)
            xbar.pack(side="bottom", fill="x")
            grid = tk.Frame(canvas, bg=DOLL_BG, padx=10, pady=10)
            canvas.create_window(0, 0, window=grid, anchor="nw")

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            line = 0

            def cell(row, col, text, fg=TEXT, bold=False, anchor="e", **grid_opts):
                label = tk.Label(grid, text=text, bg=DOLL_BG, fg=fg, anchor=anchor,
                                 justify="center" if anchor == "center" else "left",
                                 font=theme.font(0, bold),
                                 wraplength=(105 if len(columns) <= 3 else 76) if in_panel else
                                 (190 if anchor == "center" else 0))
                label.grid(row=row, column=col, sticky="ew",
                           padx=(4 if len(columns) <= 3 else 2) if in_panel else 8,
                           pady=1, **grid_opts)
                return label

            # Headings: icon, name in its quality colour, worn or not.
            for n, c in enumerate(columns, 1):
                colour = QUALITY.get(c[7], "#ffffff")
                photo = icon_for(c[6]) if c[6] else None
                if photo is not None:
                    box = tk.Label(grid, image=photo, bg=theme.ICON_BG, bd=0,
                                   highlightbackground=colour, highlightthickness=2)
                    box.image = photo
                else:
                    box = tk.Frame(grid, bg=theme.ICON_BG, highlightbackground=colour,
                                   highlightthickness=2, width=30, height=30)
                box.grid(row=0, column=n, pady=(0, 4))
                name = c[0][len("Worn: "):] if c[3] is None else c[0]
                cell(1, n, name, fg=colour, bold=True, anchor="center")
                cell(2, n, "worn now" if c[3] is None else "upgrade", fg=DIM,
                     anchor="center")
            line = 3

            def section(title):
                nonlocal line
                tk.Frame(grid, bg=theme.BORDER, height=1).grid(
                    row=line, column=0, columnspan=len(columns) + 1, sticky="ew",
                    pady=(8, 2))
                line += 1
                cell(line, 0, title, fg=DIM, bold=True, anchor="w")
                line += 1

            def plain(label, values):
                nonlocal line
                cell(line, 0, label, anchor="w")
                for n, v in enumerate(values, 1):
                    cell(line, n, v, fg=DIM)
                line += 1

            def compared(label, value_of, as_text=fmt, coloured=True, places=2):
                """One row: worn columns plain, upgrade columns coloured
                against the worn item in the same slot. A slot where nothing
                has the stat stays blank rather than showing rows of zeros."""
                nonlocal line
                cell(line, 0, label, anchor="w")
                for n, c in enumerate(columns, 1):
                    v = value_of(c)
                    if not any(value_of(e) for e in columns if e[5] == c[5]):
                        cell(line, n, "")
                        continue
                    if c[3] is None:
                        cell(line, n, as_text(v))
                        continue
                    base = next(value_of(e) for e in columns
                                if e[3] is None and e[5] == c[5])
                    diff = round(v - base, places)
                    text = as_text(v) if not diff else "%s (%+g)" % (as_text(v), diff)
                    fg = TEXT if not coloured else UP if diff > 0 else \
                        DOWN if diff < 0 else SAME
                    cell(line, n, text, fg=fg)
                line += 1

            section("Item")
            plain("Slot", [gearplan.SLOT_LABEL.get(c[5], "") for c in columns])
            plain("Type", [info_of(c).get("type") or "" for c in columns])
            plain("Requires level", [str(info_of(c).get("req") or "") for c in columns])
            plain("Source", [c[4] for c in columns])
            if any(info_of(c).get("random") for c in columns):
                plain("Random bonus", ["yes, not counted" if info_of(c).get("random")
                                       else "" for c in columns])
            section("Stats")
            for key in keys:
                label = {"dps": "Damage per second", "speed": "Speed"}.get(
                    key, STAT_NAMES.get(key, key))
                # Speed is neither better nor worse in itself, so it isn't coloured.
                compared(label, lambda c, k=key: stat(info_of(c), k),
                         coloured=key != "speed")
            section("Score for %s" % role)
            plain("Item points", ["%.1f" % c[2] for c in columns])
            plain("Ranked gain", ["" if c[3] is None else "%+.1f" % c[3] for c in columns])
            grid.update_idletasks()
            if canvas is not None:
                canvas.configure(scrollregion=(0, 0, grid.winfo_reqwidth(),
                                               grid.winfo_reqheight()),
                                 height=grid.winfo_reqheight())

        draw()
        if in_panel:
            return
        win.draw = draw
        tk.Label(win, bg=DOLL_BG, fg=DIM, padx=10, pady=6, justify="left",
                 wraplength=640, anchor="w", text=LEGEND).pack(fill="x")
        win.update_idletasks()
        win.geometry("%dx%d" % (min(grid.winfo_reqwidth() + 24,
                                    root.winfo_screenwidth() - 80),
                                min(grid.winfo_reqheight() + 90,
                                    root.winfo_screenheight() - 120)))
        # Fetch any missing icons; the window fills them in as they arrive.
        missing = [c[6] for c in columns if c[6] and icon_for(c[6]) is None]
        if missing and wowhead and ImageTk and auto_var.get():
            run_fetch(missing, True, False)

    upgrade_tab.tree.bind("<Motion>", upgrade_hover)
    upgrade_tab.tree.bind("<Leave>", upgrade_leave)
    upgrade_tab.tree.bind("<Double-1>", upgrade_open)
    upgrade_tab.tree.bind("<Return>", upgrade_open)
    compare_button.configure(command=compare_selected)

    # ---- stat weights: change how upgrades are scored, per class and role ---
    WEIGHT_EXTRA = {"dps_main": "Main-hand DPS", "dps_off": "Off-hand DPS",
                    "dps_two": "Two-hand DPS", "dps_ranged": "Ranged DPS",
                    "school": "School Spell Power"}
    custom_weights = {"saved": gearplan.load_custom_weights(HERE) if gearplan else {}}

    def write_weights(saved):
        result = gearplan.save_custom_weights(HERE, saved)
        if result is False:
            return False
        custom_weights["saved"] = result
        return True

    def open_weights(_event=None):
        if not gearplan:
            return
        who = picked_character()
        cls = (by_name.get(who) or {}).get("class") or "Warrior"
        win = child_window("Stat weights", "weights")
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        ttk.Label(top, text="Class:").pack(side="left")
        cls_var = tk.StringVar(value=cls)
        ttk.Combobox(top, textvariable=cls_var, state="readonly", width=10,
                     values=sorted(gearplan.DEFAULT_WEIGHTS)).pack(side="left", padx=6)
        ttk.Label(top, text="Role:").pack(side="left", padx=(10, 0))
        role_box_var = tk.StringVar(value=role_for(who, cls) if who else
                                    gearplan.roles_for(cls)[0])
        role_box = ttk.Combobox(top, textvariable=role_box_var, state="readonly", width=12)
        role_box.pack(side="left", padx=6)
        ttk.Label(body, style="Small.TLabel", wraplength=460, justify="left",
                  text="How much one point of each stat is worth when scoring upgrades "
                       "(Strength is usually 1). Crit, hit, dodge and the like are per 1%%. "
                       "0 ignores a stat. Changed values are gold; the default is shown "
                       "beside each. Saved in %s beside the scripts."
                       % gearplan.WEIGHTS_FILE).pack(fill="x", pady=(8, 6))
        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        entries = {}

        def stats_for(c, r):
            base = gearplan.DEFAULT_WEIGHTS[c][r]
            order = STAT_ORDER + list(WEIGHT_EXTRA)
            known = [k for k in order if k in base or k in ("str", "agi", "sta", "int", "spi")]
            rest = [k for k in order if k not in known]
            return known + rest

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            entries.clear()
            c = cls_var.get()
            roles = list(gearplan.DEFAULT_WEIGHTS.get(c) or {})
            role_box.configure(values=roles)
            if role_box_var.get() not in roles:
                role_box_var.set(gearplan.DEFAULT_ROLE.get(c, roles[0]))
            r = role_box_var.get()
            base = gearplan.DEFAULT_WEIGHTS[c][r]
            now = gearplan.ROLE_WEIGHTS[c][r]
            keys = stats_for(c, r)
            half = (len(keys) + 1) // 2
            for n, key in enumerate(keys):
                col, row = (n // half) * 3, n % half
                ttk.Label(grid, text=STAT_NAMES.get(key) or WEIGHT_EXTRA.get(key, key)
                          ).grid(row=row, column=col, sticky="w", padx=(0 if col == 0 else 18, 6),
                                 pady=1)
                var = tk.StringVar(value="%g" % now.get(key, 0))
                entry = tk.Entry(grid, textvariable=var, width=6, bg=theme.PANEL,
                                 relief="flat", insertbackground=theme.TEXT, justify="right")
                entry.grid(row=row, column=col + 1, pady=1)
                ttk.Label(grid, text="(%g)" % base.get(key, 0), style="Small.TLabel"
                          ).grid(row=row, column=col + 2, sticky="w", padx=(4, 0))

                def recolour(*_a, v=var, e=entry, d=base.get(key, 0)):
                    try:
                        changed = float(v.get() or 0) != d
                        e.configure(fg=theme.GOLD if changed else theme.TEXT)
                    except ValueError:
                        e.configure(fg=theme.BAD)
                var.trace_add("write", recolour)
                recolour()
                entries[key] = var

        def save():
            c, r = cls_var.get(), role_box_var.get()
            values = {}
            for key, var in entries.items():
                try:
                    values[key] = float(var.get() or 0)
                except ValueError:
                    say("'%s' isn't a number: not saved." % var.get())
                    return
            saved = custom_weights["saved"]
            saved.setdefault(c, {})[r] = values
            if persist("weights", saved, write_weights):
                say("Saved the %s %s weights." % (r, c))
            rescore_all()
            draw()

        def reset():
            c, r = cls_var.get(), role_box_var.get()
            saved = custom_weights["saved"]
            (saved.get(c) or {}).pop(r, None)
            if persist("weights", saved, write_weights):
                say("%s %s weights back to the defaults." % (r, c))
            rescore_all()
            draw()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=save).pack(side="left")
        ttk.Button(buttons, text="Back to defaults", command=reset).pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
        cls_var.trace_add("write", lambda *_: draw())
        role_box.bind("<<ComboboxSelected>>", lambda e: draw())
        draw()

    def rescore_all():
        """New weights: drop the old scores, re-score whoever is showing."""
        planner["results"].clear()
        who = picked_character()
        if who:
            show_upgrades(who)
            find_upgrades()

    weights_button.configure(command=open_weights)

    upgrade_view = {"two": False}

    def layout_upgrade_columns(one_slot):
        """With one slot picked, Slot and Replaces would say the same thing on
        every row, so hide them and share their room out."""
        tree = upgrade_tab.tree
        two = upgrade_view["two"]
        shown = ["Upgrade", "Req", "Gain"] + (["2nd role"] if two else []) + ["Source"]
        if not one_slot:
            shown = ["Slot"] + shown + ["Replaces"]
        tree.configure(displaycolumns=shown)
        total = max(tree.winfo_width(), 420) - 4
        fixed = {"Req": px(52), "Gain": px(62)}
        if two:
            fixed["2nd role"] = 78
        if one_slot:
            share = {"Upgrade": 0.45, "Source": 0.55}
        else:
            fixed["Slot"] = 66
            share = {"Upgrade": 0.34, "Source": 0.36, "Replaces": 0.30}
        spare = total - sum(fixed.values())
        for column, width in fixed.items():
            tree.column(column, width=width)
        for column, part in share.items():
            tree.column(column, width=int(spare * part))

    def show_upgrades(who):
        upgrade_tab.clear()
        upgrade_details.clear()
        places_tab.clear()
        place_rows.clear()
        set_place_text([("Select a place under Where to go to see why it is worth "
                         "going: the upgrades there and, for quests, the quests that "
                         "give them and the XP on offer. Double-click a place for "
                         "all of it in the details panel. Click an item or a quest for its "
                         "details.\n\n", ""), (DATA_NOTE, "dim")])
        row = by_name.get(who)
        if not gearplan or not wowhead:
            upgrade_note.configure(text="Needs gearplan.py and wowhead.py next to this script.")
            upgrade_button.state(["disabled"])
            return
        if not row:
            return
        cls = row["class"]
        role_pick.configure(values=gearplan.roles_for(cls))
        role = role_for(who, cls)
        role_var.set(role)
        role2 = role2_for(who, cls)
        role2_pick.configure(values=[NO_ROLE] + [r for r in gearplan.roles_for(cls)
                                                 if r != role])
        role2_var.set(role2 or NO_ROLE)
        upgrade_view["two"] = bool(role2)
        layout_upgrade_columns(slot_var.get() != "All slots")
        ahead = levels_ahead()
        done = planner["results"].get((who, role, ahead))
        if not done:
            upgrade_note.configure(
                text="Press Find upgrades to check quest rewards, dungeon and raid drops up "
                     "to level %d. The first time it fetches item stats from Wowhead (a "
                     "minute or two); after that it is instant." % (row["level"] + ahead))
            return
        all_rows, places, stamp = done
        # A second role: its gain for each item, and items only it wants.
        second = planner["results"].get((who, role2, ahead)) if role2 else None
        gain2 = {}
        if second:
            for r in second[0]:
                key = (r["item"], r["slot_id"])
                gain2[key] = max(gain2.get(key, r["gain"]), r["gain"])
            have = {(r["item"], r["slot_id"]) for r in all_rows}
            extra = [dict(r, second_only=True) for r in second[0]
                     if (r["item"], r["slot_id"]) not in have]
            all_rows = list(all_rows) + extra
        kind = SOURCE_KINDS.get(source_var.get())

        def wanted(s):
            if s["kind"] == "worn":
                return True                   # swaps show under every source
            if kind == "crafted":
                return s["kind"] == "crafted" and s.get("known", True)
            if kind == "learn":
                return s["kind"] == "crafted" and not s.get("known", True)
            # Quests done inside an instance are their own source, so the
            # outdoor list is what can be had without entering one.
            if kind == "quest":
                return s["kind"] == "quest" and not s.get("dungeon")
            if kind == "dquest":
                return s["kind"] == "quest" and s.get("dungeon")
            return s["kind"] == kind
        if kind:
            all_rows = [dict(r, sources=[s for s in r["sources"] if wanted(s)])
                        for r in all_rows]
            all_rows = [r for r in all_rows if r["sources"]]
        slot = slot_var.get()
        if slot == "All slots":
            rows, per = [], defaultdict(int)
            for r in all_rows:                # best five per slot (and role)
                per[(r["slot"], r.get("second_only"))] += 1
                if per[(r["slot"], r.get("second_only"))] <= 5:
                    rows.append(r)
        else:
            rows = [r for r in all_rows if r["slot"] == slot][:20]
        main_rows = [r for r in all_rows if not r.get("second_only")]
        if slot == "All slots":
            places = places_from(main_rows, by_zone_var.get())
        else:
            places = places_from([r for r in main_rows if r["slot"] == slot],
                                 by_zone_var.get(), both_hands=True)
        for r in rows:
            # The table stays to name, level, gain and source; the rest of
            # what is known about a row goes in its hover tooltip.
            name = item_name(r["item"])
            notes = []
            if r.get("not_preferred"):
                name += " (not your preference)"
                notes.append("Not your preference · gain adjusted")
            if r["info"]["random"]:
                notes.append("Rolls a random bonus, not counted in the gain")
            if not r.get("best", True) and not r.get("swap_from"):
                notes.append("Scores better in the other hand")
            skill = skill_note(who, r["info"]).strip(" ()")
            if skill:
                notes.append(skill)
                name += " (untrained)" if "not trained" in skill else " (low skill)"
            replaced = equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            rep_text = replaced["name"] if replaced else "(empty)"
            if r["replaces_random"]:
                rep_text += " *"
            pct = " (+%.0f%%)" % r["pct"] if r["pct"] is not None else ""
            sources = sorted(r["sources"], key=lambda s: (s["kind"] != "worn",
                                                          s["kind"] != "quest"))
            src = source_text(sources[0])
            if len(sources) > 1 and sources[0]["kind"] != "worn":
                src += "  (+%d more)" % (len(sources) - 1)
            req = r["info"]["req"] or ""
            g2 = gain2.get((r["item"], r["slot_id"]))
            if r.get("second_only"):
                notes.append("An upgrade for %s only" % role2)
            gain_text = "-" if r.get("second_only") else "%.1f" % r["gain"]
            iid = upgrade_tab.add(
                (r["slot"], name, req, gain_text, "" if g2 is None else "%.1f" % g2,
                 src, rep_text),
                {"Slot": r["slot_id"], "Upgrade": name.lower(), "Req": req or 0,
                 "Gain": -1 if r.get("second_only") else r["gain"],
                 "2nd role": -1 if g2 is None else g2, "Source": src.lower(),
                 "Replaces": rep_text.lower()})
            upgrade_details[iid] = (r, notes, sources, rep_text, pct)
        for p in places[:40]:
            d = p["detail"]
            if p["kind"] in ("dungeon", "raid"):
                levels = "%d-%d" % (d["levels"][1], d["levels"][2])
                kind = p["kind"].title()
            elif p["kind"] == "crafted":
                sk = sorted(p.get("skills") or [])
                levels = ("skill %d" % sk[0] if len(sk) == 1 else
                          "skill %d-%d" % (sk[0], sk[-1]) if sk else "-")
                kind = "Crafted" if d.get("known", True) else "Recipe to learn"
            elif p["kind"] == "route":
                levels = "%d-%d" % (d["levels"][1], d["levels"][2])
                kind = "Route"
            elif p["kind"] == "zone":
                lv = sorted(d["levels"])
                levels = "quests %d-%d" % (lv[0], lv[-1]) if lv[0] != lv[-1] \
                    else "quests %d" % lv[0]
                kind = "Zone (%d quest%s)" % (len(d["quests"]),
                                              "" if len(d["quests"]) == 1 else "s")
            else:
                levels = "quest %d" % d["level"]
                kind = "Quest"
            name = p["name"] + (" - %s" % d["zone"] if p["kind"] == "quest" and d.get("zone") else "")
            iid = places_tab.add((name, kind, levels, p["count"], "%.1f" % p["total"]),
                                 {"Where to go": name.lower(), "Type": kind,
                                  "Levels": levels, "Upgrades": p["count"],
                                  "Total gain": p["total"]})
            place_rows[iid] = dict(p, label=name, type=kind, level_text=levels)
        upgrade_tab.descending["Gain"] = False
        upgrade_tab.sort("Gain")
        places_tab.descending["Total gain"] = False
        places_tab.sort("Total gain")
        layout_upgrade_columns(slot != "All slots")
        shown = ("the best 5 per slot" if slot == "All slots"
                 else "the top %d for %s" % (len(rows), slot))
        if slot != "All slots" and rows:
            shown += ", replacing %s" % (
                (equipment.get(who, {}).get("slots", {}).get(rows[0]["slot_id"]) or
                 {}).get("name", "nothing")
                if slot not in ("Finger", "Trinket") else "the weaker one")
        note = ("%d upgrades for %s as %s up to level %d (showing %s), checked %s. "
                % (len({r["item"] for r in all_rows}), who, role, row["level"] + ahead, shown, stamp))
        if planner.get("obj") is not None and who not in planner["obj"].completed:
            note += ("No quest history recorded for %s, so quests already done may "
                     "be listed. " % who)
        if role2:
            note += ("2nd role is the gain as %s; rows with Gain - are upgrades for %s "
                     "only. " % (role2, role2)) if second else \
                ("Press Find upgrades again to score them as %s too. " % role2)
        if any(r["replaces_random"] for r in rows):
            note += "* the worn item has a random bonus that isn't counted, so it may " \
                    "be better than it scores. "
        if not rows:
            note = "Nothing up to level %d beats what %s wears%s as %s. " % (
                row["level"] + ahead, who,
                "" if slot == "All slots" else " in %s" % slot, role)
        import gearprefs
        note = gearprefs.empty_hint(preferences(who), slot, rows, cls, row["level"]) + note
        upgrade_note.configure(text=note + "Quests already done are left out; quest "
                               "prerequisites are not checked.")

    def style_text(widget, dark=True):
        """The tags rich_text() uses."""
        base = 1 if dark else 0
        widget.tag_configure("head", font=theme.font(base + 2 if dark else base + 1, True))
        widget.tag_configure("sub", font=theme.font(base, True))
        widget.tag_configure("gain", foreground=theme.GOOD if dark else "#1a8f2a")
        widget.tag_configure("dim", foreground="#9a9a9a" if dark else "#777777")
        widget.tag_configure("link", foreground=theme.LINK if dark else "#1a5fb4",
                             underline=True)
        widget.tag_configure("bad", foreground=theme.BAD if dark else "#b02020")

    def rich_text(widget, parts):
        """Fill a Text with (text, style[, link]) parts and item tooltips."""
        if not hasattr(widget, "rich_links"):
            widget.rich_links = RichLinks(widget, open_link, hide_tip, lambda e, i:
                                          show_tip(e, item_lines(i), item_colour(i)))
        widget.rich_links.fill(parts, note_writer)

    style_text(place_text)

    def set_place_text(parts):
        rich_text(place_text, parts)

    def item_db():
        """foreverbuilds' item database, loaded the first time it's wanted
        (None until Find upgrades has downloaded it)."""
        db = planner.get("itemdb")
        if db is None and gearplan and not planner.get("itemdb_tried"):
            planner["itemdb_tried"] = True
            try:
                db = planner["itemdb"] = gearplan.ItemDB(HERE)
            except (OSError, ValueError):
                db = None
        return db or None

    def item_name(item_id):
        """Every offline source first (saved files, the Wowhead cache, the
        item database, Questie), so names show without a connection."""
        name = item_names.get(item_id) or \
            ((art["cache"] or {}).get(str(item_id)) or {}).get("name")
        if not name:
            db = item_db()
            name = db.name(item_id) if db else None
        if not name:
            questie = planner["obj"].db if planner.get("obj") else None
            name = (questie.item(item_id) or {}).get("name") if questie else None
        if name:
            item_names.setdefault(item_id, name)
            return name
        return "item %d" % item_id

    def item_colour(item_id):
        return QUALITY.get(((art["cache"] or {}).get(str(item_id)) or {}).get("quality"),
                           "#ffffff")

    def upgrade_row(who, item_id):
        """This character's upgrade row for an item, from the last check."""
        results = planner["results"]
        row = by_name.get(who) or {}
        key = (who, role_for(who, row["class"]), levels_ahead()) if row else None
        keys = ([key] if key in results else []) + [k for k in results if k[0] == who]
        for k in keys:
            for r in results[k][0]:
                if r["item"] == item_id:
                    return r
        return None

    RUN_ON = re.compile(r"(?<=[0-9a-z)])(?=(?:Classes|Races|Requires|Durability|"
                        r"Sell Price|Max Stack|Unique)\b)")

    def tidy_tooltip(lines):
        """Wowhead's sell price line loses its coin pictures and can run on
        from the line before ("Max Stack: 20Sell Price: 1 64"): put it on its
        own line, in gold, silver and copper."""
        out = []
        split = []
        for line in lines:                # "Durability 50 / 50Classes: Warrior"
            split += [bit for bit in RUN_ON.split(line) if bit]
        for line in split:
            at = line.find("Sell Price:")
            if at < 0:
                out.append(line)
                continue
            if line[:at].strip():
                out.append(line[:at].strip())
            copper = altdata.vendor_sell_prices({"0": {"lines": [line[at:]]}}).get(0)
            match = altdata._SELL_PRICE.match(line[at:])
            out.append("Sell price: %s" % money(copper) if copper else line[at:])
            rest = line[at + match.end():].strip() if match else ""
            if rest:
                out.append(rest)
        return out

    def item_lines(item_id, who=None):
        """Tooltip lines for any item: Wowhead's text when cached, else the
        stats we know, plus the upgrade it would be for `who`."""
        who = who or detail_who()
        r = upgrade_row(who, item_id) if who else None
        cached = (art["cache"] or {}).get(str(item_id)) or {}
        lines = [item_name(item_id)]
        info = (r or {}).get("info")
        if info is None and planner.get("itemdb"):
            try:
                info = planner["itemdb"].info(item_id)
            except Exception:
                errlog.note()
                info = None
        if len(cached.get("lines") or []) > 1:
            lines += tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        elif info:
            kind = " ".join(x for x in (info.get("type"), (r or {}).get("slot")) if x)
            if kind:
                lines.append(kind)
            if info.get("dps"):
                lines.append("%.1f damage per second%s" % (
                    info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
            for stat, value in sorted((info.get("stats") or {}).items()):
                if value and stat != "school":      # shown per school instead
                    lines.append("+%g %s" % (value, STAT_NAMES.get(stat, stat)))
            if info.get("req"):
                lines.append("Requires level %d" % info["req"])
        else:
            lines.append("(no details cached yet)")
        if r:
            worn = equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            pct = " (+%.0f%%)" % r["pct"] if r.get("pct") is not None else ""
            lines += ["", "Upgrade for %s: +%.1f points%s over %s" % (
                who, r["gain"], pct, worn["name"] if worn else "(empty)")]
            lines.append("From:")
            lines += ["  " + source_text(x) for x in r["sources"]]
        return lines

    def detail_who():
        """The character the detail windows are about: the one picked on
        whichever of the Equipment or Zones tabs is showing."""
        if notebook.select() == str(zone_frame):
            return zone_picked() or picked_character()
        if notebook.select() == str(equip_frame):
            return picked_character() or zone_picked()
        return current_character() or picked_character() or zone_picked()

    # ---- details panel ------------------------------------------------------
    # Items, quests and places open here, docked on the right of the main
    # window, with Back to retrace the links followed and x (or Escape) to
    # close it again.
    DRAWER_WIDTH = 440
    drawer = tk.Frame(main_split, bg=theme.PANEL, highlightthickness=1,
                      highlightbackground=theme.BORDER)
    drawer_head = tk.Frame(drawer, bg=theme.HEAD)
    drawer_head.pack(side="top", fill="x")

    def head_button(text, command):
        label = tk.Label(drawer_head, text=text, bg=theme.HEAD, fg=theme.DIM,
                         font=theme.font(1, True), padx=10, pady=5, cursor="hand2")
        label.bind("<Button-1>", lambda e: command())
        label.bind("<Enter>", lambda e: label.configure(fg=theme.GOLD, bg=theme.HEAD_ACTIVE))
        label.bind("<Leave>", lambda e: label.configure(fg=theme.DIM, bg=theme.HEAD))
        return label

    back_button = head_button("\u2039", lambda: drawer_back())
    close_button = head_button("\u2715", lambda: close_drawer())
    close_button.pack(side="right")
    drawer_title = tk.Frame(drawer_head, bg=theme.HEAD)      # spacer
    drawer_title.pack(side="left", fill="x", expand=True)
    drawer_text = tk.Text(drawer, width=50, wrap="word", relief="flat", padx=14, pady=10,
                          font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                          bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
    drawer_bar = ttk.Scrollbar(drawer, orient="vertical", command=drawer_text.yview)
    drawer_text.configure(yscrollcommand=drawer_bar.set)
    drawer_bar.pack(side="right", fill="y")
    drawer_text.pack(side="left", fill="both", expand=True)
    style_text(drawer_text)
    drawer_text.tag_configure("hang", lmargin2="80p")    # wrapped lines stay in column
    drawer_text.tag_configure("directions", foreground=theme.DIM, lmargin2=0)
    nav = {"stack": [], "open": False}   # stack of (key, title, reopen)

    def wm_geometry():
        """(width, height, x, y) as the window manager has them: placing the
        window with winfo_x/y would creep it down by the title bar."""
        return tuple(int(v.replace("+", "")) for v in re.match(
            r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", root.geometry()).groups())

    def open_drawer():
        """Dock the panel on the right. The window grows to make room for it
        where the screen allows, so the tabs keep their width; past that the
        tabs give up the room."""
        if nav["open"]:
            return
        nav["open"] = True
        nav["grown"] = 0
        if root.state() == "normal":
            width, height, x, y = wm_geometry()
            room = root.winfo_screenwidth() - (x + width) - 8
            if room < DRAWER_WIDTH and x > 0:          # slide left to make room
                shift = min(x, DRAWER_WIDTH - max(room, 0))
                x, room = x - shift, room + shift
            grow = max(0, min(DRAWER_WIDTH, room))
            if grow:
                nav["grown"] = grow
                nav["moved_from"] = wm_geometry()[2]
                root.geometry("%dx%d+%d+%d" % (width + grow, height, x, y))
        main_split.add(drawer, weight=0)
        root.update_idletasks()
        main_split.sashpos(0, max(420, main_split.winfo_width() - DRAWER_WIDTH))

    # Tk discards embedded windows on Text.delete, but Python still owns
    # their bindings and PhotoImages. Release those before changing pages.
    atlas_widgets = []
    atlas_links = {}

    def clear_atlas():
        atlas_links.clear()
        while atlas_widgets:
            atlas_widgets.pop().destroy()

    def atlas_link(event):
        line = int(drawer_text.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        action = atlas_links.get(line)
        if action:
            action()

    drawer_text.tag_configure("atlas", foreground=theme.LINK, underline=True)
    drawer_text.tag_bind("atlas", "<Button-1>", atlas_link)
    drawer_text.tag_bind("atlas", "<Enter>", lambda e: drawer_text.configure(cursor="hand2"))
    drawer_text.tag_bind("atlas", "<Leave>", lambda e: drawer_text.configure(cursor="arrow"))
    drawer_text.tag_configure("door_choice", background="#4e4031")

    def close_drawer(_event=None):
        hide_tip()
        clear_atlas()
        if nav["open"]:
            main_split.forget(drawer)
            nav["open"] = False
            if nav.get("grown") and root.state() == "normal":
                width, height, _x, y = wm_geometry()
                root.geometry("%dx%d+%d+%d" % (width - nav["grown"], height,
                                               nav["moved_from"], y))
            nav["grown"] = 0
        nav["stack"].clear()

    def return_to_alerts(source, who, history, top):
        """Return from a details panel or a tab, including the original summary."""
        clear_alert_return()
        notebook.select(source)
        if who in visible():
            choose_character(who)
            select_row(chars_tab, who)
            if history:
                nav["stack"][:] = history[:-1]
                open_character(who)
                drawer_text.yview_moveto(top)
                return
        close_drawer()
        alert_text.yview_moveto(top)

    def clear_alert_return():
        nav.pop("alert_tab", None)
        alert_back.pack_forget()

    def follow_alert(who, link, summary=False):
        if who not in visible():
            return
        choose_character(who)
        select_row(chars_tab, who)
        source = notebook.select()
        history = nav["stack"][:] if summary else []
        top = (drawer_text if summary else alert_text).yview()[0]
        restore = partial(return_to_alerts, source, who, history, top)
        if history:
            # Preserve the summary's scroll position as well as its earlier trail.
            nav["stack"][-1] = (("char", who), who, restore)
        else:
            nav["stack"][:] = [(("alerts", who), "Alerts", restore)]
        open_link(link)
        fallback = not nav["open"] and notebook.select() == str(prof_frame)
        if link[0] in ("bags", "mail") or fallback:
            # Tab targets need a way back even after the drawer has closed.
            close_drawer()
            nav["alert_tab"] = notebook.select(), restore
            alert_back.configure(text="‹  Back to " + (who if summary else "Alerts"))
            alert_back.pack(before=main_split, anchor="w", padx=8)

    def back_from_tab():
        if nav.get("alert_tab"):
            nav["alert_tab"][1]()

    alert_back = ttk.Button(root, command=back_from_tab)

    def drawer_back():
        stack = nav["stack"]
        if len(stack) < 2:
            if nav.get("alert_tab"):
                if nav["open"]:
                    close_drawer()
                else:
                    back_from_tab()
            return
        stack.pop()
        _key, _title, reopen = stack.pop()
        reopen()

    root.bind("<Escape>", lambda _: mapview.close(root) or close_drawer())
    root.bind("<Alt-Left>", lambda e: drawer_back())

    def detail_window(key, title, reopen):
        """Show the details panel for `key`, ready to fill: returns its Text,
        or None when it is already showing that."""
        stack = nav["stack"]
        if nav["open"] and stack and stack[-1][0] == key:
            return None
        clear_atlas()
        stack.append((key, title, reopen))
        del stack[:-40]
        if len(stack) > 1:
            previous = stack[-2][1]
            if len(previous) > 30:
                previous = previous[:29] + "\u2026"
            back_button.configure(text="\u2039  " + previous)
            back_button.pack(side="left", before=drawer_title)
        else:
            back_button.pack_forget()
        open_drawer()
        hide_tip()
        drawer_text.yview_moveto(0)
        return drawer_text

    def open_link(link):
        kind, value = link[0], link[1]
        if kind == "item":
            open_item(value)
        elif kind == "quest":
            open_quest(value)
        elif kind == "compare":
            compare_selected(picked=[value])
        elif kind == "char":
            open_character(value)
        elif kind == "bags":
            open_baganator(value)
        elif kind == "mail":
            close_drawer()
            open_baganator(value, to_mail=True)
        elif kind == "equip":
            go_to(equip_frame, value)
        elif kind == "zones":
            go_to(zone_frame, value)
        elif kind == "call":
            value()
        elif kind == "url":
            import webbrowser
            webbrowser.open(value)

    big_photos = {}

    def big_icon(item_id):
        """The item's icon at full size (56px) for the details panel."""
        if not (wowhead and ImageTk):
            return None
        if big_photos.get(item_id) is None:
            path = wowhead.icon_file(item_id, art["cache"])
            if path:
                try:
                    big_photos[item_id] = ImageTk.PhotoImage(
                        Image.open(path).resize((56, 56), Image.LANCZOS))
                except Exception:
                    errlog.note()
                    pass
        return big_photos.get(item_id)

    def add_item_picture(text, item_id, key):
        """Put the item's icon, framed in its quality colour, before the
        name at the top of the panel. If it isn't downloaded yet, fetch it
        and redraw the panel when it arrives (if it still shows this)."""
        photo = big_icon(item_id)
        if photo is None:
            if wowhead and ImageTk and auto_var.get() and not fetching["busy"]:
                run_fetch([item_id], True, True)
                waited = {"n": 0}

                def check():
                    waited["n"] += 1
                    stack = nav["stack"]
                    if not (nav["open"] and stack and stack[-1][0] == key):
                        return
                    if big_icon(item_id) is not None:
                        _k, _t, reopen = stack.pop()
                        reopen()
                    elif waited["n"] < 20:
                        root.after(500, check)
                root.after(500, check)
            return
        frame = tk.Label(text, image=photo, bd=0, bg=theme.ICON_BG,
                         highlightthickness=2,
                         highlightbackground=item_colour(item_id))
        frame.image = photo
        text.configure(state="normal")
        text.window_create("1.0", window=frame, align="center", padx=0, pady=2)
        text.insert("1.0 + 1 chars", "  ")
        text.configure(state="disabled")

    def set_summary(who, item):
        found = [s for s in gearsets.catalogue() if any(p[0] == item for p in s[6])]
        if not found or who not in by_name:
            return []
        stock = gearsets.holdings(who, equipment, items)
        parts = [("\nGear sets · " + who + "\n", "sub")]
        for row in found:
            parts.append((gearsets.label(row), "link", ("call", partial(open_sets, who, gearsets.label(row)))))
            parts.append(("  ·  " + gearsets.progress(row, stock) + "\n", "dim"))
            for piece in row[6]:
                if stock.get(piece[0]):
                    parts.append((piece[2] + " · " + stock[piece[0]] + "\n", "gain"))
        return parts

    def set_boss(place, boss):
        plan = quest_planner()
        raids = instanceref.raid_entries(the_journal(), plan.dungeons if plan else ())
        matches = [e for e in dungeon_list() + raids if journal.same_place(e["name"], place)]
        if not matches:
            say("No journal entry for " + place)
            return
        entry = next((e for e in matches if any(b["name"] == boss for b in bosses_of(e))), matches[0])
        close_drawer()
        open_dungeon_named(entry["name"], bool(entry.get("raid")))
        if picked_entry():
            names = [b["name"] for b in bosses_of(picked_entry())]
            dungeon_state["boss"] = boss if boss in names else next(
                (n for n in names if boss in n or n in boss), None)
            if dungeon_state["boss"]:
                show_bosses(picked_entry())
                dj_pages.select(dj_boss_page)
                if dj_boss_tab.tree.selection():
                    dj_boss_tab.tree.see(dj_boss_tab.tree.selection()[0])
            else:
                dj_pages.select(dj_over_box)
                say(f"{boss} is not listed separately in {entry['name']}.")

    def set_vendor(who, name):
        db, zones = questie_db()
        if not db:
            say("Install QuestieDB to locate " + name)
            return
        cache = planner.setdefault("nearby", {})
        if "set_npcs" not in cache:
            names = defaultdict(list)
            for key in db.npc_meta:
                if key.startswith("Npc-") and key.endswith("-S") and key[4:-2].isdigit():
                    npc = int(key[4:-2])
                    names[db.npc(npc).get(1)].append(npc)
            cache["set_npcs"] = names
        access = access_for(who)
        places = access.vendors(db, zones, cache["set_npcs"].get(name, ()))
        if not places:
            say("No reachable location recorded for " + name)
            return
        place = access.visit(places[0])
        stop = place["x"] * 100, place["y"] * 100, place["journey"], name, "Gear sets"
        open_outdoor(zone=place["zone"], who=who, stop=stop)

    def open_sets(who, selected=None, all_classes=False, replace=False):
        if who not in by_name:
            close_drawer()
            return
        cls = by_name[who]["class"]
        choices = gearsets.choices(None if all_classes else cls)
        if selected and not replace and not any(gearsets.label(s) == selected for s in choices):
            choices, all_classes = gearsets.choices(None), True
        stock = gearsets.holdings(who, equipment, items)
        choices.sort(key=lambda s: not any(stock.get(p[0]) for p in s[6]))
        row = next((s for s in choices if gearsets.label(s) == selected), choices[0] if choices else None)
        selected = gearsets.label(row) if row else ""
        key = ("sets", who, selected, all_classes)
        if replace and nav["stack"] and nav["stack"][-1][0][0] == "sets":
            nav["stack"].pop()
        text = detail_window(key, "Gear sets · " + who, partial(open_sets, *key[1:]))
        if text is None:
            return
        if not row:
            rich_text(text, [("Gear set catalogue unavailable.\n", "dim")])
            return
        parts = [(f"Gear sets  ·  {who}\n", "head"), ("\n", ""),
                 (selected + "\n", "sub"), (gearsets.progress(row, stock) + "  ·  ", "gain"),
                 (row[5] or "All classes", "dim"), ("\n", "")]
        db, _ = questie_db()
        for item, slot, name, quality, *codes in row[6]:
            slot = slot.removeprefix("INVTYPE_").replace("WEAPONMAINHAND", "Main hand").replace(
                "WEAPONOFFHAND", "Off hand").title()
            parts.extend([("\n" + slot + "  ·  ", "dim"), (name, "", ("item", item)),
                          ("  ·  " + stock.get(item, "missing") + "\n", "gain" if stock.get(item) else "warn")])
            count = 0
            for code in codes:
                source = gearsets.source(code, faction_of(who))
                if not source:
                    continue
                count += 1
                label, target = source
                if not target:
                    parts.append((label + "\n", "dim"))
                    continue
                if target[0] == "boss":
                    target = ("call", partial(set_boss, *target[1:]))
                elif target[0] == "npc":
                    target = ("call", partial(set_vendor, who, target[1]))
                elif target[0] == "quest" and db:
                    title = db._small(f"Quest-{target[1]}-S").get(1)
                    if title:
                        label += " · " + title
                parts.append((label, "link", target))
                parts.append(("\n", ""))
            if not count:
                parts.append(("No source recorded for this faction.\n", "dim"))
        parts.append(("\n" + voidquest.CREDIT + "  ·  ForeverGearSets\n", "dim"))
        rich_text(text, parts)
        controls = ttk.Frame(text)
        pick = ttk.Combobox(controls, width=28, values=list(map(gearsets.label, choices)), state="readonly")
        pick.set(selected)
        pick.pack(anchor="w")
        pick.bind("<<ComboboxSelected>>", lambda _: open_sets(who, pick.get(), all_classes, True))
        ttk.Button(controls, text="Only " + cls if all_classes else "All classes",
                   command=partial(open_sets, who, selected, not all_classes, True)).pack(anchor="w", pady=3)
        text.configure(state="normal")
        text.window_create("2.0", window=controls)
        text.configure(state="disabled")

    def open_item(item_id):
        """A window with an item's full details; Wowhead link at the foot."""
        text = detail_window(("item", item_id), item_name(item_id),
                             lambda: open_item(item_id))
        if text is None:
            return
        text.tag_configure("q", foreground=item_colour(item_id),
                           font=theme.font(3, True))
        lines = item_lines(item_id)
        parts = [(lines[0] + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]
        parts += set_summary(detail_who(), item_id)
        parts += item_research(item_id)
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        rich_text(text, parts)
        add_item_picture(text, item_id, ("item", item_id))

    def item_research(item_id):
        """Parts for the item panel: who holds it, how it's found, and goals."""
        parts = []
        held = defaultdict(lambda: defaultdict(int))
        for r in items:
            if r.get("id") == item_id:
                held[r["character"]][r["where"]] += r["count"]
        if held:
            parts.append(("\nHeld by\n", "sub"))
            for who in sorted(held):
                parts.append((who, "", ("char", who)))
                parts.append((": %s\n" % ", ".join(
                    "%d in %s" % (n, where) for where, n in held[who].items()), ""))
        try:
            _kind, where_lines = item_where(item_id)
        except Exception:
            errlog.note()
            where_lines = []
        if where_lines:
            parts.append(("\nHow to get it (Questie)\n", "sub"))
            parts += [(line + "\n", "") for line in where_lines[:6]]
        goals = [g for g in goal_list() if g["item"] == item_id]
        parts.append(("\nGoal\n", "sub"))
        for g in goals:
            parts.append(("A goal for %s since %s  " % (g["who"], g.get("added", "?")), "gain"))
            parts.append(("unpin", "", ("call", lambda g=g: set_goal(g["who"], item_id, False))))
            parts.append(("\n", ""))
        who = detail_who()
        if who and not any(g["who"] == who for g in goals):
            parts.append(("Pin as a goal for %s" % who, "", (
                "call", lambda: set_goal(who, item_id, True))))
            parts.append(("  (goals are listed under Search, Ctrl+K)\n", "dim"))
        return parts

    def goal_list():
        """Saved goals whose character is one of those read, with "who" set
        to the name shown now (goals are saved by character GUID)."""
        out = []
        for g in settings.get("goals", []):
            if not isinstance(g, dict) or not g.get("item"):
                continue
            who = owner_of(g.get("char") or g.get("who"))
            if who:
                out.append(dict(g, who=who))
        return out

    def goal_has(who, item_id):
        """'worn', 'held' or None: whether the character has the goal item."""
        worn = (equipment.get(who) or {}).get("slots", {})
        if any(i.get("item_id") == item_id for i in worn.values()):
            return "worn"
        if any(r.get("id") == item_id and r["character"] == who for r in items):
            return "held"
        return None

    def set_goal(who, item_id, on):
        key = char_key(who)
        goals = [g for g in settings.get("goals", []) if not (
            g.get("item") == item_id and
            (g.get("char") == key or owner_of(g.get("char") or g.get("who")) == who))]
        if on:
            goals.append({"char": key, "who": who, "item": item_id,
                          "added": dt.date.today().strftime("%d %b %Y")})
        settings["goals"] = goals
        persist_settings()
        if nav["stack"] and nav["stack"][-1][0] == ("item", item_id):
            nav["stack"].pop()
        open_item(item_id)

    def open_worn(who, slot_id):
        """A worn item in the details panel: its tooltip, the random bonus
        it rolled and its enchant, then the best upgrades found for that slot."""
        item = (equipment.get(who) or {}).get("slots", {}).get(slot_id)
        if not item:
            return
        item_id = item["item_id"]
        key = ("worn", who, slot_id)
        text = detail_window(key, item["name"], lambda: open_worn(who, slot_id))
        if text is None:
            return
        db = item_db()                    # None until Find upgrades has downloaded it
        colour = QUALITY.get(item["quality"], "#ffffff")
        text.tag_configure("q", foreground=colour, font=theme.font(3, True))
        text.tag_configure("ench", foreground=theme.GOOD)
        parts = [(item["name"] + "\n", "q")]
        cached = (art["cache"] or {}).get(str(item_id)) or {}
        lines = cached.get("lines") or []
        if len(lines) > 1:
            parts += [(line + "\n", "") for line in tidy_tooltip(lines[1:])
                      if "<Random enchantment>" not in line]
        else:
            parts += [(line + "\n", "") for line in item_lines(item_id, who)[1:]
                      if line and not line.startswith(("Upgrade for", "From:", "  "))]
        # The random bonus ("of the Monkey"): its stats, from the bonus ID in
        # the item link, worked out as the game does.
        if db and gearplan:
            try:
                bonus = gearplan.link_bonus_ids(item.get("link"))
                with_bonus = db.info(item_id, bonus) if bonus else None
                plain = db.info(item_id) if with_bonus else None
            except Exception:
                errlog.note()
                with_bonus = None
            if with_bonus and with_bonus.get("suffix"):
                extra = []
                for stat, value in sorted(with_bonus["stats"].items()):
                    gained = value - (plain["stats"].get(stat, 0) if plain else 0)
                    if gained >= 0.5 and stat != "school":
                        extra.append("+%g %s" % (round(gained, 1), STAT_NAMES.get(stat, stat)))
                if extra:
                    parts.append(("Random bonus (%s): %s\n"
                                  % (with_bonus["suffix"], ", ".join(extra)), "ench"))
        if item["enchant"]:
            parts.append(("Enchanted: %s\n" % (item["enchant_name"]
                                               or "enchant %d" % item["enchant"]), "ench"))
        parts.append(("\nWorn by %s in the %s slot.\n" % (who, SLOT_NAMES[slot_id]), "dim"))

        parts += set_summary(who, item_id)

        # The best upgrades already found for this slot, if Find upgrades ran.
        row = by_name.get(who) or {}
        found_key = (who, role_for(who, row["class"]), levels_ahead()) if row else None
        results = planner["results"].get(found_key)
        if results is None:
            results = next((v for k, v in planner["results"].items() if k[0] == who), None)
        if results is not None:
            better = [r for r in results[0] if r.get("slot_id") == slot_id][:5]
            parts.append(("\nBetter for this slot\n", "sub"))
            if not better:
                parts.append(("Nothing better found with the current choices.\n", "dim"))
            for r in better:
                parts.append((item_name(r["item"]), "", ("item", r["item"])))
                parts.append(("  +%.1f\n" % r["gain"], "gain"))
                if r.get("sources"):
                    parts.append(("    " + source_text(r["sources"][0]) + "\n", "dim"))
        else:
            parts.append(("\nFind upgrades lists better choices for this slot.\n", "dim"))
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        rich_text(text, parts)
        add_item_picture(text, item_id, key)

    quest_book = questnotes.Book(os.path.dirname(SETTINGS_FILE))

    def retry_personal(book):
        try:
            return book.retry()
        except ValueError as error:
            say(str(error))
            return False

    quest_book.notify = lambda dirty: track_save("quest notes", quest_book, retry_personal, not dirty)

    def open_quest(quest_id):
        """Prepare the panel before committing its key to the Back stack."""
        key = ("quest", quest_id)
        if nav["open"] and nav["stack"] and nav["stack"][-1][0] == key:
            return
        plan = planner.get("obj")
        q = quest_record(quest_id, plan, quest_zone_xp())
        who = detail_who()
        row = by_name.get(who) or {}
        parts = [(q["name"] + "\n", "head")]
        where = "Level %d" % q["level"] if q["level"] else "Level ?"
        if q["req"] and q["req"] != q["level"]:
            where += " (can start at %d)" % q["req"]
        if q["zone"]:
            where += "  -  %s" % q["zone"]
        parts.append((where + "\n", "dim"))
        if q.get("partial"):
            parts.append(("Full Questie details unavailable for quest %d.\n" % quest_id, "dim"))
        done = plan.completed.get(who, set()) if who and plan else set()
        in_log = quest_logs.get(who, set()) if who else set()
        if who and quest_id in done:
            parts.append(("%s has done this quest.\n" % who, "gain"))
        elif who and (not plan or who not in plan.completed):
            parts.append(("No quest history recorded for %s, so whether it's done "
                          "isn't known.\n" % who, "dim"))
        elif who and quest_id in in_log:
            parts.append(("In %s's quest log.\n" % who, "gain"))
        elif who and row and zone_state.get("obj") is not None:
            base = zone_state["obj"].base_xp.get(quest_id)
            if base:
                xp = gearplan.quest_xp(base[1], base[0] or q["level"],
                                       max(row["level"], q["req"]))
                if xp:
                    parts.append(("Worth %s XP to %s at level %d\n"
                                  % (format(xp, ","), who, row["level"]), ""))

        def show_spot(zone, spot):
            label = spot.get("label") or q["name"]
            open_outdoor(zone=zone, who=who, stop=(spot["x"], spot["y"], None, label, "Quest notes"))

        parts.extend(quest_book.details(quest_id, show_spot))
        editor_index = "%d.0" % (1 + sum(p[0].count("\n") for p in parts))
        parts.append(("\n", ""))

        def people(label, givers):
            if not givers:
                return
            parts.append(("\n%s: " % label, "sub"))
            for n, (kind, _x, name, zone) in enumerate(givers[:4]):
                text_ = name + (" (%s)" % zone if zone and zone != q["zone"] else "")
                if kind == "object":
                    text_ += " (object)"
                elif kind == "item":
                    text_ += " (item)"
                parts.append(((", " if n else "") + text_, ""))
            parts.append(("\n", ""))
        # The chain first: where the character is up to and what's next.
        chain = quest_chain(quest_id, who, done, in_log)
        parts += chain
        people("Starts with", q["starts"])
        people("Hand in to", q["ends"])
        if q["text"]:
            parts.append(("\nObjectives\n", "sub"))
            for line in q["text"]:
                parts.append((line + "\n", ""))
        if q["targets"]:
            verbs = {"kill": "Kill", "credit": "Kill or do", "object": "Use",
                     "item": "Collect"}
            for kind, x, name in q["targets"]:
                if kind == "item":
                    parts.append(("\t%s " % verbs[kind], "dim"))
                    parts.append((name, "", ("item", x)))
                    parts.append(("\n", ""))
                else:
                    parts.append(("\t%s %s\n" % (verbs.get(kind, ""), name), "dim"))
        if q["rewards"]:
            needs = plan.reward_needs(who, quest_id) if plan else ""
            parts.append(("\nRewards\n", "sub"))
            if needs:
                parts.append(("Reward needs " + needs + " · excluded from upgrades.\n", "bad"))
            for item_id in sorted(q["rewards"], key=lambda i: -((upgrade_row(who, i)
                                                                  or {}).get("gain") or 0)):
                parts.append(("\t", ""))
                parts.append((item_name(item_id), "", ("item", item_id)))
                r = upgrade_row(who, item_id) if who and not needs else None
                if r:
                    parts.append(("  +%.1f upgrade (%s)" % (r["gain"], r["slot"]), "gain"))
                parts.append(("\n", ""))
        if q["rep"]:
            parts.append(("\nReputation\n", "sub"))
            for faction, value in q["rep"]:
                parts.append(("\t%+g %s\n" % (value, factions.get(faction)
                                               or "faction %d" % faction),
                              "gain" if value > 0 else "bad"))
        for label, quests in (() if chain else
                              (("Comes after", q["pre"]), ("Leads to", q["next"]))):
            if quests:
                parts.append(("\n%s: " % label, "sub"))
                for n, (qid, name) in enumerate(quests):
                    parts.append((", " if n else "", ""))
                    parts.append((name, "", ("quest", qid)))
                    if qid in done:
                        parts.append((" (done)", "dim"))
                parts.append(("\n", ""))
        parts += [("\n", ""), ("Open on Wowhead", "",
                                ("url", WOWHEAD_QUEST_PAGE % quest_id))]
        text = detail_window(key, q["name"], lambda: open_quest(quest_id))
        if text is not None:
            rich_text(text, parts)
            from questnotesui import Editor, embed

            def redraw():
                planner.pop("nearby", None)
                nav["stack"].pop()
                open_quest(quest_id)

            candidates = quest_book.suggestions(quest_id, quest_spots.get(quest_id),
                                                quest_zone_xp(), q["targets"])
            editor = Editor(text, quest_book, quest_id, positions.get(who), redraw, candidates)
            atlas_widgets.append(editor)
            embed(text, editor, editor_index)

    def traveller(who, row):
        """Snapshot carried items only. Neither bank nor mail can pay a cast."""
        return dict(row, bags={i["id"]: i["count"] for i in items
                               if i["character"] == who and i["where"] == "bags"},
                    engineering=prof_rows.get(who, {}).get("Engineering", (0, 0))[0])

    def quest_journey(zx, row, who):
        """Plan inter-zone journeys using this character's known flight points."""
        from pathlib import Path
        import travel
        try:
            om = travel.OpenMap(Path(game_addons) if game_addons else None)
        except Exception:
            errlog.note()
            return None
        if not om:
            return None
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        return travel.QuestJourneys(om, zx.zone_name, side, level, known_fp(om, who), traveller(who, row))

    def last_place(who, zx):
        """(zoneID, x, y, name) where `who` last took or handed in a quest,
        from Questie's journey, or None."""
        for e in reversed(journeys.get(who) or []):
            if e.get("Event") == "Quest" and e.get("Quest"):
                places = zx.quest_places(e["Quest"])
                return places["end"] if e.get("SubType") == "Complete" else places["start"]
        return None

    def recorded_origin(who):
        pos = positions.get(who)
        if not pos:
            return None
        plan = rank_planner()
        if not plan:
            return None
        names = planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        return altdata.saved_origin(pos, journeys.get(who) or (), names,
                                    quest_zone_xp() if pos.get("instance") else None)

    def origin_label(who, fallback):
        saved = recorded_origin(who)
        return f"where {who} logged out ({saved[1]})" if saved else fallback

    def where_is(who):
        """Prefer a fresh map fix, then the previous zone and quest estimates."""
        plan = rank_planner()
        if plan is None:
            return None
        row = by_name.get(who) or {}
        names = planner.setdefault("zone_ids", {v: k for k, v in plan.zones.items()})
        saved = recorded_origin(who)
        if saved:
            return saved[0]
        zone = names.get(row.get("zone"))
        spot = None
        zx = quest_zone_xp()
        if zx is not None:
            try:
                spot = last_place(who, zx)
            except Exception:
                errlog.note()
        return altdata.estimated_origin(positions.get(who), journeys.get(who) or (), zone, spot)

    def rank_planner():
        """Questie's data for where to train, loaded on first use."""
        if planner.get("obj") is None and gearplan:
            try:
                planner["obj"] = new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return planner.get("obj")

    def weapon_hint(who, skill):
        """Where `who` learns weapon skill line `skill`: text naming the
        nearest weapon masters, or ""."""
        plan = rank_planner()
        row = by_name.get(who) or {}
        if plan is None or not row:
            return ""
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("weapon", who, skill)
        cache = planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = gearplan.weapon_trainers(plan.db, skill, faction,
                                                      where_is(who))
            except Exception:
                errlog.note()
                cache[key] = []
        places = cache[key]
        if not places:
            return ""

        def place(p):
            spot = (" %.1f, %.1f" % (p["x"], p["y"])) if p["x"] is not None else ""
            return "%s, %s%s" % (p["name"], plan.zones.get(p["zone"])
                                 or "zone %d" % p["zone"], spot)
        cost = money(gearplan.WEAPON_SKILL_COST.get(skill, 1000))
        need = gearplan.WEAPON_SKILL_LEVEL.get(skill)
        return "Learn %s from %s%s (%s%s)" % (
            SKILL_NAMES.get(skill, "it"), place(places[0]),
            "".join(" or " + place(p) for p in places[1:]), cost,
            ", from level %d" % need if need else "")

    def rank_hint(who, profession, maximum, *, details=False):
        """How `who` learns the next rank of `profession`: (short text for
        the alerts strip, parts for the details panel), or None."""
        step = altdata.NEXT_RANK.get(maximum)
        plan = rank_planner()
        row = by_name.get(who) or {}
        if details and step:
            place = nearby(who)[0].get((profession, step[0]))
            if place:
                parts = [("Quickest trainer\n", "sub")]
                service_line(parts, who, place)
                return place["name"], parts
        if not step or plan is None:
            return None
        faction = "H" if row.get("race") in gearplan.HORDE_RACES else "A"
        key = ("rank", who, profession, maximum)
        cache = planner.setdefault("rank_hints", {})
        if key not in cache:
            try:
                cache[key] = gearplan.rank_help(plan.db, profession, step[0], faction,
                                                where_is(who))
            except Exception:
                errlog.note()
                cache[key] = None
        found = cache[key]
        if not found:
            return None

        def place(p):
            spot = (" %.1f, %.1f" % (p["x"], p["y"])) if None not in (p["x"], p["y"]) else ""
            far = " (on the other continent)" if p["near"] == "far" and \
                gearplan.continent(p["zone"]) else ""
            return "%s (%s), %s%s%s" % (p["name"], p["title"], plan.zones.get(p["zone"])
                                        or "zone %d" % p["zone"], spot, far)
        places = found["places"]
        parts = []
        if found["kind"] == "trainer":
            if not places:
                return None
            short_text = "nearest trainer: " + place(places[0])
            for i, p in enumerate(places):
                if not details:
                    parts.append((("; or " if i else "\t\tTrainer: ") + place(p), "dim"))
                    continue
                parts.append(("\n\nAnother trainer\n" if i else "Nearest trainer\n", "sub"))
                parts.append((place(p), ""))
                zone = plan.zones.get(p["zone"])
                if outdoor_zone_id(zone):
                    stop = None
                    if p["x"] is not None and p["y"] is not None:
                        stop = (p["x"], p["y"], None, p["name"], "Profession trainer  ·  Questie")
                    parts.append(("  Map", "link", ("call", partial(
                        open_outdoor, zone=zone, who=who, stop=stop))))
            parts.append(("\n", ""))
            return short_text, parts
        if found["kind"] == "book":
            item = found["item"]
            book = item_name(item)
            bits = []
            if places:
                bits.append("from " + " or ".join(place(p) for p in places))
            record = market.get(item)
            if record and record.get("m") is not None:
                when = record["days"][-1][0].strftime("%d %b") if record.get("days") else ""
                bits.append("on the auction house from %s (cheapest at the last scan%s)"
                            % (money(record["m"]), ", " + when if when else ""))
            if not bits:
                return None
            short_text = "buy %s %s" % (book, "; or ".join(bits))
            parts.append(("Buy the book\n", "sub") if details else ("\t\tBuy ", "dim"))
            parts.append((book, "", ("item", item)))
            if details:
                for bit in bits:
                    parts.append(("\n" + bit[0].upper() + bit[1:] + "\n", ""))
            else:
                parts.append((" %s\n" % "; or ".join(bits), "dim"))
            return short_text, parts
        quest = found["quest"]
        info = plan.db.quest_details(quest, plan.zones) or {}
        title = info.get("name") or "quest %d" % quest
        short_text = "quest \"%s\"%s" % (
            title, " from " + place(places[0]) if places else "")
        parts.append(("Start the quest\n", "sub") if details else ("\t\tQuest: ", "dim"))
        parts.append((title, "", ("quest", quest)))
        parts.append(((" from %s" % place(places[0]) if places else "") +
                      ", the start of a short chain\n", "dim"))
        return short_text, parts

    def open_rank(who, profession):
        """Re-read the rank on click or Back. A refresh may have changed it."""
        if who not in by_name:
            close_drawer()
            return
        choose_character(who)
        rank, maximum = prof_rows.get(who, {}).get(profession, (0, 0))
        step = next_rank(profession, rank, maximum, by_name[who].get("level") or 0)
        if step:
            rank_name = altdata.NEXT_RANK[maximum][0]
            if profession_trainers(who, profession, rank_name):
                open_trainer(who, profession, rank=rank_name)
                return
        hint = rank_hint(who, profession, maximum, details=True) if step else None
        if not hint:
            close_drawer()
            picked_prof.update(who=who, prof=profession if profession in prof_names else None)
            go_to(prof_frame, who)
            show_recipes()
            plan_sync()
            return
        text = detail_window(("rank", who, profession), profession,
                             partial(open_rank, who, profession))
        if text is None:
            return
        rank_name = altdata.NEXT_RANK[maximum][0]
        status = "Ready to learn" if step[0] == "ready" else step[1].split(": ", 1)[-1]
        parts = [(f"{who}  \u00b7  {profession} {rank}/{maximum}\n", "dim"),
                 (f"Next rank  \u00b7  {rank_name}\n", "head"),
                 (status + "\n\n", "gain" if step[0] == "ready" else "")]
        rich_text(text, parts + hint[1])
        text.tag_remove("hang", "1.0", "end")

    route_first, route_expanded = {}, defaultdict(set)

    def choose_start(who, first):
        if who in by_name:
            route_first[char_key(who)] = first
            nav["stack"].pop()
            open_next(who)

    def open_next(who):
        """A route of quest stops for `who`'s next couple of hours."""
        row = by_name.get(who)
        plan = quest_planner()  # F5 invalidates the old planner, even outside Zones.
        zx = quest_zone_xp()
        text = detail_window(("next", who), "What next for %s" % who,
                             lambda: open_next(who))
        if text is None:
            return
        if not row or zx is None or plan is None:
            message = "What next? needs Questie's quest data: open the Zones tab first."
            rich_text(text, [("What next for %s\n" % who, "head"), (message, "dim")])
            say(message)
            return
        rewards = {}
        ups, _note = zone_upgrades(who)
        for z in (ups or {}).values():
            for qid, gives in z["quests"].items():
                rewards[qid] = max([g for _i, g, _s in gives] + [rewards.get(qid, 0)])
        done = plan.completed.get(who, set())
        try:
            zx.quests()
            where = where_is(who)
            journeys_for_route = quest_journey(zx, row, who)
            route = zx.plan_route(row["class"], row["race"], row["level"], done,
                                  quest_logs.get(who, set()), zone_pace(), where,
                                  rewards, above=zone_above(),
                                  finished={q for q, v in (quest_progress.get(who) or {})
                                            .items() if v == 1},
                                  journey=journeys_for_route, skills=prof_rows.get(who),
                                  reputations=reps.get(who), spells=row.get("known_spells"),
                                  factions=factions, first=route_first.get(char_key(who)),
                                  lockouts=loaded.get("lockouts", {}).get(who))
        except Exception as err:
            errlog.note()
            rich_text(text, [("What next for %s\n" % who, "head"),
                             ("Could not plan a route: %s\n" % err, "bad")])
            return
        parts = [("What next for %s\n" % who, "head")]

        def nearby_instances():
            # Never include a dungeon the character cannot enter by faction.
            entries = [e for e in dungeon_list() if can_enter(e, who) and
                       e["levels"][1] - 3 <= row["level"] <= e["levels"][2] + 3]
            if row["level"] >= 57:
                entries.extend(instanceref.raid_entries(the_journal(), plan.dungeons))
            if entries:
                parts.append(("\nInstance preparation\n", "sub"))
                for e in entries:
                    parts.append(("Prepare for " + e["name"] + "\n", "link",
                                  ("call", partial(open_prep, who, e))))

        if row["level"] >= gearplan.MAX_LEVEL:
            parts.append(("%s is level %d: quests give no XP now.\n" % (who, row["level"]),
                          "dim"))
            nearby_instances()
            rich_text(text, parts)
            return
        stops = route["stops"]
        uncertain = who in loaded.get("quest_partial", {})
        if where:
            origin = zx.zone_name(where[0])
            if recorded_origin(who):
                origin = origin_label(who, origin) + " %.1f,%.1f" % where[1:3]
            elif None not in where[1:3]:
                origin += " %.0f,%.0f (last quest location)" % (where[1], where[2])
            else:
                origin += " (exact position unknown)"
            parts.append(("Level %d. Starting from %s.\n" % (row["level"], origin), "dim"))
        else:
            parts.append(("Level %d.\n" % row["level"], "dim"))

        if uncertain:
            parts.append(("Last quest log read was incomplete. Check hand-ins in game.\n", "dim"))

        if route.get("blocked"):
            parts.append(("\nComing up  ·  quest requirements\n", "sub"))
            for qid, name, reasons in route["blocked"]:
                parts.append((name, "", ("quest", qid)))
                parts.append(("\nUnlocks after ", "dim"))
                for index, (label, pre) in enumerate(reasons):
                    if index:
                        parts.append((", ", "dim"))
                    parts.append((label, "", ("quest", pre)) if pre else (label, ""))
                parts.append(("\n", ""))

        def dungeon_note():
            """Log quests done inside an instance: left out of the route."""
            if not route.get("dungeon"):
                return
            parts.append(("\nIn your log, done inside a dungeon or instance\n", "sub"))
            parts.append(("These are left out of the route above until they're done%s.\n"
                          % ("" if quest_progress.get(who) else " (the companion addon "
                             "notes when a quest's objectives are done)"), "dim"))
            for qid, name, place in route["dungeon"]:
                parts.append(("\t", ""))
                parts.append((name, "", ("quest", qid)))
                if place:
                    parts.append((": ", "dim"))
                    parts.append((place, "dim", ("call", lambda p=place:
                                                 open_dungeon_named(p))))
                parts.append(("\n", ""))

        if not stops:
            parts.append(("\nNo quests to plan: nothing in the log and nothing to take "
                          "up to level %d.\n" % (row["level"] + zone_above()), ""))
            dungeon_note()
            nearby_instances()
            rich_text(text, parts)
            return
        minutes = sum(h["minutes"] + h["travel"] for h in stops)
        xp = sum(h["xp"] for h in stops)
        parts.append(("About %s, %s XP (%.1f levels).\n" % (
            "%.1f hours" % (minutes / 60.0) if minutes >= 90 else "%d minutes" % minutes,
            format(xp, ","), gearplan.levels_worth(row["level"], row.get("xp") or 0, xp)),
            "dim"))

        import routeui
        owner = char_key(who)
        if route.get("chosen"):
            parts.append(("\nRoute starts at %s (your choice) · " % routeui.title(stops[0]), "sub"))
            parts.append(("Back to the suggested route\n", "link", ("call", partial(choose_start, who, None))))
        else:
            route_first.pop(owner, None)
        routeui.stops(parts, route, journeys_for_route, uncertain, partial(open_outdoor, who=who))
        dungeon_note()
        nearby_instances()
        routeui.alternatives(parts, text, route["others"], route_expanded[owner],
                             partial(choose_start, who), uncertain)
        record = taxi.get(who)
        flights = ("using the %d flight points %s has learned" % (len(record[0]), who)
                   if record else "assuming every flight point is known until %s opens a "
                   "flight master's map with the companion addon" % who)
        parts.append(("\nTimes are your characters' own (\"Hours\" on the Zones tab). "
                      "Travel within a zone is a rough guess (about 6 minutes across it); "
                      "between zones the directions use approximate positions, %s. "
                      "Without a route, travel time is an estimate.\n" % flights,
                      "dim"))
        rich_text(text, parts)

    def quest_zone_xp():
        """The ZoneXP reader (Questie's quest list), made on first use."""
        if zone_state.get("obj") is None and planner.get("obj") is not None:
            try:
                zone_state["obj"] = gearplan.ZoneXP(sv_dir, db=planner["obj"].db,
                                                    zones=planner["obj"].zones, notes=quest_book)
            except Exception:
                errlog.note()
                return None
        return zone_state.get("obj")

    def quest_chain(quest_id, who, done, in_log):
        """The 'Quest chain' part of a quest's details: every step with where
        `who` is up to, then how to carry on (or pick the chain up)."""
        zx = quest_zone_xp()
        row = by_name.get(who) or {}
        if zx is None:
            return []
        try:
            line = zx.chain_line(quest_id, row.get("class"), row.get("race"))
            others = zx.other_endings(quest_id, row.get("class"), row.get("race"))
        except Exception:
            errlog.note()
            return []
        if not line:
            return []
        steps = [(qid, step) for qid, step, _kind in line]
        kind_of = {qid: kind for qid, _step, kind in line}
        choices = defaultdict(list)                  # step -> its "one of" quests
        for qid, step, kind in line:
            if kind in ("any", "all"):
                choices[step].append(qid)
        level = row.get("level") or 0

        def state(qid):
            info = zx.info(qid) or {}
            if qid in done:
                return "done"
            if qid in in_log:
                return "log"
            kind = kind_of.get(qid)
            step = dict(steps).get(qid)
            if kind == "any" and any(x in done for x in choices[step]):
                return "skipped"
            if kind == "lead":
                target = (info.get("breadcrumb_for") or info.get("next"))
                if target in done or target in in_log or \
                        any(x in done for x in choices.get(step, ())):
                    return "skipped"
            if any(x in done for x in (info.get("exclusive") or ())):
                return "skipped"
            if info.get("pre_all") and not all(x in done for x in info["pre_all"]):
                return "locked"
            if info.get("pre_any") and not any(x in done for x in info["pre_any"]):
                return "locked"
            if level and info.get("req", 0) > level:
                return "level"
            return "open"

        marks = {"done": ("\u2713", "gain"), "log": ("\u25b6", "gain"),
                 "open": ("\u25cb", ""), "level": ("\u25cb", "dim"),
                 "locked": ("\u00b7", "dim"), "skipped": ("\u2013", "dim")}
        notes = {"done": "done", "log": "in the log", "open": "can take it now",
                 "skipped": "not needed: another choice was taken"}
        states = {qid: state(qid) for qid, _step in steps}
        count = len({step for _q, step in steps})
        current_step = dict(steps).get(quest_id)
        upgrades = zone_upgrades(who)[0] if row else None
        inline, payoff = chain_rewards(upgrades, steps, states, current_step, item_name)
        parts = [("\nQuest chain", "sub")]
        if current_step:
            parts.append(("  \u00b7  Step %d of %d" % (current_step, count), "gain"))
        if who:
            parts.append(("  for %s" % who, "dim"))
        parts.append(("\n", ""))
        shown_choice = set()
        for qid, step in steps:
            info = zx.info(qid) or {}
            kind = kind_of.get(qid)
            mark, style = marks[states[qid]]
            indent = ""
            if kind in ("any", "all"):
                if step not in shown_choice:
                    shown_choice.add(step)
                    parts.append(("    %d. %s\n" % (step, "One of these (each opens the "
                                                     "next step):" if kind == "any" else
                                                     "All of these:"), "dim"))
                indent = "      "
            if kind == "lead":
                target = info.get("breadcrumb_for") or info.get("next")
                parts.append(("%s      optional: " % mark, style))
                parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                parts.append(("  [%d]  sends you on to %s%s\n" % (
                    info.get("level") or 0,
                    (zx.info(target) or {}).get("name") or "the next step",
                    ", " + notes["done"] if states[qid] == "done" else ""), "dim"))
                parts.extend(inline.get(qid, ()))
                continue
            parts.append(("%s  %s" % (mark, indent or "%d. " % step), style))
            parts.append((info.get("name") or "quest %d" % qid,
                          "sub" if qid == quest_id else "", ("quest", qid)))
            note = notes.get(states[qid])
            if states[qid] == "level":
                note = "needs level %d" % info["req"]
            elif states[qid] == "locked":
                note = "after the steps before it"
            if states[qid] == "skipped" and kind == "any":
                note = "not needed: another one was done"
            parts.append(("  [%d]  %s\n" % (info.get("level") or 0, note), "dim"))
            parts.extend(inline.get(qid, ()))
        parts.extend(payoff)
        if others:
            parts.append(("The same start also leads to ", "dim"))
            for n, qid in enumerate(others[:4]):
                if n:
                    parts.append((" and " if n == len(others[:4]) - 1 else ", ", "dim"))
                info = zx.info(qid) or {}
                parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                zone = zx.zone_name(info["zone"]) if (info.get("zone") or 0) > 0 else ""
                if zone:
                    parts.append((" (%s)" % zone, "dim"))
            parts.append((": the same chain in other places, each with its own "
                          "rewards.\n", "dim"))

        # Where to go from here.
        plan = planner["obj"]
        current = [qid for qid, _s in steps if states[qid] == "log"]
        ready = [qid for qid, _s in steps if states[qid] == "open" and kind_of[qid] != "lead"]
        ready += [qid for qid, _s in steps if states[qid] == "open" and kind_of[qid] == "lead"]
        waiting = [qid for qid, _s in steps if states[qid] == "level"]
        parts.append(("\nWhat next\n", "sub"))

        def where(givers):
            bits = []
            for kind, _x, name, zone in givers[:3]:
                if kind == "item":
                    bits.append("the item %s (it starts the quest when you loot "
                                "and read it)" % name)
                elif kind == "object":
                    bits.append("%s, an object you click%s" % (
                        name, " in %s" % zone if zone else ""))
                else:
                    bits.append(name + (" in %s" % zone if zone else ""))
            if len(givers) > 3:
                bits.append("or %d others" % (len(givers) - 3))
            return ", ".join(bits) if bits else "someone Questie doesn't know"

        def details(qid):
            if not plan:
                return zx.info(qid) or {}
            try:
                return plan.db.quest_details(qid, plan.zones) or {}
            except Exception:
                errlog.note()
                return {}
        if current:
            for qid in current:
                d = details(qid)
                parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
                parts.append((" is in the log. ", ""))
                if d.get("ends"):
                    parts.append(("Finish it and hand it in to %s.\n" % where(d["ends"]), ""))
                else:
                    parts.append(("\n", ""))
        if ready and not current:
            qid = ready[0]
            d = details(qid)
            first = all(states[x] != "done" for x, _s in steps)
            parts.append(("To %s the chain, pick up " % ("start" if first else "carry on"), ""))
            parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
            parts.append((" from %s." % where(d.get("starts") or []), ""))
            req = (zx.info(qid) or {}).get("req") or 0
            if req > 1:
                parts.append((" It needs level %d." % req, "dim"))
            parts.append(("\n", ""))
            for extra in ready[1:3]:
                d = details(extra)
                parts.append(("Also open: ", "dim"))
                parts.append((d.get("name") or "quest %d" % extra, "", ("quest", extra)))
                parts.append((" from %s.\n" % where(d.get("starts") or []), "dim"))
        elif not current and waiting:
            qid = waiting[0]
            info = zx.info(qid) or {}
            parts.append(("The next step, ", ""))
            parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
            parts.append((", needs level %d (%s is %d).\n" % (info["req"], who, level), ""))
        elif not current and all(states[x] in ("done", "skipped") or kind_of[x] == "lead"
                                 for x, _s in steps):
            parts.append(("%s has finished this chain.\n" % who, "gain"))
        elif not current:
            parts.append(("Nothing in the chain can be picked up yet.\n", "dim"))
        return parts

    def new_quest_planner():
        return gearplan.Planner(sv_dir, completed=loaded.get("completed"), lockouts=loaded.get("lockouts"))

    def quest_planner():
        """Questie's data (gearplan.Planner), read on first use."""
        if planner.get("obj") is None and gearplan:
            try:
                planner["obj"] = new_quest_planner()
            except Exception:
                errlog.note()
                return None
        return planner.get("obj")

    def quest_log_parts(who):
        """The character's quest log for the details panel, by zone: each
        quest with its place in a chain and who to hand it in to."""
        log = sorted(quest_logs.get(who) or ())
        if not log:
            return [("No quests in the log (or Questie and DataStore_Quests "
                     "haven't seen it).\n", "dim")]
        plan = quest_planner()
        zx = quest_zone_xp() if plan else None
        if plan is None:
            return [("%d quests in the log; Questie is needed to name them.\n" % len(log),
                     "dim")]
        row = by_name.get(who) or {}
        done = plan.completed.get(who, set())
        by_zone = defaultdict(list)
        for qid in log:
            try:
                d = plan.db.quest_details(qid, plan.zones) or {}
            except Exception:
                errlog.note()
                d = {}
            by_zone[d.get("zone") or "Elsewhere"].append((qid, d))
        parts = []
        for zone in sorted(by_zone, key=lambda z: (z == "Elsewhere", z)):
            parts.append(("%s\n" % zone, "sub"))
            for qid, d in sorted(by_zone[zone], key=lambda t: t[1].get("level") or 0):
                parts.append(("\t", ""))
                parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
                bits = ["[%d]" % d["level"]] if d.get("level") else []
                try:
                    steps = zx.chain(qid, row.get("class"), row.get("race")) if zx else []
                except Exception:
                    errlog.note()
                    steps = []
                if steps:
                    depth = dict(steps)
                    bits.append("step %d of %d" % (depth.get(qid, 1), max(depth.values())))
                ends = [name for kind, _x, name, _z in (d.get("ends") or [])
                        if kind == "npc"][:1]
                if ends:
                    bits.append("hand in to %s" % ends[0])
                if qid in done:
                    bits.append("done")
                state = (quest_progress.get(who) or {}).get(qid)
                if state == 1:
                    bits.append("probably done, hand in (incomplete log read)"
                                if who in loaded.get("quest_partial", {}) else "objectives done: hand it in")
                elif state == -1:
                    bits.append("failed")
                parts.append(("  " + "  ·  ".join(bits) + "\n", "dim"))
        return parts

    def nearby(who):
        """One shared result for character details, training and profession plans."""
        import services
        import travel
        row = by_name.get(who)
        if not row or not gearplan:
            return {}, ""
        cache = planner.setdefault("nearby", {})
        if who not in cache:
            om = travel.OpenMap(game_addons)
            pos = journey_position(who)
            start, label = journey_start(om, row, pos)
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            found = services.nearest(om, start, side, traveller(who, row), known_fp(om, who),
                                     planner.get("obj"))
            origin = (origin_label(who, "last quest position") if pos else "approximate position in " + label) if start else ""
            cache[who] = found, origin
        return cache[who]

    def access_for(who):
        import services
        import travel
        cache = planner.setdefault("nearby", {})
        key = ("access", who)
        if key not in cache:
            row = by_name[who]
            om = travel.OpenMap(game_addons)
            start, _ = journey_start(om, row, journey_position(who))
            if not start:
                pos = positions.get(who) or {}
                start = travel.to_world(pos.get("map"), pos.get("x"), pos.get("y"))
            side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
            cache[key] = services.Access(om, start, side, traveller(who, row), known_fp(om, who))
        return cache[key]

    def item_sources(item):
        db, _ = questie_db()
        if not item or not db:
            return {}
        cache = planner.setdefault("nearby", {})
        key = ("sources", item)
        if key not in cache:
            cache[key] = db.item_sources(item)
        return cache[key]

    def vendor_places(who, item):
        sellers = item_sources(item).get("vendors")
        if not sellers:
            return []
        cache = planner.setdefault("nearby", {})
        key = ("vendors", who, item)
        if key not in cache:
            db, zones = questie_db()
            cache[key] = access_for(who).vendors(db, zones, sellers)
        return cache[key]

    def service_line(parts, who, place, details=None):
        import travel
        x, y = place["x"] * 100, place["y"] * 100
        dest = (x, y, place["journey"], place["name"], place["source"])
        trip = place["journey"] or {}
        seconds = trip.get("seconds")
        duration = ("travel time unknown" if seconds is None else
                    travel.minutes(seconds) if seconds >= 60 else "under 1 min")
        for leg in trip.get("legs", ()):
            if leg["kind"] == "teleport":
                duration += " via " + leg["action"].removeprefix("Teleport to ")
                if leg["reagents"]:
                    duration += " (1 rune)"
                if leg["cooldown"]:
                    duration += " if ready"
        name = (place["name"] + "   ", "link", ("call", details)) if details else (place["name"] + "   ", "")
        parts.extend([name,
                      ("Map", "link", ("call", lambda: open_outdoor(
                          zone=place["zone"], who=who, stop=dest))),
                      (f"\n{place['zone']}  {x:.1f}, {y:.1f}   ·   {duration}\n", "dim")])

    def profession_trainers(who, profession, rank=None, teachers=()):
        key = ("teachers", who, profession, rank, tuple(teachers))
        cache = planner.setdefault("nearby", {})
        if key not in cache:
            db, zones = questie_db()
            cache[key] = access_for(who).trainers(profession, db, zones, rank=rank, teachers=teachers)
        return cache[key]

    def trainer_line(parts, who, profession, rank=None):
        places = profession_trainers(who, profession, rank)
        if places:
            service_line(parts, who, access_for(who).visit(places[0]),
                         partial(open_trainer, who, profession, rank=rank))
        return bool(places)

    def fee_text(value):
        return "no price" if value is None else altdata.coin(value) if value else "0c"

    def open_trainer(who, profession, craft=None, rank=None, npc=None):
        import services
        if who not in by_name:
            close_drawer()
            return
        data = skillup.load(game_addons)
        lesson = data.get("recipes", {}).get(profession, {}).get((craft or "").lower(), {})
        teachers = skillup.teachers(data, lesson)
        # An old or incomplete catalogue cannot identify a specific recipe teacher.
        places = [] if craft and not teachers else profession_trainers(who, profession, rank, teachers)
        chosen = next((p for p in places if p["npc"] == npc), places[0] if places else None)
        key = ("trainer", who, profession, craft, rank, npc)
        text = detail_window(key, profession + " trainer", partial(open_trainer, *key[1:]))
        if text is None:
            return
        current, maximum = prof_rows.get(who, {}).get(profession, (0, 0))
        parts = [(f"{who}  ·  {profession} {current}/{maximum}\n", "dim")]
        if craft:
            parts.append((f"Learn {craft}  ·  {fee_text(lesson.get('fee'))}\n", "head"))
            if "skill" in lesson:
                need = lesson["skill"]
                parts.append((f"Requires {profession} {need}\n", "gain" if current >= need else "warn"))
        if rank:
            parts.append((f"Next rank  ·  {rank}\n", "head"))
            step = next_rank(profession, current, maximum, by_name[who]["level"])
            if step and altdata.NEXT_RANK[maximum][0] == rank:
                parts.append((("Ready to learn" if step[0] == "ready" else step[1]) + "\n", "dim"))
        if not chosen:
            parts.append(("No suitable trainer located for this character.\n", "dim"))
            rich_text(text, parts)
            return
        title = chosen["title"] or profession + " trainer"
        parts.append(("\n" + title + "\n", "sub"))
        service_line(parts, who, access_for(who).visit(chosen))
        side = "Horde" if access_for(who).side == 2 else "Alliance"
        parts.append((f"For {side}  ·  {chosen['source']}\n", "dim"))
        if not taxi.get(who):
            parts.append(("Travel assumes friendly flight points are known.\n", "dim"))
        parts.append(("SkillUp base fees · personal discount unknown\n", "dim"))
        alternatives = [p for p in places if p != chosen]
        if alternatives:
            parts.append(("\nAlso  ", "dim"))
            for i, other in enumerate(alternatives):
                if i:
                    parts.append(("  ·  ", "dim"))
                parts.append((other["name"], "link", ("call", partial(
                    open_trainer, who, profession, craft, rank, other["npc"]))))
            parts.append(("\n", ""))
        parts.append(("\nRank training  ·  estimated from title\n", "sub"))
        cap = services.trainer_cap(title)
        for old, (name, need, level) in altdata.NEXT_RANK.items():
            if (gearplan.RANK_STEP[name] > cap or (profession, name) in gearplan.RANK_BOOKS
                    or (profession, name) in gearplan.RANK_QUESTS):
                continue
            fee = skillup.rank_fee(data, profession, old)
            tag = "  ·  known" if maximum > old else ""
            parts.append((f"{name}  ·  skill {need}, level {level}  ·  {fee_text(fee)}{tag}\n",
                          "gain" if tag else ""))
        known = [r.get("name") for r in (recipes.get(who, {}).get(profession) or {}).get("recipes", ())]
        lessons = skillup.syllabus(data, profession, chosen["npc"], known)
        parts.append(("\nRecipes taught here  ·  skill and base fee\n", "sub"))
        if not lessons:
            parts.append(("No recipe list recorded for this trainer.\n", "dim"))
        for required, name, fee, level, learned in lessons:
            tag = "  ·  known" if learned else ""
            level_text = f", level {level}" if level else ""
            parts.append((f"{required}{level_text}   {name}  ·  {fee_text(fee)}{tag}\n",
                          "gain" if learned else "sub" if name.lower() == (craft or "").lower() else ""))
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_recipe_source(who, craft, item):
        if who not in by_name:
            close_drawer()
            return
        key = ("recipe_source", who, craft, item)
        text = detail_window(key, "Recipe sources", partial(open_recipe_source, *key[1:]))
        if text is None:
            return
        data = skillup.load(game_addons)
        db, zones = questie_db()
        info = item_sources(item)
        label = (db.item(item) or {}).get("name") if db else None
        label = label or item_name(item)
        parts = [(f"Learn {craft}\n", "head"), (label + "\n", "", ("item", item))]
        if label.startswith(("Recipe:", "Formula:", "Plans:", "Pattern:")) and craft.lower() not in label.lower():
            parts.append(("Source names differ. Verify the recipe before buying.\n", "warn"))
        sellers = vendor_places(who, item)
        base = next((fee for i, fee in data.get("vendors", {}).values() if i == item), None)
        cost = vendor_prices.get(item, base)
        if sellers or cost is not None or info.get("vendors"):
            basis = "observed" if item in vendor_prices else "base"
            parts.append((f"\nVendors  ·  {fee_text(cost)} ({basis})\n", "sub"))
            if not sellers:
                parts.append(("No suitable vendor located.\n", "dim"))
            for seller in sellers[:3]:
                service_line(parts, who, access_for(who).visit(seller))
            parts.append(("Stock and personal discounts may vary.\n", "dim"))
        source = data.get("sources", {}).get(str(item), {})
        rates = dict(source.get("drops", ()))
        drops = list(dict.fromkeys([*rates, *info.get("drops", ())]))
        if drops or source.get("world"):
            parts.append(("\nDrops\n", "sub"))
            if source.get("world"):
                parts.append(("World drop · chance unknown\n", "dim"))
            for enemy in drops:
                name = (db.npc(enemy).get(1) if db else None) or f"NPC {enemy}"
                place = ""
                if db:
                    spots = db.npc_places(enemy, most=1)
                    if spots and zones.get(spots[0][0]):
                        place = "  ·  " + zones[spots[0][0]]
                rate = f"  ·  {rates[enemy]:g}%" if enemy in rates else ""
                parts.append((name + place + rate + "\n", ""))
        if info.get("quests"):
            parts.append(("\nQuest rewards\n", "sub"))
            for qid in info["quests"]:
                title = (db.quest_details(qid, zones) or {}).get("name") or f"Quest {qid}"
                parts.append((f"{title}\n", "link", ("quest", qid)))
        for obj in info.get("objects", ()):
            parts.append((f"Object · {db.object_name(obj) or obj}\n", ""))
        if not (sellers or cost is not None or any(info.values()) or source):
            parts.append(("No source recorded. Check QuestieDB and SkillUp data.\n", "dim"))
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_services(who):
        import services
        row = by_name.get(who)
        if not row:
            return
        text = detail_window(("services", who), "Nearest services", lambda: open_services(who))
        if text is None:
            return
        found, origin = nearby(who)
        parts = [(who + "  ·  Nearest services\n", "head")]
        if not found:
            parts.append(("No reachable services from the recorded position. Check the logout zone "
                          "and travel data.\n", "dim"))
        else:
            parts.append(("Travel from " + origin + ". Select Map for directions.\n", "dim"))
            if not taxi.get(who):
                parts.append(("Assumes all friendly flight points are known.\n", "dim"))
            parts.append((next(iter(found.values()))["source"] + "\n", "dim"))
            for kind in (*services.COMMON, row["class"], *sorted(services.PROFESSIONS.values())):
                if kind in found:
                    title = kind if kind in services.COMMON else kind + " trainer"
                    parts.append(("\n" + title + "\n", "sub"))
                    if kind == row["class"]:
                        service_line(parts, who, found[kind], partial(open_training, who))
                    elif kind in services.COMMON or not trainer_line(parts, who, kind):
                        service_line(parts, who, found[kind])
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_training(who):
        from pathlib import Path
        import travel
        row = by_name.get(who)
        if not row:
            return
        text = detail_window(("training", who), "Spells to train", lambda: open_training(who))
        if text is None:
            return
        visit = nav["stack"][-1]
        cls, level = row["class"], row["level"]
        catalogue = trainer_data
        groups = voidquest.training(row, catalogue)
        lessons = groups["lessons"]
        side = 2 if gearplan and row["race"] in gearplan.HORDE_RACES else 1
        faction = "Horde" if side == 2 else "Alliance"
        required_at = {spell: s["level"] for spell, s in lessons.items()}
        trainers = voidquest.candidates(cls, side)
        places, origin = nearby(who)
        closest = places.get(cls)
        start = journey_position(who) if trainers and not closest else None
        addons = Path(game_addons) if game_addons else None
        route = None
        pending = bool(start)
        flights = taxi.get(who)
        headings = [("now", "Train now"), ("later", "Next 10 levels"),
                    ("blocked", "Earlier rank needed")]
        if not row.get("known_spells"):
            headings = [("later", "Next 10 levels")]
        headings.extend([("conditional", "Check skill or talent"),
                         ("pet", "Pet abilities · check Beast Training"),
                         ("extra", "Other spells · trainer availability unconfirmed")])
        wanted = {i for group, _ in headings for spell, _, prev in groups[group]
                  for i in (spell, prev) if i}

        wanted.update(t["spell"] for t in groups["tomes"])

        def location(parts, trainer, journey):
            name, mid, x, y, _ = trainer
            zone = outdoor.ZONES.get(mid, ("",))[0]
            parts.extend([(name + "  ", "sub"),
                          (f"{zone or mid}  {x*100:.1f}, {y*100:.1f}  ", "")])
            if zone:
                stop = (x * 100, y * 100, journey, name)
                parts.append(("Map", "link", ("call", lambda: open_outdoor(
                    zone=zone, who=who, stop=stop))))
            parts.append(("\n", ""))

        def render():
            if not nav["open"] or not nav["stack"] or nav["stack"][-1] is not visit:
                return
            top = text.yview()[0]
            cache = wowhead.load_cache(wowhead.SPELL_CACHE) if wowhead else {}

            def spell_name(i):
                return (cache.get(str(i)) or {}).get("name") or f"spell {i}"

            parts = [(f"{who}  ·  {cls} {level}\n", "head"),
                     (voidquest.CREDIT +
                      ("   ·   What's Training? (MIT)" if catalogue else "") + "\n", "dim")]
            if not lessons:
                parts.append(("\nNo training data for this class.\n", "dim"))
                rich_text(text, parts)
                return
            if closest:
                parts.append(("\nQuickest trainer from " + origin + "\n", "gain"))
                if closest.get("title"):
                    parts.append((closest["title"] + "\n", "sub"))
                service_line(parts, who, closest)
                parts.append((closest["source"] + "\n", "dim"))
                if not flights:
                    parts.append(("Assumes all friendly flight points are known.\n", "dim"))
            elif route:
                trainer, journey = route
                parts.append(("\nQuickest trainer  ·  " + travel.minutes(journey["seconds"])
                              + " from " + origin_label(who, "last quest position") + "\n", "gain"))
                location(parts, trainer, journey)
                if not flights:
                    parts.append(("Assumes all flight points are known.\n", "dim"))
            elif pending:
                parts.append(("\nChecking routes…\n", "dim"))
            elif trainers:
                parts.append(("\nNo route estimate. See trainer locations below.\n", "dim"))
            if not row.get("known_spells"):
                parts.append(("\nNo usable DataStore spellbook. Log in with DataStore_Spells "
                              "enabled and log out before refreshing.\n", "dim"))
            else:
                parts.append((f"\n{len(groups['known'])} known trainer spells hidden\n", "dim"))
            def amount(cost, pct):
                if cost is None:
                    return "no price"
                return altdata.coin(whatstraining.price(cost, pct)) if cost else "0c"

            def rate(role):
                fid = whatstraining.discount(catalogue, role, faction, reps.get(who, {}))
                if not fid:
                    return 0
                name = factions.get(fid) or f"Faction {fid}"
                standing = altdata.standing(reps[who][fid])[0]
                parts.append((f"10% off at {name} trainers ({standing}).\n", "gain"))
                return 10

            pct = rate(cls.upper())
            if groups["pet"]:
                parts.append(("Check learned pet abilities separately. ", "dim"))
                pet_pct = rate("PET")
                if not pet_pct:
                    parts.append(("Base prices.\n", "dim"))
            for group, title in headings:
                entries = groups[group]
                if not entries and group not in ("now", "later"):
                    continue
                header = f"\n{title}  ·  {len(entries)}"
                if group == "now":
                    cost, missing = whatstraining.total(entries, lessons, pct)
                    header += ("  ·  Subtotal " if missing else "  ·  Total ") + amount(cost, 0)
                    if missing:
                        header += f" + {missing} unpriced"
                parts.append((header + "\n", "sub"))
                for spell, at, prev in entries:
                    lesson = lessons[spell]
                    cost = amount(lesson.get("cost"), pet_pct if group == "pet" else pct)
                    parts.extend([(f"Lv {at}    ", "dim"),
                                  (spell_name(spell), "", ("url",
                                   f"https://www.wowhead.com/forever/spell={spell}")),
                                  ("   " + cost, "gain" if "cost" in lesson else "dim")])
                    if lesson.get("skills"):
                        for skill, rank in lesson["skills"]:
                            label = "Poisons" if skill == 40 else f"skill {skill}"
                            parts.append((f"   needs {label} {rank}", "dim"))
                    if lesson.get("talent") and group == "conditional":
                        parts.append(("   talent " + spell_name(lesson["talent"]), "dim"))
                    if prev and row.get("known_spells"):
                        prerequisite = spell_name(prev)
                        if prerequisite == spell_name(spell):
                            prerequisite = (f"Lv {required_at[prev]} rank" if prev in required_at
                                            else f"earlier rank (spell {prev})")
                        parts.append(("   needs " + prerequisite, "dim"))
                    parts.append(("\n", ""))
            if groups["tomes"]:
                parts.append(("\nPet tomes by family · full price, separate purchases\n", "sub"))
                parts.append(("Check your demon’s abilities before buying.\n", "dim"))
                for tome in sorted(groups["tomes"], key=lambda t: (t["family"], t["level"])):
                    item = tome["item"]
                    parts.extend([(f"Lv {tome['level']}   {tome['family']}   ", "dim"),
                                  (spell_name(tome["spell"]), "", ("item", item)),
                                  ("   " + amount(tome["cost"], 0) + "\n", "gain")])
            if not route and not pending:
                parts.append(("\nClass trainers\n", "sub"))
                for trainer in trainers:
                    location(parts, trainer, None)
            rich_text(text, parts)
            text.yview_moveto(top)

        def compare():
            om = travel.OpenMap(addons)
            known = om.known_ids(flights[0]) if flights and om else None
            return voidquest.quickest(om, trainers, start, outdoor_name(start) or "last position",
                                      side, level, known)

        def found(result):
            nonlocal pending, route
            pending, route = False, result
            render()

        render()
        if pending:
            map_task(compare, found)
        if wanted and wowhead and auto_var.get():
            cache = wowhead.load_cache(wowhead.SPELL_CACHE)
            missing = [i for i in sorted(wanted) if str(i) not in cache]
            if missing:
                run_fetch(missing, False, True, refresh=render, spells=True)

    def histories():
        levels = loaded.get("levels", {})
        return {n: levels[n] for n in visible() if levels.get(n)}

    def compare_levels():
        text = detail_window(("levelling",), "Compare levelling", compare_levels)
        if text is None:
            return
        series = histories()
        if len(series) < 2:
            rich_text(text, [("Two visible characters with level-ups are needed.", "dim")])
            return
        rich_text(text, [("Total /played at each level  ·  h:mm:ss\n\n\n", "head"),
                         ("A dash means no time was recorded.", "dim")])
        atlas_widgets.append(levelling.grid(text, "2.0", levelling.compare(series), 15))

    def open_character(name, *, show_log=False):
        """A character at a glance in the details panel."""
        row = by_name.get(name)
        if not row:
            return
        choose_character(name, follow=False)
        text = detail_window(("char", name), name, lambda: open_character(name, show_log=show_log))
        if text is None:
            if show_log:
                drawer_text.yview("quest_log")
            return
        text.tag_configure("cls", foreground=theme.class_colour(row["class"]),
                           font=theme.font(4, True))
        text.tag_configure("warn", foreground=theme.WARN)
        gear = equipment.get(name) or {}
        parts = [(name + "\n", "cls")]
        line = "Level %d %s %s" % (row["level"], row["race"], row["class"])
        if gear.get("guild"):
            line += "  <%s>" % gear["guild"]
        parts.append((line + "\n", "dim"))
        snapshot = loaded["legacies"][row["account"]] if combined else legacy_state
        if snapshot.get("achievements"):
            parts.append(("Account Legacy · " + legacy.recorded(snapshot) + "\n",
                          "link", ("call", lambda: return_to_legacy(row["account"]))))
        parts.append(("%s\n" % ("Online now" if row.get("online") else
                                 "Logged out %s ago, at %s" % (
                                     altstatus.dur(row["offline_seconds"]),
                                     row["zone"] or row["bind"] or "?")), "dim"))
        if row.get("max_xp"):
            parts.append(("\n%s / %s XP (%.0f%%), %s to level %d\n" % (
                format(row["xp"], ","), format(row["max_xp"], ","), row["xp_pct"] or 0,
                format(row["max_xp"] - row["xp"], ","), row["level"] + 1), ""))
            full = row.get("rest_full_seconds")
            parts.append(("Rested %s (%.0f%%)%s\n" % (
                format(row.get("rest_xp_est") or 0, ","), row.get("rest_pct_est") or 0,
                ", full" if full == 0 else ", full in %s" % altstatus.dur(full)
                if full else ""), "gain" if full == 0 else ""))
        parts.append(("%s   ·   played %s" % (money(row["copper"]),
                                             altstatus.dur(row["played"])), ""))
        if gear.get("ail"):
            parts.append(("   ·   item level %.1f" % gear["ail"], ""))
        parts.append(("\n", ""))

        history = loaded.get("levels", {}).get(name)
        parts.append(("\nLevelling", "head"))
        if len(histories()) >= 2:
            parts.append(("    Compare alts", "link", ("call", compare_levels)))
        parts.append(("\n" + levelling.summary(history, row["level"]) + "\n", "dim"))
        if history:
            table_line = 1 + sum(part[0].count("\n") for part in parts)
            parts.append(("\n", ""))
        parts.append(("\n", ""))
        parts.append(("Spells to train", "link", ("call", lambda: open_training(name))))
        parts.append(("   ·   " + voidquest.CREDIT + "\n", "dim"))
        parts.append(("Nearest services\n", "link", ("call", lambda: open_services(name))))
        alerts = alerts_for(name)
        if alerts:
            parts.append(("\nAlerts\n", "sub"))
            parts.extend(summary_alerts(name, alerts, follow_alert))

        profs = prof_rows.get(name) or {}
        if profs:
            parts.append(("\nProfessions\n", "sub"))
            for profession, (rank, maximum) in sorted(
                    profs.items(), key=lambda t: (t[0] in SECONDARY, t[0])):
                parts.append(("\t%s %s" % (profession, "%d/%d" % (rank, maximum)
                                            if maximum else rank), ""))
                step = next_rank(profession, rank, maximum, row["level"])
                if step:
                    parts.append(("  " + step[1].split(": ", 1)[1],
                                  "gain" if step[0] == "ready" else "dim"))
                parts.append(("\n", ""))
                if step and step[0] in ("ready", "level"):
                    hint = rank_hint(name, profession, maximum)
                    if hint:
                        parts += hint[1]

        b = bags.get(name)
        parts.append(("\nBags  ", "sub"))
        parts.append(("show", "", ("bags", name)))
        parts.append(("\n", ""))
        if b:
            free = sum(g["free"] for g in b["bags"])
            total = sum(g["slots"] for g in b["bags"])
            parts.append(("\t%d of %d bag slots free" % (free, total),
                          "bad" if free <= BAGS_WARN_FREE else ""))
            if b["bank"] is not None:
                parts.append(("   ·   bank %d of %d free" % (
                    sum(g["free"] for g in b["bank"]),
                    sum(g["slots"] for g in b["bank"])), ""))
            else:
                parts.append(("   ·   bank not opened yet", "dim"))
            parts.append(("\n", ""))
        else:
            parts.append(("\tNot in Syndicator yet\n", "dim"))

        letters = mail.get(name) or []
        if letters:
            parts.append(("\nMail (%d)\n" % len(letters), "sub", ("mail", name)))
            for l in letters[:6]:
                parts.append(("\t", ""))
                if l["item_id"]:
                    parts.append((l["name"], "", ("item", l["item_id"])))
                    if l["count"] > 1:
                        parts.append((" x%d" % l["count"], ""))
                elif l["money"]:
                    parts.append((money(l["money"]), ""))
                else:
                    parts.append((l["name"], ""))
                left = l["left"]
                parts.append(("  %s%s\n" % (
                    "may have run out" if left <= 0 else
                    "%s left" % altstatus.dur(left * 86400),
                    ", then deleted" if l["returned"] else ""),
                    "bad" if left <= MAIL_WARN_DAYS else "dim"))
            if len(letters) > 6:
                parts.append(("\t... and %d more\n" % (len(letters) - 6), "dim"))

        parts.append(("\nQuest log (%d)\n" % len(quest_logs.get(name) or ()), "sub"))
        parts += quest_log_parts(name)
        parts += [("\n", ""), ("Equipment", "", ("equip", name)), ("   ·   ", "dim"),
                  ("Zones", "", ("zones", name)), ("   ·   ", "dim"),
                  (bag_label, "", ("bags", name))]
        rich_text(text, parts)
        if history:
            atlas_widgets.append(levelling.grid(text, f"{table_line}.0", levelling.detail(history)))
        nav["show_log"] = show_log
        text.mark_set("quest_log", text.search("\nQuest log (", "1.0") + " + 1c")
        if show_log:
            text.yview("quest_log")

    def hit_where(s, with_zone=False):
        """Where one upgrade comes from, for the details pane."""
        if s["kind"] in ("dungeon", "raid"):
            text = "drops from %s" % s["boss"]
            if s.get("chance"):
                text += " (%.0f%%)" % s["chance"]
            return text + (" in %s" % s["name"] if with_zone else "")
        if s["kind"] == "quest":
            text = "%squest %s [%d]" % ("dungeon " if s.get("dungeon") else "",
                                         s["name"], s["level"])
            return text + (" in %s" % s["zone"] if with_zone and s.get("zone") else "")
        return source_text(s)

    def open_place(_event=None):
        """The place's details in the details panel, with
        every upgrade and quest listed."""
        p = place_rows.get(places_tab.tree.focus())
        who = picked_character()
        if not p or not who:
            return
        show_place_details(p, who)

    def show_place_details(p, who):
        text = detail_window(("place", who, p["label"]), p["label"],
                             lambda: show_place_details(p, who))
        if text is not None:
            rich_text(text, place_parts(p, who, 99, 999))

    def place_parts(p, who, per_slot, max_quests):
        parts = [(p["label"], "head"),
                 ("   %s, %s\n" % (p["type"], p["level_text"]), "dim")]
        mixed = p["kind"] == "route"
        # Each slot's upgrades here, best first; the best one per slot is
        # what Total gain adds up.
        by_slot = defaultdict(dict)
        for r, s in p.get("hits", []):
            seen = by_slot[r["slot_id"]].get(r["item"])
            if seen is None or (s.get("chance") or 0) > (seen[1].get("chance") or 0):
                by_slot[r["slot_id"]][r["item"]] = (r, s)
        parts.append(("\nUpgrades here (%d slot%s, %.1f points in total)\n"
                      % (len(by_slot), "" if len(by_slot) == 1 else "s", p["total"]),
                      "sub"))
        for sid in sorted(by_slot, key=lambda k: -max(r["gain"] for r, _ in
                                                       by_slot[k].values())):
            hits = sorted(by_slot[sid].values(), key=lambda h: -h[0]["gain"])
            for n, (r, s) in enumerate(hits[:per_slot]):
                slot = gearplan.SLOT_LABEL.get(sid, r["slot"]) if n == 0 else ""
                parts.append(("\t%s\t" % slot, ""))
                # Like the Upgrades list: the upgrade beside what's worn, stat by stat.
                row_iid = next((i for i, d in upgrade_details.items()
                                if d[0] is r or (d[0]["item"] == r["item"]
                                                 and d[0]["slot_id"] == r["slot_id"])), None)
                parts.append((item_name(r["item"]), "",
                              ("compare", row_iid) if row_iid else ("item", r["item"])))
                parts.append(("  +%.1f  " % r["gain"], "gain"))
                if s["kind"] == "quest" and s.get("id"):
                    parts.append(("%squest " % ("dungeon " if s.get("dungeon") else ""),
                                  "dim"))
                    parts.append((s["name"], "dim", ("quest", s["id"])))
                    parts.append((" [%d]%s\n" % (s["level"], " in %s" % s["zone"]
                                                 if mixed and s.get("zone") else ""),
                                  "dim"))
                else:
                    parts.append(("%s\n" % hit_where(s, mixed), "dim"))
            if len(hits) > per_slot:
                parts.append(("\t\tand %d more (click the place for all)\n"
                              % (len(hits) - per_slot), "dim"))
        # Quest XP still on offer in a questing zone.
        zones = []
        if p["kind"] == "zone":
            zones = [p["name"]]
        elif p["kind"] == "route":
            zones = p.get("zones") or []
        elif p["kind"] == "quest" and p["detail"].get("zone") \
                and not p["detail"].get("dungeon"):
            zones = [p["detail"]["zone"]]
        xp = zone_xp(who, compute=bool(zones)) if zones else None
        for zone in zones:
            z = (xp or {}).get(zone)
            if not z:
                continue
            parts.append(("\nQuest XP in %s: " % zone, "sub"))
            parts.append(("%s XP from %d quests, about %.1f levels\n"
                          % (format(z["xp"], ","), len(z["quests"]), z["levels"]), ""))
            rewards = {s.get("id") for r, s in p.get("hits", []) if s["kind"] == "quest"}
            top = sorted(z["quests"], key=lambda q: (-(q[0] in rewards),
                                                     -q[3]))[:max_quests]
            for qid, qname, qlevel, qxp in top:
                parts.append(("\t[%d]\t" % qlevel, ""))
                parts.append((qname, "", ("quest", qid)))
                parts.append(("  %s XP%s\n" % (format(qxp, ","),
                                               "  - gives an upgrade" if qid in rewards
                                               else ""), "dim"))
            if len(z["quests"]) > len(top):
                parts.append(("\t\t...and %d more (click the place for all)\n"
                              % (len(z["quests"]) - len(top)), "dim"))
        return parts

    places_tab.tree.bind("<Double-1>", open_place)
    places_tab.tree.bind("<Return>", open_place)

    zone_state = {"obj": None, "cache": {}, "tried": set(), "pace": None}

    def zone_pace():
        """How long quests took your characters (Questie's journeys), worked
        out once per load; None until the quest data is read."""
        if zone_state["pace"] is None and zone_state["obj"] is not None:
            try:
                zone_state["pace"] = zone_state["obj"].pace(journeys)
            except Exception:
                errlog.note()
                zone_state["pace"] = {"zones": {}, "quests": {}, "secs": 0, "count": 0}
        return zone_state["pace"]

    def quest_time(qid, zone, xp):
        """-> (minutes, shown text, XP/hr text) for one quest."""
        mins, how = gearplan.quest_minutes(zone_pace(), qid, zone)
        if mins is None:
            return None, "", ""
        text = ("%d min" % round(mins) if mins >= 1 else "<1 min")
        if how != "timed":
            text = "~" + text
        return mins, text, format(int(xp * 60 / mins), ",") if xp else ""

    def zone_xp(who, above=3, compute=True):
        """{zone name: zone} of quest XP still on offer for `who`, or None
        when the quest data isn't loaded yet (compute=False) or missing."""
        row = by_name.get(who)
        if not row or not gearplan:
            return None
        if zone_state["obj"] is None:
            if not compute or planner["obj"] is None:
                return None
            try:
                zone_state["obj"] = gearplan.ZoneXP(sv_dir, db=planner["obj"].db,
                                                    zones=planner["obj"].zones, notes=quest_book)
            except Exception:
                errlog.note()
                return None
        plan = planner["obj"]
        done = plan.completed.get(who, set()) if plan else set()
        key = (who, row["level"], row.get("xp") or 0, above, len(done))
        if key not in zone_state["cache"]:
            if not compute:
                return None
            found = zone_state["obj"].for_character(
                row["class"], row["race"], row["level"], row.get("xp") or 0, done,
                above=above)
            skip = plan.instance_zones if plan else set()
            zone_state["cache"][key] = {z["zone"]: z for z in found
                                        if gearplan._place_key(z["zone"]) not in skip}
        return zone_state["cache"][key]

    def add_crafted(found, plan, itemdb, level, ahead):
        """Gear your characters can make: recipes they are known to have
        learn, plus (from Skillet's recipe list) recipes for professions they
        have but haven't learned yet, with the skill needed."""
        if planner.get("catalog") is None:
            planner["catalog"] = gearplan.crafted_catalog(sv_dir)
        catalog = planner["catalog"]

        def usable(item_id):
            info = plan.db.item(item_id) or {}
            if info and info.get("class") not in (2, 4):
                return False
            if not info and not (itemdb and item_id in itemdb):
                return False
            req = info.get("req_level") or 0
            return not (req > level + ahead or (req and req < level - 6))

        known = set()
        for maker, profs in recipes.items():
            for prof, entry in profs.items():
                for recipe in entry.get("recipes") or []:
                    item_id = recipe.get("item")
                    if not item_id or not usable(item_id):
                        continue
                    known.add((item_id, prof))
                    skill = min([k for p, k in catalog.get(item_id, []) if p == prof] or [0])
                    found[item_id].append({"kind": "crafted", "prof": prof, "who": maker,
                                           "known": True, "skill": skill,
                                           "name": "%s (%s)" % (prof, maker)})
        # Who has each profession, best skill first.
        holders = defaultdict(list)
        for maker, entry in prof_rows.items():
            for prof, value in entry.items():
                rank = value[0] if isinstance(value, (tuple, list)) else value
                holders[prof].append((rank or 0, maker))
        for item_id, options in catalog.items():
            for prof, skill in options:
                if (item_id, prof) in known or not holders.get(prof):
                    continue
                if not usable(item_id):
                    continue
                have, maker = max(holders[prof])
                if skill > have + 75:
                    continue                  # too far off to be worth planning for
                found[item_id].append({"kind": "crafted", "prof": prof, "who": maker,
                                       "known": False, "skill": skill, "have": have,
                                       "name": "%s (%s) - to learn" % (prof, maker)})

    def find_upgrades(who=None):
        who = who or picked_character()
        row = by_name.get(who)
        if not who or not row or not gearplan or not wowhead:
            return
        if fetching["busy"]:
            upgrade_note.configure(text="A Wowhead fetch is already running - try again "
                                        "when it finishes.")
            return
        role = role_for(who, row["class"])
        role2 = role2_for(who, row["class"])
        prefs = preferences(who)
        owner = char_key(who)
        ahead = levels_ahead()
        fetching["busy"] = True
        upgrade_button.state(["disabled"])
        gear = equipment.get(who, {}).get("slots", {})
        worn = {sid: item["item_id"] for sid, item in gear.items()}
        worn_links = {sid: item.get("link") for sid, item in gear.items()}

        def say(text):
            root.after(0, lambda: upgrade_note.configure(text=text))

        def work():
            try:
                if planner["obj"] is None:
                    say("Reading AtlasLoot and Questie data...")
                    planner["obj"] = new_quest_planner()
                plan = planner["obj"]
                if planner.get("itemdb") is None:
                    say("Checking the foreverbuilds item database...")
                    status = gearplan.update_item_db(HERE)
                    try:
                        planner["itemdb"] = gearplan.ItemDB(HERE)
                        planner["itemdb_note"] = "" if status in ("fresh", "updated") \
                            else " (item database not refreshed: %s)" % status
                    except (OSError, ValueError):
                        planner["itemdb"] = False      # not downloaded: Wowhead only
                        planner["itemdb_note"] = " (no item database: %s)" % status
                itemdb = planner["itemdb"] or None
                found = plan.candidates(who, row["class"], row["race"], row["level"],
                                        ahead=ahead)
                add_crafted(found, plan, itemdb, row["level"], ahead)
                ids = list(found) + list(worn.values())

                def progress(done, total, item_id):
                    say("Fetching item stats from Wowhead: %d of %d..." % (done, total))
                wowhead.prime(ids, progress=progress, with_icons=False)
                cache = wowhead.load_cache()
                tips = {i: (cache.get(str(i)) or {}).get("lines") for i in ids}
                rows, places, _ = plan.upgrades(row["class"], row["level"], role,
                                                worn, tips, found, ahead=ahead,
                                                itemdb=itemdb, links=worn_links, prefs=prefs)
                second = None
                if role2:
                    second = plan.upgrades(row["class"], row["level"], role2,
                                           worn, tips, found, ahead=ahead,
                                           itemdb=itemdb, links=worn_links, prefs=prefs)[:2]
                missing = sum(1 for i in ids if not tips.get(i) and
                              not (itemdb and i in itemdb))
            except Exception as err:          # missing addon, bad file, no network
                errlog.note()
                root.after(0, lambda e=err: finish(None, e))
                return
            root.after(0, lambda: finish((rows, places, missing, second), None))

        def finish(result, err):
            fetching["busy"] = False
            root.after(0, drain_fetch_queue)
            upgrade_button.state(["!disabled"])
            zone_button.state(["!disabled"])
            if err is not None and zone_picked() == who:
                zone_note.configure(text="Could not check upgrades: %s" % err)
            if err is not None:
                upgrade_note.configure(text="Could not check upgrades: %s" % err)
                for hook in list(upgrade_hooks):
                    hook(who)
                return
            if who not in by_name or owner != char_key(who) or prefs != preferences(who):
                if who in by_name:
                    find_upgrades(who)
                return
            rows, places, missing, second = result
            art["cache"] = wowhead.load_cache()
            for key, entry in art["cache"].items():
                if isinstance(entry, dict) and entry.get("name") and not item_names.get(int(key)):
                    item_names[int(key)] = entry["name"]
            if planner.get("itemdb"):
                for r in rows:
                    if not item_names.get(r["item"]):
                        item_names[r["item"]] = planner["itemdb"].name(r["item"]) or ""
            stamp = dt.datetime.now().strftime("%H:%M")
            if missing:
                stamp += " (%d items had no stats and were skipped)" % missing
            stamp += planner.get("itemdb_note", "")
            if planner.get("obj") and "AtlasLoot" in planner["obj"].missing:
                stamp += " (AtlasLoot not found: dungeon drops left out)"
            planner["results"][(who, role, ahead)] = (rows, places, stamp)
            if second:
                planner["results"][(who, role2, ahead)] = (second[0], second[1], stamp)
            if picked_character() == who:
                show_upgrades(who)
            if zone_picked() == who:
                show_zones(who)
            for hook in list(upgrade_hooks):
                hook(who)

        threading.Thread(target=work, daemon=True).start()

    def levels_ahead():
        try:
            return max(0, min(15, int(ahead_var.get())))
        except (tk.TclError, ValueError):
            return 5

    def rescore_if_checked(who):
        """Re-run straight away when this character was already checked:
        the items are cached, so it is only a re-score."""
        if (who, role_var.get(), levels_ahead()) not in planner["results"] and any(
                k[0] == who for k in planner["results"]):
            find_upgrades()

    def on_role(_event=None):
        who = picked_character()
        if who:
            save_role(who, role_var.get())
            show_upgrades(who)
            rescore_if_checked(who)

    def on_role2(_event=None):
        who = picked_character()
        if not who:
            return
        save_role(who, role2_var.get(), second=True)
        show_upgrades(who)
        role2 = role2_for(who, by_name[who]["class"])
        if role2 and (who, role2, levels_ahead()) not in planner["results"] and any(
                k[0] == who for k in planner["results"]):
            find_upgrades()

    def on_slot_or_levels(_event=None):
        who = picked_character()
        if who:
            show_upgrades(who)
            rescore_if_checked(who)

    role_pick.bind("<<ComboboxSelected>>", on_role)
    role2_pick.bind("<<ComboboxSelected>>", on_role2)
    slot_pick.bind("<<ComboboxSelected>>", on_slot_or_levels)
    source_pick.bind("<<ComboboxSelected>>",
                     lambda _e=None: picked_character() and show_upgrades(picked_character()))
    ahead_pick.configure(command=on_slot_or_levels)
    ahead_pick.bind("<Return>", on_slot_or_levels)
    upgrade_button.configure(command=lambda: find_upgrades())

    # ---- Zones: where the quest XP is ---------------------------------------
    # Like the Zone Finder addon: each zone ranked by the XP of the quests a
    # character can still do there, up to a few levels above them (follow-ups
    # in a chain count too), plus the quest rewards that beat their gear.
    zone_frame = ttk.Frame(notebook)
    notebook.add(zone_frame, text="Zones")
    zone_chooser = tk.Listbox(zone_frame, width=18, exportselection=False,
                              activestyle="none")
    zone_chooser.pack(side="left", fill="y", padx=(0, 10), pady=4)
    zone_box = ttk.Frame(zone_frame)
    zone_box.pack(side="left", fill="both", expand=True)
    zone_bar = ttk.Frame(zone_box)
    zone_bar.pack(side="top", fill="x", pady=(4, 2))
    ttk.Label(zone_bar, text="Quests up to").pack(side="left")
    above_var = tk.IntVar(value=3)
    above_pick = ttk.Spinbox(zone_bar, from_=0, to=8, width=3, textvariable=above_var)
    above_pick.pack(side="left", padx=6)
    ttk.Label(zone_bar, text="levels above the character").pack(side="left")
    zone_button = ttk.Button(zone_bar, text="Check upgrades")
    zone_button.pack(side="left", padx=(14, 0))
    quest_log_button = ttk.Button(zone_bar, text="Quest log", command=lambda: (
        nav["stack"].clear(), open_character(zone_picked(), show_log=True) if zone_picked() else None))
    quest_log_button.pack(side="left", padx=(6, 0))
    next_button = ttk.Button(zone_bar, text="What next?", command=lambda: (
        nav["stack"].clear(), open_next(zone_picked()) if zone_picked() else None))
    next_button.pack(side="left", padx=(6, 0))
    ttk.Button(zone_bar, text="Outdoor map", command=lambda: open_selected_zone()).pack(side="left")
    ttk.Button(zone_bar, text="World map", command=lambda: open_world(who=zone_picked())).pack(side="left")
    wrap_zones = widgets.wrap_controls(zone_bar, 3, 1, 1, 1, 1, 1)
    zone_note = ttk.Label(zone_box, anchor="w", padding=(2, 4), justify="left")
    zone_note.pack(side="top", fill="x")
    zone_note.bind("<Configure>", lambda e: zone_note.configure(
        wraplength=max(200, e.width - 12)))
    hearth_line = ttk.Frame(zone_box)
    hearth_line.pack(side="top", fill="x")
    hearth_map = ttk.Button(hearth_line, text="Map")
    hearth_note = ttk.Label(hearth_line, anchor="w", padding=(2, 3), justify="left")
    hearth_note.pack(side="left", fill="x", expand=True)
    hearth_note.bind("<Configure>", lambda e: hearth_note.configure(wraplength=max(160, e.width - 12)))
    hearth_cache = {}

    def show_hearth(who, row):
        import hearth
        zx = zone_state["obj"]
        plan = planner["obj"]

        def display(result):
            hearth_map.pack_forget()
            if isinstance(result, str):
                hearth_note.configure(text=result)
                return
            text, zone, pin = result
            hearth_note.configure(text=text)
            hearth_map.configure(command=partial(open_outdoor, zone, who=who, stop=pin))
            hearth_map.pack(side="right", before=hearth_note, padx=4)

        if who in hearth_cache:
            display(hearth_cache[who])
            return
        loading = "Comparing inns near the most remaining quest XP…"
        hearth_cache[who] = loading
        display(loading)
        done = plan.completed.get(who, set())
        log = quest_logs.get(who, set())
        finished = {i for i, state in (quest_progress.get(who) or {}).items() if state == 1}
        context = log, prof_rows.get(who), reps.get(who), row.get("known_spells"), factions
        journey = quest_journey(zx, row, who)

        def publish(result):
            if zone_state["obj"] is zx:
                hearth_cache[who] = result
                if focus["zones"] == who:
                    display(result)

        def work():
            result = "Recommended hearth unavailable · no mapped quest XP within two levels."
            try:
                hub = hearth.richest(zx.route_view(*context), row, done, log, finished)
                if hub:
                    result = hearth.recommend(hub, journey, plan) or "No reachable friendly inn found."
            except Exception:
                errlog.note()
                result = "Unable to compare inns."
            root.after(0, publish, result)

        threading.Thread(target=work, daemon=True).start()

    zone_split = ttk.PanedWindow(zone_box, orient="vertical")
    remember_split("zones", zone_split)
    zone_split.pack(side="top", fill="both", expand=True)
    zone_tab = Table("Zones", ("Zone", "Quest levels", "Quests", "Quest XP",
                               "Levels' worth", "Hours", "XP/hr", "Upgrades",
                               "Upgrade gain"),
                     (150, 90, 60, 80, 100, 60, 70, 80, 100),
                     {"Quests", "Quest XP", "Levels' worth", "Hours", "XP/hr",
                      "Upgrades", "Upgrade gain"},
                     parent=zone_split)
    zone_quests = Table("Quests", ("Quest", "Level", "XP", "Time", "XP/hr", "Upgrade"),
                        (240, 50, 70, 70, 70, 260), {"Level", "XP", "Time", "XP/hr"},
                        parent=zone_split, stretch=("Quest", "Upgrade"))
    zone_split.add(zone_tab.frame, weight=3)
    zone_split.add(zone_quests.frame, weight=2)
    zone_tab.footer.pack_forget()
    zone_quests.footer.pack_forget()
    add_help(zone_frame, "What next?",
             "What next? plans the next couple of hours of questing as a route of "
             "stops. A stop is a group of quests close together in one zone: the ones "
             "already in the quest log, and ones the character can take now. Stops are "
             "picked for the most XP per hour: your own quest times (see Hours), "
             "travel from where the last stop ended (or where the character last "
             "handed in a quest), and a few minutes at each stop for hand-ins. Quests "
             "that lead on to more get extra credit, and so do quest rewards that beat "
             "the character's gear (after Check upgrades). Quests more than 2 levels "
             "above the character are marked harder and counted at half again the time. "
             "Click a quest for its details.")
    add_help(zone_frame, "Zones",
             "Quest XP is what the quests a character hasn't done (per Questie) are worth "
             "at their level now, the way Zone Finder works it out: full XP for quests at "
             "or above their level, less for lower ones. Dungeon quests, repeatable and "
             "profession quests, and the other faction's quests are left out. Upgrades "
             "are quest rewards there that beat what they wear, from Check upgrades (or "
             "Find upgrades on the Equipment tab).\n\n"
             "Hours is how long the zone's quests should take, from how long quests "
             "really took your characters (Questie notes when each quest is taken and "
             "handed in; breaks of 20 minutes or more don't count). XP/hr is the quest "
             "XP divided by that time, so it compares zones by pace rather than size. "
             "Quests none of your characters have done are counted at your average for "
             "that zone, or your average for any quest if you haven't quested there.")
    add_help(zone_frame, "Quests",
             "Click a zone to list its quests, and click a quest for its details "
             "(who gives it, objectives, rewards). If it is part of a chain, the details "
             "list every quest in it with where the character is up to (done, in the "
             "quest log, can take now, needs a level) and say what to do next: who to "
             "hand in to, or where to pick the chain up. Quests that need an earlier one in the "
             "chain are listed when that one is also within reach. Time is the usual "
             "time it took your characters (the middle of their times); \"~\" means "
             "nobody has done it yet, so it's your average for the zone.")
    zone_rows = {}                       # zone table row -> (zone, upgrades there)
    quest_rows = {}                      # quest list row -> questID

    def zone_picked():
        picked = zone_chooser.curselection()
        return zone_chooser.get(picked[0]) if picked else None

    def zone_above():
        try:
            return max(0, min(8, int(above_var.get())))
        except (tk.TclError, ValueError):
            return 3

    def zone_upgrades(who):
        """Upgrades from outdoor quests for `who`, per zone: ({zone: {"slots":
        {slot: best gain}, "quests": {questID: [(item, gain)]}}}, note)."""
        row = by_name.get(who)
        results = planner["results"]
        key = (who, role_for(who, row["class"]), levels_ahead())
        if key not in results:
            key = next((k for k in results if k[0] == who), None)
        if key is None:
            return None, ""
        rows, _places, stamp = results[key]
        out = {}
        for r in rows:
            if not r.get("best", True):
                continue
            for s in r["sources"]:
                if s["kind"] != "quest" or s.get("dungeon") or not s.get("zone"):
                    continue
                z = out.setdefault(s["zone"], {"slots": {}, "quests": defaultdict(list)})
                z["slots"][r["slot_id"]] = max(z["slots"].get(r["slot_id"], 0), r["gain"])
                z["quests"][s.get("id")].append((r["item"], r["gain"], s))
        return out, "Upgrades: quest rewards up to level %d for the %s role, checked %s." % (
            row["level"] + key[2], key[1], stamp)

    def show_zones(who=None):
        who = who or zone_picked()
        focus["zones"] = who
        hearth_note.configure(text="")
        hearth_map.pack_forget()
        zone_tab.clear()
        zone_quests.clear()
        zone_rows.clear()
        row = by_name.get(who)
        if not row or not gearplan:
            zone_note.configure(text="" if gearplan else
                                "Needs gearplan.py next to this script.")
            return
        if planner["obj"] is None or zone_state["obj"] is None:
            load_zone_data(who)
            return
        above = zone_above()
        try:
            xp = zone_xp(who, above) or {}
        except Exception as err:          # missing or unexpected Questie data
            errlog.note()
            zone_note.configure(text="Could not read Questie's quest data: %s" % err)
            return
        show_hearth(who, row)
        ups, up_note = zone_upgrades(who)
        names = set(xp) | set(ups or {})
        total = 0
        for name in names:
            z = xp.get(name) or {"zone": name, "xp": 0, "quests": [], "levels": 0}
            u = (ups or {}).get(name) or {"slots": {}, "quests": {}}
            if z["quests"]:
                lo, hi = z["lo"], z["hi"]
                levels = "%d-%d" % (lo, hi) if lo != hi else "%d" % lo
            else:
                lo, levels = 0, "-"
            gain = sum(u["slots"].values())
            total += z["xp"]
            mins = [quest_time(q[0], name, 0)[0] for q in z["quests"]]
            hours = sum(mins) / 60.0 if mins and None not in mins else 0
            rate = z["xp"] / hours if hours and z["xp"] else 0
            iid = zone_tab.add(
                (name, levels, len(z["quests"]) or "-",
                 format(z["xp"], ",") if z["xp"] else "-",
                 "%.1f" % z["levels"] if z["xp"] else "-",
                 "%.1f" % hours if hours else "",
                 format(int(rate), ",") if rate else "",
                 len(u["slots"]) or "", "%.1f" % gain if gain else ""),
                {"Zone": name.lower(), "Quest levels": lo, "Quests": len(z["quests"]),
                 "Quest XP": z["xp"], "Levels' worth": z["levels"],
                 "Hours": hours, "XP/hr": rate,
                 "Upgrades": len(u["slots"]), "Upgrade gain": gain})
            zone_rows[iid] = (z, u)
        zone_tab.descending["Quest XP"] = False
        zone_tab.sort("Quest XP")
        if row["level"] >= gearplan.MAX_LEVEL:
            note = "%s is level %d: quests give no XP at the level cap. " % (
                who, row["level"])
        else:
            note = ("%s, level %d (%.0f%% through it): quests up to level %d in %d zones, "
                    "%s XP in all. " % (who, row["level"], row["xp_pct"] or 0,
                                        row["level"] + above,
                                        sum(1 for z in xp.values() if z["xp"]),
                                        format(total, ",")))
        if ups is None and auto_var.get() and wowhead and who not in zone_state["tried"]:
            # Downloads are allowed: check upgrades straight away, once per
            # character, rather than wait for the button.
            zone_state["tried"].add(who)
            note += ("Checking which quest rewards beat %s's gear (the first time it "
                     "fetches item stats, a minute or two)..." % who)
            root.after(10, lambda: check_zone_upgrades(auto=True))
        elif ups is None:
            note += ("Press Check upgrades to add the quest rewards that beat %s's gear "
                     "(the first time it fetches item stats, a minute or two)." % who)
        else:
            note += up_note
        pace = zone_pace()
        if pace and pace["count"]:
            note += (" Hours and XP/hr come from %d quests your characters have done "
                     "(%.1f minutes each on average)." % (
                         pace["count"], pace["secs"] / pace["count"] / 60.0))
        zone_note.configure(text=note)
        first = zone_tab.tree.get_children("")
        if first:
            zone_tab.tree.selection_set(first[0])
            zone_tab.tree.focus(first[0])
            show_zone_quests()

    # One worker owns the CASC index. Poll on Tk so a late response never
    # touches a destroyed window or a drawer that has moved to another place.
    from concurrent.futures import ThreadPoolExecutor
    import gamemaps
    map_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ForeverMap")
    game_addons = companion.addons_dir(sv_dir)
    trainer_data = whatstraining.load(game_addons)

    def map_task(work, finished):
        """Serialise cache maintenance with picture reads and writes."""
        def run():
            try:
                return work()
            except Exception:
                errlog.note()
                return None

        future = map_worker.submit(run)

        def check():
            if future.done():
                finished(future.result())
            else:
                root.after(25, check)
        root.after(25, check)

    def request_map(work, finished):
        map_task(lambda: work(gamemaps.local(game_addons, HERE)), finished)

    import outdoor

    def up_to(continent, who):
        stack = nav["stack"]
        if len(stack) > 1 and stack[-2][0][:2] == ("world", continent):
            drawer_back()
        else:
            open_world(continent, who)

    def chart_characters(enabled):
        if "characters" not in enabled:
            return ()
        from pathlib import Path
        addons = Path(game_addons) if game_addons else None
        om = travel.OpenMap(addons)
        pins = []
        for name in visible():
            row = by_name[name]

            def estimate():
                place = where_is(name)
                if place:
                    zone, x, y = place[:3]
                    mid = outdoor.zone_id(planner["obj"].zones.get(zone))
                    if mid and x is not None and y is not None:
                        return travel.to_world(mid, x / 100, y / 100)
                return om.find(row["zone"]) or om.find(row.get("parent_zone") or row.get("bind"))

            def entrance(instance):
                doors = outdoor.entrances(the_journal(), addons, instance)
                if doors:
                    mid, (x, y, _), _source = doors[0]
                    return travel.to_world(mid, x, y)
                origin = recorded_origin(name)
                if origin:
                    zone, x, y = origin[0]
                    mid = outdoor.zone_id(planner["obj"].zones.get(zone))
                    return travel.to_world(mid, x / 100, y / 100)
                return next((spot for title, spot, *_ in om.instances
                             if journal.same_place(title, instance)), None)

            pin = maplayers.character(name, row, positions.get(name), entrance, estimate)
            if pin:
                pins.append(pin)
        return tuple(pins)

    def map_bar(parent, action):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=2)
        button = ttk.Button(bar, text="Large map", width=0, command=action)
        button.pack(side="left")
        label = ttk.Label(bar, text="", foreground=theme.GOLD, width=14, anchor="e")
        label.pack(side="right")
        label.button = button
        return label

    def floor_bar_controls(parent, canvas):
        def enlarge():
            image = canvas.floor_image
            if image is None or not canvas.floor_box:
                return
            hide_tip()
            scene = mapview.floor_scene(canvas, canvas.floor_box)
            mapview.LargeMap(root, canvas.floor_title, lambda done: done((image, (0, 0, 1, 1))),
                             scene, "Floor %")

        canvas.floor_box = canvas.floor_image = None
        canvas.coords_label = map_bar(parent, enlarge)
        canvas.coords_label.button.state(["disabled"])
        mapview.track(canvas, canvas.coords_label,
                      lambda x, y: mapview.coordinates(x, y, canvas.floor_box))

    def map_controls(parent, kind, redraw, resources=None):
        button = ttk.Menubutton(parent, text="Layers")
        menu = tk.Menu(button, tearoff=False)
        button.configure(menu=menu)
        options = button.options = {}

        def toggle(key):
            value = options[key].get()
            maplayers.set_layer(settings, kind, key, value)
            if kind == "instance" and key == "route" and not value:
                dj_edit.set(False)
            persist_settings()
            redraw()

        def sync():
            enabled = maplayers.layers(settings, kind)
            for key, var in options.items():
                var.set(key in enabled)

        def filter_menu():
            sub = tk.Menu(menu, tearoff=False)
            button.filters = {}

            def apply(auto=False):
                selected = None if auto else [k for k, var in button.filters.items() if var.get()]
                gathering.choose(settings, kind, selected)
                maplayers.set_layer(settings, kind, "gathering", True)
                persist_settings()
                redraw()

            for k in gathering.available(loaded.get("gathering", {})):
                var = button.filters[k] = tk.BooleanVar(master=button, value=k in resources)
                sub.add_checkbutton(label=gathering.FILTERS[k], variable=var, command=apply)
            sub.add_separator()
            sub.add_command(label="Use character professions", command=lambda: apply(True))
            menu.add_cascade(label="    Gathering types", menu=sub)

        menu.configure(postcommand=sync)
        for key in maplayers.KINDS[kind]:
            options[key] = tk.BooleanVar(master=button)
            menu.add_checkbutton(label=maplayers.LABELS[key], variable=options[key],
                                 command=lambda k=key: toggle(k))
            if key == "gathering" and resources is not None:
                filter_menu()
        sync()
        button.pack(anchor="w", pady=2)

    def open_world(continent=None, who=None):
        import worldmap
        players = [EVERYONE] + visible()
        who = who if who in players else EVERYONE
        title = worldmap.NAMES.get(continent, "World map")
        stack = nav["stack"]
        if stack and stack[-1][0][:2] == ("world", continent):
            stack.pop()  # changing player or rechecking the level cap replaces this page
        text = detail_window(("world", continent, who), title, lambda: open_world(continent, who))
        if text is None:
            return
        owner = stack[-1]
        style = map_style()
        above = zone_above()
        row = dict(by_name.get(who) or {})
        saved_nodes = loaded.get("gathering", {})
        kinds = gathering.selection(settings, "world", prof_rows.get(who), gathering.available(saved_nodes))
        enabled = maplayers.layers(settings, "world", kinds)
        pins = chart_characters(enabled)
        cache = zone_state.setdefault("atlas", {})  # replaced on account refresh
        heading = [(title, "head")]
        if continent is not None:
            heading.append(("   ↑ World map", "link", ("call", lambda: up_to(None, who))))
        heading.append(("\n", None))
        rich_text(text, heading + [("Drawing map…", "dim")])
        text.update_idletasks()
        width = min(600, max(260, text.winfo_width() - 35))

        def active():
            return nav["open"] and stack and stack[-1] is owner

        def work():
            if "reader" not in cache:
                cache["reader"] = worldmap.Atlas(sv_dir, game_addons, completed=loaded.get("completed"))
            atlas = cache["reader"]
            zones = atlas.zones(who, row, above)
            if "gathering" in enabled:
                from dataclasses import replace
                zones = {mid: replace(z, skills=gathering.ranges(mid, saved_nodes, short=True, kinds=kinds))
                         for mid, z in zones.items()}
            art = None
            if style == "game" and game_addons:
                try:
                    art = gamemaps.local(game_addons, HERE).continent
                except Exception:
                    errlog.note()
            recorded = atlas.plan and who in atlas.plan.completed
            return worldmap.render(atlas, continent, zones, width, style, art, pins, enabled), zones, recorded

        def choose(target):
            if not active() or not target:
                return
            kind, value = target
            if kind == "character":
                choose_character(value.name, follow=False)
                select_row(chars_tab, value.name)
                open_world(continent, value.name)
            elif kind == "continent":
                open_world(value, who)
            elif kind == "zone":
                open_outdoor(zone=outdoor.ZONES[value][0], who=who)
            elif len(value) == 1:
                open_dungeon_named(*value[0])
            else:
                # Shared entrances (including wings) have individual links below.
                start = door_lines[tuple(value)]
                text.tag_remove("door_choice", "1.0", "end")
                text.tag_add("door_choice", start, f"{start} + {len(value)} lines")
                text.yview(start)

        def change(_event):
            if active():
                chosen = player.get()
                if mode.get().lower() != style:
                    set_map_style(mode.get().lower())
                if continent is not None and len(stack) > 1 and stack[-2][0][:2] == ("world", None):
                    stack[-2] = (("world", None, chosen), "World map", lambda: open_world(None, chosen))
                open_world(continent, chosen)

        door_lines = {}

        def show(result):
            if not active():
                return
            if not result:
                rich_text(text, heading + [("Could not draw this map. Try Clean in Settings.", "dim")])
                return
            from PIL import ImageTk
            nonlocal player, mode
            page, zones, recorded = result
            personal = row and any(z.count is not None for z in zones.values())
            parts = heading + [("\n", None)]  # character and style
            if page.style != style:
                note = "partly available" if page.style == "mixed" else "unavailable"
                parts.append((f"{style.title()} {note} · using Clean where needed\n", "dim"))
            if personal:
                for status, colour in worldmap.COLOURS.items():
                    if status != "All":
                        text.tag_configure(status, foreground=colour)
                        parts.append((status + "   ", status))
                parts.append(("\n", None))
            elif row:
                parts.append(("Quest data unavailable · estimated ranges only\n", "dim"))
            if personal and not recorded:
                parts.append(("No completion history · counts assume none done\n", "dim"))
            parts.append(("Estimated levels · recommended quest range\n", "sub"))
            if "gathering" in enabled:
                parts.append(("VoidGather · H Herbalism · M Mining · required skills\n", "dim"))
            image_line = 1 + sum(p[0].count("\n") for p in parts)
            parts.append(("\n", None))
            if continent is None:
                island = zones[2521]
                atlas_links[image_line + 1] = lambda: choose(("zone", island.mid))
                parts.extend([(island.details(), "atlas"), ("\n", None)])
                parts.append(("Choose a continent or open the island directly.\n", None))
                if personal:
                    parts.append(("\nIn range", "In range"))
                    parts.append((" covers your level. ", None))
                    parts.extend([("Can do", "Can do"), (" means you can earn quest XP outside "
                                  "the estimated range.\n", None), ("Too high", "Too high"),
                                  (" starts above your quest limit. ", None), ("No XP", "No XP"),
                                  (" means no eligible XP within that limit.\n", None)])
            else:
                parts.extend([("◆ Dungeon   ", "dungeon_door"), ("◆ Raid   ", "raid_door"),
                              ("Numbered doors offer a choice.\n", "dim")])
                text.tag_configure("dungeon_door", foreground="#cf99ff")
                text.tag_configure("raid_door", foreground="#ffbd4a")
                parts.append(("Full estimates appear below. City and Sparse have no recommendation.\n", "dim"))
                if personal:
                    parts.append((f"Remaining quests up to level {row['level'] + above} "
                                  f"({who} + {above}). Grey means no XP in this window.\n", "dim"))
                line = 1 + sum(p[0].count("\n") for p in parts)
                for z in sorted(zones.values(), key=lambda z: z.name):
                    if outdoor.ZONES[z.mid][1][0] == continent:
                        atlas_links[line] = lambda mid=z.mid: choose(("zone", mid))
                        parts.extend([(z.details(), "atlas"),
                                      ("  " + z.status if personal else "", z.status), ("\n", None)])
                        line += 1
                        for area, parent in outdoor.PARENT_MAPS.items():
                            if z.mid == parent:
                                atlas_links[line] = lambda name=area: open_outdoor(zone=name, who=who)
                                parts.append((f"   ↳ {area} · parent map\n", "atlas"))
                                line += 1
                if page.markers:
                    parts.append(("\nEntrances\n", "sub"))
                    line += 2
                for _, _, doors in page.markers:
                    door_lines[tuple(doors)] = f"{line}.0"
                    for name, raid in doors:
                        atlas_links[line] = lambda n=name, r=raid: open_dungeon_named(n, r)
                        parts.extend([("◆ ", "raid_door" if raid else "dungeon_door"),
                                      (name + "\n", "atlas")])
                        line += 1
                    parts.append(("\n", None))
                    line += 1

            rich_text(text, parts)
            text.configure(state="normal")
            text.tag_remove("hang", "1.0", "end")
            bar = ttk.Frame(text)
            player = ttk.Combobox(bar, width=18, values=players, state="readonly")
            player.set(who)
            player.pack(side="left", padx=(0, 6))
            mode = ttk.Combobox(bar, width=9, values=("Clean", "Terrain", "Game"), state="readonly")
            mode.set(style.title())
            mode.pack(side="left")
            if row:
                ttk.Label(bar, text=f"  Level {row['level']}").pack(side="left")
            for picker in (player, mode):
                picker.bind("<<ComboboxSelected>>", change)
            text.window_create("2.0", window=bar, pady=3)
            panel = tk.Frame(text, bg=text.cget("bg"))
            atlas_widgets.extend((bar, panel))
            photo = ImageTk.PhotoImage(page.image, master=text)
            picture = tk.Label(panel, image=photo, bd=0, highlightthickness=0)
            picture.photo = photo
            hint = "Choose a continent" if continent is None else "Choose a zone or ◆ entrance"
            info = tk.Label(panel, text=hint, anchor="w", bg=text.cget("bg"), fg=text.cget("fg"))
            info.place(x=0, y=0, relwidth=1)
            picture.pack(pady=(info.winfo_reqheight(), 0))

            def hover(event):
                target = page.hit(event.x, event.y)
                message = hint
                if target:
                    kind, value = target
                    if kind == "character":
                        message = value.hint()
                    elif kind == "continent":
                        message = worldmap.NAMES[value]
                    elif kind == "zone":
                        message = zones[value].details()
                    else:
                        message = " / ".join(n for n, raid in value)
                picture.configure(cursor="hand2" if target else "arrow")
                info.configure(text=message)

            picture.bind("<Motion>", hover)
            picture.bind("<Leave>", lambda e: info.configure(text=hint))
            picture.bind("<Button-1>", lambda e: choose(page.hit(e.x, e.y)))
            picture.bind("<MouseWheel>", lambda e: text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
            map_controls(panel, "world", lambda: open_world(continent, who), kinds)
            text.window_create(f"{image_line}.0", window=panel)
            text.configure(state="disabled")
            text.yview_moveto(0)

        player = mode = None
        map_task(work, show)

    def open_outdoor(zone=None, instance=None, who=None, pick=None, *, follow=None, stop=None):
        from pathlib import Path
        import travel
        addons = Path(game_addons) if game_addons else None
        title = instance or zone
        if not title:
            return
        if instance:
            who = who or dj_who.get() or None
            if who not in by_name:
                who = None
        map_key = ("outdoor", zone, instance, who, pick)
        if stop:
            map_key += (stop[3] if len(stop) > 3 else "quest", *stop[:2])
        if follow:
            map_key += (follow,)
            previous = map_follow.top(follow)
            if previous and previous[0] != map_key:
                nav["stack"].pop()  # the whole list visit occupies one Back step
        suffix = " — entrance map" if instance else " — outdoor map"
        text = detail_window(map_key, title + suffix,
                             lambda: open_outdoor(zone, instance, who, pick, follow=follow, stop=stop))
        if text is None:
            return
        key = nav["stack"][-1]
        text.update_idletasks()
        width = min(720, max(240, text.winfo_width() - 35))
        preference = (notes().get(instance) or {}).get("entrance_source") if instance else None

        def active():
            return nav["open"] and nav["stack"] and nav["stack"][-1] is key

        def display(body, available, selected="outdoor"):
            """Insert the source choice once, below the title, on the Tk thread."""
            rich_text(text, body)
            if not available:
                return
            options = journal.ENTRANCE_SOURCES
            picker = ttk.Combobox(text, state="readonly", width=18,
                                  values=[label for _, label in options])
            picker.current(next(i for i, (value, _) in enumerate(options) if value == selected))

            def switch(_event):
                if not active():
                    return
                source = options[picker.current()][0]
                if source == selected and source == (preference or "outdoor"):
                    return
                journal.set_entrance_source(note_entry(instance), source)
                save_notes_soon()
                nav["stack"].pop()
                open_outdoor(zone, instance, who, pick, follow=follow)

            picker.bind("<<ComboboxSelected>>", switch)
            atlas_widgets.append(picker)
            text.configure(state="normal")
            text.insert("2.0", "Map source  \n")
            text.window_create("2.end", window=picker, pady=4)
            text.configure(state="disabled")

        def ready(result):
            if not active():
                return
            available, sheet = result or (False, None)
            if sheet:
                from PIL import ImageTk
                image, legend = sheet
                body = [(instance + "\n", "head"), (journal.ATLAS_CREDIT + "\n", "dim"),
                        ("\n", None), ("Entrance legend\n", "sub")]
                for label, name in legend:
                    body.extend([((str(label) if label else "·") + "   ", "sub"), (name + "\n", None)])
                display(body, True, "atlas")
                text.tag_remove("hang", "1.0", "end")
                text.outdoor_photo = ImageTk.PhotoImage(image, master=text)
                text.configure(state="normal")
                panel = ttk.Frame(text)
                atlas_widgets.append(panel)
                picture = tk.Label(panel, image=text.outdoor_photo, bd=0, highlightthickness=0)
                picture.pack()

                def load(done):
                    def original():
                        found = journal.atlas_maps(instance, entrance=True)[0]
                        return journal.open_floor(journal.atlas_floor(*found))
                    map_task(original, lambda img: done((img, (0, 0, 1, 1)) if img else None))

                coords = map_bar(panel, lambda: mapview.LargeMap(root, instance, load, unit="Diagram %"))
                mapview.track(picture, coords, lambda x, y: mapview.coordinates(
                    x, y, (0, 0, image.width, image.height)))
                text.window_create("4.0", window=panel)
                text.configure(state="disabled")
                text.yview_moveto(0)
                return
            # Snapshot account state before computing positions on the worker.
            row = traveller(who, by_name.get(who) or {})
            note_spot = stop and len(stop) > 4 and stop[4] == "Quest notes"
            route_to = who and (instance or note_spot)
            start = journey_position(who) if route_to else None
            j = the_journal() if instance else None
            # Whose flight points to show: the instance's character, else the
            # one picked in the Zones tab.
            fp_who = who if who in by_name else (current_character() or zone_picked())
            fp_row = dict(by_name.get(fp_who) or {})

            def prepare():
                om = travel.OpenMap(addons)
                found = outdoor.entrances(j, addons, instance) if instance else []
                index = pick
                origin = journey_start(om, row, start) if route_to else (None, "")
                known = known_fp(om, fp_who)
                if index is None and len(found) > 1 and who:
                    index = quickest_entrance(om, addons, row, origin[0], found, known)
                index = index if index is not None and 0 <= index < len(found) else 0
                mid, spot, source = found[index] if found else (outdoor.zone_id(zone), None, "")
                others = [(i, f) for i, f in enumerate(found) if i != index]
                goal = travel.to_world(mid, spot[0], spot[1]) if spot else None
                directions = []
                journey, side = None, 3
                if stop and mid:
                    x, y, journey = stop[:3]
                    spot = (x / 100, y / 100, stop[3] if len(stop) > 3 else "Quest stop")
                    goal = travel.to_world(mid, spot[0], spot[1])
                    side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
                    if note_spot and who and om and goal:
                        journey, side = outdoor_journey(om, addons, who, goal, spot[2],
                                                        directions, row, origin)
                    elif journey:
                        dest = spot[2] if len(stop) > 3 else zone
                        directions = [(line + "\n", "directions")
                                      for line in travel.describe(om, journey, dest)]
                elif goal and who and om:
                    try:
                        journey, side = outdoor_journey(om, addons, who, goal, instance,
                                                        directions, row, origin)
                    except Exception:
                        errlog.note()
                elif goal and not om:
                    directions.append(("Flight points and boats are missing (data/openmap).\n", None))
                elif goal:
                    directions.append(("\nChoose a character in the Character list for directions.\n",
                                       "dim"))
                if side == 3 and known is not None and fp_row:
                    side = 2 if fp_row.get("race") in gearplan.HORDE_RACES else 1
                return (om, mid, spot, source, others, goal, directions, journey, side, index,
                        known, fp_who)

            def prepared(data):
                if not active():
                    return
                if not data:
                    display([(title + "\n", "head"), ("Outdoor map unavailable.\n", "dim")], available)
                    return
                show_outdoor(text, zone, instance, who, follow, addons, width, active,
                             lambda body: display(body, available), preference == "atlas", data, stop)

            map_task(prepare, prepared)

        def lookup():
            found = journal.atlas_maps(instance, entrance=True)
            if journal.entrance_source({"entrance_source": preference}, found) == "atlas":
                return True, journal.entrance_sheet(found[0], width)
            return bool(found), None

        rich_text(text, [(title + "\n", "head"), ("Loading map…", "dim")])
        if instance:
            map_task(lookup, ready)
        else:
            ready(None)

    def show_outdoor(text, zone, instance, who, follow, addons, width, active,
                     display, unavailable, data, stop=None):
        import travel
        (om, map_id, spot, source, others, goal, directions, journey, side, pick,
         known, fp_who) = data
        zone_name = outdoor.ZONES.get(map_id, (zone or instance, None))[0]
        parent = zone if zone in outdoor.PARENT_MAPS else None
        parts = [(parent or zone_name, "head")]
        if map_id in outdoor.ZONES:
            continent = outdoor.ZONES[map_id][1][0]
            import worldmap
            if continent not in worldmap.NAMES:
                continent = None
            parts.append(("   ↑ " + worldmap.NAMES.get(continent, "World map"), "link",
                          ("call", lambda: up_to(continent, who or zone_picked()))))
        parts.append(("\n", None))
        if unavailable:
            parts.append(("Atlas entrance unavailable. Showing the outdoor view.\n", "dim"))
        if parent:
            parts.append((f"Showing {zone_name}. This quest area has no separate map.\n", "dim"))
        elif map_id not in outdoor.ZONES and (zone or spot):
            parts.append(("No outdoor map available for this location.\n", "dim"))
        if stop and spot:
            parts.append(("%s • %.1f, %.1f (approximate approach)\n" %
                          (spot[2], *stop[:2]), "dim"))
            if len(stop) > 3:
                credit = stop[4] if len(stop) > 4 else "Class trainer  ·  " + voidquest.CREDIT
                parts.append((credit + "\n", "dim"))
        elif spot:
            parts.append(("%s entrance • %.1f, %.1f (%s)\n" %
                          (instance, spot[0] * 100, spot[1] * 100, source), None))
        elif instance:
            parts.append(("No outdoor entrance coordinates found for this instance.\n", None))
        for i, (other_map, other_spot, other_source) in others:
            parts.append(("Also: %s %.1f, %.1f (%s)  " % (
                outdoor.ZONES.get(other_map, ("?",))[0], other_spot[0] * 100, other_spot[1] * 100,
                other_source), "dim"))
            parts.append(("show this one\n", "link", ("call", lambda i=i: (
                nav["stack"].pop() if nav["stack"] else None,
                open_outdoor(zone, instance, who, i, follow=follow)))))
        parts.extend(directions)
        if map_id in outdoor.ZONES:
            parts.append(("Open interactive world map\n", "link", ("url", outdoor.web_map(map_id, spot))))
        style = map_style()

        saved = loaded.get("gathering", {})
        skills = prof_rows.get(fp_who) if fp_who in by_name else None
        kinds = gathering.selection(settings, "outdoor", skills, gathering.available(saved))
        enabled = maplayers.layers(settings, "outdoor", kinds)
        pins = chart_characters(enabled)
        features = maplayers.notes(quest_book, map_id) if "notes" in enabled else ()
        if "gathering" in enabled:
            nodes = tuple(gathering.features(map_id, saved, skills, kinds))
            features += nodes
            span = gathering.ranges(map_id, saved, kinds=kinds)
            labels = ", ".join(label for key, label in gathering.FILTERS.items() if key in kinds)
            parts.append(((labels or "No types selected") + "\n", "dim"))
            parts.append((f"VoidGather · {len(nodes)} spots · {span or 'no known requirements'}\n", "sub"))
            if nodes:
                parts.append(((fp_who if fp_who in by_name else "No character") + "   ", None))
                for key, label in (("red", "too low"), ("orange", "orange"), ("yellow", "yellow"),
                                   ("green", "green"), ("grey", "grey"), ("unknown", "unknown")):
                    text.tag_configure("g_" + key, foreground=gathering.COLOURS[key])
                    parts.append(("● " + label + "  ", "g_" + key))
                parts.append(("\n", None))
        target = None
        if stop and len(stop) > 4 and stop[4] == "Quest notes":
            target = "notes"
        elif instance:
            target = "raids" if any(r[0] == instance for r in instanceref.RAIDS.values()) else "dungeons"

        def render(selected, maps=None, size=width):
            return travel.draw_map(addons, om, map_id, size, goal, spot[2] if stop and spot else instance or "",
                                   journey, side, style=selected, game_maps=maps, known=known,
                                   pins=pins, enabled=enabled, features=features, target_layer=target)

        def show(image, ready):
            if not active():
                return
            if image is None:
                display(parts + [("No map could be drawn for this zone.\n", "dim")])
                return
            from PIL import ImageTk
            text.outdoor_photo = ImageTk.PhotoImage(image, master=text)
            actual = image.info.get("map_style", "clean")
            caption = {"terrain": "Terrain from OpenMap", "game": "Game map from WoW Forever",
                       "clean": "Drawn from OpenMap's open map data"}[actual]
            if image.info.get("schematic"):
                caption = "Airship docks · zone coordinates (%) · no coastline data"
            if actual != style:
                caption += f" ({style.title()} unavailable, showing Clean)"
            legend = []
            if "flights" in enabled:
                legend += [("●", "fp_a"), ("●", "fp_h"), ("●", "fp_n"),
                           (" flight points (Alliance, Horde, both)  ", None)]
            for key, label in (("boats", "■ boats and zeppelins"), ("notes", "■ quest notes")):
                if key in enabled and (key != "notes" or any(f.quest for f in features)):
                    legend.append((label + "  ", "fp_a" if key == "notes" else None))
            if {"dungeons", "raids"} & enabled:
                legend.append(("◆ instances  ", None))
            if goal and (not target or target in enabled):
                legend.append(("★ " + (spot[2] if stop and spot else "entrance") + "  ", None))
            if journey and "route" in enabled:
                legend.append(("cyan walk  ", None))
            if image.info.get("unknown_fp"):
                legend.append((f"○ unlearned by {fp_who}", None))
            display(parts + [(caption + " • north up\n", None)] + legend + [("\n", None)])
            text.tag_configure("fp_a", foreground=travel.FACTION_COLOUR[1])
            text.tag_configure("fp_h", foreground=travel.FACTION_COLOUR[2])
            text.tag_configure("fp_n", foreground=travel.FACTION_COLOUR[3])
            text.configure(state="normal")
            text.insert("end", "Map style  ")
            styles = [("clean", "Clean (drawn)")]
            if terrain_ready(addons):
                styles.append(("terrain", "Terrain (painted)"))
            picker = ttk.Combobox(text, state="readonly", width=21)

            def update_styles(available):
                if not active() or not picker.winfo_exists():
                    return
                if available:
                    styles.append(("game", "Game (in-game map)"))
                picker.configure(values=[label for _, label in styles])
                picker.current(next((i for i, (value, _) in enumerate(styles) if value == actual), 0))

            def restyle(_event=None):
                chosen = styles[picker.current()][0]
                if active() and (chosen != style or chosen != actual):
                    set_map_style(chosen)
                    nav["stack"].pop()
                    open_outdoor(zone, instance, who, pick, follow=follow, stop=stop)

            update_styles(ready)
            picker.bind("<<ComboboxSelected>>", restyle)
            text.window_create("end", window=picker)
            text.insert("end", "\n")
            panel = ttk.Frame(text)
            atlas_widgets.extend((picker, panel))
            picture = tk.Label(panel, image=text.outdoor_photo, bd=0, highlightthickness=0)
            picture.pack()

            def redraw(person=who):
                if active():
                    hide_tip()
                    nav["stack"].pop()
                    open_outdoor(zone, instance, person, pick, follow=follow, stop=stop)

            def point(event, click=False):
                pin = maplayers.hit(image, event.x, event.y)
                nearby = maplayers.nearby(image, event.x, event.y)
                quest = next((item.quest for item in nearby if item.quest), None)
                picture.configure(cursor="hand2" if pin or quest else "arrow")
                if pin and click:
                    choose_character(pin.name, follow=False)
                    select_row(chars_tab, pin.name)
                    redraw(pin.name)
                elif pin:
                    show_tip(event, [pin.hint()])
                elif quest and click:
                    hide_tip()
                    open_quest(quest)
                elif nearby:
                    show_tip(event, list(dict.fromkeys(item.label for item in nearby)))
                else:
                    hide_tip()

            zone_bounds = outdoor.ZONES[map_id][1]

            def large():
                hide_tip()

                def load(done):
                    def build():
                        maps = gamemaps.local(addons, HERE) if actual == "game" else None
                        # Redraw the original layers at source scale, not a stretched drawer bitmap.
                        bounds = image.info["bounds"]
                        span = (bounds[4] - bounds[2]) / (zone_bounds[4] - zone_bounds[2])
                        wide = min(3600, max(1800, round(1024 * span)))
                        result = render(actual, maps, wide)
                        return (result, mapview.zone_box(result.info["bounds"], zone_bounds)) if result else None
                    map_task(build, done)
                mapview.LargeMap(root, zone_name, load)

            coords = map_bar(panel, large)
            normalised = mapview.zone_box(image.info["bounds"], zone_bounds)
            mapview.track(picture, coords, lambda x, y: mapview.coordinates(
                x, y, (0, 0, image.width, image.height), normalised), point)
            picture.bind("<Leave>", lambda e: hide_tip())
            picture.bind("<Button-1>", lambda e: point(e, True))
            picture.bind("<MouseWheel>", lambda e: text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
            map_controls(panel, "outdoor", redraw, kinds)
            text.window_create("end", window=panel)
            text.configure(state="disabled")
            if style != "game" and game_addons:
                request_map(lambda maps: maps.available(map_id), update_styles)

        def fallback():
            rich_text(text, parts + [("Drawing map…\n", "dim")])
            map_task(lambda: render("clean" if style == "game" else style),
                     lambda image: show(image, False))

        if map_id not in outdoor.ZONES:
            display(parts)
        elif style == "game" and game_addons:
            rich_text(text, parts + [("Loading game map…\n", "dim")])
            def map_loaded(image):
                if not active():
                    return
                if image is None:
                    fallback()
                else:
                    show(image, image.info.get("map_style") == "game")

            request_map(lambda maps: render("game", maps), map_loaded)
        else:
            fallback()

    def map_style():
        return gamemaps.outdoor_style(settings)

    def set_map_style(style):
        settings["map_style"] = style
        persist_settings()

    def apply_map_prefer(j):
        """Tell the journal which dungeon map source to show first."""
        j.prefer = gamemaps.PREFERENCES.get(gamemaps.preference(settings),
                                            gamemaps.PREFERENCES["journal"])

    def set_map_prefer(value):
        settings["map_prefer"] = value
        persist_settings()
        j = dungeon_state.get("journal")
        if j:
            apply_map_prefer(j)
            e = picked_entry()
            if e:
                map_state["personal"] = None
                map_state["key"] = None
                dj_edit.set(False)
                dj_floor.set("")
                show_map(e)

    def terrain_ready(addons):
        import outdoor
        return outdoor.terrain_available(addons)

    def known_fp(om, who):
        """The flight point IDs `who` has learned (companion addon), or None
        when none are recorded, which plans treat as all known."""
        record = taxi.get(who) if who else None
        return om.known_ids(record[0]) if record and om else None

    def quickest_entrance(om, addons, row, start, found, known=None):
        """The index of the entrance `who` reaches soonest (0 when unknown)."""
        import travel
        if not om:
            return 0
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        if start is None:
            return 0
        nets = travel.walknets(addons)
        best, best_time = 0, None
        for i, (map_id, spot, _source) in enumerate(found):
            try:
                goal = travel.to_world(map_id, spot[0], spot[1])
                plan = travel.plan(om, start, goal, side, row.get("level") or 1, nets, "",
                                   known=known, character=row)
            except Exception:
                errlog.note()
                plan = None
            if plan and (best_time is None or plan["seconds"] < best_time):
                best, best_time = i, plan["seconds"]
        return best

    def journey_position(who):
        import travel
        place = where_is(who)
        plan = rank_planner()
        if place and place[1] is not None and plan is not None:
            map_id = outdoor_zone_id(plan.zones.get(place[0], ""))
            return travel.to_world(map_id, place[1] / 100, place[2] / 100) if map_id else None
        return None

    def journey_start(om, row, start):
        start_label = (om.place_name(start) or outdoor_name(start)) if start else ""
        if start is None and row.get("zone"):
            start = om.find(row["zone"])
            start_label = row["zone"]
        return start, start_label

    def outdoor_journey(om, addons, who, goal, instance, parts, row, origin):
        """Add the way for `who` to reach goal to parts; returns (journey, side)."""
        import travel
        side = 2 if row.get("race") in gearplan.HORDE_RACES else 1
        level = row.get("level") or 1
        nets = travel.walknets(addons)
        start, start_label = origin
        faction = "Horde" if side == 2 else "Alliance"
        parts.append(("\nGetting there: %s (%s, level %s)\n" % (who, faction, level), "head"))
        known = known_fp(om, who)
        journey = travel.plan(om, start, goal, side, level, nets, start_label or "where you are",
                              known=known, character=row)
        if journey is None:
            parts.append(("No route found from %s.\n" % (start_label or "where they logged out"), None))
            return None, side
        shown = journey
        if any(leg.get("cooldown") for leg in journey["legs"]):
            # No live cooldown information. Keep a usable alternative.
            alternative = travel.plan(om, start, goal, side, level, nets, start_label or "where you are",
                                      known=known, character=dict(row, used={8690, 556, 23442, 23453}))
        else:
            alternative = None
        for route in (journey, alternative):
            if route is None:
                continue
            if route is alternative:
                parts.append(("If that is on cooldown:\n", "sub"))
            for i, line in enumerate(travel.describe(om, route, instance), 1):
                parts.append(("%d. %s\n" % (i, line), None))
            parts.append(("Total %s.\n" % travel.minutes(route["seconds"]), None))
        source = "recorded abilities" if row.get("known_spells") is not None and om.travel else "level estimate"
        mount = "%.1f yd/s (%s)" % (journey["speed"], source)
        if known is None:
            flights = ("Assumes every %s flight point is known (open a flight master's map "
                       "once with the companion addon to record %s's)" % (faction, who))
        else:
            flights = "Uses the %d flight points %s has learned" % (len(known), who)
        parts.append(("Starts from %s. %s; ground speed "
                      "is %s. Times are approximate.\n" % (origin_label(who, f"where {who} last logged out or quested"),
                                                   flights, mount), "dim"))
        return shown, side

    def outdoor_zone_id(name):
        import outdoor
        return outdoor.zone_id(name or "")

    def outdoor_name(spot):
        import outdoor
        import travel
        zid = travel.zone_at(*spot)
        return outdoor.ZONES[zid][0] if zid else ""

    map_follow = outdoor.MapFollower(root, nav, open_outdoor)

    def selected_zone_row():
        picked = zone_tab.tree.selection()
        return zone_rows.get(picked[0]) if picked else None

    def open_selected_zone():
        row = selected_zone_row()
        if row:
            open_outdoor(zone=row[0]["zone"], follow="zone")

    def show_zone_quests(_event=None):
        zone_quests.clear()
        quest_rows.clear()
        row = selected_zone_row()
        map_follow.select("zone", row[0]["zone"] if row else None)
        if not row:
            return
        z, u = row
        listed = set()
        for qid, name, level, xp in z["quests"]:
            gives = u["quests"].get(qid) or []
            text = ", ".join("%s (+%.1f)" % (item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, rate = quest_time(qid, z["zone"], xp)
            quest_rows[zone_quests.add((name, level, format(xp, ","), took, rate, text),
                            {"Quest": name.lower(), "Level": level, "XP": xp,
                             "Time": mins or 0,
                             "XP/hr": xp * 60.0 / mins if mins and xp else 0,
                             "Upgrade": -max([g for _i, g, _s in gives] or [0])})] = qid
            listed.add(qid)
        # Rewards from quests beyond the XP window (or with no XP data).
        extra = defaultdict(list)
        for qid, gives in u["quests"].items():
            if qid not in listed:
                extra[qid] += gives
        for qid, gives in extra.items():
            s = gives[0][2]
            text = ", ".join("%s (+%.1f)" % (item_name(i), g)
                             for i, g, _s in sorted(gives, key=lambda h: -h[1]))
            mins, took, _rate = quest_time(qid, z["zone"], 0)
            quest_rows[zone_quests.add((s["name"], s["level"], "-", took, "", text),
                            {"Quest": s["name"].lower(), "Level": s["level"], "XP": 0,
                             "Time": mins or 0, "XP/hr": 0,
                             "Upgrade": -max(g for _i, g, _s in gives)})] = qid
        # Quests that give an upgrade first (best first), then by level.
        for iid in zone_quests.tree.get_children(""):
            k = zone_quests.keys[iid]
            k["Upgrade"] = (k["Upgrade"], k["Level"], k["Quest"])
        zone_quests.descending["Upgrade"] = True
        zone_quests.sort("Upgrade")

    def load_zone_data(who):
        """Read the Questie and AtlasLoot data on a worker thread, then show."""
        if zone_state.get("loading"):
            return
        zone_state["loading"] = True
        zone_note.configure(text="Reading Questie's quest data...")

        def work():
            err = None
            try:
                if planner["obj"] is None:
                    planner["obj"] = new_quest_planner()
                if zone_state["obj"] is None:
                    zone_state["obj"] = gearplan.ZoneXP(sv_dir, db=planner["obj"].db,
                                                        zones=planner["obj"].zones, notes=quest_book)
                    zone_state["obj"].quests()
            except Exception as e:        # Questie not installed, unreadable file
                errlog.note()
                err = e
            root.after(0, lambda: done(err))

        def done(err):
            zone_state["loading"] = False
            if err is not None:
                zone_note.configure(text="Could not read Questie's quest data (is Questie "
                                         "installed?): %s" % err)
                return
            if zone_picked():
                show_zones(zone_picked())

        threading.Thread(target=work, daemon=True).start()

    def fill_zones():
        current = current_character() or zone_picked()
        focus["zones"] = None
        zone_chooser.delete(0, "end")
        names = visible()
        for name in names:
            zone_chooser.insert("end", name)
            zone_chooser.itemconfig("end",
                                    foreground=theme.class_colour(by_name[name]["class"]))
        if names:
            at = names.index(current) if current in names else 0
            zone_chooser.selection_set(at)
            zone_chooser.see(at)
        if notebook.select() == str(zone_frame):
            show_zones()

    def check_zone_upgrades(auto=False):
        who = zone_picked()
        if not who:
            return
        if fetching["busy"] and auto:
            # An icon download is running: try again when it is done.
            root.after(2000, lambda: zone_picked() == who and check_zone_upgrades(True))
            return
        if fetching["busy"]:
            zone_note.configure(text="A Wowhead fetch is already running - try again when "
                                     "it finishes.")
            return
        zone_button.state(["disabled"])
        zone_note.configure(text="Checking quest rewards for %s..." % who)
        find_upgrades(who)

    def on_zone_pick(_event=None):
        who = zone_picked()
        if who:
            choose_character(who)
            if who != focus["zones"]:
                show_zones(who)

    zone_chooser.bind("<<ListboxSelect>>", on_zone_pick)
    zone_tab.tree.bind("<<TreeviewSelect>>", show_zone_quests)

    def zone_quest_open(_event=None):
        qid = quest_rows.get(zone_quests.tree.focus())
        if qid:
            open_quest(qid)
    zone_quests.tree.bind("<Double-1>", zone_quest_open)
    zone_quests.tree.bind("<Return>", zone_quest_open)
    above_pick.configure(command=lambda: show_zones())
    above_pick.bind("<Return>", lambda _e: show_zones())
    zone_button.configure(command=lambda: check_zone_upgrades())

    # ---- Dungeons: a journal of every dungeon --------------------------------
    # Pick a dungeon on the left; the pages on the right show it: Overview
    # (levels, entrance, who can go), Strategy, Loot, Quests and Map.
    # The bosses, loot,
    # quests and maps come from the Dungeon Journal addon when it is
    # installed, read from it each time; without it, from AtlasLoot and Questie.
    EVERYONE = "Everyone shown"
    dungeon_frame = ttk.Frame(notebook)
    notebook.add(dungeon_frame, text="Dungeons")
    raid_frame = ttk.Frame(notebook)
    notebook.add(raid_frame, text="Raids")
    instance_body = ttk.Frame(notebook)
    instance_body.pack(in_=dungeon_frame, fill="both", expand=True)
    instance_body.lift()
    dungeon_bar = ttk.Frame(instance_body)
    dungeon_bar.pack(side="top", fill="x", pady=(4, 2))
    dungeon_only = tk.BooleanVar(value=True)
    from tkinter import filedialog, messagebox
    import dungeonshare
    import strategies
    import routeorder
    from strategyui import BossCard, RunNotes, StrategyBar, StrategyPage, note_writer
    ttk.Button(dungeon_bar, text="Export notes + route…", command=lambda: export_strategy()).pack(side="right")
    ttk.Button(dungeon_bar, text="Import notes + route…", command=lambda: import_strategy()).pack(side="right")
    ttk.Button(dungeon_bar, text="Entrance map", command=lambda: open_outdoor(
        instance=(picked_entry() or {}).get("name"), follow="instance")).pack(side="right")
    dungeon_note = ttk.Label(dungeon_bar, anchor="w", padding=(6, 0))
    dungeon_note.pack(side="left", fill="x", expand=True)
    dungeon_split = ttk.PanedWindow(instance_body, orient="horizontal")
    dungeon_split.pack(side="top", fill="both", expand=True)
    dj_index = ttk.Frame(dungeon_split)
    dungeon_split.add(dj_index, weight=1)
    ttk.Label(dj_index, text="Character", font=theme.font(1, True)).pack(anchor="w")
    dj_roster_box = ttk.Frame(dj_index)
    dj_roster_box.pack(fill="x")
    dj_roster = tk.Listbox(dj_roster_box, height=5, exportselection=False,
                           bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                           font=theme.font(0), activestyle="dotbox")
    dj_roster_scroll = ttk.Scrollbar(dj_roster_box, command=dj_roster.yview)
    dj_roster.configure(yscrollcommand=dj_roster_scroll.set)
    dj_roster_scroll.pack(side="right", fill="y")
    dj_roster.pack(fill="x", expand=True)
    dj_who = tk.StringVar()
    dj_names = []
    index_label = ttk.Label(dj_index, text="Find a dungeon")
    index_label.pack(anchor="w", pady=(5, 0))
    dj_search = tk.StringVar()
    ttk.Entry(dj_index, textvariable=dj_search).pack(fill="x")
    level_filter = ttk.Checkbutton(dj_index, text="In range or can enter",
                    variable=dungeon_only, command=lambda: fill_dungeons(True))
    level_filter.pack(anchor="w")
    dungeon_tab = Table("Dungeons", ("Dungeon", "Levels", "Fit"), (170, 55, 82),
                        set(), parent=dj_index, stretch=("Dungeon",))
    dungeon_tab.frame.pack(fill="both", expand=True)
    dj_right = ttk.Frame(dungeon_split)
    dungeon_split.add(dj_right, weight=3)
    remember_split("dungeons", dungeon_split,
                   lambda size: dungeon_split.sashpos(0, max(300, min(430, size // 3))))
    dj_head = tk.Frame(dj_right, bg=theme.BG)
    dj_head.pack(side="top", fill="x", padx=(8, 0))
    dj_title = tk.Label(dj_head, bg=theme.BG, fg=theme.GOLD, anchor="w",
                        font=theme.font(4, True), text="Pick a dungeon")
    dj_title.pack(side="top", fill="x")
    dj_sub = tk.Label(dj_head, bg=theme.BG, fg=theme.DIM, anchor="w", justify="left",
                      font=theme.font(0))
    dj_sub.pack(side="top", fill="x")
    dj_band = tk.Canvas(dj_head, height=px(38), bg=theme.BG, highlightthickness=0)
    dj_band.pack(fill="x", padx=(0, 8))
    dj_pages = ttk.Notebook(dj_right)
    dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))

    def dj_text(parent, height=10):
        box = ttk.Frame(parent)
        text = tk.Text(box, height=height, wrap="word", relief="flat", padx=10, pady=8,
                       font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                       bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        style_text(text)
        return box, text

    # Overview
    dj_over_box, dj_over = dj_text(dj_pages)
    dj_pages.add(dj_over_box, text="Overview")

    dj_up = Table("Upgrades", ("Item", "Source", "Character", "Gain", "When"),
                  (170, 145, 95, 55, 100), {"Gain"}, parent=dj_pages,
                  stretch=("Item", "Source"))
    dj_pages.add(dj_up.frame, text="Upgrades")
    dj_up.footer.pack_forget()
    dj_up_rows = {}

    # Strategy owns a read-only view of the same floor and route as Map.
    strategy_page = StrategyPage(dj_pages)
    dj_pages.add(strategy_page, text="Strategy")
    strategy_split = ttk.PanedWindow(strategy_page.content, orient="vertical")
    upper = ttk.Frame(strategy_split)
    strategy_split.add(upper, weight=1)
    floor_bar = ttk.Frame(upper)
    floor_bar.pack(fill="x", pady=(0, 3))
    strategy_floor = ttk.Combobox(floor_bar, width=21, state="readonly")
    strategy_floor.pack(side="left")
    ttk.Button(floor_bar, text="Edit on the Map page",
               command=lambda: dj_pages.select(dj_map_page)).pack(side="right")
    strategy_source = ttk.Label(floor_bar, foreground=theme.DIM)
    strategy_source.pack(side="left", fill="x", expand=True, padx=8)
    strategy_columns = ttk.PanedWindow(upper, orient="horizontal")
    strategy_columns.pack(fill="both", expand=True)
    strategy_chart = ttk.Frame(strategy_columns)
    strategy_map = tk.Canvas(strategy_chart, bg=theme.PANEL, highlightthickness=0,
                             width=240, height=140)
    strategy_columns.add(strategy_chart, weight=3)
    strategy_map.pack(fill="both", expand=True)
    floor_bar_controls(strategy_chart, strategy_map)
    map_controls(strategy_chart, "instance", lambda: draw_map())
    list_box = ttk.Frame(strategy_columns)
    strategy_columns.add(list_box, weight=2)
    boss_list = ttk.Treeview(list_box, columns=("number", "boss", "summary"), show="headings",
                             selectmode="browse", height=5)
    boss_list.heading("number", text="#")
    boss_list.heading("boss", text="Boss", anchor="w")
    boss_list.column("number", width=36, minwidth=28, stretch=False, anchor="center")
    boss_list.column("boss", width=165, minwidth=90)
    boss_list.heading("summary", text="One line", anchor="w")
    boss_list.column("summary", width=154, minwidth=65)
    list_scroll = ttk.Scrollbar(list_box, orient="vertical", command=boss_list.yview)
    boss_list.configure(yscrollcommand=list_scroll.set)
    list_scroll.pack(side="right", fill="y")
    boss_list.pack(fill="both", expand=True)
    boss_list.tag_configure("noted", foreground=theme.GOLD)
    card_box = ttk.Frame(strategy_split)
    strategy_split.add(card_box, weight=1)
    def card_changed(owner):
        save_notes_soon()
        e = picked_entry()
        if e and e["name"] == owner[0]:
            # Keep typing independent of route length. Only the active row changes.
            for i, (name, values, _) in enumerate(dungeon_state.get("strategy_rows", ())):
                if name == owner[2]:
                    note = boss_card.data.get("bosses", {}).get(name)
                    summary = strategies.summary(note)
                    cells = (*values[:2], summary)
                    tags = ("noted",) if note else ()
                    boss_list.item(str(i), values=cells, tags=tags)
                    dungeon_state["strategy_rows"][i] = name, cells, tags
                    break

    def remember_role(role):
        settings["strategy_role"] = role
        persist_settings()

    def briefing_order():
        e = picked_entry()
        if not e:
            return []
        routes = route_entry(e["name"]).get("routes", {}) if selected_personal(e) else None
        return strategies.boss_order(the_journal(), e["name"], encounters(e), routes,
                                      default_source.get() == "Estimated")

    boss_card = BossCard(card_box, card_changed, remember_role, rich_text,
                         lambda: sorted(visible(), key=str.casefold), briefing_order)
    boss_card.pack(fill="both", expand=True)

    def read_boss(name):
        # The current boss might already be open in Brief. switch() saved its draft.
        boss_card.clear()
        boss_card.view.set("Learn")
        pick_boss_from_map(name, strategy=True)
        boss_list.focus_set()

    run_notes = RunNotes(strategy_page.content, strategy_split, briefing_order, read_boss,
                         boss_card.save, lambda: save_notes_soon())
    run_notes.pack(fill="both", padx=6, pady=(0, 3))
    strategy_page.track(run_notes)

    # Loot keeps the journal order, portrait, scoring and item links.
    dj_boss_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_boss_page, text="Loot")
    dj_boss_split = ttk.PanedWindow(dj_boss_page, orient="horizontal")
    dj_boss_split.pack(fill="both", expand=True)
    dj_boss_tab = Table("Bosses", ("#", "Boss", "Level"), (30, 190, 50), {"#", "Level"},
                        parent=dj_boss_split, stretch=("Boss",))
    dj_boss_tab.footer.pack_forget()
    dj_boss_split.add(dj_boss_tab.frame, weight=1)
    dj_loot_box = ttk.Frame(dj_boss_split)
    dj_boss_split.add(dj_loot_box, weight=3)
    remember_split("dungeon bosses", dj_boss_split,
                   lambda size: dj_boss_split.sashpos(0, max(220, min(300, size // 3))))
    dj_portrait = tk.Label(dj_loot_box, bg=theme.PANEL, fg=theme.TEXT,
                           anchor="w", justify="left", compound="left", padx=6, pady=3,
                           font=theme.font(1, True))
    dj_portrait.pack(fill="x")
    dj_loot_bar = ttk.Frame(dj_loot_box)
    dj_loot_bar.pack(side="top", fill="x", pady=(2, 2))
    dj_useful_only = tk.BooleanVar(value=False)
    ttk.Checkbutton(dj_loot_bar, text="Upgrades only",
                    variable=dj_useful_only, command=lambda: show_boss()).pack(side="left")
    dj_loot_note = ttk.Label(dj_loot_bar, anchor="w", padding=(10, 0))
    dj_loot_note.pack(side="left", fill="x", expand=True)
    dj_loot_tab = Table("Loot", ("Item", "Slot", "Upgrade for"), (200, 130, 220),
                        set(), parent=dj_loot_box, stretch=("Item", "Upgrade for"))
    dj_loot_tab.footer.pack_forget()
    dj_loot_tab.frame.pack(fill="both", expand=True)

    # Quests
    prep_box, prep_text = dj_text(dj_pages)
    dj_pages.add(prep_box, text="Preparation")
    prep_box.bind("<Map>", lambda _: show_preparation(picked_entry()))
    dj_quest_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_quest_page, text="Quests")
    dj_quest_split = ttk.PanedWindow(dj_quest_page, orient="vertical")
    dj_quest_split.pack(fill="both", expand=True)
    dj_quest_tab = Table("Dungeon quests", ("Quest", "Level", "Side", "Status"),
                         (230, 55, 70, 220), {"Level"}, parent=dj_quest_split,
                         stretch=("Quest", "Status"))
    dj_quest_tab.footer.pack_forget()
    dj_quest_split.add(dj_quest_tab.frame, weight=2)
    dj_quest_box, dj_quest_text = dj_text(dj_quest_split)
    dj_quest_split.add(dj_quest_box, weight=3)
    remember_split("dungeon quests", dj_quest_split)

    # Map
    dj_map_page = ttk.Frame(dj_pages)
    dj_pages.add(dj_map_page, text="Map")
    dj_map_bar = ttk.Frame(dj_map_page)
    dj_map_bar.pack(side="top", fill="x", pady=(2, 2))
    dj_floor = tk.StringVar()
    dj_floor_pick = ttk.Combobox(dj_map_bar, textvariable=dj_floor, state="readonly",
                                 width=26)
    dj_floor_pick.pack(side="left")
    default_source = tk.StringVar(value="Journal or estimated")
    default_source_pick = ttk.Combobox(dj_map_bar, state="readonly", width=19, textvariable=default_source,
                               values=("Journal or estimated", "Estimated"))
    default_source_pick.pack(side="left")
    default_source_pick.bind("<<ComboboxSelected>>", lambda _: draw_map())
    route_step = ttk.Combobox(dj_map_page, state="readonly")
    route_step.pack(fill="x")
    variant_bar = ttk.Frame(dj_map_page)
    variant_bar.pack(fill="x")
    ttk.Label(variant_bar, text="Route").pack(side="left")
    variant_pick = ttk.Combobox(variant_bar, state="readonly", width=35)
    variant_pick.pack(side="left")
    bind_tip(variant_pick, ["Estimated routes use a reviewed order where available.",
                            "Otherwise they follow list order and may double back."])
    def choose_variant(new=False):
        from tkinter import simpledialog
        entry = picked_entry()
        if not entry:
            return
        source = map_source(entry["name"])
        j = the_journal()
        pending = (j and entry["name"] in j.game_requests and entry["name"] not in j.game_floors)
        own = route_entry(entry["name"])
        names = sorted(dungeonshare.variants(own), key=str.casefold)
        if new:
            name = simpledialog.askstring("New route", "Route name", parent=root)
            if name is None:
                return
            name = name.strip()
            if not name or name.casefold() == "default" or len(name) > 100 or any(
                    name.casefold() == old.casefold() for old in names):
                messagebox.showerror("New route", "Choose a unique name of 1 to 100 characters. "
                                     "Default is reserved.", parent=root)
                return
        else:
            index = variant_pick.current()
            if not 0 <= index <= len(names):
                return
            name = names[index-1] if index else None
        dj_edit.set(False)
        if name is not None:
            # A first Game load can complete while the route dialog is open.
            # Keep the edit on the picture on which it was started.
            if source and pending and j.wants_game(entry["name"]):
                note_entry(entry["name"])["map_source"] = source
                show_map(entry)
            dungeonshare.select_route_variant(own, name)
            # An empty, explicitly created My route also needs a saved identity.
            own["active_route"] = name
            save_notes_soon()
        map_state["personal"] = (entry["name"], map_source(entry["name"]), name) if name else None
        draw_map()
    ttk.Button(variant_bar, text="New route", command=lambda: choose_variant(True)).pack(side="left")
    variant_pick.bind("<<ComboboxSelected>>", lambda _: choose_variant())
    ttk.Button(variant_bar, text="Import route…", command=lambda: exchange_route(False)).pack(side="left")
    route_export = ttk.Button(variant_bar, text="Export route…", command=lambda: exchange_route(True))
    route_export.pack(side="left")
    map_source_pick = ttk.Combobox(variant_bar, state="readonly", width=18)
    map_source_pick.pack(side="right")
    ttk.Label(variant_bar, text="Map").pack(side="right", padx=(12, 4))

    def choose_map_source(_event=None):
        """Show another map of this instance (kept per instance in its notes)."""
        e = picked_entry()
        j = the_journal()
        if not e or not j:
            return
        have = j.sources(e["name"])
        index = map_source_pick.current()
        # Selecting even the visible fallback explicitly pins it during loading.
        if not 0 <= index < len(have):
            return
        before = j.source(e["name"])
        note_entry(e["name"])["map_source"] = have[index][0]
        save_notes_soon()
        if before == have[index][0]:
            draw_map()
            return
        map_state["personal"] = None
        map_state["key"] = None
        dj_edit.set(False)
        dj_floor.set("")
        show_map(e)
    map_source_pick.bind("<<ComboboxSelected>>", choose_map_source)
    map_info = ttk.Frame(dj_map_page)
    map_info.pack(fill="x")
    map_status = ttk.Label(map_info, foreground=theme.DIM, font=theme.font(-1))
    map_status.pack(side="left")
    route_text = ttk.Label(dj_map_page, wraplength=650)
    route_text.pack(fill="x")
    dj_edit = tk.BooleanVar(value=False)
    def toggle_drawing():
        if dj_edit.get() and "route" not in maplayers.layers(settings, "instance"):
            maplayers.set_layer(settings, "instance", "route", True)
            persist_settings()
        entry = picked_entry()
        if entry and dj_edit.get() and map_source(entry["name"]) == "own":
            own = route_entry(entry["name"])
            if not dungeonshare.variants(own):
                own["active_route"] = "My route"
                map_state["personal"] = (entry["name"], "own", "My route")
                save_notes_soon()
        draw_map()

    edit_button = ttk.Checkbutton(dj_map_bar, text="Draw my own route", variable=dj_edit, command=toggle_drawing)
    edit_button.pack(side="left", padx=(12, 0))
    dj_reset = ttk.Button(dj_map_bar, text="Clear this floor",
                          command=lambda: reset_route())
    dj_reset.pack(side="left", padx=(8, 0))
    picture_button = ttk.Button(dj_map_bar, text="Use a picture…", command=lambda: choose_picture())
    unpicture_button = ttk.Button(dj_map_bar, text="Remove picture",
                                  command=lambda: choose_picture(remove=True))
    dj_map_note = ttk.Label(map_info, anchor="w", padding=(10, 0))
    dj_map_note.pack(side="left", fill="x", expand=True)

    def choose_picture(remove=False):
        """Your own map picture for an instance the Dungeon Journal has no
        (or no good) map of: copied into dungeon-maps beside this program."""
        e = picked_entry()
        j = the_journal()
        if not e or not j:
            return
        name = e["name"]
        if remove:
            if not messagebox.askyesno("Remove my picture",
                                       "Stop using your picture for %s? Routes you drew on it "
                                       "stay saved." % name, parent=root):
                return
            source = None
        else:
            source = filedialog.askopenfilename(
                parent=root, title="Map picture for %s" % name,
                filetypes=[("Pictures", " ".join("*" + x for x in journal.PICTURE_TYPES)),
                           ("All files", "*.*")])
            if not source:
                return
        try:
            journal.set_own_picture(HERE, name, source)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Map picture", str(exc), parent=root)
            return
        j.forget_pictures(name)
        if source:
            note_entry(name)["map_source"] = "own"
        elif note_entry(name).get("map_source") == "own":
            note_entry(name).pop("map_source")
        save_notes_soon()
        map_state["key"] = None
        map_state["personal"] = None
        dj_floor.set("")
        show_map(e)
    dj_map = tk.Canvas(dj_map_page, bg=theme.PANEL, highlightthickness=0)
    dj_map.pack(side="top", fill="both", expand=True)
    floor_bar_controls(dj_map_page, dj_map)
    map_controls(dj_map_page, "instance", lambda: draw_map())
    dj_legend = tk.Label(dj_map_page, bg=theme.BG, fg=theme.TEXT, anchor="w",
                         justify="left", font=theme.font(0))
    dj_legend.pack(side="top", fill="x", padx=4, pady=(2, 2))
    dj_legend.bind("<Configure>", lambda ev: dj_legend.configure(wraplength=max(100, ev.width - 8)))

    strategy_floor.configure(textvariable=dj_floor)
    strategy_floor.bind("<<ComboboxSelected>>", lambda _: draw_map())

    add_help(dungeon_frame, "Dungeons",
             "Every dungeon, lowest first, with its recommended levels and how it fits: "
             "green when the character is within them, yellow (\"can enter\") when they can "
             "go in but are below them, grey when above them, red when too low to enter. "
             "Pick one to see it on "
             "the pages on the right. With the Dungeon Journal addon installed, its "
             "bosses, loot, quests and maps are used (read from your AddOns folder each "
             "time, nothing is copied); without it, AtlasLoot's drops and Questie's "
             "quests. Select a character from the roster. Overview previews three upgrades "
             "and Upgrades lists all scored drops and rewards.")
    add_help(dungeon_frame, "Upgrades",
             "Every drop and quest reward in the dungeon that would be an upgrade, for the "
             "selected character or everyone shown, scored as Find upgrades does. Sort by "
             "any column; click a row for the item's details.")
    add_help(dungeon_frame, "Loot",
             "Each boss in the order the journal lists them, with its loot. Upgrade for "
             "names the characters a drop would be an upgrade for, scored as Find "
             "upgrades does (each one's role and stat weights), with the gain in points; "
             "\"later: Ada at 19\" is one they can only wear from that level (beyond "
             "the levels-ahead setting on the Equipment tab). "
             "The first time a dungeon is opened its drops are checked (item stats come "
             "from the Wowhead cache, fetched if automatic downloads are on). Click a drop "
             "for its details. Switch to Strategy to plan for the same boss.")
    add_help(dungeon_frame, "Quests",
             "The dungeon's quests, with where each is picked up and handed in. Status is "
             "for the selected character or group. Choose a quest to see the journal lead-in, "
             "Questie requirements, rewards and progress.")
    add_help(dungeon_frame, "Map",
             "The Dungeon Journal's map of each floor: the entrance in green, bosses "
             "numbered in red (rare spawns in grey), the ways between floors in yellow. "
             "Default follows the journal's steps where available and estimates a path elsewhere. "
             "Choose New route to draw named stops. Right-click undoes a stop while editing. "
             "Select Default at any time to return to the suggested path. Import route and "
             "Export route exchange a single named route across all its floors.")
    for tab in (dungeon_frame, raid_frame):
        add_help(tab, "Strategy",
                 "Run notes shows The way through and Trash. Jump to Trash appears on long plans. "
                 "Choose a boss link for Learn, or Map & bosses for the route and cards. "
                 "Add run notes starts an empty plan. Edit notes changes an existing one. "
                 "Gold names have notes. Change the route on Map. Choose a role to see its tasks. "
                 "Edit card shows all fields. A card source takes priority over the set source. "
                 "Lead shows the four roles and assignments. Slots travel with the set. "
                 "Names stay local for five nights but are included when you copy a Brief. "
                 "Strategy switches the general, trash and boss notes together. Use New set "
                 "for an empty set, or copy a read-only Default. Editable notes save as you "
                 "type. Export shares the active set and any selected personal main-map route. "
                 "Import offers to add a new set or replace one. Routes remain separate.")

    add_help(raid_frame, "Raids",
             "Forever's raids from the Dungeon Journal (Barrow Deeps, Hyjal Summit, "
             "Onyxia's Lair), shown with the same pages as the Dungeons tab. Readiness "
             "lists each character's level and, for Onyxia, whether the Drakefire Amulet "
             "was seen worn, in the bags or in the bank. A short guide with its source is "
             "shown where one has been reviewed. Raid loot appears only where AtlasLoot "
             "has Forever raid loot.")
    add_help(raid_frame, "Loot",
             "Choose a boss for its drops and upgrade scores. Strategy keeps the same selection.")

    dungeon_rows = {}                    # table row -> dungeon entry
    dungeon_state = {"dirty": True, "picked": None, "boss": None, "quest": None,
                     "journal": None, "journal_tried": False, "notes": None}
    upgrade_hooks = []                   # called with (who) after Find upgrades
    loot_gains = {}                      # itemID -> {who: gain}, from the journal pages
    dj_fits = {}                         # dungeon name -> {who: {itemID: gain}}
    dj_later = {}                        # ... -> {who: {itemID: (gain, level)}}: wearable later
    dj_scored = {}                       # ... -> {who: {itemID: {slotID: scored row}}}
    dj_boss_rows, dj_loot_rows, dj_quest_rows = {}, {}, {}
    dj_clicks = []                       # (table, show) wired up with on_click below

    def the_journal():
        """The Dungeon Journal addon's data, read on first use (None without it)."""
        if not dungeon_state["journal_tried"]:
            dungeon_state["journal_tried"] = True
            path = journal.find(sv_dir)
            if path:
                try:
                    dungeon_state["journal"] = journal.Journal(path)
                    dungeon_state["journal"].pictures = HERE
                    dungeon_state["journal"].chosen = _MapPicks()
                    apply_map_prefer(dungeon_state["journal"])
                except Exception:
                    errlog.note()
        return dungeon_state["journal"]

    def notes():
        if dungeon_state["notes"] is None:
            try:
                dungeon_state["notes"] = journal.load_notes(HERE, strict=True)
            except OSError as err:
                errlog.note()
                dungeon_state["notes"] = {}
                dungeon_state["notes_blocked"] = str(err)
        return dungeon_state["notes"]

    def store_notes(data):
        if dungeon_state.get("notes_blocked"):
            raise OSError(dungeon_state["notes_blocked"] + " Reopen after repair.")
        journal.save_notes(HERE, data)

    def note_entry(name):
        return notes().setdefault(name, {})

    def map_source(name):
        """Which map source the Map page shows for an instance (None without one)."""
        j = the_journal()
        return j.source(name) if j else None

    def route_entry(name):
        """Where an instance's drawn routes live for the map source in use: the
        notes themselves for its main map, else notes["maps"][source], so a
        route drawn on one map never shows on another."""
        j = the_journal()
        entry = note_entry(name)
        source = j.source(name) if j else None
        if not j or not source or source == j.main_source(name):
            return entry
        return entry.setdefault("maps", {}).setdefault(source, {})

    def with_route_entry(name, source, routes):
        """Replace routes on the picture whose signature the import checked."""
        updated = dict(notes())
        j = the_journal()
        if not j or not source or source == j.main_source(name):
            updated[name] = routes
        else:
            entry = dict(updated.get(name) or {})
            entry["maps"] = dict(entry.get("maps") or {})
            entry["maps"][source] = routes
            updated[name] = entry
        return updated

    class _MapPicks:
        """The map source picked by hand for each instance, kept in its notes."""
        def get(self, name, default=None):
            return (notes().get(name) or {}).get("map_source", default)

    def save_notes_soon():
        if dungeon_state.get("saving"):
            root.after_cancel(dungeon_state["saving"])
        dungeon_state["saving"] = root.after(800, save_notes_now)

    def save_notes_now():
        dungeon_state["saving"] = None
        try:
            store_notes(notes())
        except OSError as err:
            # The edits stay in memory and are tried again on the next change
            # or when the window closes.
            errlog.note()
            dungeon_state["unsaved"] = True
            track_save("dungeon notes", None, lambda _: flush_notes(), False)
            dungeon_note.configure(text="Could not save your notes (they're kept "
                                        "until it works): %s" % err)
            return False
        if dungeon_state.pop("unsaved", False):
            dungeon_note.configure(text="Your notes are saved.")
            track_save("dungeon notes", None, None, True)
        return True

    def flush_notes():
        """Save a note being typed straight away (closing, Refresh).
        -> False if it couldn't be saved (the edits are still in memory)."""
        if dungeon_state.get("carried"):
            return True
        try:
            save_strategy()
            run_notes.save()
        except tk.TclError:
            pass
        pending = dungeon_state.get("saving")
        if pending:
            try:
                root.after_cancel(pending)
            except tk.TclError:
                pass
        if pending or dungeon_state.get("unsaved"):
            return save_notes_now()
        return True

    def dungeon_list():
        """[entry] for every dungeon: name, key, levels (enter, low, high),
        forever, al (AtlasLoot's dungeon or None), fdj (the journal's or None)."""
        plan = quest_planner()
        al = [d for d in plan.dungeons if not d["raid"]] if plan else []
        j = the_journal()
        out, used = [], set()
        for name in (j.order if j else ()):
            rec = j.dungeons[name]
            match = next((d for d in al if journal.same_place(d["name"], name) and
                          d["key"] not in used), None)
            if match:
                used.add(match["key"])
            low, high = rec["levels"] or (match["levels"][1:] if match else (1, 60))
            enter = min(match["levels"][0], low) if match else low
            out.append({"name": name, "key": match["key"] if match else
                        journal.place_key(name), "levels": (enter, low, high),
                        "forever": match["forever"] if match else False,
                        "al": match, "fdj": rec})
        for d in al:
            if d["key"] not in used:
                out.append({"name": d["name"], "key": d["key"], "levels": d["levels"],
                            "forever": d["forever"], "al": d, "fdj": None})
        return out

    def faction_of(who):
        return "H" if (by_name.get(who) or {}).get("race") in gearplan.HORDE_RACES else "A"

    def can_enter(e, who):
        blocked = gearplan.ALLIANCE_ONLY if faction_of(who) == "H" else gearplan.HORDE_ONLY
        return e["key"] not in blocked

    def standing_for(e, who):
        row = by_name.get(who) or {}
        if not row or not can_enter(e, who):
            return None
        return gearplan.in_range(e["levels"], row["level"])

    def dj_people():
        """The characters the pages are for: the one picked in For:, or
        everyone shown."""
        who = dj_who.get()
        return [who] if who in by_name and who in visible() else visible()

    def entrance_text(e):
        zx = quest_zone_xp()
        if zx is None:
            return ""
        try:
            doors = zx.entrance(e["al"]["name"] if e["al"] else e["name"], e["key"])
        except Exception:
            errlog.note()
            doors = []
        if not doors:
            return ""
        zone, x, y = doors[0]
        return "%s %.1f, %.1f" % (zx.zones.get(zone) or "zone %d" % zone, x, y)

    def fill_dungeons(force=False, requested=None):
        try:
            showing = notebook.select() in (str(dungeon_frame), str(raid_frame))
        except tk.TclError:
            showing = False
        if not showing and not force:
            dungeon_state["dirty"] = True
            return
        sync_dungeon_scores()
        dungeon_state["dirty"] = False
        people_shown = visible()
        names = [EVERYONE] + people_shown
        key = dungeon_state.get("person_key")
        who = current_character(key, EVERYONE) or owner_of(key)
        if key == EVERYONE or not people_shown:
            who = EVERYONE
        elif who not in people_shown:
            selected = picked_character()
            who = selected if selected in people_shown else people_shown[0]
        dj_who.set(who)
        if people_shown:
            dungeon_state["person_key"] = EVERYONE if who == EVERYONE else char_key(who)
        dj_names[:] = names
        dj_roster.delete(0, "end")
        for name in names:
            row = by_name.get(name)
            dj_roster.insert("end", "%s   %d" % (name, row["level"]) if row else name)
            if row:
                dj_roster.itemconfigure("end", foreground=theme.class_colour(row["class"]))
        idx = names.index(who)
        dj_roster.selection_set(idx)
        dj_roster.activate(idx)
        dj_roster.see(idx)
        dungeon_tab.clear()
        dungeon_rows.clear()
        raids = dungeon_state.get("raids", False)
        if raids:
            plan = quest_planner()
            entries = instanceref.raid_entries(the_journal(), plan.dungeons if plan else ())
        else:
            entries = dungeon_list()
        people = dj_people()
        shown_rows, pick_iid = 0, None
        for e in entries:
            if dj_search.get().strip().casefold() not in e["name"].casefold():
                continue
            here = [(w, standing_for(e, w)) for w in people]
            now = sorted((w for w, st in here if st == "in range"),
                         key=lambda w: -by_name[w]["level"])
            soon = [w for w, st in here if st == "can enter"]
            if not raids and dungeon_only.get() and not now and not soon:
                continue
            enter, low, high = e["levels"]
            levels = str(low) if low == high else "%d–%d" % (low, high)
            # Colour: green in the recommended levels, yellow able to enter
            # below them, grey above them, red too low (or barred).
            if now:
                colour = "fit-in"
            elif soon:
                colour = "fit-enter"
            elif any(st == "above" for _w, st in here):
                colour = "fit-above"
            else:
                colour = "fit-low"
            if len(people) == 1:
                fit = (here[0][1] or ("too low" if can_enter(e, people[0]) else "restricted"))
            else:
                fit = ("%d in range" % len(now) if now else
                       "%d can enter" % len(soon) if soon else "—")
            iid = dungeon_tab.add((e["name"], levels, fit),
                                  {"Dungeon": (low, e["name"].lower()),
                                   "Levels": (low, high), "Fit": (len(now), len(soon))},
                                  tags=(colour,))
            dungeon_rows[iid] = e
            if e["name"] == (requested or dungeon_state["picked"]):
                pick_iid = iid
            shown_rows += 1
        if not dungeon_tab.last_sort:
            dungeon_tab.sort("Levels", toggle=False)
        else:
            dungeon_tab.resort()
        j = the_journal()
        dungeon_note.configure(text="%d %s%s" % (
            shown_rows, "raids" if raids else "dungeons", "" if j else "   ·   install the Dungeon Journal addon for "
            "bosses, quests and maps"))
        if pick_iid:
            dungeon_tab.tree.selection_set(pick_iid)
            show_dungeon(dungeon_rows[pick_iid], keep=True)
        elif dungeon_rows:
            first = dungeon_tab.tree.get_children()[0]
            dungeon_tab.tree.selection_set(first)
            show_dungeon(dungeon_rows[first])
        else:
            save_strategy()
            run_notes.save()
            map_follow.select("instance", None)
            boss_card.clear()
            dungeon_state.update(picked=None, boss=None, quest=None)
            strategy_bar.cancel()
            strategy_bar.pack_forget()
            dj_pages.pack_forget()
            dj_title.configure(text="No matching dungeons" if entries else "Dungeon data unavailable")
            dj_sub.configure(text="Clear the search or widen the level filter." if entries else
                             "Install ForeverDungeonJournal or enable the AtlasLoot and Questie data.")
            dj_band.delete("all")

    dungeon_tab.tree.tag_configure("fit-in", foreground=theme.GOOD)
    dungeon_tab.tree.tag_configure("fit-enter", foreground=theme.GOLD)
    dungeon_tab.tree.tag_configure("fit-above", foreground=theme.DIM)
    dungeon_tab.tree.tag_configure("fit-low", foreground=theme.BAD)

    def dungeon_tab_shown(_event=None):
        try:
            selected = notebook.select()
            if selected not in (str(dungeon_frame), str(raid_frame)):
                return
            raids = selected == str(raid_frame)
            if raids != dungeon_state.get("raids", False):
                save_strategy()
                run_notes.save()
                dungeon_state["raids"] = raids
                dungeon_state["picked"] = None
                instance_body.pack_forget()
                instance_body.pack(in_=raid_frame if raids else dungeon_frame, fill="both", expand=True)
                instance_body.lift()
                level_filter.state(["disabled"] if raids else ["!disabled"])
                dj_pages.tab(dj_over_box, text="Readiness" if raids else "Overview")
                dj_pages.select(dj_over_box)
                dj_search.set("")
                index_label.configure(text="Find a raid" if raids else "Find a dungeon")
                dungeon_state["dirty"] = True
            who = current_character(dungeon_state.get("person_key"), EVERYONE)
            if sync_dungeon_scores() or dungeon_state["dirty"] or (who and who != dj_who.get()):
                fill_dungeons(True)
        except tk.TclError:
            pass
    notebook.bind("<<NotebookTabChanged>>", dungeon_tab_shown, add="+")

    def dungeon_hook(_who):
        dungeon_state["dirty"] = True
        dungeon_tab_shown()
    upgrade_hooks.append(dungeon_hook)

    def on_dj_who(_event=None):
        selection = dj_roster.curselection()
        if selection and selection[0] < len(dj_names):
            who = dj_names[selection[0]]
            key = EVERYONE if who == EVERYONE else char_key(who)
            if who != EVERYONE:
                choose_character(who)
            if key != dungeon_state.get("person_key"):
                dungeon_state["person_key"] = key
                fill_dungeons(True)
    dj_roster.bind("<<ListboxSelect>>", on_dj_who)
    dj_search.trace_add("write", lambda *_: fill_dungeons(True))

    def picked_entry():
        name = dungeon_state["picked"]
        return next((e for e in dungeon_rows.values() if e["name"] == name), None)

    def show_dungeon(e, keep=False):
        """Fill every page for dungeon entry `e`."""
        if not keep or dungeon_state["picked"] != e["name"]:
            dungeon_state["boss"] = dungeon_state["quest"] = None
        run_notes.save()
        if not dj_pages.winfo_manager():
            dj_pages.pack(side="top", fill="both", expand=True, padx=(6, 0), pady=(4, 0))
        changed = dungeon_state["picked"] != e["name"]
        dungeon_state["picked"] = e["name"]
        map_follow.select("instance", e["name"])
        enter, low, high = e["levels"]
        dj_title.configure(text=e["name"])
        sub = ("Level %d" % low) if low == high else "Recommended %d–%d" % (low, high)
        if enter < low:
            sub += ", can enter from %d" % enter
        if e["fdj"] and e["fdj"]["location"]:
            sub += "   ·   " + e["fdj"]["location"]
        if e.get("raid"):
            sub += "   ·   %d players" % e["size"]
        if e["forever"]:
            sub += "   ·   a Forever dungeon"
        who = dj_who.get()
        if who in by_name:
            sub += "   ·   %s, level %d" % (who, by_name[who]["level"])
        dj_sub.configure(text=sub)
        draw_level_band()
        load_notes_for(e)
        show_overview(e)
        show_bosses(e)
        show_quests(e)
        if dj_pages.select() == str(prep_box):
            show_preparation(e)
        if changed:
            map_state["personal"] = None
            dj_edit.set(False)
            dj_floor.set("")
        show_map(e)
        check_loot(e)

    CAN_ENTER = "#6a5a24"          # the band from the entry level up to the recommended

    def draw_level_band(_event=None):
        dj_band.delete("all")
        entry = picked_entry()
        if not entry:
            return
        enter, low, high = entry["levels"]
        who = dj_who.get()
        level = by_name.get(who, {}).get("level")
        end = max(60, high, level or 1)
        left, right = px(14), max(px(90), dj_band.winfo_width() - px(16))
        y = px(19)
        def x(n):
            return left + (right - left) * (n - 1) / (end - 1)
        dj_band.create_line(left, y, right, y, fill=theme.BORDER, width=px(3))
        entry_shown = bool(enter and enter < low)
        if entry_shown:
            # Can enter from here, but it's below the recommended range.
            dj_band.create_line(x(enter), y, x(low), y, fill=CAN_ENTER, width=px(7))
            dj_band.create_line(x(enter), y - px(5), x(enter), y + px(5),
                                fill=theme.WARN, width=px(2))
        dj_band.create_line(x(low), y, max(x(low) + 2, x(high)), y,
                            fill=theme.GOOD, width=px(7))
        if level:
            dj_band.create_line(x(level), y - px(7), x(level), y + px(6),
                                fill=theme.GOLD, width=px(2))
        # Labels, most important first; one that would overlap a label
        # already placed tries the other side of the line, else is left out.
        labels = []
        if level:
            labels.append((level, "%s %d" % (who, level), theme.GOLD, "above"))
        if entry_shown:
            labels.append((enter, "enter %d" % enter, theme.WARN, "below"))
        labels.append((low, "min %d" % low, theme.GOOD, "below"))
        if high != low:
            labels.append((high, "max %d" % high, theme.GOOD, "below"))
        labels += [(1, "1", theme.DIM, "below"), (end, str(end), theme.DIM, "below")]
        placed = []
        for n, text, colour, side in labels:
            for where in (side, "below" if side == "above" else "above"):
                ty, anchor = (y + px(6), "n") if where == "below" else (y - px(6), "s")
                item = dj_band.create_text(x(n), ty, anchor=anchor, text=text,
                                           fill=colour, font=theme.font(-1))
                x1, y1, x2, y2 = dj_band.bbox(item)
                if x1 < 0:
                    dj_band.move(item, -x1, 0)
                elif x2 > dj_band.winfo_width():
                    dj_band.move(item, dj_band.winfo_width() - x2, 0)
                x1, y1, x2, y2 = dj_band.bbox(item)
                if any(x1 < b[2] + px(4) and b[0] < x2 + px(4) and y1 < b[3] and b[1] < y2
                       for b in placed):
                    dj_band.delete(item)
                    continue
                placed.append((x1, y1, x2, y2))
                break
    dj_band.bind("<Configure>", draw_level_band)

    def dungeon_picked(_event):
        selected = dungeon_tab.tree.selection()
        entry = dungeon_rows.get(selected[0]) if selected else None
        if not entry:
            map_follow.select("instance", None)
        elif entry["name"] != dungeon_state["picked"]:
            show_dungeon(entry)

    # Mouse, keyboard and programmatic selection share one path. Unlike a
    # detail link, picking an instance must not clear the drawer history.
    dungeon_tab.tree.bind("<<TreeviewSelect>>", dungeon_picked)

    # ---- the bosses and what they drop ----------------------------------------
    def bosses_of(e):
        """[{name, level, rare, trash, description, loot: [{id, name, slot}]}]."""
        if e["fdj"]:
            return [b for b in e["fdj"]["bosses"] if not b["hidden"]]
        if e["al"]:
            return [{"name": b["name"], "level": None, "rare": False, "trash": False,
                     "description": "", "loot": [{"id": i, "name": "", "slot": ""}
                                                 for i in b["items"]]}
                    for b in e["al"]["bosses"]]
        return []

    def reward_ids(e):
        if not e["fdj"]:
            return []
        return [r["id"] for q in e["fdj"]["quests"] for r in q["reward_items"]]

    def dungeon_sources(e, who, completed):
        drops = defaultdict(list)
        for boss in bosses_of(e):
            for item in boss["loot"]:
                if boss["name"] not in drops[item["id"]]:
                    drops[item["id"]].append(boss["name"])
        side = "Horde" if faction_of(who) == "H" else "Alliance"
        for quest in (e["fdj"] or {}).get("quests", ()):
            if (quest.get("unavailable") or quest.get("hidden") or quest["id"] in completed
                    or quest["faction"] not in ("Both", side)
                    or quest["classes"] and by_name[who]["class"] not in quest["classes"]):
                continue
            for item in quest["reward_items"]:
                drops[item["id"]].append(quest["name"])
        return drops

    def sync_dungeon_scores():
        """Forget scores made with another look-ahead, role or roster:
        True when they were thrown away."""
        prefs = load_raw_roles().get("_prefs") or {}
        signature = (levels_ahead(), tuple((char_key(w), role_for(w, by_name[w]["class"]),
                                            prefs.get(char_key(w)))
                                           for w in visible()))
        if signature != dungeon_state.get("score_inputs"):
            dungeon_state["score_inputs"] = signature
            dungeon_state["epoch"] = dungeon_state.get("epoch", 0) + 1
            dj_fits.clear()
            dj_later.clear()
            dj_scored.clear()
            loot_gains.clear()
            return True
        return False

    def score_request(name):
        return dungeon_state.get("epoch", 0), name

    def checking(name):
        return score_request(name) in dungeon_state.get("pending", ())

    def check_loot(e):
        """Score every drop and quest reward of the dungeon for each shown
        character (as Find upgrades would), in the background."""
        name = e["name"]
        sync_dungeon_scores()
        if name in dj_fits or not gearplan or checking(name):
            show_fit_note(e)
            return
        people = [w for w in visible() if can_enter(e, w) and
                  by_name[w]["level"] >= e["levels"][1] - 6]
        if not people:
            dj_fits[name] = {}
            show_fit_note(e)
            return
        ids = sorted({it["id"] for b in bosses_of(e) for it in b["loot"]} |
                     set(reward_ids(e)))
        request = score_request(name)
        dungeon_state.setdefault("pending", set()).add(request)
        dj_loot_note.configure(text="Checking the drops for %s..." % ", ".join(people))
        download = bool(wowhead and auto_var.get() and not fetching["busy"])
        if download:
            fetching["busy"] = True

        soon = levels_ahead()
        saved_prefs = load_raw_roles().get("_prefs") or {}
        prefs = {w: saved_prefs.get(char_key(w)) for w in people}
        roles = {w: role_for(w, by_name[w]["class"]) for w in people}
        gear_of = {w: equipment.get(w, {}).get("slots", {}) for w in people}
        worn_ids = sorted({it["item_id"] for g in gear_of.values() for it in g.values()})

        def work():
            fits, later, rows_of = {}, {}, {}
            try:
                plan = quest_planner()
                if plan is None:
                    raise RuntimeError("Questie's data could not be read")
                # Each character's own reward pool: quests of the other
                # faction, another class or already done are left out.
                sources = {w: dungeon_sources(e, w, plan.completed.get(w, ()))
                           for w in people}
                if download:
                    wowhead.prime(ids + worn_ids, with_icons=False)
                cache = wowhead.load_cache() if wowhead else {}
                # What they wear too: a worn item without stats isn't scored
                # as an empty slot.
                tips = {i: (cache.get(str(i)) or {}).get("lines") for i in ids + worn_ids}
                itemdb = item_db()
                source = [{"kind": "dungeon", "name": name, "boss": ""}]
                for who in people:
                    row = by_name[who]
                    found = {i: source for i in sources[who]}
                    gear = gear_of[who]
                    worn = {sid: it["item_id"] for sid, it in gear.items()}
                    links = {sid: it.get("link") for sid, it in gear.items()}
                    # Upgrades within the usual look-ahead; and, apart, the
                    # ones they can only wear later (by the dungeon's top level).
                    far = max(soon, e["levels"][2] - row["level"])
                    rows, _places, _cur = plan.upgrades(
                        row["class"], row["level"], roles[who], worn,
                        tips, found, ahead=far, itemdb=itemdb, links=links, prefs=prefs[who])
                    best, late = {}, {}
                    kept = rows_of.setdefault(who, {})
                    for r in rows:
                        if r["item"] not in found:
                            continue
                        r["dungeon_origins"] = sources[who][r["item"]]
                        kept.setdefault(r["item"], {})[r["slot_id"]] = r
                        # Moving the worn weapon to the other hand can beat
                        # either plain swap: count the best way to wear it.
                        gain = r["gain"]
                        req = (r.get("info") or {}).get("req") or 0
                        if req > row["level"] + soon:
                            if gain > late.get(r["item"], (0, 0))[0]:
                                late[r["item"]] = (gain, req)
                        else:
                            best[r["item"]] = max(best.get(r["item"], 0), gain)
                    fits[who], later[who] = best, late
            except Exception as err:
                errlog.note()
                root.after(0, lambda err=err: done(None, err))
                return
            root.after(0, lambda: done((fits, later, rows_of), None))

        def done(fits, err):
            if download:
                fetching["busy"] = False
                root.after(0, drain_fetch_queue)
            dungeon_state["pending"].discard(request)
            if request != score_request(name):
                return
            if err is not None:
                if picked_entry() and picked_entry()["name"] == name:
                    dj_loot_note.configure(text="Could not check the drops: %s" % err)
                return
            fits, later, rows_of = fits
            dj_fits[name] = fits
            dj_later[name] = later
            dj_scored[name] = rows_of
            for who, best in fits.items():
                for item_id, gain in best.items():
                    loot_gains.setdefault(item_id, {})[who] = gain
            if wowhead:
                art["cache"] = wowhead.load_cache()
            if dungeon_state["picked"] == name:
                current = picked_entry()
                if current:
                    show_overview(current)
                    show_bosses(current)
                    show_quests(current)
                    show_fit_note(current)

        threading.Thread(target=work, daemon=True).start()

    def show_fit_note(e):
        if checking(e["name"]):
            return
        fits = dj_fits.get(e["name"])
        if fits is None:
            dj_loot_note.configure(text="")
        elif not fits:
            dj_loot_note.configure(text="Nobody shown is near its level.")
        else:
            selected = [w for w in dj_people() if w in fits]
            dj_loot_note.configure(text=("Scored for " + selected[0] if len(selected) == 1
                                   else "Scored for %d characters" % len(selected)))

    def gains_for(e, item_id):
        """[(who, gain)] best first, for the people the pages are for."""
        fits = dj_fits.get(e["name"]) or {}
        people = set(dj_people())
        return sorted(((w, g[item_id]) for w, g in fits.items()
                       if w in people and item_id in g), key=lambda t: -t[1])

    def gains_text(gains):
        return ", ".join("%s +%.1f" % (w, g) for w, g in gains)

    def later_for(e, item_id):
        """[(who, gain, level)] for those who can only wear it later."""
        later = dj_later.get(e["name"]) or {}
        people = set(dj_people())
        return sorted(((w, g[item_id][0], g[item_id][1]) for w, g in later.items()
                       if w in people and item_id in g), key=lambda t: t[2])

    def later_text(rows):
        return ", ".join("%s at %d (+%.1f)" % (w, lvl, g) for w, g, lvl in rows)

    def encounter_names(e):
        name = e["name"]
        listed = [b["name"] for b in bosses_of(e)]
        entry = note_entry(name)
        for data in entry.get("strategies", {}).values():
            listed.extend(data.get("bosses", {}))
        listed.extend((instanceref.default_strategy(name) or {}).get("bosses", {}))
        return strategies.boss_order(the_journal(), name, listed, {})

    def encounters(e):
        rows = {b["name"]: b for b in bosses_of(e)}
        for name in encounter_names(e):
            rows.setdefault(name, dict(name=name, level=None, rare=False, trash=False,
                                       description="", loot=[]))
        return rows

    def refresh_strategy_list(e, personal=False):
        name = e["name"]
        bosses = encounters(e)
        data = strategies.active(name, note_entry(name))
        routes = route_entry(name).get("routes", {}) if personal else None
        order = strategies.boss_order(the_journal(), name, bosses, routes,
                                      default_source.get() == "Estimated")
        values = []
        for i, boss in enumerate(order, 1):
            note = data.get("bosses", {}).get(boss)
            summary = strategies.summary(note)
            values.append((boss, (i, boss, summary), ("noted",) if note else ()))
        if values != dungeon_state.get("strategy_rows"):
            dungeon_state["strategy_rows"] = values
            boss_list.delete(*boss_list.get_children())
            for i, (_, cells, tags) in enumerate(values):
                boss_list.insert("", "end", iid=str(i), values=cells, tags=tags)
        for i, (boss, _, _) in enumerate(values):
            if boss == dungeon_state["boss"] and boss_list.selection() != (str(i),):
                boss_list.selection_set(str(i))
                boss_list.focus(str(i))
                boss_list.see(str(i))
        return {boss: (i, bosses[boss]) for i, boss in enumerate(order, 1)}

    def strategy_picked(_event):
        selected = boss_list.selection()
        if selected:
            name = dungeon_state["strategy_rows"][int(selected[0])][0]
            if name != dungeon_state["boss"]:
                pick_boss_from_map(name, strategy=True)

    boss_list.bind("<<TreeviewSelect>>", strategy_picked)

    def show_bosses(e):
        dj_boss_tab.clear()
        dj_boss_rows.clear()
        bosses = list(encounters(e).values())
        keep = None
        for n, b in enumerate(bosses, 1):
            useful = any(gains_for(e, it["id"]) for it in b["loot"])
            label = b["name"] + (" (rare)" if b["rare"] else "")
            tags = ("gain",) if useful else ("dim",) if b["rare"] or b["trash"] else ()
            iid = dj_boss_tab.add(("" if b["trash"] else str(n), label,
                                   b.get("level") or ""),
                                  {"#": n, "Boss": label.lower(),
                                   "Level": int(re.sub(r"\D", "", str(b.get("level")))
                                                or 0) if b.get("level") else 0},
                                  tags=tags)
            dj_boss_rows[iid] = b
            if b["name"] == dungeon_state["boss"]:
                keep = iid
        if keep is None and dj_boss_rows:
            keep = next(iter(dj_boss_rows))
        if keep:
            dj_boss_tab.tree.selection_set(keep)
            dungeon_state["boss"] = dj_boss_rows[keep]["name"]
        show_boss()

    dj_boss_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    dj_boss_tab.tree.tag_configure("dim", foreground=theme.DIM)

    def picked_boss():
        e = picked_entry()
        if not e:
            return None, None
        b = encounters(e).get(dungeon_state["boss"])
        return e, b

    def show_portrait(boss):
        j = the_journal()
        path = j.portrait_path(boss) if j and boss and not boss["trash"] else None
        photo = None
        if path and Image and ImageTk:
            if getattr(dj_portrait, "path", None) == path:
                photo = dj_portrait.photo
            else:
                try:
                    with Image.open(path) as image:
                        face = image.convert("RGBA")
                        face.thumbnail((px(96), px(96)), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(face)
                except (OSError, ValueError):
                    pass
        dj_portrait.photo = photo
        dj_portrait.path = path if photo else None
        label = boss["name"] if boss else ""
        if boss and not boss["trash"] and photo is None:
            label += "  ·  Portrait unavailable"
        dj_portrait.configure(image=photo or "", text=label)

    def show_boss():
        save_strategy()
        dj_loot_tab.clear()
        dj_loot_rows.clear()
        e, b = picked_boss()
        show_portrait(b)
        if not b:
            boss_card.clear()
            return
        for it in b["loot"]:
            gains = gains_for(e, it["id"])
            later = later_for(e, it["id"])
            if dj_useful_only.get() and not gains and not later:
                continue
            name = it.get("name") or item_name(it["id"])
            text = gains_text(gains)
            if later:
                text += ("; " if text else "") + "later: " + later_text(later)
            iid = dj_loot_tab.add((name, it.get("slot") or "", text),
                                  {"Item": name.lower(), "Slot": (it.get("slot") or "").lower(),
                                   "Upgrade for": gains[0][1] if gains else 0},
                                  tags=("gain",) if gains else ())
            dj_loot_rows[iid] = it["id"]
        if dj_loot_tab.last_sort:
            dj_loot_tab.resort()
        name_unknown_loot(it["id"] for it in b["loot"])
        name, boss = e["name"], b["name"]
        entry = note_entry(name)
        data = strategies.active(name, entry)
        key = entry["active_strategy"]
        others = strategies.also_has(name, entry, boss)
        hint = "   ·   Also in " + ", ".join(others) if others else ""
        cls = by_name.get(dj_who.get(), {}).get("class")
        role = strategies.viewer_role(cls, role_for(dj_who.get(), cls)) if cls else None
        fallback = settings.get("strategy_role")
        boss_card.show((name, key, boss), entry, data,
                       key == strategies.DEFAULT or bool(dungeon_state.get("notes_blocked")),
                       role, fallback if fallback in strategies.ROLES else "",
                       b.get("description"), hint)

    dj_loot_tab.tree.tag_configure("gain", foreground=theme.GOOD)

    def save_strategy():
        boss_card.save()

    def boss_picked(iid):
        if iid in dj_boss_rows:
            dj_boss_tab.tree.selection_set(iid)
            dungeon_state["boss"] = dj_boss_rows[iid]["name"]
            show_boss()
    dj_clicks.append((dj_boss_tab, boss_picked))
    def open_dj_item(e, item_id, origin, who=None):
        """A dungeon item as the Upgrades page shows it: compared with what the
        character it suits best (or `who`) wears; plain details otherwise."""
        if e and who is None:
            gains = gains_for(e, item_id)
            later = later_for(e, item_id)
            who = gains[0][0] if gains else later[0][0] if later else None
        if e and who:
            open_dj_upgrade(item_id, who, e["name"], origin)
        else:
            open_item(item_id)

    def name_unknown_loot(ids):
        """Raid loot from AtlasLoot comes without names: look up the ones no
        offline source knows (once each, when automatic downloads are on)."""
        asked = dungeon_state.setdefault("named", set())
        missing = [i for i in dict.fromkeys(ids)
                   if i not in asked and item_name(i) == "item %d" % i]
        if missing and wowhead and auto_var.get():
            asked.update(missing)
            run_fetch(missing, False, True)

    def rename_loot_rows():
        """After a Wowhead lookup: put the new names on the loot list."""
        for iid, item_id in dj_loot_rows.items():
            try:
                if dj_loot_tab.tree.set(iid, "Item").startswith("item "):
                    dj_loot_tab.tree.set(iid, "Item", item_name(item_id))
            except tk.TclError:
                pass

    def loot_picked(iid):
        if iid in dj_loot_rows:
            e, b = picked_boss()
            open_dj_item(e, dj_loot_rows[iid], b["name"] if b else "")
    dj_clicks.append((dj_loot_tab, loot_picked))

    # ---- Overview ---------------------------------------------------------------
    def show_overview(e):
        enter, low, high = e["levels"]
        parts = []
        if e["fdj"] and e["fdj"]["description"]:
            parts.append((e["fdj"]["description"] + "\n\n", ""))
        door = entrance_text(e)
        if door or (e["fdj"] and e["fdj"]["location"]):
            parts.append(("Entrance: ", "sub"))
            parts.append(("%s\n" % "  ·  ".join(
                x for x in ((e["fdj"] or {}).get("location"), door) if x), ""))
        bosses = bosses_of(e)
        named = [b for b in bosses if not b["trash"] and not b["rare"]]
        parts.append(("%d bosses" % len(named), "dim"))
        rares = [b for b in bosses if b["rare"]]
        if rares:
            parts.append((", %d rare" % len(rares), "dim"))
        if e["fdj"]:
            parts.append((", %d quests" % len(
                [q for q in e["fdj"]["quests"] if not q["hidden"]]), "dim"))
        parts.append(("\n", ""))

        who_list = dj_people()
        if e.get("raid"):
            parts.append(("\nReadiness\n", "sub"))
            plan = planner.get("obj")
            for who in who_list:
                parts.append(("%s · level %s\n" % (who, by_name[who]["level"]), ""))
                if e["raid"] == "ONYXIA":
                    completed = plan.completed.get(who, ()) if plan else ()
                    status = instanceref.amulet_status(bags.get(who), equipment.get(who), completed)
                    parts.append(("Drakefire Amulet: " + status + "\n", "dim"))
            if not any(b["loot"] for b in bosses):
                parts.append(("Raid loot data unavailable.\n", "dim"))
        for title, guide, url in instanceref.ITINERARIES.get(e["name"], ()):
            parts.extend([("\n" + title + "\n", "sub"), (guide + "\n", ""),
                          ("Source · reviewed " + instanceref.REVIEWED + "\n", "", ("url", url))])
        here = {w: standing_for(e, w) for w in who_list}
        now = sorted((w for w in who_list if here[w] == "in range"),
                     key=lambda w: -by_name[w]["level"])
        parts.append(("\nWho can go\n", "sub"))
        if not now:
            parts.append(("Nobody shown is in range.\n", "dim"))
        groups = defaultdict(list)
        for w in now:
            row = by_name[w]
            role = role_for(w, row["class"])
            groups[gearplan.group_role(role)].append((w, row, role))
        for kind in ("Tank", "Healer", "Damage"):
            if groups.get(kind):
                parts.append(("%s: " % kind, "sub"))
                for n, (w, row, role) in enumerate(groups[kind]):
                    if n:
                        parts.append((", ", ""))
                    parts.append((w, "", ("char", w)))
                    parts.append((" (%d %s, %s)" % (row["level"], row["class"], role),
                                  "dim"))
                parts.append(("\n", ""))
        if len(now) > 1 and not groups.get("Tank"):
            parts.append(("No tank among them (set roles on the Equipment tab).\n", "dim"))
        if len(now) > 1 and not groups.get("Healer"):
            parts.append(("No healer among them.\n", "dim"))
        for label, kind in (("Can enter, below its levels", "can enter"),
                            ("Above its levels", "above")):
            names = [w for w in who_list if here[w] == kind]
            if names:
                parts.append(("%s: %s\n" % (label, ", ".join(
                    "%s (%d)" % (w, by_name[w]["level"]) for w in names)), "dim"))
        barred = [w for w in who_list if not can_enter(e, w)]
        if barred:
            parts.append(("Can't go in (inside the other side's city): %s\n" %
                          ", ".join(barred), "dim"))

        dj_up.clear()
        dj_up_rows.clear()
        fits = dj_fits.get(e["name"])
        later = dj_later.get(e["name"], {})
        origins = defaultdict(list)
        local_names = {}
        for boss in bosses:
            for drop in boss["loot"]:
                if drop.get("name"):
                    local_names[drop["id"]] = drop["name"]
                if boss["name"] not in origins[drop["id"]]:
                    origins[drop["id"]].append(boss["name"])
        for quest in (e["fdj"] or {}).get("quests", ()):
            for reward in quest["reward_items"]:
                if reward.get("name"):
                    local_names[reward["id"]] = reward["name"]
                origins[reward["id"]].append(quest["name"])
        def origin_for(who, iid):
            slots = dj_scored.get(e["name"], {}).get(who, {}).get(iid, {})
            row = next(iter(slots.values()), {})
            return ", ".join(row.get("dungeon_origins", origins[iid]))

        ranked = []
        for who in who_list:
            for iid, gain in (fits or {}).get(who, {}).items():
                ranked.append((0, -gain, iid, who, "Within gear horizon"))
            for iid, (gain, level) in later.get(who, {}).items():
                ranked.append((1, -gain, iid, who, "Level %d" % level))
        ranked.sort()
        for late, neg, iid, who, when in ranked:
            name = local_names.get(iid) or item_name(iid)
            origin = origin_for(who, iid)
            row = dj_up.add((name, origin, who, "%.1f" % -neg, when),
                            {"Item": name.lower(), "Source": origin, "Character": who,
                             "Gain": -neg, "When": (late, when)})
            dj_up_rows[row] = (iid, who, e["name"], origin)
        if dj_up.last_sort:
            dj_up.resort()
        parts.append(("\nUpgrades\n", "sub"))
        if fits is None:
            summary = "Checking gear…" if checking(e["name"]) else "Gear not scored yet."
        elif not any(w in fits for w in who_list):
            summary = "No gear scores for this selection."
        elif not ranked:
            summary = "No scored upgrade for this selection."
        else:
            summary = "%d upgrade%s for %s." % (len(ranked), "" if len(ranked) == 1 else "s",
                      who_list[0] if len(who_list) == 1 else "the characters shown")
        dj_up.footer.configure(text=summary)
        parts.append((summary + "\n", ""))
        if ranked:
            for late, neg, iid, who, when in (ranked[:3] if len(who_list) == 1 else []):
                parts.append((local_names.get(iid) or item_name(iid), "",
                              ("call", lambda iid=iid, who=who: open_dj_upgrade(
                                  iid, who, e["name"], origin_for(who, iid)))))
                parts.append(("  +%.1f  ·  %s%s\n" % (-neg, origin_for(who, iid),
                              "  ·  " + when if late else ""), "dim"))
            parts.append(("View all upgrades\n", "", ("call", lambda: dj_pages.select(dj_up.frame))))
        own = strategies.active(e["name"], note_entry(e["name"]))
        parts.append(("\nStrategy · " + note_entry(e["name"])["active_strategy"] + "\n",
                      "link", ("call", lambda: dj_pages.select(strategy_page))))
        if own.get("general"):
            parts.append((own["general"].strip() + "\n", "note"))
        rich_text(dj_over, parts)

    dj_up.footer.pack(fill="x")
    dj_clicks.append((dj_up, lambda row: row in dj_up_rows and open_dj_upgrade(*dj_up_rows[row])))

    def open_dj_upgrade(item_id, who, dungeon, origin):
        """A dungeon upgrade beside what it would replace: both items' details,
        then the stat-by-stat comparison (as the Equipment tab's Compare). A
        weapon that suits either hand is compared with both, and the ways of
        wearing it (moving the worn weapon across too) are added up."""
        by_slot = (dj_scored.get(dungeon) or {}).get(who, {}).get(item_id)
        if not by_slot:
            open_item(item_id)               # not scored for them: plain details
            return
        slots = sorted(by_slot, key=lambda sid: (sid not in (16, 17), sid))
        if not any(sid in (16, 17) for sid in slots):
            slots = sorted(by_slot, key=lambda sid: -by_slot[sid]["gain"])[:1]
        top = max((by_slot[sid] for sid in slots), key=lambda r: r["gain"])
        gear = (equipment.get(who) or {}).get("slots", {})
        cached = (art["cache"] or {}).get(str(item_id)) or {}
        columns = []
        for sid in slots:
            r = by_slot[sid]
            worn = gear.get(sid)
            columns.append(
                ("Worn: %s" % (worn["name"] if worn else "(empty)"), r.get("replaces_info"),
                 r.get("base", 0), None, "Worn now", sid,
                 worn["item_id"] if worn else None, worn["quality"] if worn else None))
            columns.append(
                (item_name(item_id), r.get("info"), r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"],
                 origin, sid, item_id, cached.get("quality")))
        where = " or ".join("%+.1f directly in the %s" % (by_slot[sid].get("direct_gain", by_slot[sid]["gain"]), SLOT_NAMES.get(sid, "?"))
                            for sid in slots)
        intro = [("%s for %s\n" % (item_name(item_id), who), "head"),
                 ("%s points, from %s\n" % (where, dungeon), "dim"),
                 ("Not your preference · gain adjusted\n" if top.get("not_preferred") else "", "dim"),
                 ("\nThe upgrade: %s\n" % item_name(item_id), "sub")]
        intro += [(line + "\n", "") for line in item_lines(item_id, who)[1:]
                  if line and not line.startswith(("Upgrade for", "From:", "  "))]
        for sid in slots:
            worn = gear.get(sid)
            intro.append((("\nWorn now (%s): " % SLOT_NAMES.get(sid, "?")) if len(slots) > 1
                          else "\nWorn now: ", "sub"))
            if worn:
                intro.append((worn["name"], "", ("call", lambda sid=sid: open_worn(who, sid))))
                intro.append(("\n", ""))
                intro += [(line + "\n", "") for line in item_lines(worn["item_id"], who)[1:]
                          if line and "<Random enchantment>" not in line
                          and not line.startswith(("Upgrade for", "From:", "  "))]
                if " of " in worn["name"]:
                    intro.append(("Its random bonus is counted in the comparison below.\n", "dim"))
                if worn.get("enchant"):
                    intro.append(("Enchanted: %s\n" % (worn.get("enchant_name") or
                                  "enchant %d" % worn["enchant"]), "dim"))
            else:
                intro.append(("Nothing in this slot.\n", "dim"))
        hands = top.get("hands")
        if hands:
            mh, oh = gear.get(16), gear.get(17)
            intro.append(("\nWays to wear it\n", "sub"))
            now = hands[0]["total"] - hands[0].get("raw_gain", hands[0]["gain"])
            kept = {h["key"]: h for h in hands}
            now_off = kept["main"]["off"] if "main" in kept else now - kept["off"]["main"]
            intro.append(("Both hands' points added up, against %.1f now (%s %.1f + %s %.1f).\n" % (
                now, mh["name"] if mh else "empty main hand", now - now_off,
                oh["name"] if oh else "empty off hand", now_off), "dim"))
            for n, h in enumerate(hands):
                intro.append(("%s%s: %.1f + %.1f = %.1f (%+.1f)\n" % (
                    "Best: " if n == 0 else "", h["text"], h["main"], h["off"],
                    h["total"], h["gain"]),
                    "gain" if n == 0 and h["gain"] > 0 else "" if h["gain"] > 0 else "dim"))
        intro.append(("\nComparison\n", "sub"))
        row = by_name.get(who) or {}
        compare_view(who, columns, ("dj-compare", who, dungeon, item_id),
                     lambda: open_dj_upgrade(item_id, who, dungeon, origin),
                     role_for(who, row.get("class") or "Warrior"), intro,
                     panel_max=4)

    # ---- Quests -----------------------------------------------------------------
    def show_preparation(e):
        people = dj_people()
        if not e or not people:
            rich_text(prep_text, [("Choose an instance and a character.", "dim")])
            return
        who = current_character()
        render_preparation(prep_text, e, who if who in people else people[0])

    def open_prep(who, e):
        text = detail_window(("prep", who, e["name"]), "Prepare for " + e["name"],
                             lambda: open_prep(who, e))
        if text is not None:
            render_preparation(text, e, who, build=True)

    def render_preparation(text, e, who, build=False):
        import preparation
        import routeui
        row = by_name.get(who)
        plan = quest_planner()
        zx = quest_zone_xp()
        parts = [(f"{e['name']} · {who}\n", "head")]
        if not build:
            parts.append(("Choose a different character in the list on the left.\n", "dim"))
        if not row or zx is None or plan is None or not can_enter(e, who):
            parts.append(("This faction cannot enter." if not can_enter(e, who) else
                          "Preparation needs a character and QuestieDB quest data.", "bad"))
            rich_text(text, parts)
            return
        done = plan.completed.get(who, set())
        log = quest_logs.get(who, set())
        finished = {i for i, status in (quest_progress.get(who) or {}).items() if status == 1}
        view = zx.route_view(log, prof_rows.get(who), reps.get(who), row.get("known_spells"), factions)
        prep = preparation.guide(view, e, row, done, log, finished, bags.get(who), equipment.get(who))
        if build:
            journey = quest_journey(view, row, who)
            tasks = preparation.tasks(view, prep, row["level"], log, zone_pace())
            route = view.plan_route(row["class"], row["race"], row["level"], done, log,
                                    where=where_is(who), journey=journey, tasks=tasks)
            if tasks:
                parts.append(("Open outdoor steps · XP is for completing the quest. "
                              "After logout or /reload, press F5 for the next steps.\n", "dim"))
                routeui.stops(parts, route, journey, who in loaded.get("quest_partial", {}),
                              partial(open_outdoor, who=who))
            else:
                parts.append(("No open outdoor steps with known locations. Check the chains below.\n", "dim"))
        else:
            parts.append(("Build a prep route\n", "link", ("call", partial(open_prep, who, e))))
        parts.append(("\nKeys and items to bring\n", "sub"))
        if not prep["items"]:
            parts.append(("No key or quest item recorded for this run.\n", "dim"))
        for item, label, status in prep["items"]:
            parts.append((label, "", ("item", item)) if item else (label, ""))
            parts.append(("  " + status + "\n", "dim"))
        if e.get("raid") == "BARROW":
            parts.append(("Optional door · Check the shard and reputation requirements in game. "
                          "The second quest lists 2 Arcanite Bars, a Greater Eternal Essence "
                          "and an Intricate Filigree.\n", "dim"))
        if not prep["paths"]:
            parts.append(("\nNo applicable quest chains recorded.\n", "dim"))
        journal_quests = {q["id"]: q for q in (e.get("fdj") or {}).get("quests", ())}
        for target, steps in prep["paths"]:
            parts.append(("\n" + steps[-1][1] + "\n", "sub"))
            for i, name, state, either in steps:
                prefix = ("One of · " if either else "") + ("✓ " if state == "done" else "")
                parts.append((f"{prefix}{name}  #{i}", "", ("quest", i)))
                parts.append(("  " + state + "\n", "gain" if state in ("done", "available now") else "dim"))
                if i not in prep["actions"]:
                    continue
                action, spot = prep["actions"][i]
                if spot:
                    zone, x, y = spot[:3]
                    person = spot[3] if len(spot) > 3 else ""
                    label = view.zone_name(zone)
                    pin = (x, y, None, person or name, "Preparation")
                    parts.append(("    " + action + " · " + (person + ", " if person else "") +
                                  f"{label} {x:.0f},{y:.0f}  ", ""))
                    parts.append(("Map\n", "link", ("call", partial(open_outdoor, label, who=who, stop=pin))))
                elif action == "Inside instance":
                    parts.append(("    Continue inside the instance.\n", "dim"))
                else:
                    # Item drops such as The Unsent Letter have no outdoor giver.
                    hint = journal_quests.get(i, {}).get({"Pick up": "pickup", "Objective": "objective",
                                                          "Hand in": "turnin"}.get(action))
                    if hint:
                        parts.append(("    " + hint + "\n", "dim"))
                        continue
                    detail = view.db.quest_details(i, view.zones) or {}
                    places = detail.get("starts" if action == "Pick up" else "ends") or []
                    label = ", ".join(filter(None, places[0][2:4])) if places and action != "Objective" else ""
                    parts.append((f"    {action} · {label or 'location unconfirmed'} · no map pin\n", "dim"))
        rich_text(text, parts)

    def quest_state(q, who):
        """(status text, sort key, style) for one character."""
        plan = planner.get("obj")
        row = by_name.get(who) or {}
        done = plan.completed.get(who, set()) if plan else set()
        if q["id"] in done:
            return "done", 5, "dim"
        if q["id"] in (quest_logs.get(who) or ()):
            return "in the log", 0, "gain"
        side = "H" if faction_of(who) == "H" else "A"
        if q["faction"] in ("Alliance", "Horde") and q["faction"][0] != side:
            return None
        if q["classes"] and row.get("class") not in q["classes"]:
            return None
        if row.get("level", 0) < (q["requires"] or 0):
            return "needs level %d" % q["requires"], 3, "dim"
        zx = quest_zone_xp()
        info = (zx.info(q["id"]) or {}) if zx else {}
        if q.get("unavailable"):
            return "unavailable", 4, "dim"
        if not plan or who not in plan.completed:
            return "history unknown", 2, "dim"
        j = the_journal()
        lead = j.lead_in(q["id"]) if j else []
        pre = (info.get("pre_all") or [])
        either = (info.get("pre_any") or [])
        missing = [qid for qid in pre if qid not in done]
        if missing or (either and not any(qid in done for qid in either)):
            ids = missing or either
            first = (zx.info(ids[0]) or {}).get("name") or "Quest #%s" % ids[0]
            prefix = "Needs " if missing else "Needs one of "
            return prefix + first + (" +%d" % (len(ids)-1) if len(ids)>1 else ""), 2, "dim"
        pending = [step for step in lead if step["id"] not in done and not step.get("breadcrumb")]
        if pending and not (pre or either):
            step = pending[0]
            return "See lead-in: " + (step.get("name") or "#%s" % step["id"]), 2, "dim"
        if not info:
            return "eligibility unverified", 2, "dim"
        return "can take it", 1, "gain"

    def quests_of(e):
        """[{id, name, level, requires, faction, ...}]: the journal's quests,
        or Questie's dungeon quests without it."""
        if e["fdj"]:
            return [q for q in e["fdj"]["quests"] if not q["hidden"]]
        zx = quest_zone_xp()
        if zx is None:
            return []
        out, seen = [], set()
        for w in dj_people():
            row = by_name[w]
            plan = planner.get("obj")
            try:
                found = zx.dungeon_quests(e["al"]["name"] if e["al"] else e["name"],
                                          row["class"], row["race"], row["level"],
                                          plan.completed.get(w, set()) if plan else set(),
                                          also=e["key"])
            except Exception:
                errlog.note()
                found = []
            for qid, _state in found:
                if qid in seen:
                    continue
                seen.add(qid)
                info = zx.info(qid) or {}
                out.append({"id": qid, "name": info.get("name") or "quest %d" % qid,
                            "level": info.get("level") or 0, "requires": info.get("req") or 0,
                            "faction": "Both", "classes": None, "pickup": "", "turnin": "",
                            "objective": "", "note": "", "warning": "", "rewards": "",
                            "reward_items": [], "inside": False, "hidden": False})
        return out

    def show_quests(e):
        dj_quest_tab.clear()
        dj_quest_rows.clear()
        people = dj_people()
        keep = None
        for q in quests_of(e):
            states = [(w, quest_state(q, w)) for w in people]
            states = [(w, s) for w, s in states if s]
            if not states:
                continue
            if len(people) == 1:
                status = states[0][1][0]
            else:
                by = defaultdict(list)
                for w, s in states:
                    by[s[0]].append(w)
                status = "; ".join("%s: %s" % (k, ", ".join(v))
                                   for k, v in sorted(by.items(),
                                                      key=lambda t: _state_rank(t[0])))
            best = min(s[1] for _w, s in states)
            style = "gain" if best <= 1 else "dim"
            side = {"Alliance": "Alliance", "Horde": "Horde"}.get(q["faction"], "Both")
            iid = dj_quest_tab.add((q["name"], q["level"] or "", side, status),
                                   {"Quest": q["name"].lower(), "Level": q["level"] or 0,
                                    "Side": side, "Status": (best, status)},
                                   tags=(style,))
            dj_quest_rows[iid] = q
            if q["id"] == dungeon_state["quest"]:
                keep = iid
        if not dj_quest_tab.last_sort:
            dj_quest_tab.sort("Level", toggle=False)
        else:
            dj_quest_tab.resort()
        if keep is None and dj_quest_rows:
            keep = dj_quest_tab.tree.get_children()[0]
        if keep:
            dj_quest_tab.tree.selection_set(keep)
            show_dj_quest(dj_quest_rows[keep])
        else:
            rich_text(dj_quest_text, [("No quests here for %s." % (
                people[0] if len(people) == 1 else "the characters shown"), "dim")])

    def _state_rank(text):
        order = ("in the log", "can take it", "Needs ", "See lead-in", "needs level",
                 "done")
        return next((n for n, k in enumerate(order) if text.startswith(k)), 9)

    dj_quest_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    dj_quest_tab.tree.tag_configure("dim", foreground=theme.DIM)

    def show_dj_quest(q):
        dungeon_state["quest"] = q["id"]
        e = picked_entry()
        parts = [(q["name"], "head", ("quest", q["id"])), ("\n", "")]
        bits = []
        if q["level"]:
            bits.append("Level %d" % q["level"])
        if q["requires"]:
            bits.append("can start at %d" % q["requires"])
        if q["faction"] in ("Alliance", "Horde"):
            bits.append(q["faction"] + " only")
        if q["classes"]:
            bits.append(", ".join(q["classes"]) + " only")
        if bits:
            parts.append((", ".join(bits) + "\n", "dim"))
        zx = quest_zone_xp()
        info = (zx.info(q["id"]) or {}) if zx else {}
        j = the_journal()
        lead = j.lead_in(q["id"]) if j else []
        if lead or info.get("pre_all") or info.get("pre_any"):
            heading = ("Requires all · Questie" if info.get("pre_all") else
                       "Requires one of · Questie" if info.get("pre_any") else
                       "Lead-in · ForeverDungeonJournal")
            def jump_to_requirements():
                start = dj_quest_text.search(heading, "1.0", stopindex="end")
                if start:
                    dj_quest_text.yview(start)
            parts.append(("View prerequisites and lead-in\n", "", ("call", jump_to_requirements)))
        if q["objective"]:
            parts.append(("\n" + q["objective"] + "\n", ""))
        if q["pickup"]:
            parts.append(("\nPick it up: ", "sub"))
            parts.append((q["pickup"] + "\n", ""))
        if q["turnin"]:
            parts.append(("Hand it in: ", "sub"))
            parts.append((q["turnin"] + "\n", ""))
        if q["note"]:
            parts.append(("\n" + q["note"] + "\n", "dim"))
        if q["warning"]:
            parts.append((q["warning"] + "\n", "bad"))
        if q["reward_items"]:
            parts.append(("\n%s\n" % ("Choose one reward:" if q["choice"] else "Rewards:"),
                          "sub"))
            for r in q["reward_items"]:
                parts.append(("   ", ""))
                origin = "Quest: %s" % q["name"]
                parts.append((r["name"] or item_name(r["id"]), "",
                              ("call", lambda i=r["id"], o=origin: open_dj_item(e, i, o))))
                gains = gains_for(e, r["id"]) if e else []
                if gains:
                    parts.append(("  upgrade for ", "gain"))
                    for n, (w, g) in enumerate(gains):
                        parts.append((", " if n else "", "gain"))
                        parts.append(("%s +%.1f" % (w, g), "",
                                      ("call", lambda i=r["id"], o=origin, w=w:
                                       open_dj_item(e, i, o, w))))
                parts.append(("\n", ""))
        elif q["rewards"]:
            parts.append(("\nRewards: %s\n" % q["rewards"].replace("\n", ", "), "dim"))
        people = dj_people()
        for w in people:
            s = quest_state(q, w)
            if s:
                parts.append(("%s: " % w, "sub"))
                parts.append(("%s\n" % s[0], s[2]))
        for field, title in (("pre_all", "Requires all"), ("pre_any", "Requires one of")):
            ids = info.get(field) or ()
            if ids:
                parts.append(("\n%s · Questie\n" % title, "sub"))
                for qid in ids:
                    name = (zx.info(qid) or {}).get("name") or "Quest"
                    parts.append(("%s (#%s)\n" % (name, qid), "", ("quest", qid)))
        if lead:
            parts.append(("\nLead-in · ForeverDungeonJournal\n", "sub"))
            plan = planner.get("obj")
            who = people[0] if len(people) == 1 else None
            for n, step in enumerate(lead, 1):
                qid = step["id"]
                parts.append(("%d. %s (#%d)" % (n, step.get("name") or "Quest", qid),
                              "", ("quest", qid)))
                states = []
                if step.get("breadcrumb"):
                    states.append("optional lead")
                if step.get("itemStep"):
                    states.append("item step")
                if who:
                    if qid in (quest_logs.get(who) or {}):
                        states.append("in the log")
                    elif plan and who in plan.completed:
                        states.append("done" if qid in plan.completed[who] else "not recorded complete")
                    else:
                        states.append("history unknown")
                parts.append(("  ·  " + ", ".join(states) + "\n" if states else "\n", "dim"))
                for key, label in (("pickup", "Pick up"), ("objective", "Objective"), ("turnin", "Turn in")):
                    if isinstance(step.get(key), str) and step[key]:
                        parts.append(("    %s: %s\n" % (label, step[key]), ""))
        # The quests that lead to it, from Questie, for the first character
        # who hasn't done it.
        who = next((w for w in people if (quest_state(q, w) or ("done",))[0] != "done"),
                   people[0] if people else None)
        plan = planner.get("obj")
        if who and plan and not lead:
            chain = quest_chain(q["id"], who, plan.completed.get(who, set()),
                                quest_logs.get(who, set()))
            if chain:
                parts += chain
        rich_text(dj_quest_text, parts)

    def dj_quest_picked(iid):
        if iid in dj_quest_rows:
            dj_quest_tab.tree.selection_set(iid)
            show_dj_quest(dj_quest_rows[iid])
    dj_clicks.append((dj_quest_tab, dj_quest_picked))

    # ---- Map --------------------------------------------------------------------
    map_state = {"photo": None, "box": None, "floor": 1, "markers": []}

    def request_game_floors(j, name):
        requests = j.game_requests
        if not game_addons or name not in gamemaps.FLOORS or name in requests:
            return
        requests.add(name)    # avoid duplicate requests during resize

        def loaded(floors):
            if j is not dungeon_state.get("journal") or requests is not j.game_requests:
                return
            if map_source_pick.instate(["pressed"]) or variant_pick.instate(["pressed"]):
                root.after(80, lambda: loaded(floors))
                return
            before = j.source(name)
            j.replace_game_floors(name, floors or [])
            map_state["key"] = None
            e = picked_entry()
            if e and e["name"] == name:
                if j.source(name) != before:
                    map_state["personal"] = None
                    dj_edit.set(False)
                    dj_floor.set("")
                show_map(e)

        reference = j.source_floors(name, "journal")
        request_map(lambda maps: maps.floors(name, reference), loaded)

    def show_map(e):
        j = the_journal()
        have = j.sources(e["name"]) if j else []
        map_source_pick.configure(values=[label for _key, label in have])
        used = j.source(e["name"]) if j else None
        keys = [key for key, _label in have]
        if used in keys:
            map_source_pick.current(keys.index(used))
        else:
            map_source_pick.set("")
        map_source_pick.configure(state="readonly" if have else "disabled")
        floors = j.floors(e["name"]) if j else []
        labels = []
        for n, f in enumerate(floors, 1):
            labels.append("Floor %d%s" % (n, ": " + f["label"] if f["label"] else ""))
        dj_floor_pick.configure(values=labels)
        strategy_floor.configure(values=labels, state="readonly" if labels else "disabled")
        if labels and dj_floor.get() not in labels:
            dj_floor.set(labels[0])
        if not labels:
            dj_floor.set("")
        draw_map()

    def current_floor():
        values = list(dj_floor_pick.cget("values") or ())
        try:
            return values.index(dj_floor.get()) + 1
        except ValueError:
            return 1

    def own_route(name, floor):
        routes = route_entry(name).get("routes") or {}
        return routes.get(str(floor))

    def select_route_step(_event):
        steps = map_state.get("steps", ())
        index = route_step.current()
        if 0 <= index < len(steps):
            leg = steps[index]
            map_state["step"] = index
            if leg["floor"] > len(dj_floor_pick.cget("values")):
                return
            dj_floor_pick.current(leg["floor"] - 1)
            draw_map()

    route_step.bind("<<ComboboxSelected>>", select_route_step)
    trace_jobs = set()

    def estimate_route(j, name, floor):
        key = name, floor, j.source(name)
        if key in j._routes:
            return j._routes[key]
        # Snapshot both inputs on Tk. A late Game load or a source change
        # must not mix one picture's grid with another picture's stops.
        img = j.floor_image(name, floor)
        job = j, key, id(img)
        if job not in trace_jobs:
            suggested = j.stops(name, floor)
            recorded = routeorder.recorded(name, key[2], floor, suggested)
            if recorded:
                j._routes[key] = recorded
                return recorded
            points = [(x, y) for x, y, _ in suggested]
            if len(points) < 2:
                j._routes[key] = []
                return []
            trace_jobs.add(job)

            def worker():
                try:
                    legs = journal.trace(journal.build_grid(img), points)
                except Exception:
                    errlog.note()
                    legs = []
                root.after(0, finished, legs)

            def finished(legs):
                trace_jobs.discard(job)
                if j._images.get(key) is not img:
                    return  # invalidated by a cache rebuild
                j._routes[key] = legs
                if (j is the_journal() and dungeon_state["picked"] == name and
                        current_floor() == floor and j.source(name) == key[2]):
                    draw_map()

            threading.Thread(target=worker, daemon=True).start()
        return []

    def draw_map(_event=None):
        planning = dj_pages.select() == str(strategy_page)
        canvas = strategy_map if planning else dj_map
        if (not planning and dj_pages.select() != str(dj_map_page)) or not canvas.winfo_ismapped():
            return
        canvas.delete("all")
        canvas.floor_box = canvas.floor_image = None
        canvas.coords_label.configure(text="")
        canvas.coords_label.button.state(["disabled"])
        variant_pick.set("")
        variant_pick.configure(values=())
        map_state["box"] = None
        route_text.configure(text="")
        route_step.configure(values=())
        route_step.set("")
        route_step.pack_forget()
        map_state["markers"] = []
        e = picked_entry()
        j = the_journal()
        if e and j:
            request_game_floors(j, e["name"])
        own_pic = bool(e and journal.own_picture(HERE, e["name"]))
        source = j.source(e["name"]) if e and j else None
        status = ""
        if e and j and source != "game" and j.wants_game(e["name"]):
            name = e["name"]
            loading = game_addons and name in gamemaps.FLOORS and name not in j.game_floors
            status = "Loading Game map…" if loading else "Game map unavailable."
            if source:
                status += " Showing %s." % dict(j.SOURCES)[source]
        map_status.configure(text=status)
        if source == "journal":
            default_source_pick.pack(side="left", after=dj_floor_pick)
        else:
            default_source_pick.pack_forget()
        if e and j:
            picture_button.configure(text="Change picture…" if own_pic else "Use a picture…")
            picture_button.pack(side="right")
        else:
            picture_button.pack_forget()
        if own_pic and source == "own":
            unpicture_button.pack(side="right", padx=(0, 4))
        else:
            unpicture_button.pack_forget()
        if planning and e:
            ordered = refresh_strategy_list(e, selected_personal(e))
            strategy_source.configure(text="No interior map")
        if not e or not j or (not e["fdj"] and not j.floors(e["name"])):
            for control in (edit_button, dj_reset, route_export):
                control.state(["disabled"])
            default_source_pick.configure(state="disabled")
            dj_edit.set(False)
            dj_legend.configure(text="")
            dj_map_note.configure(text="")
            canvas.create_text(20, 20, anchor="nw", fill=theme.DIM, font=theme.font(1),
                               text="Maps come from the Dungeon Journal addon."
                               if not j else "The Dungeon Journal has no map of this "
                               "dungeon.")
            return
        entry_notes = route_entry(e["name"])
        active = entry_notes.get("active_route", "My route")
        names = sorted(dungeonshare.variants(entry_notes), key=str.casefold)
        personal = map_state.get("personal") == (e["name"], map_source(e["name"]), active) and active in names
        floor = current_floor()
        steps = j.itinerary(e["name"]) if source == "journal" else []
        authored = [s for s in steps if s["floor"] == floor]
        forced = default_source.get() == "Estimated"
        default_label = routeorder.label(authored, forced)
        if planning:
            label = dict(j.SOURCES).get(source, "No interior map")
            route = active if personal else default_label
            credit = "  ·  " + journal.ATLAS_CREDIT if source == "atlas" else ""
            strategy_source.configure(text=f"{label}  ·  {route}{credit}", wraplength=max(150, floor_bar.winfo_width() - 340))
        empty_picture = source == "own" and not names
        variant_pick.configure(values=["Draw your route" if empty_picture else default_label]
                               + ["Personal: " + n for n in names],
                               state="disabled" if empty_picture else "readonly")
        variant_pick.current(names.index(active) + 1 if personal else 0)
        route_export.state(["!disabled"] if personal and any(entry_notes.get("routes", {}).values()) else ["disabled"])
        edit_button.state(["!disabled"] if personal or empty_picture else ["disabled"])
        default_source_pick.configure(state="disabled" if personal or source != "journal"
                                      else "readonly")
        if not personal:
            dj_edit.set(False)

        if not j.floors(e["name"]):
            edit_button.state(["disabled"])
            dj_edit.set(False)
            dj_map_note.configure(text="Interior floor map unavailable. Use Entrance map to see the outdoor approach.")
            dj_reset.state(["disabled"])
            dj_legend.configure(text="")
            canvas_text = ("The Dungeon Journal has no interior map of this %s. If you have a "
                           "picture of one (a map from a guide or wiki, saved to your computer), "
                           "choose Use a picture… to show it here and draw your own routes on it."
                           % ("raid" if e.get("raid") else "dungeon"))
            itinerary = instanceref.ITINERARIES.get(e["name"], ())
            if itinerary:
                canvas_text += "\n\n" + "\n\n".join(title + "\n" + guide for title, guide, _ in itinerary)
            canvas.create_text(12, 12, anchor="nw", fill=theme.TEXT, width=max(150, canvas.winfo_width()-24),
                               font=theme.font(1), text=canvas_text)
            return
        img = j.floor_image(e["name"], floor) if Image else None
        cw, ch = max(50, canvas.winfo_width()), max(50, canvas.winfo_height())
        if img is None:
            canvas.create_text(20, 20, anchor="nw", fill=theme.DIM, font=theme.font(1),
                               text="No picture of this floor%s." % (
                                   "" if Image else " (needs Pillow)"))
            box = (0, 0, cw, ch)
        else:
            scale = min(cw / img.width, ch / img.height)
            w, h = max(1, int(img.width * scale)), max(1, int(img.height * scale))
            key = (e["name"], source, floor, w, h)
            if map_state.get("key") != key:
                map_state["photo"] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
                map_state["key"] = key
            x0, y0 = (cw - w) // 2, (ch - h) // 2
            canvas.create_image(x0, y0, anchor="nw", image=map_state["photo"])
            box = (x0, y0, w, h)
        map_state["box"] = box if img else None
        if Image:
            # Some Journal floors supply positions without artwork. Preserve
            # that vector view without enabling route editing on a blank floor.
            canvas.floor_box = box
            canvas.floor_image = img or Image.new("RGB", box[2:], theme.PANEL)
            canvas.floor_title = f"{e['name']}  ·  Floor {floor}"
            canvas.coords_label.button.state(["!disabled"])
        x0, y0, w, h = box

        def at(x, y):
            return x0 + x * w, y0 + y * h

        m = j.markers(e["name"], floor)
        own = own_route(e["name"], floor)
        show_own = personal
        use_authored = not personal and not forced and authored
        stops = [tuple(p) for p in own] if own and show_own else None
        if use_authored and steps:
            labels = ["%d. Floor %d - %s" % (i, s["floor"], s.get("boss") or s.get("spot")
                      or ("To floor %s" % s["to"] if s.get("to") else "Waypoint"))
                      for i, s in enumerate(steps, 1)]
            route_step.pack(fill="x", before=variant_bar)
            route_step.configure(values=labels)
            index = map_state.get("step", 0)
            if not 0 <= index < len(steps) or steps[index]["floor"] != floor:
                index = next((i for i, s in enumerate(steps) if s["floor"] == floor), -1)
            if index >= 0:
                route_step.current(index)
                route_text.configure(text=steps[index]["instruction"])
        map_state["steps"] = steps
        if stops:
            # Your own route goes straight from stop to stop: you place as
            # many as the way needs.
            legs = [([a, b], True) for a, b in zip(stops, stops[1:])]
        elif show_own or source == "own" or (source == "game" and not m):
            legs = []
        elif use_authored:
            legs = [(s["points"], True) for s in authored if not s.get("teleport")]
        else:
            legs = estimate_route(j, e["name"], floor) if img else []
        r = px(3)
        enabled = maplayers.layers(settings, "instance")
        pins = strategies.map_bosses(j, e["name"], floor) if planning else m.get("bosses")
        legs, transitions, ent, pins = maplayers.floor_layers(enabled, m, legs, pins)
        for pts, ok in legs:
            flat = [c for p in pts for c in at(*p)]
            if len(flat) >= 4:
                canvas.create_line(*flat, fill="#000000", width=px(6), capstyle="round",
                                   joinstyle="round")
                canvas.create_line(*flat, fill="#38e1ff", width=px(3), capstyle="round",
                                   joinstyle="round", arrow="last",
                                   arrowshape=(px(10), px(12), px(5)),
                                   dash=() if ok else (px(6), px(4)))
        if "route" in enabled and stops and not planning and dj_edit.get():
            for n, (x, y) in enumerate(stops, 1):
                cx, cy = at(x, y)
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#38e1ff",
                                   outline="#000000")
        legend = []
        for t in transitions:
            if t["floor"] == floor:
                cx, cy = at(t["x"], t["y"])
                canvas.create_rectangle(cx - px(7), cy - px(7), cx + px(7), cy + px(7),
                                        fill="#e0b000", outline="#000000")
                canvas.create_text(cx, cy, text=str(t["to"]), fill="#000000",
                                   font=theme.font(-1, True))
        if ent and ent["floor"] == floor:
            cx, cy = at(ent["x"], ent["y"])
            canvas.create_oval(cx - px(8), cy - px(8), cx + px(8), cy + px(8),
                               fill="#2fbf3a", outline="#000000", width=2)
        if planning:
            bosses = ordered
        else:
            cards = encounters(e)
            order = cards if personal else strategies.boss_order(j, e["name"], cards, estimated=forced)
            bosses = {name: (i, cards[name]) for i, name in enumerate(order, 1)}
        for spot in pins:
            if spot["floor"] != floor:
                continue
            n, b = bosses.get(spot.get("name"), (None, None))
            cx, cy = at(spot["x"], spot["y"])
            rare = bool(b and b["rare"])
            useful = bool(b and any(gains_for(e, it["id"]) for it in b["loot"]))
            selected = planning and spot.get("name") == dungeon_state["boss"]
            size = px(12 if selected else 10)
            if planning:
                size = min(size, max(6, int(h / 28)) + (2 if selected else 0))
            tag = "boss%d" % len(map_state["markers"])
            canvas.create_oval(cx - size, cy - size, cx + size, cy + size,
                               fill="#7a7a7a" if rare else "#c4271f",
                               outline=theme.GOLD if selected else theme.GOOD if useful else "#000000",
                               width=3 if useful or selected else 2, tags=(tag,))
            canvas.create_text(cx, cy, text=str(n or "?"), fill="#ffffff",
                               font=theme.font(-1, True), tags=(tag,))
            map_state["markers"].append(spot.get("name"))
            canvas.tag_bind(tag, "<Button-1>",
                            lambda ev, name=spot.get("name"): pick_boss_from_map(name, planning))
            canvas.tag_bind(tag, "<Enter>", lambda ev, name=spot.get("name"), b=b: (
                canvas.configure(cursor="hand2"),
                show_tip(ev, [name or "?"] + ([b["level"] and "Level %s" % b["level"]]
                                              if b and b.get("level") else []) +
                         (["Upgrades here for " + ", ".join(sorted({
                             w for it in b["loot"] for w, _g in gains_for(e, it["id"])}))]
                          if b and any(gains_for(e, it["id"]) for it in b["loot"])
                          else []))))
            canvas.tag_bind(tag, "<Leave>", lambda ev: (canvas.configure(cursor=""),
                                                        hide_tip()))
            if "%s %s" % (n or "?", spot.get("name") or "?") not in legend:
                legend.append("%s %s" % (n or "?", spot.get("name") or "?"))
        floor_info = j.floors(e["name"])[floor - 1] if 1 <= floor <= len(j.floors(e["name"])) else {}
        if floor_info.get("atlas"):
            # The numbers are drawn on the Atlas picture itself: name them.
            legend = [f"{label} {name}".strip() for label, name in
                      journal.atlas_rows(floor_info.get("legend") or [])]
            dj_legend.configure(text=journal.ATLAS_CREDIT + "\n" + "   ".join(legend))
        else:
            dj_legend.configure(text="   ".join(sorted(legend, key=lambda t: (not t.split()[0].isdigit(), int(t.split()[0]) if t.split()[0].isdigit() else 0))))
        if "route" not in enabled:
            dj_map_note.configure(text="Route hidden · enable it in Layers.")
        elif use_authored:
            dj_map_note.configure(text="Journal route" if authored else "No authored path on this floor.")
        elif source == "own" and not personal:
            dj_map_note.configure(text="Draw your route. Tick Draw my own route." if empty_picture else
                                  "Select a personal route or choose New route.")
        elif source == "game" and not show_own and not m:
            dj_map_note.configure(text="No matching Journal floor for suggested stops. Choose New route to draw.")
        elif source == "game" and not show_own and len(j.stops(e["name"], floor)) < 2:
            dj_map_note.configure(text="Fewer than two suggested stops on this floor. Choose New route to draw.")
        elif show_own and not stops:
            dj_map_note.configure(text="Click the map to begin." if dj_edit.get() else "No drawn stops on this floor.")
        elif stops:
            dj_map_note.configure(text="Your route (%d stops)." % len(own) +
                                  ("  Click to add a stop, right-click to take the last "
                                   "off." if dj_edit.get() else ""))
        else:
            missing = sum(1 for _p, ok in legs if not ok)
            dj_map_note.configure(text=(
                "Tracing suggested route…" if img and not legs and (e["name"], floor, source) not in j._routes else
                "No suggested route on this floor." if not legs else
                "Estimated loop using recorded turns." if e["name"] == routeorder.SITE and
                routeorder.recorded(e["name"], source, floor, j.stops(e["name"], floor)) else
                "Suggested route, traced from the picture%s." % (
                    ". Dashed lines mark untraced legs" if missing else "")))
        dj_reset.state(["!disabled"] if personal and own else ["disabled"])

    def map_point(event):
        box = map_state.get("box")
        if not box:
            return None
        x0, y0, w, h = box
        x, y = (event.x - x0) / w, (event.y - y0) / h
        if 0 <= x <= 1 and 0 <= y <= 1:
            return (round(x, 4), round(y, 4))
        return None

    def map_click(event):
        if not dj_edit.get():
            return
        e = picked_entry()
        p = map_point(event)
        if not e or not p or not selected_personal(e):
            return
        routes = route_entry(e["name"]).setdefault("routes", {})
        routes.setdefault(str(current_floor()), []).append(list(p))
        save_notes_soon()
        draw_map()

    def map_undo(_event=None):
        e = picked_entry()
        if not e or not dj_edit.get() or not selected_personal(e):
            return
        routes = route_entry(e["name"]).get("routes") or {}
        stops = routes.get(str(current_floor()))
        if stops:
            stops.pop()
            save_notes_soon()
            draw_map()

    def main_personal(e):
        """Is a route of your own picked on the instance's main map (the one
        strategy files carry routes for)?"""
        j = the_journal()
        return bool(j) and map_state.get("personal") == (
            e["name"], j.main_source(e["name"]),
            note_entry(e["name"]).get("active_route", "My route"))

    def selected_personal(e):
        return map_state.get("personal") == (e["name"], map_source(e["name"]),
                                             route_entry(e["name"]).get("active_route", "My route"))

    def reset_route():
        e = picked_entry()
        if not e or not selected_personal(e) or not messagebox.askyesno(
                "Clear this floor", "Remove the drawn stops on this floor of the selected route?", parent=root):
            return
        routes = route_entry(e["name"]).get("routes") or {}
        routes.pop(str(current_floor()), None)
        save_notes_soon()
        draw_map()

    def pick_boss_from_map(name, strategy=False):
        e = picked_entry()
        if not e or not name or (not strategy and dj_edit.get()):
            return
        dungeon_state["boss"] = name
        show_bosses(e)
        if strategy:
            j = the_journal()
            if j:
                floors = [i for i in range(1, len(j.floors(e["name"])) + 1)
                          if any(p["name"] == name for p in strategies.map_bosses(j, e["name"], i))]
                if floors and current_floor() not in floors:
                    strategy_floor.current(floors[0] - 1)
            draw_map()
        else:
            dj_pages.select(dj_boss_page)

    strategy_map.bind("<Map>", lambda _: root.after_idle(draw_map))
    strategy_map.bind("<Configure>", lambda _: root.after_idle(draw_map))
    dj_map.bind("<Map>", lambda _: root.after_idle(draw_map))
    dj_map.bind("<Button-1>", map_click, add="+")
    dj_map.bind("<Button-3>", map_undo)
    dj_map.bind("<Configure>", lambda e: (map_state.get("after") and
                                          root.after_cancel(map_state["after"]),
                                          map_state.__setitem__(
                                              "after", root.after(150, draw_map))))
    dj_floor_pick.bind("<<ComboboxSelected>>", draw_map)

    # ---- Notes ------------------------------------------------------------------
    def strategy_floors(entry):
        j = the_journal()
        return j.floors(entry["name"], j.main_source(entry["name"])) if j else []

    def check_export_path(path):
        from pathlib import Path
        if Path(path).resolve() == (Path(HERE) / journal.NOTES_FILE).resolve():
            raise ValueError("Choose an export file other than dungeon-notes.json.")

    def exchange_route(export):
        e = picked_entry()
        if not e:
            return
        name = e["name"]
        own = route_entry(name)
        j = the_journal()
        source = j.source(name) if j else None
        pending = j and name in j.game_requests and name not in j.game_floors
        floors = j.floors(name) if j else []
        filters = [("Map route", "*.route.json"), ("JSON", "*.json")]
        try:
            if export:
                if not selected_personal(e):
                    return
                doc = dungeonshare.pack_route(name, own, floors)
                path = filedialog.asksaveasfilename(parent=root, filetypes=filters, defaultextension=".route.json",
                    initialfile=re.sub(r"[^\w -]", "", name + " " + doc["name"]) + ".route.json")
                if path:
                    check_export_path(path)
                    dungeonshare.write(path, doc, dungeonshare.validate_route)
                return
            path = filedialog.askopenfilename(parent=root, title="Import a named map route", filetypes=filters)
            if not path:
                return
            if not flush_notes():
                messagebox.showerror("Import route", "Save your current edits before importing.", parent=root)
                return
            doc = dungeonshare.read(path, dungeonshare.validate_route)
            entry, label = dungeonshare.import_route(name, own, doc, floors)
            if not messagebox.askokcancel("Import map route", "%s: %s (%d floors). Your other routes and notes are kept."
                                          % (name, label, len(doc["routes"])), parent=root):
                return
            # The file picker can run Tk callbacks and finish a Game load.
            # Keep a confirmed import on the original, verified picture.
            updated = with_route_entry(name, source, entry)
            if source and pending and j.wants_game(name):
                updated[name]["map_source"] = source
            store_notes(updated)
            dungeon_state["notes"] = updated
            map_state["personal"] = (name, source, label)
            dj_edit.set(False)
            show_map(e)
        except (ValueError, OSError) as err:
            messagebox.showerror("Map route", str(err), parent=root)

    def apply_strategy(name, key, change):
        """Flush typed edits before staging a set change against the latest instance."""
        from copy import deepcopy
        e = picked_entry()
        if not e or e["name"] != name or note_entry(name)["active_strategy"] != key:
            raise ValueError("Selection changed. Choose the set again.")
        if not flush_notes():
            raise OSError("Could not save current edits. They are still open.")
        entry = deepcopy(note_entry(name))
        result = change(entry)
        route_label = None
        if result is not None:
            entry, route_label = result
        updated = dict(notes())
        updated[name] = entry
        try:
            store_notes(updated)
        except OSError:
            errlog.note()
            raise
        boss_card.clear()
        dungeon_state.update(notes=updated)
        load_notes_for(e)
        show_bosses(e)
        draw_map()
        show_overview(e)
        if route_label:
            j = the_journal()
            map_state["personal"] = (name, j.main_source(name) if j else None, route_label)
            dj_edit.set(False)
            draw_map()
            dungeon_note.configure(text="Route added on the main map: " + route_label)

    def export_strategy(notes_only=False):
        e = picked_entry()
        if not e:
            dungeon_note.configure(text="Select a dungeon or raid to export.")
            return
        save_strategy()
        run_notes.save()
        name = e["name"]
        own = note_entry(name)
        dj_pages.select(strategy_page)
        strategy_bar.cancel()
        try:
            floors = strategy_floors(e)
            include = not notes_only and main_personal(e)
            try:
                doc = dungeonshare.pack(name, own, floors, include_routes=include)
            except ValueError:
                if not include or not own.get("routes"):
                    raise
                dungeonshare.pack(name, own, floors, include_routes=False)
                strategy_bar.begin()
                row = strategy_bar.row()
                strategy_bar.buttons(row, "Export notes only", lambda: export_strategy(True))
                ttk.Label(row, text="The selected route cannot be exported.").pack(side="left")
                return
            title = name + " - " + doc["set"]
            filename = re.sub(r"[^\w -]", "", title) + ".strategy.json"

            def write_file(path):
                check_export_path(path)
                save_strategy()
                run_notes.save()
                current = picked_entry()
                if (not current or current["name"] != name or own is not note_entry(name)
                        or own["active_strategy"] != doc["set"]):
                    raise ValueError("Strategy changed. Start the export again.")
                current_doc = dungeonshare.pack(name, own, strategy_floors(current),
                                                include_routes=include and main_personal(current))
                dungeonshare.write(path, current_doc)
                strategy_bar.cancel()
                dungeon_note.configure(text="Exported " + title)

            strategy_bar.file_row(os.path.join(HERE, filename), write_file, export=True)
        except (OSError, ValueError) as err:
            strategy_bar.warn(str(err))

    def import_strategy():
        e = picked_entry()
        if not e:
            dungeon_note.configure(text="Select a destination dungeon or raid first.")
            return
        dj_pages.select(strategy_page)

        def preview(path):
            doc = dungeonshare.read(path)
            if doc["dungeon"] != e["name"]:
                raise ValueError("Select " + doc["dungeon"] + " to import this strategy.")
            strategy_bar.preview(doc, strategy_floors(e))

        strategy_bar.file_row("", preview)

    def load_notes_for(e):
        name = e["name"]
        entry = note_entry(name)
        key = strategies.prepare(name, entry, settings.get("first_strategy") == "Default")
        strategy_bar.display(name, entry)
        if dungeon_state.get("notes_blocked"):
            strategy_bar.warn(dungeon_state["notes_blocked"] + " Reopen after repair.")
        if not strategy_bar.winfo_manager():
            strategy_bar.pack(before=run_notes, fill="x", padx=8, pady=(4, 0))
        run_notes.load((name, key), strategies.active(name, entry),
                       key == strategies.DEFAULT or bool(dungeon_state.get("notes_blocked")),
                       strategy_bar.attribution)

    strategy_bar = StrategyBar(strategy_page.content, apply_strategy)

    # ---- Professions ------------------------------------------------------
    # The rank grid on top; click a profession cell and that character's
    # recipes for it are listed underneath.
    prof_frame = ttk.Frame(notebook)
    notebook.add(prof_frame, text="Professions")
    prof_split = ttk.PanedWindow(prof_frame, orient="vertical")
    remember_split("professions", prof_split)
    prof_split.pack(fill="both", expand=True)

    prof_tab = Table("Professions", ("Character",) + tuple(prof_names),
                     (150,) + (105,) * len(prof_names), set(prof_names),
                     parent=prof_split)
    prof_split.add(prof_tab.frame, weight=1)

    recipe_box = ttk.Frame(prof_split)
    prof_split.add(recipe_box, weight=2)
    recipe_heading = ttk.Label(recipe_box, anchor="w", padding=(4, 8, 4, 2),
                               font=theme.font(1, True))
    recipe_heading.pack(side="top", fill="x")
    recipe_tab = Table("Recipes", ("Recipe", "Category", "Skill-up", "Can make",
                                   "Gathered / crafted (have)", "Vendor (have, each)",
                                   "Vendor cost"),
                       (210, 140, 70, 70, 330, 300, 85), {"Can make", "Vendor cost"},
                       parent=recipe_box)
    recipe_tab.frame.pack(side="top", fill="both", expand=True)
    for value, colour in DIFFICULTY_FG.items():
        recipe_tab.tree.tag_configure("d%d" % value, foreground=colour)
    recipe_tab.footer.pack_forget()
    # The reagents are in the details panel now (click a recipe), so the list
    # keeps to the columns worth scanning and sorting.
    recipe_tab.tree.configure(displaycolumns=("Recipe", "Category", "Skill-up", "Can make",
                                              "Vendor cost"))
    add_help(prof_frame, "Ranks",
             "▲ means you can train now. Journeyman, Expert and Artisan can be learned "
             "at 50, 125 and 200 (levels 10, 20 and 35). You need them to go past "
             "75, 150 and 225 respectively. Secondary skills may need a book or quest.")
    add_help(prof_frame, "Recipes",
             "Click a profession, then a recipe for reagents. Can make counts bags and "
             "bank. — means reagents are unknown, 0 means materials are short. "
             "+ ? means some vendor prices are missing. Orange always gives a skill "
             "point, yellow usually, green sometimes and grey never.")
    add_help(prof_frame, "Levelling plan",
             "Choose a character and profession, then Show plan. It also counts that "
             "character's mailbox. Follow the Forever guide to your cap or change the "
             "target. The account estimate lists what others can send, excluding "
             "soulbound items and materials kept for someone else. Mark future "
             "professions proposed or confirmed. Learning one supersedes the plan.")

    picked_prof = {"who": None, "prof": None}

    recipe_rows = {}                     # recipe list row -> (recipe, who, profession)

    # -- Levelling plan: a profession's route for one character, with what
    # the rest of the account can send them (profplan.py).
    plan_bar = ttk.Frame(recipe_box)
    plan_bar.pack(side="top", fill="x", before=recipe_heading)
    ttk.Label(plan_bar, text="Levelling plan for", padding=(4, 6)).pack(side="left")
    plan_who = tk.StringVar()
    plan_who_box = ttk.Combobox(plan_bar, textvariable=plan_who, state="readonly", width=16)
    plan_who_box.pack(side="left", padx=4)
    ttk.Label(plan_bar, text="in", padding=(4, 6)).pack(side="left")
    plan_prof = tk.StringVar()
    plan_prof_box = ttk.Combobox(
        plan_bar, textvariable=plan_prof, state="readonly", width=16,
        values=[profplan.R.ROUTES[k]["name"] for k in sorted(profplan.R.ROUTES)])
    plan_prof_box.pack(side="left", padx=4)
    show_plan = ttk.Button(plan_bar, text="Show plan", command=lambda: open_plan())
    show_plan.pack(side="left", padx=8)
    plan_notice = ttk.Label(plan_bar, anchor="w", justify="left")
    plan_notice.pack(side="left", fill="x", expand=True)
    plan_notice.bind("<Configure>", lambda e: plan_notice.configure(wraplength=max(100, e.width - 8)))

    def select_route(prof):
        selected, notice = profplan.plan_sync(prof, plan_prof.get())
        plan_prof.set(selected)
        plan_notice.configure(text=notice)
        show_plan.state(["disabled"] if notice or not plan_who.get() else ["!disabled"])

    plan_prof_box.bind("<<ComboboxSelected>>", lambda e: select_route(plan_prof.get()))

    def raw_plans():
        if "profession plan" in pending_writes:
            return pending_writes["profession plan"][0]
        return profplan.load_plans(HERE)

    def write_plans(data):
        return persist("profession plan", data, lambda raw: profplan.save_plans(HERE, raw))

    def load_plan_data():
        """profession-plan.json, with its characters (saved by GUID) turned
        into the names shown; the rest is kept to be saved back untouched."""
        raw = raw_plans()
        plans, plans_rest = by_label(raw.get("plans"))
        reserves, reserves_rest = by_label(raw.get("reserves"))
        return {"plans": plans, "reserves": reserves,
                "_rest": {"plans": plans_rest, "reserves": reserves_rest}}

    def migrate_saved():
        """Move roles, goals and plans saved under a name (older files) or a
        provisional full-name key to the character's GUID key while the name
        still belongs to one character, so they aren't stranded when a second
        character with that name turns up. Files are only written if
        something moved."""
        raw = load_raw_roles()
        if raw:
            top = {k: v for k, v in raw.items() if not k.startswith("_")}
            top, moved = identity.migrate(by_name, top)
            second, moved2 = identity.migrate(by_name, raw.get("_second") or {})
            prefs, moved3 = identity.migrate(by_name, raw.get("_prefs") or {})
            if moved or moved2 or moved3:
                out = {k: v for k, v in raw.items() if k.startswith("_")}
                out.update(top)
                if second:
                    out["_second"] = second
                if prefs:
                    out["_prefs"] = prefs
                write_roles(out)
        previous = settings.get("goals", [])
        goals, conflicts = identity.migrate_goals(by_name, previous)
        if goals != previous:
            settings["goals"] = goals
            if conflicts:
                settings.setdefault("goal_conflicts", []).extend(conflicts)
            persist_settings()
        plans = raw_plans()
        new_plans, m1 = identity.migrate(by_name, plans.get("plans"))
        new_res, m2 = identity.migrate(by_name, plans.get("reserves"))
        if m1 or m2:
            write_plans({"plans": new_plans, "reserves": new_res})

    migrate_saved()
    plan_data = {"data": load_plan_data()}

    def follow_profession(who):
        # Keep the chosen profession, including an unlearned levelling plan.
        if who != picked_prof["who"]:
            picked_prof["who"] = who
            show_recipes()
        if who != plan_who.get():
            plan_who.set(who)
        select_row(prof_tab, who)

    def on_plan_pick(_event):
        who = plan_who.get()
        if who in visible():
            choose_character(who)
            follow_profession(who)

    plan_who_box.bind("<<ComboboxSelected>>", on_plan_pick)

    def plan_sync():
        """Follow the character and profession picked in the grid."""
        names = list(visible())
        plan_who_box.configure(values=names)
        who, prof = picked_prof["who"], picked_prof["prof"]
        if who in names:
            plan_who.set(who)
        elif plan_who.get() not in names:
            plan_who.set(names[0] if names else "")
        select_route(prof)

    def save_plan_data():
        data = plan_data["data"]
        rest = data.get("_rest") or {}
        return write_plans({
            "plans": by_key(data["plans"], rest.get("plans") or {}),
            "reserves": by_key(data["reserves"], rest.get("reserves") or {})})

    def plan_target(who, prof):
        """Where the plan stops: what was set, else the current cap, else 75."""
        entry = (plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        if entry.get("target"):
            return entry["target"]
        rank, top = prof_rows.get(who, {}).get(prof, (0, 0))
        return top if top and top > rank else (300 if rank else 75)

    def plan_route(who, prof, target=None):
        key = profplan.route_key(prof)
        if not key:
            return None
        cls = (by_name.get(who) or {}).get("class")
        return profplan.Route(key, to=target or plan_target(who, prof), cls=cls)

    def plan_holdings():
        return profplan.Holdings(items)

    def item_link(route, key, count=None, *, label=None):
        """(text, style, link) for an item named in a route."""
        item_id = plan_holdings_ids.get(key) or plan_recipe_ids.get(key)
        label = (label or route.show(key)) + ("" if count is None else " x%d" % count)
        return (label, "", ("item", item_id)) if item_id else (label, "")

    plan_holdings_ids = {}
    plan_recipe_ids = {}

    def vendor_each(route, key, data):
        each = skillup.vendor(data, key, plan_holdings_ids, vendor_prices)
        return each if each is not None else profplan.R.VENDOR_PRICES.get(route.show(key))

    def change_plan(who, prof, status=None, target=None):
        profplan.set_status(plan_data["data"], who, prof,
                            status or ((plan_data["data"]["plans"].get(who) or {})
                                       .get(prof) or {}).get("status") or "proposed",
                            target=target)
        save_plan_data()
        open_plan(who, prof, again=True)

    def change_reserve(who, key, count, prof):
        kept = plan_data["data"]["reserves"].setdefault(who, {})
        if count:
            kept[key] = count
        else:
            kept.pop(key, None)
        save_plan_data()
        open_plan(who, prof, again=True)

    def drop_hint(data, item):
        def npc_name(npc):
            db, _ = questie_db()
            return db.npc(npc).get(1) if db else None
        return skillup.drop_source(data.get("sources", {}).get(str(item), {}), npc_name)

    def plan_steps(parts, result, top, level, data):
        """One block per remaining craft. Only scheduled batches spend stock."""
        route, start, who = result["route"], result["start"], result["who"]
        gates = profplan.training(start, route.target, top, level)
        known = [r.get("name") for r in (recipes.get(who, {}).get(route.name) or {}).get("recipes", ())]
        estimate = skillup.estimate(result, gates, data, plan_holdings_ids, vendor_prices, market, known)

        def price(value):
            return "no price" if value is None else altdata.coin(value) if value else "0c"

        if estimate["points"]:
            incomplete = estimate["partial"]
            heading = "Known subtotal" if incomplete else "Estimated total"
            average = "per skill-up unavailable" if incomplete else price(estimate["average"]) + " per skill-up"
            parts.append((f"{heading}  {price(estimate['total'])}  ·  {average}\n", "sub"))
            ranks = price(estimate["training"])
            if None in estimate["ranks"].values():
                ranks += " + unknown"
            parts.append((f"Rank training {ranks}  ·  Possible lessons {price(estimate['lessons'])}\n", ""))
            origin = "installed" if data.get("installed") else "bundled" if data else "unavailable"
            parts.append((f"SkillUp Forever ({origin}). Includes held materials and listed extras. "
                          "Base fees assume unrecorded lessons are needed. Books, tools and "
                          "unlisted fees excluded.\n", "dim"))

        def cost_lines(costs, missing, sources):
            breakdown = [f"{kind} {price(value)}" for kind, value in costs.items()]
            if missing:
                breakdown.append("no price for " + ", ".join(missing))
            parts.append(("Batch  " + (" · ".join(breakdown) or "inputs counted earlier") + "\n", "dim"))
            for craft, lesson in sources:
                if "fee" in lesson:
                    parts.append((f"Learn {craft}", "link", ("call", partial(
                        open_trainer, who, route.name, craft))))
                    parts.append((f"  ·  {price(lesson['fee'])}\n", "dim"))
                item = lesson.get("item")
                if item:
                    label = item_name(item)
                    if label == f"item {item}":
                        label = f"Recipe for {craft} (#{item})"
                    hint = drop_hint(data, item)
                    prompt = "Or use " if "fee" in lesson else "Learn from "
                    parts.append((prompt + label, "link", ("call", partial(
                        open_recipe_source, who, craft, item))))
                    parts.append(((" · " + hint if hint else "") + "\n", "dim"))

        def ingredients(counts, factor=1):
            for i, (key, n) in enumerate(counts.items()):
                if i:
                    parts.append((", ", "dim"))
                parts.append(("%d " % (n * factor), ""))
                parts.append(item_link(route, key))

        def train(gate):
            rank, cap, need, ready = gate
            parts.append(("Train %s before %d (level %d)%s · %s\n" % (
                rank, cap, need, "" if ready else ", %s is %s" % (who, level),
                price(estimate["ranks"][cap])),
                "sub" if ready else "bad"))
            trainer_line(parts, who, route.name, rank)

        def supplies(row):
            actual = row["actual"]
            batch = actual["batch"] if actual else None
            state = row["state"]
            if state == "short":
                parts.append(("Short  ·  %d of %d crafts possible" % (
                    actual["crafts"], row["count"]), "bad"))
            elif state == "later":
                parts.append(("Later  ·  earlier materials needed" if row["short"] else
                              "Later  ·  no further shortage forecast", "dim"))
            elif state == "mail":
                parts.append(("Ready after mail" + (" and purchase" if batch.buy else ""), ""))
            elif state == "buy":
                parts.append(("Ready after buying", ""))
            else:
                parts.append(("Ready", "gain"))
            if row["short"]:
                parts.append(("\nMissing  ", "bad" if actual else "dim"))
                ingredients(row["short"])
            parts.append(("\n", ""))
            totals = row["totals"]
            parts.append(("Ingredients  ·  full step\n", "sub"))
            if not actual:
                parts.append(("Forecast only · stock not allocated\n", "dim"))
            elif actual["crafts"] < row["count"]:
                parts.append((f"Sources below cover {actual['crafts']} crafts now.\n", "dim"))

            def allocation(key, total):
                parts.append(item_link(route, key))
                parts.append((f"  {total}", "sub"))
                use = row["allocations"].get(key)
                if use:
                    sources = [f"{n} in " + ("mailbox" if loc == "mail" else loc)
                               for loc, n in use["used"].items()]
                    here = sum(use["before"].values())
                    if here > sum(use["used"].values()):
                        sources.append(f"{here} held before this step")
                    if use["crafted"]:
                        sources.append(f"{use['crafted']} from crafting")
                    for transfer in use["send"]:
                        loc = transfer["where"] if transfer["where"] != "mail" else "mailbox"
                        sources.append(f"send {transfer['count']} from {transfer['from']}'s {loc}"
                                       + ("*" if transfer["unknown"] else ""))
                    if sources:
                        parts.append(("  ·  " + ", ".join(sources), ""))
                if key in row["short"]:
                    parts.append((f"  ·  short {row['short'][key]}", "bad"))
                parts.append(("\n", ""))
                if not use or not use["buy"]:
                    return
                n = use["buy"]
                note = profplan.R.NOT_VENDOR.get(route.show(key))
                if note:
                    parts.append((f"Get {n} · {note}\n", "dim"))
                    return
                each = vendor_each(route, key, data)
                cost = price(n * each if each is not None else None)
                parts.append((f"Buy {n} {route.show(key)}  ·  {cost}\n", "gain"))
                places = vendor_places(who, plan_holdings_ids.get(key))
                if places:
                    service_line(parts, who, access_for(who).visit(places[0]))
                else:
                    parts.append(("No suitable vendor located.\n", "dim"))

            for key, total in totals.items():
                allocation(key, total)
            planned = row["forecast"].needed
            indirect = {k: n for k, n in planned.items() if k not in totals}
            for key in row["allocations"]:
                if key not in totals:
                    indirect.setdefault(key, batch.needed[key])
            if indirect:
                parts.append(("For preparation\n", "dim"))
                for key, total in indirect.items():
                    allocation(key, total)

        if start >= route.target:
            parts.append(("Target reached. Choose a higher target to continue.\n"
                          if start < route.end else "Route complete.\n", "gain"))
        for row, costs in zip(result["steps"], estimate["rows"]):
            e, count = row["entry"], row["count"]
            extra = e["kind"] == "extra"
            parts.append(("\n", ""))
            if not extra:
                while gates and gates[0][1] <= max(start, e["from"]):
                    train(gates.pop(0))
            if row["current"]:
                parts.append(("CURRENT  ", "gain"))
            if extra:
                parts.append(("Optional at %d  " % e["skill"], "dim"))
            else:
                parts.append(("%d–%d  " % (max(start, e["from"]), e["to"]), "sub"))
            if e["kind"] == "manual":
                parts.append((e["craft"] + "  ·  manual\n", "sub"))
            else:
                # A forecast includes any missing ingredients. These preparation
                # quantities are for the whole remaining step, even if blocked.
                batch = (row["actual"]["batch"] if row["actual"] and not row["short"]
                         else row["forecast"])
                if batch.made:
                    parts.append(("Prepare for the full step\n", "dim"))
                    for key, qty in batch.made.items():
                        rec = route.make[key]
                        if rec["split"]:
                            parts.append(("Split ", ""))
                            ingredients(rec["reagents"], qty // rec["yields"])
                            parts.append((" into ", "dim"))
                            parts.append(item_link(route, key, qty))
                            parts.append(("\n", ""))
                            continue
                        parts.append(("Make ", ""))
                        parts.append(item_link(route, key, qty))
                        parts.append(("  (", "dim"))
                        ingredients(rec["reagents"], qty // rec["yields"])
                        parts.append((")\n", "dim"))
                parts.append(item_link(route, e["craft"].lower(), label=e["craft"]))
                parts.append((" × %d" % count, "sub"))
                if e["yields"] > 1:
                    parts.append(("  ·  makes %d" % (count * e["yields"]), "dim"))
                parts.append(("\n", ""))
                cost_lines(*costs)
            # Some guide ranges cross a cap, e.g. Alchemy 70–90.
            if not extra:
                while gates and gates[0][1] < e["to"]:
                    train(gates.pop(0))
            if e["kind"] != "manual":
                supplies(row)
                if e.get("source"):
                    parts.append((e["source"] + "\n", "dim"))

    def open_plan(who=None, prof=None, again=False):
        who = who or plan_who.get()
        prof = prof or plan_prof.get()
        if not who or not prof:
            return
        route = plan_route(who, prof)
        if route is None:
            say("There's no levelling route for %s yet." % prof)
            return
        key = ("plan", who, prof)
        if again and nav["stack"] and nav["stack"][-1][0] == key:
            nav["stack"].pop()
        text = detail_window(key, "%s plan: %s" % (prof, who),
                             lambda: open_plan(who, prof))
        if text is None:
            return
        holdings = plan_holdings()
        plan_holdings_ids.clear()
        plan_holdings_ids.update(holdings.ids)
        plan_prices = skillup.load(game_addons)
        for key, (item, _price) in plan_prices.get("vendors", {}).items():
            plan_holdings_ids.setdefault(key, item)
        for item_id, name in item_names.items():
            plan_holdings_ids.setdefault(str(name).lower(), item_id)
        # Output IDs can be known from a recipe even if no one holds the
        # item. Keep link lookups independent of the existing price lookup.
        plan_recipe_ids.clear()
        for book in recipes.values():
            for recipe in (book.get(prof) or {}).get("recipes", ()):
                if recipe.get("item") and recipe.get("name"):
                    plan_recipe_ids.setdefault(recipe["name"].lower(), recipe["item"])
        reserves = plan_data["data"]["reserves"]
        rank, top = prof_rows.get(who, {}).get(prof, (0, 0))
        level = (by_name.get(who) or {}).get("level")
        start = max(rank, 1)
        route.vendors(plan_holdings_ids, vendor_ids, lambda item: item_sources(item).get("vendors"))
        result = profplan.plan(route, who, holdings, start, reserves)
        parts = [("%s - %s\n" % (who, prof), "sub")]

        places, origin = nearby(who)
        if prof in places:
            parts.append(("Nearest " + prof + " trainer from " + origin + "\n", "sub"))
            if not trainer_line(parts, who, prof):
                service_line(parts, who, places[prof])
            parts.append(("Check rank requirements below before travelling.\n\n", "dim"))
        else:
            parts.append(("Nearest services\n", "link", ("call", lambda: open_services(who))))

        # Plan status next to what the game shows.
        entry = (plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        status = entry.get("status")
        if rank:
            parts.append(("Learned: %d/%d" % (rank, top), "gain"))
            if status == "proposed":
                parts.append(("  (your plan still says proposed: ", "dim"))
                parts.append(("mark it confirmed", "", (
                    "call", lambda: change_plan(who, prof, "confirmed"))))
                parts.append((")", "dim"))
            elif status:
                parts.append(("  (plan: %s)" % status, "dim"))
            parts.append(("\n", ""))
        else:
            parts.append(("Not learned. Plan: %s   " % (status or "none"), ""))
            for choice, label in (("proposed", "propose"), ("confirmed", "confirm"),
                                  ("superseded", "drop")):
                if choice != status:
                    parts.append((label, "", ("call", lambda c=choice: change_plan(
                        who, prof, c))))
                    parts.append(("   ", ""))
            parts.append(("\n", ""))
        if entry.get("history"):
            parts.append(("History: %s\n" % ", ".join(
                "%s %s" % (status_word, when) for when, status_word in entry["history"]),
                "dim"))

        target_text = ("Plan from %d to %d" % (start, route.target) if start < route.target
                       else "Target %d reached" % route.target)
        parts.append((target_text + "   ", ""))
        for cap in sorted({c for c in (top, 75, 150, 225, 300)
                           if c and c > start and c != route.target}):
            parts.append(("to %d" % cap, "", ("call", lambda c=cap: change_plan(
                who, prof, target=c))))
            parts.append(("  ", ""))
        parts.append(("\n", ""))

        def jump(heading):
            index = text.search("\n" + heading + "\n", "1.0", stopindex="end")
            if index:
                text.yview(index + " +1line")

        parts += [("\nSteps\n", "head"),
                  ("Jump to materials", "", ("call", lambda: jump("How far the materials go"))),
                  ("  ·  Estimated crafts in route order\n", "dim")]
        if result["steps"] and not result["steps"][0]["current"] and start < route.target:
            parts.append(("Jump to current step", "", ("call", lambda: text.yview(
                text.search("CURRENT  ", "1.0", stopindex="end") or "1.0"))))
            parts.append(("\n", ""))
        plan_steps(parts, result, top, level, plan_prices)

        def reach(label, sim):
            stop = sim["stopped"]
            why = ("all the way" if not stop else "runs out in %s (%d-%d)"
                   % (stop["craft"], stop["from"], stop["to"]))
            parts.append(("%s: ~%d, %s\n" % (label, sim["skill"], why),
                          "gain" if not stop else ""))
        parts.append(("\nHow far the materials go\n", "head"))
        parts.append(("Back to steps\n", "", ("call", lambda: jump("Steps"))))
        reach("With %s's own" % who, result["own"])
        if result["reserved"]:
            reach("With what's kept for %s too" % who, result["reserved"])
        reach("With what everyone can send", result["account"])
        if combined:
            parts.append(("Between accounts, send tradeable items by mail. Account bank tools "
                          "only work within one account.\n", "dim"))
        for line in result["account"]["assumed"]:
            parts.append(("(assumes %s first)\n" % line, "dim"))
        if result["held_back"]:
            kept = "; ".join("%s for %s" % (", ".join(
                "%s %d" % (route.show(k), n) for k, n in c.items()), target)
                for target, c in sorted(result["held_back"].items()))
            parts.append(("Kept for others: %s. Without that: ~%d\n"
                          % (kept, result["free_reach"]), "dim"))
        def transfer_label(name):
            account = by_name.get(name, {}).get("account")
            if combined and account and not name.endswith(f" ({account})"):
                return f"{name} ({account})"
            return name

        parts.append(("\nTo send %s\n" % transfer_label(who), "sub"))
        if not result["transfers"]:
            parts.append(("Nothing: %s\n" % (
                "their own stock is enough" if result["own"]["skill"] >= route.target
                else "no transfers for the reachable steps"), "dim"))
        groups = defaultdict(list)
        for t in result["transfers"]:
            groups[(t["from"], t["where"])].append(t)
        for (sender, where), rows in sorted(
                groups.items(), key=lambda g: (g[0][0] != who, g[0][1] == "mail", g[0])):
            if sender == who:
                head = "Waiting in %s's mailbox (collect it first): " % who
            elif where == "mail":
                head = "%s, still in their mailbox: " % transfer_label(sender)
            else:
                head = "From %s's %s: " % (transfer_label(sender), where)
            parts.append((head, ""))
            for n, t in enumerate(rows):
                if n:
                    parts.append((", ", ""))
                parts.append(item_link(route, t["key"], t["count"]))
                if t["unknown"]:
                    parts.append(("*", "dim"))
            parts.append(("\n", ""))
        if any(t["unknown"] for t in result["transfers"]):
            parts.append(("* from Altoholic's copy, which doesn't record whether an item "
                          "is soulbound\n", "dim"))

        if result["vendor"]:
            parts.append(("\nFrom a vendor\n", "sub"))
            total, unknown = 0, False
            for k in route.order(list(result["vendor"])):
                n = result["vendor"][k]
                each = vendor_each(route, k, plan_prices)
                parts.append(item_link(route, k, n))
                if each is None:
                    unknown = True
                    parts.append(("  ?\n", "dim"))
                else:
                    total += each * n
                    parts.append(("  %s\n" % money(each * n), "dim"))
            parts.append(("Total %s%s\n" % (money(total), " + ?" if unknown else ""), ""))

        short = +result["rest"].short
        parts.append(("\nStill missing for the rest of the route\n", "sub"))
        if not short:
            parts.append(("Nothing: the account has it all\n", "gain"))
        mine = reserves.get(who) or {}
        for k in route.order(list(short)):
            parts.append(item_link(route, k, short[k]))
            parts.append(("   ", ""))
        if short:
            parts.append(("\n", ""))

        parts.append(("\nKept for %s\n" % who, "sub"))
        parts.append(("Kept materials stay out of everyone else's plans.\n", "dim"))
        for k, n in sorted(mine.items()):
            parts.append(("%s %d  " % (route.show(k), n), ""))
            parts.append(("release", "", ("call", lambda k=k: change_reserve(who, k, 0, prof))))
            parts.append(("\n", ""))
        drawn = result["account"]["ledger"].drawn
        offer = [(k, drawn[k]) for k in route.order(drawn)
                 if k not in mine and k not in route.bought]
        if offer:
            parts.append(("Keep what this plan uses: ", "dim"))
            for n, (k, count) in enumerate(offer):
                if n:
                    parts.append(("  ", ""))
                parts.append(("%s %d" % (route.show(k), count), "", (
                    "call", lambda k=k, c=count: change_reserve(who, k, c, prof))))
            parts.append(("\n", ""))
        effects = profplan.reserve_effect(
            lambda w, p: plan_route(w, p), holdings, reserves,
            {w: r for w, r in prof_rows.items() if w != who}) if reserves else []
        for other, other_prof, with_r, without in effects:
            parts.append(("%s's %s: ~%d with these kept, ~%d without\n" % (
                other, other_prof, with_r, without), "dim"))

        if route.notes:
            parts.append(("\nNotes\n", "sub"))
            parts += [("%s\n" % note, "dim") for note in route.notes]
        if route.source:
            parts += [("\n", ""), ("Route from wow-professions.com", "",
                                   ("url", route.source)), ("\n", "")]
        rich_text(text, parts)
        # The normal two-column hanging indent wastes space on long recipes.
        text.tag_remove("hang", "1.0", "end")
        text.tag_configure("plan_wrap", lmargin2="10p")
        text.tag_add("plan_wrap", "1.0", "end")

    def show_recipes():
        recipe_tab.clear()
        recipe_rows.clear()
        who, prof = picked_prof["who"], picked_prof["prof"]
        if not who or who not in visible():
            # Nobody picked yet: the first character shown with recipes saved.
            who = next((w for w in visible() if recipes.get(w)), None)
            prof = next((p for p in prof_names if p in recipes.get(who, {})), None) \
                if who else None
            picked_prof.update(who=who, prof=prof)
        if not who or not prof:
            recipe_heading.configure(
                text="Click a character's profession above to list their recipes here.")
            return
        rank = prof_rows.get(who, {}).get(prof)
        entry = recipes.get(who, {}).get(prof)
        if not rank:
            recipe_heading.configure(text="%s doesn't know %s." % (who, prof))
            return
        if entry is None:
            recipe_heading.configure(
                text="%s - %s %d/%d. No recipes recorded yet: open the %s window on %s "
                     "once in game with the Forever Alt Status addon on."
                     % (who, prof, rank[0], rank[1], prof, who))
            return

        unnamed = 0
        unpriced = set()
        for r in entry["recipes"]:
            gathered, bought = [], []
            cost, cost_known = 0, True
            for item_id, qty, have in r["reagents"]:
                name = item_names.get(item_id)
                if not name:
                    unnamed += 1
                    name = "item %d" % item_id
                if item_id in vendor_ids:
                    each = vendor_prices.get(item_id)
                    if each is None:
                        cost_known = False
                        unpriced.add(item_id)
                        bought.append("%s x%d (%d)" % (name, qty, have))
                    else:
                        cost += each * qty
                        bought.append("%s x%d (%d, %s)" % (name, qty, have, coin(each)))
                else:
                    gathered.append("%s x%d (%d)" % (name, qty, have))
            if not bought:
                cost_text, cost_sort = "", -1
            else:
                cost_text = altdata.recipe_vendor_cost(cost, cost_known)
                cost_sort = cost if cost_known else cost + 0.5
            capacity, capacity_sort = altdata.recipe_capacity(r["can_make"])
            colour = r["colour"]
            made = " (makes %d)" % r["made"] if r["made"] and r["made"] > 1 else ""
            gathered_text = ", ".join(gathered) or \
                ("-" if bought else "(reagents not recorded)")
            bought_text = ", ".join(bought) or "-"
            recipe_rows[recipe_tab.add(
                (r["name"] + made, r["category"] or "-",
                 DIFFICULTY.get(colour, "?"),
                 capacity,
                 gathered_text, bought_text, cost_text),
                {"Recipe": r["name"].lower(),
                 "Category": (r["category_order"], r["category"].lower(), r["name"].lower()),
                 "Skill-up": (9 if colour is None else colour, r["name"].lower()),
                 "Can make": capacity_sort,
                 "Gathered / crafted (have)": gathered_text.lower(),
                 "Vendor (have, each)": bought_text.lower(),
                 "Vendor cost": cost_sort},
                tags=("d%d" % colour,) if colour is not None else ())] = (r, who, prof)

        bits = ["%s - %s %d/%d" % (who, prof, entry["skill"], entry["max"]),
                "%d recipes" % len(entry["recipes"])]
        if entry["read_at"] is not None and entry["read_at"] != entry["skill"]:
            bits.append("colours as of skill %d - open the window in game to update"
                        % entry["read_at"])
        if unpriced:
            bits.append("%d vendor reagent%s without a price: visit a vendor that sells "
                        "%s with the Forever Alt Status addon on" % (
                            len(unpriced), "" if len(unpriced) == 1 else "s",
                            "it" if len(unpriced) == 1 else "them"))
        if unnamed:
            bits.append("%d unnamed reagent%s: %s" % (
                unnamed, "" if unnamed == 1 else "s",
                "looking them up on Wowhead..." if fetching["busy"]
                else "Data > Fetch from Wowhead names them"))
        recipe_heading.configure(text="   ·   ".join(bits))
        # Default order is the game's: category, then name.
        if recipe_tab.last_sort:
            recipe_tab.resort()
        else:
            recipe_tab.sort("Category")

    def on_prof_click(event):
        tree = prof_tab.tree
        if tree.identify_region(event.x, event.y) != "cell":
            return
        iid = tree.identify_row(event.y)
        index = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
        if not iid or index < 0:
            return
        who = tree.item(iid, "values")[0]
        if index == 0:
            # The name itself: their first profession with recipes recorded.
            known = recipes.get(who, {})
            prof = next((p for p in prof_names if p in known), None) \
                or next(iter(prof_rows.get(who, {})), None)
        else:
            prof = prof_tab.columns[index]
        choose_character(who)
        picked_prof.update(who=who, prof=prof)
        show_recipes()
        plan_sync()

    prof_tab.tree.bind("<ButtonRelease-1>", on_prof_click)

    def fill_professions():
        prof_tab.clear()
        for who in visible():
            entry = prof_rows.get(who, {})
            values, sort_values = [who], {"Character": who.lower()}
            for profession in prof_names:
                rank, maximum = entry.get(profession, (0, 0))
                if profession not in entry:
                    text = ""                     # blank, so the ranks stand out
                elif maximum:
                    text = "%d/%d" % (rank, maximum)
                    step = next_rank(profession, rank, maximum,
                                     (by_name.get(who) or {}).get("level") or 0)
                    if step and step[0] == "ready":
                        text += "  \u25b2"       # the next rank can be learned
                else:
                    text = str(rank)
                values.append(text)
                sort_values[profession] = rank if profession in entry else -1
            prof_tab.add(tuple(values), sort_values)
        if prof_from_skillet:
            prof_tab.footer.configure(
                text="From Skillet (may include unlearned professions): %s."
                     % ", ".join(prof_from_skillet))
            prof_tab.footer.pack(side="bottom", fill="x", before=prof_tab.body)
        else:
            prof_tab.footer.pack_forget()
        prof_tab.resort()
        who = current_character()
        if who:
            picked_prof["who"] = who
            select_row(prof_tab, who)
        show_recipes()
        plan_sync()

    # ---- Reputation & skills ----------------------------------------------
    rep_frame = ttk.Frame(notebook)
    notebook.add(rep_frame, text="Reputation & skills")
    rep_split = ttk.PanedWindow(rep_frame, orient="vertical")
    remember_split("reputation", rep_split)
    rep_split.pack(fill="both", expand=True)
    # Reputation is drawn on a canvas (a Treeview can't colour single cells):
    # each cell is a dark box with a bar for progress through the standing,
    # and the text in the standing's in-game colour.
    rep_box = ttk.Frame(rep_split)
    rep_bar = ttk.Frame(rep_box)
    rep_bar.pack(side="top", fill="x")
    ttk.Label(rep_bar, text="Show:", padding=(4, 6)).pack(side="left")
    rep_who = tk.StringVar(value="Everyone")
    rep_pick = ttk.Combobox(rep_bar, textvariable=rep_who, state="readonly", width=18)
    rep_pick.pack(side="left", padx=4)
    ttk.Label(rep_bar, text="Select a faction for vendor unlocks  ·  " +
              voidquest.CREDIT).pack(side="left", padx=6)
    rep_body = ttk.Frame(rep_box)
    rep_body.pack(side="top", fill="both", expand=True)
    rep_canvas = tk.Canvas(rep_body, bg=DOLL_BG, highlightthickness=0)
    rep_ybar = ttk.Scrollbar(rep_body, orient="vertical", command=rep_canvas.yview)
    rep_xbar = ttk.Scrollbar(rep_box, orient="horizontal", command=rep_canvas.xview)
    rep_canvas.configure(yscrollcommand=rep_ybar.set, xscrollcommand=rep_xbar.set)
    rep_canvas.pack(side="left", fill="both", expand=True)
    rep_ybar.pack(side="right", fill="y")
    rep_xbar.pack(side="top", fill="x")
    rep_canvas.bind("<MouseWheel>",
                    lambda e: rep_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    skill_tab = Table("Skills", ("Character", "Lvl"), (130, 45), {"Lvl"}, parent=rep_split)
    skill_tab.footer.pack_forget()
    add_help(rep_frame, "Reputation",
             "Reputation from Altoholic (each character as of their last logout), in "
             "the game's colours; the bar under each is progress through that standing. "
             "Pick one character in Show (or click a name at the top) for just theirs, "
             "with how far each faction is from the next standing.")
    add_help(rep_frame, "Skills",
             "Weapon skills and Defense from the Forever Alt Status addon (or AltsForever): "
             "skill / cap; blank = not trained. Missing for a character until they've "
             "logged in with it on. Click a character for the weapon skills they can "
             "still learn and the nearest weapon master who teaches each.")
    rep_split.add(rep_box, weight=3)
    rep_split.add(skill_tab.frame, weight=2)

    def rep_text(value):
        name, into, size = standing(value)
        return name if name == "Exalted" else "%s %d/%d" % (name, into, size)

    def open_reputation(name, who, fid):
        key = ("reputation", name, who, fid)
        text = detail_window(key, name, lambda: open_reputation(name, who, fid))
        if text is None:
            return

        visit = nav["stack"][-1]

        def render():
            if not nav["open"] or not nav["stack"] or nav["stack"][-1] is not visit:
                return
            top = text.yview()[0]
            parts = [(name + "\n", "head")]
            people = [who] if who else list(visible())
            for person in people:
                value = reps.get(person, {}).get(fid)
                progress = voidquest.progress(name, value)
                label = rep_text(value) + "  ·  " if value is not None else ""
                parts.extend([(person, "sub"), ("   " + label + progress + "\n", "")])
            if not voidquest.REP:
                parts.append(("\nVendor data unavailable.\n", "dim"))
            else:
                parts.append(("Vendor scan " + voidquest.REP["scanned"] + "  ·  "
                              + voidquest.CREDIT + "\n", "dim"))
            if name not in voidquest.VENDORS and voidquest.REP:
                parts.append(("\nNo items listed for this faction.\n", "dim"))
            value = reps.get(who, {}).get(fid)
            for label, gap, items in voidquest.standings(name, value):
                parts.append(("\n" + label, "sub"))
                if who:
                    mark = "Reached" if gap == 0 else "Locked" if gap else "Unknown"
                    parts.append(("   " + mark, "gain" if gap == 0 else "dim"))
                else:
                    met = [w for w in people if any(
                        rank == label and left == 0
                        for rank, left, _ in voidquest.standings(name, reps.get(w, {}).get(fid)))]
                    if met:
                        parts.append(("   " + ", ".join(met), "gain"))
                parts.append(("\n" if items else "   ·   No items\n", "dim"))
                for item in items:
                    colour = item_colour(item)
                    tag = "vendor" + colour
                    text.tag_configure(tag, foreground=colour)
                    parts.extend([("    ", ""), (item_name(item), tag, ("item", item)), ("\n", "")])
            rich_text(text, parts)
            text.yview_moveto(top)

        render()
        if wowhead and auto_var.get():
            missing = [i for items in voidquest.VENDORS.get(name, {}).values()
                       for i in items if not (art["cache"] or {}).get(str(i))]
            if missing:
                run_fetch(missing, False, True, refresh=render)

    def faction_links(ordered, who, width, row_h):
        """Use canvas coordinates so the entire row works after scrolling."""
        c = rep_canvas
        targets = {r: (factions.get(f) or "faction %d" % f, who, f)
                   for r, f in enumerate(ordered, 1)}
        extra = voidquest.unmet(factions, reps)
        row = len(ordered) + (1 if ordered or not who else 2)
        if extra:
            c.create_text(6, (row + .5) * row_h, anchor="w", fill=theme.GOLD,
                          font=theme.font(-1, True), text="Not met yet")
            for name in extra:
                row += 1
                targets[row] = (name, who, None)
                c.create_text(6, (row + .5) * row_h, anchor="w", fill=theme.LINK,
                              font=theme.font(-1), text=name)
            row += 1

        def target(event):
            if who or c.canvasx(event.x) < width:
                return targets.get(int(c.canvasy(event.y) // row_h))

        def click(event):
            args = target(event)
            if args:
                open_reputation(*args)

        def hover(event):
            header = not who and c.canvasy(event.y) < row_h and c.find_withtag("current")
            if not header:
                c.configure(cursor="hand2" if target(event) else "")

        c.bind("<Button-1>", click)
        c.bind("<Motion>", hover)
        return row * row_h

    def fill_one_reputation(who):
        """One character's reputations, a wide bar each, best first in each group."""
        c = rep_canvas
        c.delete("all")
        name_w, group_w, bar_w, row_h = px(230), px(140), px(360), px(30)
        font, bold = theme.font(-1), theme.font(-1, True)
        mine = reps.get(who, {})
        for x, text in ((6, "Faction"), (name_w + 6, "Group"),
                        (name_w + group_w + 6, "%s's standing" % who),
                        (name_w + group_w + bar_w + 16, "To next standing")):
            c.create_text(x, row_h / 2, text=text, anchor="w", fill=theme.GOLD, font=bold)
        ordered = sorted(mine, key=lambda f: (faction_groups.get(f) or "~", -mine[f],
                                              factions.get(f) or ""))
        for r, f in enumerate(ordered, 1):
            y, value = r * row_h, mine[f]
            if r % 2:
                c.create_rectangle(0, y, name_w + group_w + bar_w + px(200), y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(6, y + row_h / 2, anchor="w", fill=theme.TEXT, font=font,
                          text=factions.get(f) or "faction %d" % f)
            c.create_text(name_w + 6, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text=faction_groups.get(f) or "")
            name, into, size = standing(value)
            colour = STANDING_COLOUR[name]
            left, right = name_w + group_w, name_w + group_w + bar_w
            c.create_rectangle(left, y + 3, right, y + row_h - 3,
                               fill=theme.ICON_BG, outline=theme.BORDER)
            share = 1.0 if name == "Exalted" else max(0.0, min(1.0, into / size))
            if share > 0:
                c.create_rectangle(left + 1, y + row_h - 8, left + 1 + (right - left - 2) * share,
                                   y + row_h - 5, fill=colour, width=0)
            c.create_text((left + right) / 2, y + row_h / 2 - 2, fill=colour, font=bold,
                          text=rep_text(value))
            c.create_text(right + 10, y + row_h / 2, anchor="w", fill=theme.DIM, font=font,
                          text="" if name == "Exalted" else "%s more" % format(size - into, ","))
        if not ordered:
            c.create_text(6, row_h * 1.5, anchor="w", fill=theme.DIM, font=font,
                          text="No reputations saved for %s yet: log in once with "
                               "Altoholic on." % who)
        c.configure(scrollregion=(0, 0, name_w + group_w + bar_w + px(200),
                                  faction_links(ordered, who, name_w, row_h)))

    def on_rep_pick(_event=None):
        if rep_who.get() != "Everyone":
            choose_character(rep_who.get())
        fill_reputation()
    rep_pick.bind("<<ComboboxSelected>>", on_rep_pick)

    def fill_reputation():
        who_list = [w for w in visible()]
        rep_pick.configure(values=["Everyone"] + who_list)
        who = current_character(rep_who.get(), "Everyone")
        if who:
            rep_who.set(who)
        elif rep_who.get() not in who_list:
            rep_who.set("Everyone")
        c = rep_canvas
        c.delete("all")
        if rep_who.get() != "Everyone":
            fill_one_reputation(rep_who.get())
            fill_skills(who_list)
            return
        name_w, group_w, cell_w, row_h, pad = px(190), px(140), px(140), px(30), 3
        font, bold = theme.font(-1), theme.font(-1, True)
        fg, dim = theme.TEXT, theme.DIM
        c.create_text(6, row_h / 2, text="Faction", anchor="w", fill=theme.GOLD, font=bold)
        c.create_text(name_w + 6, row_h / 2, text="Group", anchor="w", fill=theme.GOLD, font=bold)
        x0 = name_w + group_w
        for col, w in enumerate(who_list):
            head = "rephead_%d" % col
            c.create_text(x0 + col * cell_w + cell_w / 2, row_h / 2, text=w,
                          fill=theme.class_colour(by_name.get(w, {}).get("class")),
                          font=bold, tags=head)
            c.tag_bind(head, "<Button-1>",
                       lambda e, w=w: (rep_who.set(w), on_rep_pick()))
            c.tag_bind(head, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(head, "<Leave>", lambda e: c.configure(cursor=""))
        ids = {f for w in who_list for f in reps.get(w, {})}
        ordered = sorted(ids, key=lambda f: (faction_groups.get(f) or "~",
                                             factions.get(f) or ""))
        for r, f in enumerate(ordered, 1):
            y = r * row_h
            if r % 2:
                c.create_rectangle(0, y, x0 + len(who_list) * cell_w, y + row_h,
                                   fill=theme.STRIPE, width=0)
            c.create_text(6, y + row_h / 2, anchor="w", fill=fg, font=font,
                          text=factions.get(f) or "faction %d" % f)
            c.create_text(name_w + 6, y + row_h / 2, anchor="w", fill=dim, font=font,
                          text=faction_groups.get(f) or "")
            for col, w in enumerate(who_list):
                value = reps.get(w, {}).get(f)
                left = x0 + col * cell_w + pad
                right = left + cell_w - 2 * pad
                if value is None:
                    c.create_text((left + right) / 2, y + row_h / 2, text="\u00b7",
                                  fill=theme.FAINT, font=font)
                    continue
                name, into, size = standing(value)
                colour = STANDING_COLOUR[name]
                c.create_rectangle(left, y + pad, right, y + row_h - pad,
                                   fill=theme.ICON_BG, outline=theme.BORDER)
                share = 1.0 if name == "Exalted" else max(0.0, min(1.0, into / size))
                if share > 0:
                    c.create_rectangle(left + 1, y + row_h - pad - 4,
                                       left + 1 + (right - left - 2) * share,
                                       y + row_h - pad - 2, fill=colour, width=0)
                c.create_text((left + right) / 2, y + row_h / 2 - 3, fill=colour,
                              font=font, text=rep_text(value))
        height = faction_links(ordered, None, name_w, row_h)
        c.configure(scrollregion=(0, 0, x0 + len(who_list) * cell_w, height))
        fill_skills(who_list)

    def fill_skills(who_list):
        present = [k for k in SKILL_ORDER
                   if any(k in skills.get(w, {}) for w in who_list)]
        labels = tuple(SKILL_NAMES[k] for k in present)
        skill_tab.set_columns(("Character", "Lvl") + labels,
                              (130, 45) + (80,) * len(labels), {"Lvl"} | set(labels))
        skill_tab.clear()
        for w in who_list:
            mine = skills.get(w, {})
            row = by_name[w]
            values, keys = [w, row["level"]], {"Character": w.lower(), "Lvl": row["level"]}
            for k, label in zip(present, labels):
                rank, top = mine.get(k, (None, None))
                values.append("%d/%d" % (rank, top) if rank is not None else "")
                keys[label] = rank if rank is not None else -1
            skill_tab.add(tuple(values), keys)
        skill_tab.resort()

    # ---- Bags, bank and mail -------------------------------------------------------------
    # One tab, two sides: every character's bags at a glance on the left, and
    # the one picked shown Baganator-style on the right - bags, bank and mail as
    # grids of item buttons with a search box that fades what doesn't match.
    # Click an item for its details in the details panel.
    bag_frame = ttk.Frame(notebook)
    bag_label = "Bags & Mail"
    notebook.add(bag_frame, text=bag_label)
    add_help(bag_frame, "Overview",
             "Each box is one bag: the number is its slots, brighter = bigger, and a "
             "gold corner means it is soulbound. Hover a bag for its name. Click a "
             "character for their bags, bank and mail. A red Mail count means a letter "
             "may expire within %d days. Click the count to jump to the mailbox." % MAIL_WARN_DAYS)
    add_help(bag_frame, "Inventory",
             "Search by item or mail sender. Highlight fades other slots. Click an item "
             "for details or right-click for Wowhead. Worth uses the last auction scan "
             "for items only. Mail money is shown separately.")
    add_help(bag_frame, "Mail",
             "Soonest first unless sorted by quality. Red means under %d days, amber "
             "under 7. Hover for the sender and return status. Returned mail is deleted "
             "at expiry. Reopen the mailbox with Altoholic loaded and log out to update "
             "the estimates. Baganator takes priority for attachments." % MAIL_WARN_DAYS)
    bag_split = ttk.PanedWindow(bag_frame, orient="horizontal")
    bag_split.pack(side="top", fill="both", expand=True)
    over_box = ttk.Frame(bag_split)
    bag_split.add(over_box, weight=0)
    bag_canvas = tk.Canvas(over_box, bg=DOLL_BG, highlightthickness=0, width=470)
    bag_ybar = ttk.Scrollbar(over_box, orient="vertical", command=bag_canvas.yview)
    bag_canvas.configure(yscrollcommand=bag_ybar.set)
    bag_ybar.pack(side="right", fill="y")
    bag_xbar = ttk.Scrollbar(over_box, orient="horizontal", command=bag_canvas.xview)
    bag_canvas.configure(xscrollcommand=bag_xbar.set)
    bag_canvas.pack(side="left", fill="both", expand=True)

    inv_box = tk.Frame(bag_split, bg=theme.BG)
    bag_split.add(inv_box, weight=1)
    remember_split("bags", bag_split,
                   lambda total: bag_state["widen"]())
    inv_top = tk.Frame(inv_box, bg=theme.BG)
    inv_top.pack(fill="x", padx=10, pady=(8, 4))
    inv_title = tk.Label(inv_top, text="", bg=theme.BG, fg=theme.GOLD,
                         font=theme.font(3, True))
    inv_title.pack(side="left")
    bag_query = tk.StringVar()
    bag_search = tk.Entry(inv_top, textvariable=bag_query, width=8, bg=theme.PANEL,
                          fg=theme.TEXT, insertbackground=theme.TEXT, relief="flat")
    bag_search.pack(side="right", ipady=3, fill="x", expand=True)
    tk.Label(inv_top, text="Search", bg=theme.BG, fg=theme.DIM).pack(side="right", padx=6)
    fetch_btn = tk.Button(inv_box, text="Fetch icons", bg=theme.HEAD, fg=theme.TEXT,
                          relief="flat", activebackground=theme.HEAD_ACTIVE)
    inv_tools = tk.Frame(inv_box, bg=theme.BG)
    inv_tools.pack(fill="x", padx=10, pady=(0, 4))
    tk.Label(inv_tools, text="Highlight", bg=theme.BG, fg=theme.DIM).grid(row=0, column=0)
    inv_tools.columnconfigure(1, weight=1)
    BAG_FILTERS = ("Everything", "Junk (grey)", "Uncommon and better", "Rare and better",
                   "Not bound (tradeable)", "Soulbound", "Stacks of 2 or more")
    bag_filter = tk.StringVar(value=BAG_FILTERS[0])
    bag_filter_box = ttk.Combobox(inv_tools, textvariable=bag_filter, values=BAG_FILTERS,
                                  state="readonly", width=10)
    bag_filter_box.grid(row=0, column=1, sticky="ew", padx=6)
    bag_sorted = tk.BooleanVar(value=bool(settings.get("bags_sorted", False)))
    sort_button = ttk.Checkbutton(inv_tools, text="Sort by quality and name", variable=bag_sorted,
                                  command=lambda: (settings.__setitem__("bags_sorted", bag_sorted.get()),
                                                   persist_settings(), draw_inventory()))

    def fit_tools(event):
        if event.width < px(430):
            sort_button.grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 0))
        else:
            sort_button.grid(row=0, column=2, columnspan=1, sticky="e", pady=0)

    inv_tools.bind("<Configure>", fit_tools)
    bag_worth = tk.Label(inv_box, text="", bg=theme.BG, fg=theme.GOLD,
                         font=theme.font(-1), justify="left", anchor="w")
    bag_worth.pack(fill="x", padx=10, pady=(0, 4))
    inv_body = tk.Frame(inv_box, bg=theme.BG)
    inv_body.pack(fill="both", expand=True, padx=(6, 0), pady=(0, 4))
    inv_canvas = tk.Canvas(inv_body, bg=theme.BG, highlightthickness=0)
    inv_ybar = ttk.Scrollbar(inv_body, orient="vertical", command=inv_canvas.yview)
    inv_canvas.configure(yscrollcommand=inv_ybar.set)
    inv_ybar.pack(side="right", fill="y")
    inv_canvas.pack(side="left", fill="both", expand=True)
    bag_state = {"who": None, "fetched": set(), "width": 0}

    def unit_price(item_id):
        """Latest recorded unit price, or None."""
        return bag_prices().get(item_id)

    def bag_prices():
        if bag_state.get("prices_from") is not items:
            bag_state["prices"] = {r["id"]: r["unit"] for r in items if r.get("unit") is not None}
            bag_state["prices_from"] = items
        return bag_state["prices"]

    def mailbox(who):
        return mail_cells(mail.get(who), (bags.get(who) or {}).get("mail_slots"))

    def filter_ok(s):
        f = bag_filter.get()
        q = s["quality"] or 0
        return {"Junk (grey)": q == 0,
                "Uncommon and better": q >= 2,
                "Rare and better": q >= 3,
                "Not bound (tradeable)": s["bound"] is False,
                "Soulbound": bool(s["bound"]),
                "Stacks of 2 or more": s["count"] > 1}.get(f, True)

    def size_colour(slots):
        """Darker for small bags, brighter for big ones."""
        for limit, colour in ((4, "#4a2c2c"), (6, "#5a4523"), (8, "#3f5a23"),
                              (10, "#235a3c"), (12, "#23505a"), (16, "#2c3a6b")):
            if slots <= limit:
                return colour
        return "#4b2c6b"

    def bag_lines(b):
        if b["kind"] == "empty":
            return ["Empty bag slot", "No bag equipped here"]
        lines = [b["name"] or "Bag", "%d slots, %d free" % (b["slots"], b["free"])]
        if "tab_id" in b:
            lines.append("Bank tab %d (%s)" % (b["tab_id"], b["source"]))
        if b["kind"] in ("bag",):
            if b["bound"] is not None:
                lines.append("Soulbound" if b["bound"] else "Not bound - can be traded")
        return lines

    def draw_bag(c, x, y, b, w=44, h=30):
        """One bag box; returns its canvas tag for hover binding."""
        tag = "bag%d_%d" % (x, y)
        if b["kind"] == "empty":
            c.create_rectangle(x, y, x + w, y + h, outline="#555555", dash=(3, 3),
                               fill="", tags=tag)
            c.create_text(x + w / 2, y + h / 2, text="-", fill="#666666",
                          font=theme.font(), tags=tag)
        else:
            c.create_rectangle(x, y, x + w, y + h, fill=size_colour(b["slots"]),
                               outline=QUALITY.get(b["quality"], "#888888")
                               if b["kind"] == "bag" else "#777777", tags=tag)
            c.create_text(x + w / 2, y + h / 2, text=str(b["slots"]), fill="#ffffff",
                          font=theme.font(2, True), tags=tag)
            if b["bound"]:
                c.create_polygon(x + w - 12, y + 1, x + w - 1, y + 1, x + w - 1, y + 12,
                                 fill=theme.GOLD, outline="", tags=tag)
        c.tag_bind(tag, "<Enter>", lambda e, b=b: show_tip(e, bag_lines(b), "#ffffff"))
        c.tag_bind(tag, "<Leave>", hide_tip)
        return tag

    def pick_mail(_event):
        for tag in bag_canvas.gettags("current"):
            if tag.startswith("inbox_"):
                open_baganator(tag[len("inbox_"):], to_mail=True)
                break

    bag_canvas.tag_bind("mail_count", "<Button-1>", pick_mail)
    bag_canvas.tag_bind("mail_count", "<Enter>", lambda e: bag_canvas.configure(cursor="hand2"))
    bag_canvas.tag_bind("mail_count", "<Leave>", lambda e: bag_canvas.configure(cursor=""))

    def fill_bags():
        """The overview: one row per character, their bags as boxes."""
        c = bag_canvas
        c.delete("all")
        hide_tip()
        names = visible()
        who = current_character()
        if who:
            if who != bag_state["who"]:
                bag_state.pop("jump", None)
                inv_canvas.yview_moveto(0)
            bag_state["who"] = who
        elif bag_state["who"] not in names:
            bag_state["who"] = names[0] if names else None
        fg, dim, bold = theme.TEXT, theme.DIM, theme.font(-1, True)
        row_h = max(40, px(30) + 10)
        box_w = max(28, measure("20", 2, True) + 6)
        x_lvl = 20 + max(measure("Character", -1, True),
                         max((measure(n, 1, True) for n in names), default=0))
        x_bags = x_lvl + max(measure("Lvl", -1, True), measure("60")) + 12
        x_free = x_bags + 5 * (box_w + 3) + measure("Free", -1, True) + 5
        x_bank = x_free + 12
        x_mail = x_bank + max(measure("Bank free", -1, True), measure("120 of 120")) + 12
        x_mail += max(measure("Mail", -1, True), measure("100", 1, True))
        x_worth = x_mail + measure("9999g 99s") + 14
        for x, text, anchor in ((10, "Character", "w"), (x_lvl, "Lvl", "w"),
                                (x_bags, "Bags", "w"), (x_free, "Free", "e"),
                                (x_bank, "Bank free", "w"), (x_mail, "Mail", "e"),
                                (x_worth, "Worth", "e")):
            c.create_text(x, 14, text=text, anchor=anchor, fill=theme.GOLD, font=bold)
        for r, w in enumerate(names):
            y = 30 + r * row_h
            row, b = by_name[w], bags.get(w)
            band = "row_%d" % r
            picked = w == bag_state["who"]
            c.create_rectangle(0, y - 4, 2000, y + row_h - 6, width=0, tags=band,
                               fill=theme.SELECT if picked else
                               theme.STRIPE if r % 2 == 0 else DOLL_BG)
            c.create_text(10, y + 15, text=w, anchor="w",
                          fill=theme.class_colour(row.get("class")),
                          font=theme.font(1, True), tags=band)
            c.create_text(x_lvl, y + 15, text=str(row["level"]), anchor="w", fill=dim,
                          tags=band)
            c.tag_bind(band, "<Button-1>", lambda e, w=w: show_bags(w))
            c.tag_bind(band, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(band, "<Leave>", lambda e: c.configure(cursor=""))
            cells = mailbox(w)
            urgent = any(l["left"] <= MAIL_WARN_DAYS for l in mail.get(w, ()))
            mail_tag = "inbox_" + w
            c.create_text(x_mail, y + 15, text="–" if cells is None else str(len(cells)),
                          anchor="e", fill=theme.BAD if urgent else theme.LINK,
                          font=theme.font(1, True), tags=(mail_tag, "mail_count"))
            worth = inventory_worth(b, cells, bag_prices())
            if worth:
                c.create_text(x_worth, y + 15, anchor="e", fill=theme.GOLD, tags=band,
                              text=theme.money(worth) if worth < 10000 else
                              "%dg %02ds" % (worth // 10000, worth // 100 % 100))
            if not b:
                c.create_text(x_bags, y + 15, anchor="w", fill=dim, tags=band,
                              text="No bags recorded")
                continue
            for i, bag in enumerate(b["bags"]):
                tag = draw_bag(c, x_bags + i * (box_w + 3), y, bag, box_w)
                c.tag_bind(tag, "<Button-1>", lambda e, w=w: show_bags(w))
            free = sum(g["free"] for g in b["bags"])
            c.create_text(x_free, y + 15, text=str(free), anchor="e", tags=band,
                          fill=theme.BAD if free <= 3 else fg, font=theme.font(1, True))
            if b["bank"] is None:
                text, colour = "not opened", dim
            else:
                total = sum(g["slots"] for g in b["bank"])
                bank_free = sum(g["free"] for g in b["bank"])
                text = "%d of %d" % (bank_free, total)
                colour = theme.BAD if bank_free <= 3 else fg
            c.create_text(x_bank, y + 15, anchor="w", fill=colour, text=text, tags=band)
        c.configure(scrollregion=(0, 0, x_worth + 10, 40 + len(names) * row_h),
                    width=x_worth + 10)

        def widen():
            if not bag_split.winfo_ismapped():
                return
            # Leave a usable item grid when a larger font or the drawer
            # constrains the overview. All columns remain reachable.
            room = max(120, bag_split.winfo_width() - max(320, px(214)))
            need = x_worth + 10 + bag_ybar.winfo_reqwidth()
            at = bag_split.sashpos(0)
            target = min(room, need if at == bag_state.get("auto_width") else max(at, need))
            bag_state["auto_width"] = min(room, need)
            if at != target:
                bag_split.sashpos(0, target)
        bag_state["widen"] = widen
        root.after_idle(widen)
        draw_inventory()

    def overview_resized(event):
        if event.width < bag_canvas.winfo_reqwidth():
            bag_xbar.pack(side="bottom", fill="x", before=bag_canvas)
        else:
            bag_xbar.pack_forget()
            bag_canvas.xview_moveto(0)

    bag_canvas.bind("<Configure>", overview_resized)
    bag_split.bind("<Configure>", lambda e: bag_state["widen"]() if "widen" in bag_state else None)

    def show_bags(who):
        """Publish a character choice across tabs."""
        choose_character(who)
        bag_state.pop("jump", None)
        if bag_state["who"] != who:
            inv_canvas.yview_moveto(0)
        bag_state["who"] = who
        fill_bags()

    def open_baganator(who, to_mail=False):
        notebook.select(bag_frame)
        show_bags(who)
        if to_mail:
            # Let the notebook restore its parked page and divider first.
            bag_state["jump"] = who
            root.after_idle(scroll_mail)
        else:
            inv_canvas.yview_moveto(0)

    def scroll_mail():
        if bag_state.get("jump") and bag_state["jump"] == bag_state["who"] and inv_canvas.winfo_ismapped():
            inv_canvas.yview_moveto(bag_state["mail_y"] / bag_state["height"])

    def manual_scroll(*args):
        bag_state.pop("jump", None)
        inv_canvas.yview(*args)

    inv_ybar.configure(command=manual_scroll)
    inv_canvas.bind("<Map>", lambda e: root.after_idle(scroll_mail))

    bag_photos = {}
    SLOT_PX, GAP = 41, 3

    def bag_icon(item_id):
        if not (wowhead and ImageTk):
            return None
        if item_id in bag_photos:
            return bag_photos[item_id]
        path = wowhead.icon_file(item_id, art["cache"])
        photo = None
        if path:
            try:
                photo = ImageTk.PhotoImage(
                    Image.open(path).resize((SLOT_PX - 4, SLOT_PX - 4), Image.LANCZOS))
            except Exception:
                errlog.note()
                photo = None
        bag_photos[item_id] = photo
        return photo

    def item_menu(event, item_id):
        m = tk.Menu(inv_canvas, tearoff=False)
        m.add_command(label="Item details", command=lambda: (
            nav["stack"].clear(), open_item(item_id)))
        m.add_command(label="Open on Wowhead", command=lambda: open_link(
            ("url", WOWHEAD_ITEM_PAGE % item_id)))
        m.tk_popup(event.x_root, event.y_root)

    # Bind once for the whole grid. Resizing and typing in Search can
    # rebuild hundreds of cells without registering new Tcl callbacks.
    hit_cells = {}

    def cell_event(event, action):
        current = inv_canvas.find_withtag("current")
        if not current or current[0] not in hit_cells:
            return
        item_id, lines, colour = hit_cells[current[0]]
        if action == "hover":
            inv_canvas.configure(cursor="hand2" if item_id else "")
            show_tip(event, lines, colour)
        elif item_id and action == "open":
            hide_tip()
            nav["stack"].clear()
            open_item(item_id)
        elif item_id:
            item_menu(event, item_id)

    for sequence, action in (("<Enter>", "hover"), ("<ButtonRelease-1>", "open"),
                             ("<Button-3>", "menu"), ("<Button-2>", "menu")):
        inv_canvas.tag_bind("cell", sequence, lambda e, a=action: cell_event(e, a))
    inv_canvas.tag_bind("cell", "<Leave>", lambda e: (inv_canvas.configure(cursor=""), hide_tip()))

    def hit_box(c, x, y, width, height, item_id, lines, colour):
        target = c.create_rectangle(x, y, x + width, y + height, outline="", fill="", tags="cell")
        hit_cells[target] = item_id, lines, colour

    def draw_coins(c, x, y, cash):
        mid = x + SLOT_PX / 2
        c.create_oval(x + 14, y + 3, x + 27, y + 16, fill="#e5a71b", outline=theme.GOLD, width=2)
        c.create_oval(x + 17, y + 6, x + 24, y + 13, outline="#92630a")
        amount = theme.money(cash)
        if cash >= 10000:
            amount = amount.replace(" ", "\n", 1)
        c.create_text(mid, y + 29, text=amount, fill=theme.GOLD,
                      font=(theme.FAMILY, 7, "bold"), justify="center")

    def draw_cell(c, x, y, s, needle, in_mail=False):
        item = s["id"]
        cash = s.get("money", 0)
        name = s["name"]
        match = (not needle or needle in name.lower() or needle in s.get("sender", "").lower())
        match = match and (filter_ok(s) if item else bag_filter.get() == BAG_FILTERS[0])
        border = QUALITY.get(s["quality"], "#ffffff") if (s["quality"] or 0) >= 2 else theme.BORDER
        c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX, fill="#0d0d0d",
                           outline=border, width=2 if border != theme.BORDER else 1)
        photo = bag_icon(item) if item else None
        mid = x + SLOT_PX / 2
        if not item and cash:
            draw_coins(c, x, y, cash)
        elif not item:
            c.create_rectangle(x + 6, y + 11, x + 35, y + 30, outline=theme.TEXT)
            c.create_line(x + 6, y + 11, mid, y + 23, x + 35, y + 11, fill=theme.TEXT)
        elif photo is not None:
            c.create_image(mid, y + SLOT_PX / 2, image=photo)
        else:
            c.create_text(mid, y + SLOT_PX / 2 - 2,
                          text="".join(p[0] for p in name.split()[:2]),
                          fill=QUALITY.get(s["quality"], "#ffffff"),
                          font=(theme.FAMILY, 10, "bold"))
        if s["bound"]:
            c.create_polygon(x + SLOT_PX - 12, y + 1, x + SLOT_PX - 1, y + 1,
                             x + SLOT_PX - 1, y + 12, fill=theme.GOLD, outline="")
        if item and s["count"] > 1:
            for offset, colour in ((0, "#000000"), (1, "#ffffff")):
                c.create_text(x + SLOT_PX - 2 - offset, y + SLOT_PX - 1 - offset, anchor="se",
                              text=str(s["count"]), fill=colour, font=(theme.FAMILY, 8, "bold"))
        lines = [name]
        if in_mail:
            days = s["left"]
            colour = (theme.DIM if days is None else theme.BAD if days < MAIL_WARN_DAYS
                      else theme.WARN if days < 7 else theme.TEXT)
            if s["returned"]:
                c.create_text(x + 2, y, text="R", fill=theme.BAD, anchor="nw",
                              font=(theme.FAMILY, 9, "bold"))
                lines.append("Returned · deleted at expiry")
            if cash:
                lines.append(theme.money(cash))
            lines.append("From " + (s["sender"] or "unknown sender"))
            lines.append("Expiry unknown" if days is None else "May have expired" if days <= 0
                         else mail_time(days) + " left")
            c.create_text(mid, y + SLOT_PX + 3, text=mail_time(days), anchor="n",
                          fill=colour if match else theme.FAINT, font=theme.font(-1, True))
        if item:
            if s["count"] > 1:
                lines.append("Stack of %d" % s["count"])
            if s["bound"]:
                lines.append("Soulbound")
            price = unit_price(item)
            if price is not None:
                lines.append("AH: %s each" % theme.money(price) +
                             (", %s for the stack" % theme.money(price * s["count"])
                              if s["count"] > 1 else ""))
            else:
                lines.append("AH: no price")
            lines.append("Click for details")
        if not match:
            c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX,
                               fill="#000000", stipple="gray75", outline="")
        hit_box(c, x, y, SLOT_PX, SLOT_PX, item, lines, QUALITY.get(s["quality"], "#ffffff"))

    def quality_order(s):
        return (not s["id"], -(s["quality"] or 0), s["name"].lower(), -s["count"])

    def mail_panel(c, x, y, width, cells, letters):
        cash = sum(s["money"] for s in letters or ())
        title = "Mail" if cells is None else "Mail · %d letter%s" % (len(cells), "" if len(cells) == 1 else "s")
        c.create_text(x + 10, y + 14, text=title, anchor="w", fill="#ffffff", font=theme.font(1, True))
        top = y + 34
        if cells is not None:
            amount = theme.money(cash)
            if measure(title, 1, True) + measure(amount) + 36 > width:
                top += px(20)
            c.create_text(x + width - 10, top - 20, text=amount, anchor="e", fill=theme.GOLD)
        note = ""
        if cells is None:
            note = "No mail seen yet: open the mailbox once with Altoholic loaded"
        elif len(letters or ()) > sum(s["left"] is not None for s in cells):
            note = "Mailbox snapshots differ. Recheck in game. Attachments follow Baganator."
        elif not cells:
            note = "No mail at the last check."
        if note:
            msg = c.create_text(x + 10, top, text=note, anchor="nw", fill=theme.DIM,
                                width=width - 20, font=theme.font(-1))
            top = c.bbox(msg)[3] + 8
        if cells:
            step = max(62, measure("Unknown", -1, True) + 10)
            cols = max(1, (width - 12) // step)
            row_h = SLOT_PX + int(root.tk.call("font", "metrics", theme.font(-1, True), "-linespace")) + 12
            needle = bag_query.get().strip().lower()
            if bag_sorted.get():
                cells = sorted(cells, key=quality_order)
            for i, cell in enumerate(cells):
                left = x + 6 + (i % cols) * step + (step - SLOT_PX) // 2
                draw_cell(c, left, top + (i // cols) * row_h, cell, needle, True)
            top += ((len(cells) + cols - 1) // cols) * row_h
        c.create_rectangle(x, y, x + width, top, outline=theme.BORDER)
        return top - y

    def bag_panel(c, x0, y0, title, holders, contents, columns, money_text=None):
        """Draw one Baganator panel; returns its (width, height)."""
        needle = bag_query.get().strip().lower()
        if bag_sorted.get():
            # One packed grid: best quality first, then by name, empties last.
            full = [s for slots in contents for s in slots if s]
            empty = sum(1 for slots in contents for s in slots if s is None)
            full.sort(key=quality_order)
            contents = [full + [None] * empty]
        worth = slots_worth(contents, bag_prices())
        width = columns * (SLOT_PX + GAP) - GAP + 20
        c.create_text(x0 + 10, y0 + 12, text=title, anchor="w", fill="#ffffff",
                      font=theme.font(1, True))
        # The bags along the top, each with its slot count.
        bx = x0 + 10
        for b in holders:
            w = 30
            c.create_rectangle(bx, y0 + 26, bx + w, y0 + 26 + w,
                               fill=size_colour(b["slots"]) if b["kind"] != "empty"
                               else "#1c1c1c",
                               outline=QUALITY.get(b["quality"], "#555555"))
            c.create_text(bx + w / 2, y0 + 26 + w / 2,
                          text=str(b["slots"]) if b["kind"] != "empty" else "",
                          fill="#ffffff", font=(theme.FAMILY, 8, "bold"))
            if b["bound"]:
                c.create_polygon(bx + w - 9, y0 + 27, bx + w - 1, y0 + 27,
                                 bx + w - 1, y0 + 35, fill=theme.GOLD, outline="")
            hit_box(c, bx, y0 + 26, w, w, None, bag_lines(b), "#ffffff")
            bx += w + 4
        used = sum(1 for slots in contents for s in slots if s)
        total = sum(len(slots) for slots in contents)
        count = "%d/%d" % (used, total)
        extra = px(18) if bx + measure(count, -1) + 10 > x0 + width else 0
        c.create_text(x0 + width - 10, y0 + (58 + extra // 2 if extra else 41),
                      anchor="e", fill=theme.DIM, text=count, font=theme.font(-1))
        # The items, bag after bag, in one grid.
        y_grid = y0 + 66 + extra
        n = 0
        for slots in contents:
            for s in slots:
                col, line = n % columns, n // columns
                x = x0 + 10 + col * (SLOT_PX + GAP)
                y = y_grid + line * (SLOT_PX + GAP)
                n += 1
                if s is None:
                    c.create_rectangle(x, y, x + SLOT_PX, y + SLOT_PX,
                                       fill="#1f1b18", outline="#2c2723")
                    continue
                draw_cell(c, x, y, s, needle)
        rows_used = (n + columns - 1) // columns
        height = y_grid - y0 + rows_used * (SLOT_PX + GAP) + 6
        value = "Worth %s at AH prices" % theme.money(worth) if worth else ""
        if worth:
            c.create_text(x0 + 10, y0 + height, anchor="nw", fill=theme.DIM,
                          text=value, font=theme.font(-1))
        if money_text is not None:
            if measure(value, -1) + measure(money_text, -1) + 30 > width:
                height += px(18)
            c.create_text(x0 + width - 10, y0 + height, anchor="ne",
                          fill=theme.GOLD, text=money_text, font=theme.font(-1))
        if worth or money_text is not None:
            height += px(20)
        c.create_rectangle(x0, y0, x0 + width, y0 + height, outline=theme.BORDER)
        return width, height

    def draw_inventory(_event=None):
        """Wrap whole panels first, then reduce the grid columns on narrow panes."""
        c = inv_canvas
        c.delete("all")
        c.configure(cursor="")
        hit_cells.clear()
        hide_tip()
        who = bag_state["who"]
        room = max(210, c.winfo_width() - 8)
        bag_state["width"] = c.winfo_width()
        bag_worth.configure(wraplength=room - 12)
        if not who:
            bag_worth.configure(text="")
            inv_title.configure(text="")
            fetch_btn.pack_forget()
            c.configure(scrollregion=(0, 0, 1, 1))
            return
        row = by_name.get(who) or {}
        inv_title.configure(text=who, fg=theme.class_colour(row.get("class")))
        b = bags.get(who)
        cells = mailbox(who)
        x = y = 4
        bottom = 4
        if b:
            for title, holders, slots, limit in (
                    ("Bags", b["bags"], b["bag_slots"], 10),
                    ("Bank", b["bank"], b["bank_slots"], 12)):
                columns = min(limit, max(1, (room - 20 + GAP) // (SLOT_PX + GAP)))
                width = columns * (SLOT_PX + GAP) - GAP + 20
                if x + width > room + 4:
                    x, y = 4, bottom + 12
                if holders is None:
                    msg = c.create_text(x + 6, y, anchor="nw", fill=theme.DIM, width=room - 16,
                                        text="Bank not seen yet: open it once on %s." % who)
                    bottom = max(bottom, c.bbox(msg)[3])
                    x, y = 4, bottom + 12
                    continue
                w, h = bag_panel(c, x, y, title, holders, slots, columns,
                                 money(row.get("copper")) if title == "Bags" else None)
                bottom = max(bottom, y + h)
                x += w + 12
        else:
            msg = c.create_text(12, y, anchor="nw", width=room - 16, fill=theme.DIM,
                                text="No bags or bank recorded for %s yet." % who)
            y = c.bbox(msg)[3] + 12
        if room + 4 - x < max(240, px(188)):
            x, y = 4, bottom + 12
        width = min(room + 4 - x, 620)
        h = mail_panel(c, x, y, width, cells, mail.get(who))
        height = max(bottom, y + h) + 10
        bag_state.update(mail_y=y, height=height)
        c.configure(scrollregion=(0, 0, room + 8, height))
        if bag_state.get("jump") == who:
            scroll_mail()
        total = inventory_worth(b, cells, bag_prices())
        bag_worth.configure(text="Bags, bank and mail worth %s (last Auctionator scan)"
                            % theme.money(total) if total else "")
        groups = b["bag_slots"] + (b["bank_slots"] or []) if b else []
        ids = [s["id"] for slots in groups + [cells or []] for s in slots if s and s["id"]]
        missing = [i for i in dict.fromkeys(ids) if bag_icon(i) is None]
        if missing and wowhead and ImageTk and who not in bag_state["fetched"] \
                and auto_var.get():
            # Once per character per session: fetch them straight away. They
            # fill in as they arrive, and are cached for next time.
            bag_state["fetched"].add(who)
            run_fetch(missing, True, False)
        if missing and wowhead and ImageTk and not fetching["busy"]:
            fetch_btn.configure(text="Fetch %d icons" % len(missing),
                                command=lambda: run_fetch(missing, True, False))
            fetch_btn.pack(before=inv_body, anchor="e", padx=10, pady=(0, 4))
        else:
            fetch_btn.pack_forget()

    def redraw_inventory():
        bag_state["resize"] = None
        draw_inventory()

    def inv_resized(event):
        if bag_state.get("jump"):
            root.after_idle(scroll_mail)
        if event.width != bag_state["width"]:
            if bag_state.get("resize"):
                root.after_cancel(bag_state["resize"])
            bag_state["resize"] = root.after(45, redraw_inventory)

    inv_canvas.bind("<Configure>", inv_resized)
    bag_query.trace_add("write", lambda *_: draw_inventory())
    bag_filter_box.bind("<<ComboboxSelected>>", lambda e: draw_inventory())

    def bag_wheel(canvas):
        def scroll(event):
            if canvas is inv_canvas:
                bag_state.pop("jump", None)
            canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind(seq, scroll)
    bag_wheel(inv_canvas)
    bag_wheel(bag_canvas)

    def redraw_bag_windows():
        bag_photos.clear()
        draw_inventory()

    # ---- Items ------------------------------------------------------------
    items_tab = Table("Items", ("Item", "Character", "Where", "Count", "Each", "Value",
                                "Last seen", "Days left"),
                      (270, 120, 70, 70, 110, 110, 118, 80), {"Count", "Each", "Value", "Last seen", "Days left"})
    items_tab.tree.tag_configure("expiring", foreground=theme.BAD)
    add_help(items_tab.frame, None,
             "Every stack in bags, bank and mail (bank only where that character has "
             "opened it), from Altoholic or Syndicator, valued at the last known Auctionator "
             "buyout. Type in Find to filter by name, pick Bags, Bank or Mail to see one "
             "place, and tick Group by item for one row per item with totals. Days left "
             "is how long mail has before it runs out (from DataStore_Mails, counted from "
             "when the mailbox was last opened); under %d days it shows red. Right-click "
             "a row to copy it or open the item." % MAIL_WARN_DAYS)

    search = ttk.Frame(items_tab.frame)
    search.pack(side="top", fill="x", before=items_tab.body)
    ttk.Label(search, text="Find:", padding=(4, 6)).pack(side="left")
    query = tk.StringVar()
    box = ttk.Entry(search, textvariable=query, width=34)
    box.pack(side="left", padx=4)
    ttk.Label(search, text="In:", padding=(12, 6, 4, 6)).pack(side="left")
    where_var = tk.StringVar(value="Everywhere")
    where_box = ttk.Combobox(search, textvariable=where_var, state="readonly", width=11,
                             values=("Everywhere", "Bags", "Bank", "Mail"))
    where_box.pack(side="left")
    group_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(search, text="Group by item", variable=group_var,
                    command=lambda: fill_items()).pack(side="left", padx=(14, 0))

    def mail_days(who, item_id):
        """Fewest days left on that character's mail holding this item."""
        lefts = [l["left"] for l in mail.get(who, []) if l["item_id"] == item_id]
        return min(lefts) if lefts else None

    def days_text(left):
        if left is None:
            return ""
        return "<1" if left < 1 else "%d" % int(left)

    def auction_help(_event=None):
        import capabilities
        text = detail_window(("auction-help",), "Auctionator", auction_help)
        if text is not None:
            rich_text(text, [("Auctionator prices\n", "head"),
                             ("Enable Auctionator, run a full scan at the auction house, then "
                              "log out or /reload and press F5. Last seen is the date of the "
                              "item listing. The newest scan can be later. Items without "
                              "a recorded price are excluded from the subtotal.\n\n", ""),
                             ("Open download page", "link", ("url", capabilities.PAGES["Auctionator"]))])

    price_footer = ttk.Frame(items_tab.frame)
    price_footer.pack(side="bottom", fill="x", before=items_tab.body)
    items_tab.footer.pack_forget()
    ttk.Button(price_footer, text="Auctionator help", command=auction_help).pack(side="right", padx=6)
    items_tab.footer.pack(in_=price_footer, side="left", fill="x", expand=True)
    items_tab.footer.lift()  # The label is a sibling of its new packing frame.
    scan_cache = {}

    def fill_items(*_):
        def seen(i):
            days = (market.get(i) or {}).get("days")
            return days[-1][0].isoformat() if days else "-"

        needle = query.get().strip().lower()
        place = where_var.get().lower()
        allowed = set(visible())
        items_tab.clear()
        item_rows.clear()
        picked = []
        for row in items:
            if row["character"] not in allowed:
                continue
            if place in BUCKETS and row["where"] != place:
                continue
            if needle and needle not in row["item"].lower():
                continue
            left = mail_days(row["character"], row.get("id")) if row["where"] == "mail" \
                else None
            picked.append(dict(row, left=left))
        if market is not scan_cache.get("source"):
            scan_cache.update(source=market, date=max(
                (r["today"] for r in market.values() if r.get("today")), default=None))

        if group_var.get():
            groups = {}
            for r in picked:
                g = groups.setdefault(r.get("id") or r["item"], {
                    "item": r["item"], "id": r.get("id"), "unit": r["unit"], "count": 0,
                    "value": None, "who": defaultdict(int), "where": set(), "left": None})
                g["count"] += r["count"]
                if r["value"] is not None:
                    g["value"] = (g["value"] or 0) + r["value"]
                    g["unit"] = r["unit"]
                g["who"][r["character"]] += r["count"]
                g["where"].add(r["where"])
                if r["left"] is not None:
                    g["left"] = r["left"] if g["left"] is None else min(g["left"], r["left"])
            rows = sorted(groups.values(), key=lambda g: (-(g["value"] or 0), g["item"].lower()))
            for g in rows:
                people = sorted(g["who"].items(), key=lambda kv: -kv[1])
                who_text = people[0][0] if len(people) == 1 else \
                    ", ".join("%s %d" % kv for kv in people)
                where = ", ".join(b for b in BUCKETS if b in g["where"])
                item_rows[items_tab.add(
                    (g["item"], who_text, where, g["count"], altdata.price_text(g["unit"]),
                     altdata.price_text(g["value"]), seen(g.get("id")), days_text(g["left"])),
                    {"Item": g["item"].lower(), "Character": (-len(people), who_text.lower()),
                     "Where": where, "Count": g["count"], "Each": g["unit"], "Last seen": seen(g.get("id")),
                     "Value": g["value"], "Days left": 999 if g["left"] is None else g["left"]},
                    tags=("expiring",) if g["left"] is not None and g["left"] < MAIL_WARN_DAYS
                    else ())] = g["id"]
            counted = "%d items in %d stacks" % (len(rows), len(picked))
        else:
            for row in sorted(picked, key=lambda r: (-(r["value"] or 0), r["item"].lower())):
                left = row["left"]
                item_rows[items_tab.add(
                    (row["item"], row["character"], row["where"], row["count"],
                     altdata.price_text(row["unit"]), altdata.price_text(row["value"]), seen(row.get("id")), days_text(left)),
                    {"Item": row["item"].lower(), "Character": row["character"].lower(),
                     "Where": row["where"], "Count": row["count"],
                     "Each": row["unit"], "Last seen": seen(row.get("id")), "Value": row["value"],
                     "Days left": 999 if left is None else left},
                    tags=("expiring",) if left is not None and left < MAIL_WARN_DAYS
                    else ())] = row.get("id")
            counted = "%d of %d stacks" % (len(picked), len(items))
        older = sorted({r["character"] for r in picked if "Altoholic" in r.get("source", "")})
        if older:
            names = ", ".join(older[:4]) + (" and %d more" % (len(older) - 4)
                                            if len(older) > 4 else "")
            older = "   ·   Altoholic's copy for %s (Help > Setup check)" % names
        scan = scan_cache["date"]
        stamp = " · Newest scan " + scan.isoformat() if scan else ""
        items_tab.footer.configure(
            text=altdata.coverage(picked) + stamp + "\n" + counted +
            (" matching '%s'" % needle if needle else "") + (older or ""))
        items_tab.resort()

    query.trace_add("write", fill_items)
    where_box.bind("<<ComboboxSelected>>", fill_items)

    # ---- Market -----------------------------------------------------------
    # What Auctionator's scans say: which crafts make money, what's worth
    # selling, and how one item's price has moved.
    market_frame = ttk.Frame(notebook)
    notebook.add(market_frame, text="Market")
    add_help(market_frame, None,
             "Prices come from Auctionator's scans at the auction house. One scan can "
             "catch an odd price, so this tab goes by each item's usual price: the middle "
             "of its cheapest listings over the last week of scans. Scan more often for "
             "fresher numbers.")
    add_help(market_frame, "Crafting profit",
             "Everything your shown characters can make that sells at the auction house. "
             "Find matches the item, recipe, profession, how to learn it and who makes "
             "it; every word typed must match (try: tailoring vendor). "
             "Sells for is one craft at its usual price, less the 5% the auction house "
             "keeps. Reagents cost what a vendor charges where a vendor sells them (seen "
             "with the Forever Alt Status addon), otherwise their usual price; ? means "
             "a reagent has no price. Made by lists who knows it, each name in its "
             "skill-up colour (orange, yellow, green or grey), and who could learn it "
             "now. Recipes nobody has yet are in italics, with How to learn from "
             "SkillUp Forever and AtlasLoot (trainer unless a recipe item teaches it, "
             "? where neither says for a Forever recipe); untick "
             "Recipes they could learn to hide them. Look it up on wow-forever.gg "
             "(under the table, or right-click a row) opens the item on that site, which "
             "says where Forever's own recipes come from. Where Questie knows, How to "
             "learn says who sells or drops a recipe item and where. Hover over Item, "
             "Profession or How to learn for the item, the recipe with your characters' "
             "skill in that profession, or the recipe (View > Settings turns these off).")
    add_help(market_frame, "Selling",
             "What your shown characters hold in bags, bank and mail that has an auction "
             "price, most valuable first, at the usual price. Listed is how many were up "
             "for sale at the last scan; 7-day compares the last scan's price with the "
             "week before it, so a big number may just be one odd scan.")
    add_help(market_frame, "Below sell-to-vendor price",
             "Items listed on the auction house, at the last scan, for less than a vendor "
             "pays for them: buy them and sell them to any vendor. These rows have a "
             "green background, and so do rows in Crafting profit and Selling whose "
             "cheapest listing is below what a vendor pays. What a vendor pays comes from "
             "the Wowhead tooltips the window has fetched (hover items, or Data > Fetch "
             "icons and tooltips, to learn more). The last scan's cheapest listing may be "
             "a single item, and the deal may have gone since.")
    add_help(market_frame, "Below buy-from-vendor price",
             "Items a vendor sells that are listed on the auction house, at the last "
             "scan, for less than the vendor charges: if you need one, buy it there "
             "rather than from the vendor. Saving each is the vendor's price less the "
             "cheapest listing. Vendor prices are only known for vendors visited with the "
             "Forever Alt Status addon; Vendor says which vendor and where.")
    add_help(market_frame, "Above vendor price",
             "Items a vendor sells that usually sell on the auction house for well over "
             "the vendor's price: buy them from the vendor and sell them at the auction "
             "house. Profit each is the usual price less the auction house's 5% cut and "
             "the vendor's price (the deposit isn't counted, as a sale returns it). An "
             "item shows when its usual price is at least the markup above the vendor's "
             "and the profit is at least the amount set in View > Settings, so cheap "
             "items with a big ratio but a tiny gain stay out. Vendor prices are only "
             "known for vendors visited with the Forever Alt Status addon; tick Vendor "
             "items with no price yet to also list (in grey) items Questie says a vendor "
             "sells that are worth at least the minimum profit at the auction house, "
             "so you know which vendors to visit. Where says which vendor and zone. "
             "Auctionator records listings, not sales, so Selling? only describes how the "
             "listings changed over the last week of scans: no movement when the cheapest "
             "price is exactly the same in every scan (the same listing still sitting "
             "there, often an overpriced one nobody buys), listings move when the cheapest "
             "price changes in most scans and the count listed drops, some movement in "
             "between, ? with fewer than three scans. "
             "It's a hint (partial scans and reposts move the numbers too) and gets "
             "better the more often you scan. Rows that seem to sell are green. Hide "
             "white items leaves out common (white) items.")
    add_help(market_frame, "Price history",
             "Click a row (or type a name in Find) for that item's price over the days "
             "Auctionator scanned it: the gold line is each day's cheapest listing, the "
             "grey bars how many were listed.")

    market_bar = ttk.Frame(market_frame)
    market_bar.pack(side="top", fill="x")
    ttk.Label(market_bar, text="Show:", padding=(4, 6)).pack(side="left")
    market_view = tk.StringVar(value="Crafting profit")
    market_box = ttk.Combobox(market_bar, textvariable=market_view, state="readonly",
                              width=26, values=("Crafting profit", "Selling",
                                                "Below sell-to-vendor price",
                                                "Below buy-from-vendor price",
                                                "Above vendor price"))
    market_box.pack(side="left")
    ttk.Label(market_bar, text="Find:", padding=(14, 6, 4, 6)).pack(side="left")
    market_query = tk.StringVar()
    ttk.Entry(market_bar, textvariable=market_query, width=30).pack(side="left")
    market_profitable = tk.BooleanVar(value=False)
    market_tick = ttk.Checkbutton(market_bar, text="Only profitable",
                                  variable=market_profitable,
                                  command=lambda: fill_market())
    market_tick.pack(side="left", padx=(14, 0))
    market_learn = tk.BooleanVar(value=True)
    market_learn_tick = ttk.Checkbutton(market_bar, text="Recipes they could learn",
                                        variable=market_learn,
                                        command=lambda: fill_market())
    market_learn_tick.pack(side="left", padx=(14, 0))
    market_unpriced = tk.BooleanVar(value=False)
    market_hide_white = tk.BooleanVar(value=bool(settings.get("flip_hide_white", False)))

    def toggle_hide_white():
        settings["flip_hide_white"] = bool(market_hide_white.get())
        persist_settings()
        fill_market()
    market_white_tick = ttk.Checkbutton(market_bar, text="Hide white items",
                                        variable=market_hide_white,
                                        command=toggle_hide_white)
    market_unpriced_tick = ttk.Checkbutton(market_bar, text="Vendor items with no price yet",
                                           variable=market_unpriced,
                                           command=lambda: fill_market())

    market_split = ttk.PanedWindow(market_frame, orient="vertical")
    remember_split("market", market_split)
    market_split.pack(fill="both", expand=True)
    CRAFT_COLUMNS = (("Item", "Profession", "Made by", "How to learn", "Sells for",
                      "Reagents", "Profit", "Listed", "7-day"),
                     (230, 100, 230, 100, 85, 85, 85, 65, 60),
                     {"Sells for", "Reagents", "Profit", "Listed", "7-day"})
    SELL_COLUMNS = (("Item", "Count", "Held by", "Each", "Total", "Last scan",
                     "Vendor pays", "Listed", "7-day"),
                    (250, 60, 200, 90, 100, 90, 90, 70, 70),
                    {"Count", "Each", "Total", "Last scan", "Vendor pays", "Listed",
                     "7-day"})
    ABOVE_COLUMNS = (("Item", "Vendor charges", "Usual price", "Profit each", "Markup",
                      "Listed", "Selling?", "Where"),
                     (240, 105, 90, 90, 75, 65, 75, 330),
                     {"Vendor charges", "Usual price", "Profit each", "Markup", "Listed"})
    CHEAPER_COLUMNS = (("Item", "Last scan", "Vendor charges", "Saving each", "Listed",
                        "Vendor"),
                       (260, 90, 105, 95, 70, 330),
                       {"Last scan", "Vendor charges", "Saving each", "Listed"})
    BELOW_COLUMNS = (("Item", "Last scan", "Vendor pays", "Gain each", "Listed"),
                     (300, 100, 100, 100, 80),
                     {"Last scan", "Vendor pays", "Gain each", "Listed"})

    def sell_prices():
        """What a vendor pays for each item, from the cached Wowhead tooltips
        (worked out again only when the cache grows)."""
        cache = art["cache"] or {}
        if planner.get("sell_size") != len(cache):
            planner["sell_prices"] = altdata.vendor_sell_prices(cache)
            planner["sell_size"] = len(cache)
        return planner.get("sell_prices") or {}

    def under_vendor(item_id):
        """True when the last scan's cheapest listing is below what a vendor pays."""
        record = market.get(item_id) or {}
        pays = sell_prices().get(item_id)
        return bool(pays and record.get("m") is not None and record["m"] < pays)

    def any_name(item_id):
        name = market_name(item_id)
        if name.startswith("item "):
            name = ((art["cache"] or {}).get(str(item_id)) or {}).get("name") or name
        return name
    # With Pillow, Made by moves into the tree column as a small picture of the
    # names, each in its skill-up colour (a table cell holds only one colour).
    if ImageTk:
        CRAFT_COLUMNS = tuple(
            tuple(v for c, v in zip(CRAFT_COLUMNS[0], part) if c != "Made by")
            for part in CRAFT_COLUMNS[:2]) + (CRAFT_COLUMNS[2],)
    market_tab = Table("Market", *CRAFT_COLUMNS, parent=market_split)
    market_tab.tree.tag_configure("loss", foreground=theme.BAD)
    market_tab.tree.tag_configure("gain", foreground=theme.GOOD)
    market_tab.tree.tag_configure("learnable", font=theme.font(0, False, True))
    market_tab.tree.tag_configure("cheap", background=theme.CHEAP_BG)
    market_tab.solid_tags.add("cheap")
    market_tab.tree.tag_configure("unpriced", foreground=theme.DIM)
    market_split.add(market_tab.frame, weight=3)

    chart_box = ttk.Frame(market_split)
    market_split.add(chart_box, weight=2)
    chart_title = ttk.Label(chart_box, anchor="w", padding=(4, 6, 4, 0),
                            font=theme.font(1, True))
    chart_title.pack(side="top", fill="x")
    chart_who = tk.Text(chart_box, height=1, background=theme.BG, foreground=theme.TEXT,
                        borderwidth=0, highlightthickness=0, font=theme.font(-1),
                        wrap="word", padx=4, cursor="arrow")
    for value, colour in theme.DIFFICULTY.items():
        chart_who.tag_configure("c%d" % value, foreground=colour)
    chart_who.tag_configure("label", foreground=theme.DIM)
    chart_who.tag_configure("link", foreground=theme.LINK, underline=True)

    def open_forever_gg(_event=None):
        import webbrowser
        if chart_state["item"]:
            webbrowser.open(FOREVER_GG_ITEM % chart_state["item"])
    chart_who.tag_bind("link", "<Button-1>", open_forever_gg)
    chart_who.tag_bind("link", "<Enter>", lambda e: chart_who.configure(cursor="hand2"))
    chart_who.tag_bind("link", "<Leave>", lambda e: chart_who.configure(cursor="arrow"))
    chart_note = ttk.Label(chart_box, anchor="w", padding=(4, 0, 4, 4),
                           style="Small.TLabel", justify="left")
    chart_note.pack(side="top", fill="x")
    chart_note.bind("<Configure>", lambda e: chart_note.configure(
        wraplength=max(200, e.width - 12)))
    chart = tk.Canvas(chart_box, background=theme.PANEL, highlightthickness=0,
                      height=px(170))
    chart.pack(side="top", fill="both", expand=True, padx=4, pady=(0, 4))

    market_rows = {}                     # table row -> (itemID, crafting row or None)
    market_tips_var = tk.BooleanVar(value=bool(settings.get("market_tooltips", True)))
    chart_state = {"item": None, "craft": None}

    def market_name(item_id):
        names = dict(item_names)
        names.update({r["id"]: r["item"] for r in items if r.get("id")})
        return names.get(item_id) or "item %d" % item_id

    COLOUR_WORD = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}
    name_pictures = {}                   # (parts, size) -> PhotoImage
    picture_font = {}

    def names_font():
        """A TrueType font for drawing names, at the window's text size."""
        from PIL import ImageFont
        size = max(8, int(round(theme.SIZE * float(root.tk.call("tk", "scaling")))))
        if size not in picture_font:
            windows = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            for path in (os.path.join(windows, "segoeui.ttf"),
                         os.path.join(windows, "arial.ttf"),
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                         "/Library/Fonts/Arial.ttf"):
                try:
                    picture_font[size] = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
            else:
                picture_font[size] = ImageFont.load_default()
        return picture_font[size]

    def names_picture(row):
        """Made by as a picture: each name in its skill-up colour, then who
        could learn it (dimmed label). None without Pillow."""
        if not ImageTk:
            return None
        from PIL import ImageDraw
        parts = []
        for n, (who, colour) in enumerate(by_colour(row["makers"])):
            parts.append(((", " if n else "") + who, theme.DIFFICULTY.get(colour, theme.TEXT)))
        if row.get("learners"):
            parts.append((("   " if parts else "") + "could learn: ", theme.FAINT))
            for n, (who, colour) in enumerate(by_colour(row["learners"])):
                parts.append(((", " if n else "") + who,
                              theme.DIFFICULTY.get(colour, theme.TEXT)))
        # Kept inside the Made by column (the picture would spill over Item):
        # names that don't fit end in "...", and the tooltip lists them all.
        try:
            limit = int(market_tab.tree.column("#0", "width")) - px(26)
        except tk.TclError:
            limit = px(214)
        limit = max(limit, px(40))
        key = (tuple(parts), theme.SIZE, limit)
        if key not in name_pictures:
            font = names_font()
            dots = "\u2026"
            full = sum(font.getlength(text) for text, _ in parts)
            height = theme.row_height() - 2
            picture = Image.new("RGBA", (int(min(full, limit)) + 4, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(picture)
            x = 0.0
            room = limit - (font.getlength(dots) if full > limit else 0)
            for text, colour in parts:
                if full > limit and x + font.getlength(text) > room:
                    while text and x + font.getlength(text) > room:
                        text = text[:-1]
                    draw.text((x, height / 2), text.rstrip(", ") + dots, font=font,
                              fill=colour, anchor="lm")
                    break
                draw.text((x, height / 2), text, font=font, fill=colour, anchor="lm")
                x += font.getlength(text)
            name_pictures[key] = ImageTk.PhotoImage(picture)
        return name_pictures[key]

    def by_colour(people):
        return sorted(people, key=lambda p: (p[1] if p[1] is not None else 9, p[0].lower()))

    def people_text(row):
        """Made by: "Bram (orange), Ada (grey)", then who could learn it."""
        def named(people):
            return ", ".join("%s (%s)" % (w, COLOUR_WORD[c]) if c in COLOUR_WORD else w
                             for w, c in by_colour(people))
        bits = [named(row["makers"])] if row["makers"] else []
        if row.get("learners"):
            bits.append("could learn: " + named(row["learners"]))
        return "; ".join(bits)

    # Where recipe items come from, from QuestieDB (vendors with where they
    # stand, drops, chests, quests): read once, the first time it's wanted.
    recipe_places = {"db": None, "zones": {}, "tried": False, "cache": {}}

    def questie_db():
        if planner.get("obj") is not None:
            return planner["obj"].db, planner["obj"].zones
        if not recipe_places["tried"] and gearplan:
            recipe_places["tried"] = True
            try:
                recipe_places["db"] = gearplan.QuestieDB(sv_dir)
                recipe_places["zones"] = gearplan.zone_names(sv_dir)
            except Exception:             # Questie not installed, unreadable file
                errlog.note()
        return recipe_places["db"], recipe_places["zones"]

    FACTION_WORD = {"A": "Alliance", "H": "Horde"}

    def item_where(item_id):
        """(kind, [lines]) for how to get an item: kind is "vendor", "drop",
        "object", "quest" or None; lines say who sells or drops it and where."""
        if item_id in recipe_places["cache"]:
            return recipe_places["cache"][item_id]
        try:
            result = find_where(item_id)
        except Exception:                 # odd data in Questie: just say nothing
            errlog.note()
            result = (None, [])
        recipe_places["cache"][item_id] = result
        return result

    def find_where(item_id):
        db, zones = questie_db()
        kind, lines = None, []
        if db is not None:
            found = db.item_sources(item_id)

            def place(npc_id):
                spots = []
                for zone, x, y in db.npc_places(npc_id):
                    name = zones.get(zone, "")
                    if name and x is not None:
                        name += " %.1f, %.1f" % (x, y)
                    if name:
                        spots.append(name)
                return "; ".join(spots)

            def npc_text(npc_id, where=True):
                npc = db.npc(npc_id)
                text = npc.get(1) or "NPC %d" % npc_id
                side = FACTION_WORD.get(npc.get(13))
                if side:
                    text += " (%s)" % side
                spot = place(npc_id) if where else ""
                return text + (", " + spot if spot else "")

            def few(names, most=3):
                names = list(dict.fromkeys(names))
                more = len(names) - most
                return ", ".join(names[:most]) + (" and %d more" % more if more > 0 else "")

            if found.get("vendors"):
                kind = "vendor"
                # Vendors your characters' side can use come first.
                horde = [(by_name.get(w) or {}).get("race") in gearplan.HORDE_RACES
                         for w in visible()]
                side = "H" if horde and sum(horde) * 2 > len(horde) else "A"
                vendors = sorted(found["vendors"],
                                 key=lambda n: side not in (db.npc(n).get(13) or side))
                lines += ["Sold by " + npc_text(n) for n in vendors[:4]]
                if len(found["vendors"]) > 4:
                    lines.append("  and %d more vendors" % (len(found["vendors"]) - 4))
            if found.get("quests"):
                kind = kind or "quest"
                for quest_id in found["quests"][:3]:
                    quest = db.quest(quest_id) or {}
                    text = "Reward from the quest %s" % (quest.get("name") or quest_id)
                    if quest.get("level"):
                        text += " (level %d)" % quest["level"]
                    start = db.starters(quest_id)
                    givers = start[0] if isinstance(start, list) and start and \
                        isinstance(start[0], list) else []
                    if givers:
                        text += ", from " + npc_text(givers[0])
                    lines.append(text)
            if found.get("drops"):
                kind = kind or "drop"
                drops = found["drops"]
                lines.append("Drops from " + (npc_text(drops[0]) if len(drops) == 1 else
                                              few([npc_text(n, False) for n in drops])))
            if found.get("objects"):
                kind = kind or "object"
                lines.append("Found in " + few(
                    [db.object_name(o) or "object %d" % o for o in found["objects"]]))
        return kind, lines

    def learn_text(row):
        source = row.get("source") or ""
        # Questie's database (Forever's) wins over Skillet's older recipe
        # lists, which call quest rewards and vendor items "world drops".
        if source not in ("trainer", "unknown") and row.get("recipe_item"):
            source = {"vendor": "vendor", "drop": "drop", "object": "world drop",
                      "quest": "quest"}.get(item_where(row["recipe_item"])[0], source)
        return {"sold by a vendor": "vendor", "found in the world": "world drop",
                "drops": "drop", "quest reward": "quest",
                "a recipe item": "recipe item", "unknown": "?"}.get(source, source)

    def change_text(fraction):
        if fraction is None:
            return ""
        return "%+d%%" % round(fraction * 100)

    def matches(*texts):
        """Every word typed in Find appears somewhere in these texts (item,
        recipe, profession, how to learn, who makes or could learn it)."""
        words = market_query.get().lower().split()
        haystack = " ".join(t for t in texts if t).lower()
        return all(word in haystack for word in words)

    def fill_market(*_):
        crafting = market_view.get() == "Crafting profit"
        below = market_view.get() == "Below sell-to-vendor price"
        cheaper = market_view.get() == "Below buy-from-vendor price"
        above = market_view.get() == "Above vendor price"
        columns = CRAFT_COLUMNS if crafting else BELOW_COLUMNS if below else \
            CHEAPER_COLUMNS if cheaper else ABOVE_COLUMNS if above else SELL_COLUMNS
        if market_tab.columns != columns[0]:
            market_tab.set_columns(*columns)
        if crafting and ImageTk:
            market_tab.tree.configure(show=("tree", "headings"))
            market_tab.tree.heading("#0", text="Made by", anchor="w",
                                    command=lambda: market_tab.sort("Made by"))
            market_tab.tree.column("#0", width=px(240), stretch=False, minwidth=px(80))
        else:
            market_tab.tree.configure(show="headings")
        if crafting:
            market_tick.pack(side="left", padx=(14, 0))
            market_learn_tick.pack(side="left", padx=(14, 0))
        else:
            market_tick.pack_forget()
            market_learn_tick.pack_forget()
        if above:
            market_unpriced_tick.pack(side="left", padx=(14, 0))
            market_white_tick.pack(side="left", padx=(14, 0))
        else:
            market_unpriced_tick.pack_forget()
            market_white_tick.pack_forget()
        needle = market_query.get().strip().lower()
        allowed = set(visible())
        market_tab.clear()
        market_rows.clear()
        if crafting:
            mine = {who: profs for who, profs in recipes.items() if who in allowed}
            rows = altdata.crafting_profit(
                mine, market, vendor_ids, vendor_prices,
                catalog if market_learn.get() else None,
                {who: prof_rows.get(who, {}) for who in allowed})
            shown_rows = 0
            for row in rows:
                name = market_name(row["item"])
                if name.startswith("item ") and row["recipe"]:
                    name = row["recipe"]
                if needle and not matches(
                        name, row["recipe"], row["profession"], learn_text(row),
                        *[who for who, _ in row["makers"] + row.get("learners", [])]):
                    continue
                if market_profitable.get() and not (row["profit"] or 0) > 0:
                    continue
                record = market.get(row["item"]) or {}
                days = record.get("days") or []
                who_text = people_text(row)
                listed = days[-1][3] if days and days[-1][3] is not None else None
                change = altdata.price_change(days)
                profit = row["profit"]
                label = name + (" (x%d)" % row["made"] if row["made"] > 1 else "")
                if row.get("variant"):
                    label += " · " + row["variant"]
                learn = "" if row["makers"] else learn_text(row)
                tags = ("loss",) if profit is not None and profit < 0 else \
                    ("gain",) if profit else ()
                if not row["makers"]:
                    tags += ("learnable",)
                if under_vendor(row["item"]):
                    tags += ("cheap",)
                cells = (label, row["profession"], who_text, learn, altdata.price_text(row["sells"]),
                         "?" if row["cost"] is None else altdata.price_text(row["cost"]),
                         "?" if profit is None else
                         ("-" + altdata.price_text(-profit) if profit < 0 else altdata.price_text(profit)),
                         "" if listed is None else format(listed, ","), change_text(change))
                picture = names_picture(row)
                if picture:
                    cells = cells[:2] + cells[3:]
                iid = market_tab.add(
                    cells,
                    {"Item": label.lower(), "Profession": row["profession"].lower(),
                     "Made by": (not row["makers"], who_text.lower()),
                     "How to learn": learn, "Sells for": row["sells"],
                     "Reagents": row["cost"] if row["cost"] is not None else 1e12,
                     "Profit": profit if profit is not None else -1e12,
                     "Listed": listed or 0, "7-day": change if change is not None else -9},
                    tags=tags)
                if picture:
                    market_tab.tree.item(iid, image=picture)
                market_rows[iid] = (row["item"], row)
                shown_rows += 1
            good = sum(1 for r in rows if (r["profit"] or 0) > 0)
            known = sum(1 for r in rows if r["makers"])
            market_tab.footer.configure(
                text="%d of %d items with an auction price (%d known, %d could be "
                     "learned)   ·   %d make a profit" % (
                         shown_rows, len(rows), known, len(rows) - known, good))
        elif above:
            fill_above(needle)
        elif cheaper:
            for r in altdata.cheaper_than_vendor(market, vendor_prices):
                name = any_name(r["item"])
                where = vendor_where(r["item"])
                if needle and not matches(name, where):
                    continue
                days = (market.get(r["item"]) or {}).get("days") or []
                listed = days[-1][3] if days and days[-1][3] is not None else None
                market_rows[market_tab.add(
                    (name, altdata.price_text(r["ah"]), altdata.price_text(r["charges"]), altdata.price_text(r["saving"]),
                     "" if listed is None else format(listed, ","), where),
                    {"Item": name.lower(), "Last scan": r["ah"],
                     "Vendor charges": r["charges"], "Saving each": r["saving"],
                     "Listed": listed or 0, "Vendor": where.lower()})] = (r["item"], None)
            market_tab.footer.configure(
                text="%d items listed at the last scan for less than a vendor charges: "
                     "if you need one, buy it at the auction house   ·   vendor prices "
                     "known for %d items (vendors visited with the Forever Alt Status "
                     "addon)" % (len(market_rows), len(vendor_prices)))
        elif below:
            found = altdata.below_vendor(market, sell_prices())
            for r in found:
                name = any_name(r["item"])
                if needle and not matches(name):
                    continue
                days = (market.get(r["item"]) or {}).get("days") or []
                listed = days[-1][3] if days and days[-1][3] is not None else None
                market_rows[market_tab.add(
                    (name, altdata.price_text(r["ah"]), altdata.price_text(r["pays"]), altdata.price_text(r["gain"]),
                     "" if listed is None else format(listed, ",")),
                    {"Item": name.lower(), "Last scan": r["ah"], "Vendor pays": r["pays"],
                     "Gain each": r["gain"], "Listed": listed or 0},
                    tags=("cheap",))] = (r["item"], None)
            market_tab.footer.configure(
                text="%d items listed at the last scan for less than a vendor pays for "
                     "them   ·   what a vendor pays is known for %d items (those whose "
                     "Wowhead tooltip has been fetched)" % (
                         len(market_rows), len(sell_prices())))
        else:
            held, left_bound, unverified, unpriced = {}, 0, 0, 0
            for r in items:
                item_id = r.get("id")
                if r["character"] not in allowed or not item_id:
                    continue
                if needle and not matches(r["item"], r["character"]):
                    continue
                # Soulbound copies can't be sold on the auction house; copies
                # whose binding isn't recorded are shown apart, not counted.
                unknown = r.get("unknown", r["count"] if r.get("bound") is None else 0)
                bound = r.get("bound") or 0
                free = r["count"] - bound - unknown
                left_bound += bound
                unverified += unknown
                if free <= 0 and not unknown:
                    continue
                if item_id not in market:
                    unpriced += 1
                    continue
                h = held.setdefault(item_id, {"name": r["item"], "count": 0, "unknown": 0,
                                              "who": defaultdict(int)})
                h["count"] += max(0, free)
                h["unknown"] += unknown
                h["who"][r["character"]] += max(0, free) + unknown
            total = 0
            for item_id, h in held.items():
                record = market[item_id]
                days = record.get("days") or []
                each = altdata.usual_price(record)
                value = each * h["count"]
                total += value
                people = sorted(h["who"].items(), key=lambda kv: -kv[1])
                who_text = people[0][0] if len(people) == 1 else \
                    ", ".join("%s %d" % kv for kv in people)
                listed = days[-1][3] if days and days[-1][3] is not None else None
                change = altdata.price_change(days)
                pays = sell_prices().get(item_id)
                count_text = "%d" % h["count"] + (" +%d?" % h["unknown"] if h["unknown"]
                                                   else "")
                market_rows[market_tab.add(
                    (h["name"], count_text, who_text, altdata.price_text(each), altdata.price_text(value),
                     altdata.price_text(record["m"]), altdata.price_text(pays) if pays else "",
                     "" if listed is None else format(listed, ","),
                     change_text(change)),
                    {"Item": h["name"].lower(), "Count": h["count"],
                     "Held by": who_text.lower(), "Each": each, "Total": value,
                     "Last scan": record["m"], "Vendor pays": pays or 0,
                     "Listed": listed or 0,
                     "7-day": change if change is not None else -9},
                    tags=("cheap",) if under_vendor(item_id) else ())] = (item_id, None)
            market_tab.footer.configure(
                text=("%d stacks unpriced · " % unpriced if unpriced else "") +
                     "%d items with an auction price   ·   %s at their usual "
                     "prices (before the 5%% cut)%s" % (
                         len(held), altdata.price_text(total if held else None),
                         ("   ·   %d soulbound left out" % left_bound if left_bound else "")
                         + ("   ·   +N? = copies whose binding isn't recorded (Altoholic's "
                            "copy), not counted in the totals" if unverified else "")))
        if market_tab.last_sort:
            market_tab.resort()
        else:                                 # best first
            best = "Profit" if crafting else "Gain each" if below else \
                "Saving each" if cheaper else "Profit each" if above else "Total"
            market_tab.descending[best] = True
            market_tab.sort(best, toggle=False)
        # Nothing in the list matches what was typed: chart the item by name.
        if needle and not market_rows:
            for item_id in market:
                if needle in market_name(item_id).lower():
                    show_chart(item_id)
                    break
        elif chart_state["item"] is None and market_rows:
            first = market_tab.tree.get_children("")
            if first:
                show_chart(*market_rows[first[0]])
        else:
            draw_chart()

    SELLING_ORDER = {"yes": 3, "slowly": 2, "no sign": 1}
    SELLING_WORDS = {"yes": "listings move", "slowly": "some movement",
                     "no sign": "no movement"}

    def flip_limits():
        """(markup as a fraction, minimum profit in copper) from the settings."""
        try:
            markup = max(0.0, float(settings.get("flip_markup", 100))) / 100
        except (TypeError, ValueError):
            markup = 1.0
        try:
            profit = max(0.0, float(settings.get("flip_min_profit", 10))) * 100
        except (TypeError, ValueError):
            profit = 1000
        return markup, profit

    def vendor_where(item_id):
        """Which vendor sells it and where: the one the addon saw, else the
        first vendor Questie names (your characters' side first)."""
        seen = vendor_seen.get(item_id)
        if seen:
            return "%s, %s" % seen if seen[1] else seen[0]
        kind, lines = item_where(item_id)
        if kind == "vendor" and lines:
            return lines[0].replace("Sold by ", "", 1)
        return ""

    def fill_above(needle):
        markup, min_profit = flip_limits()
        found = altdata.above_vendor(market, vendor_prices, markup, min_profit)

        def listed_of(item_id):
            days = (market.get(item_id) or {}).get("days") or []
            return days[-1][3] if days and days[-1][3] is not None else None

        def white(item_id):
            return market_hide_white.get() and \
                ((art["cache"] or {}).get(str(item_id)) or {}).get("quality") == 1

        def selling(item_id):
            word, _scans = altdata.turnover((market.get(item_id) or {}).get("days") or [])
            return SELLING_WORDS.get(word, "?"), SELLING_ORDER.get(word, 0)

        hidden = 0
        for r in found:
            if white(r["item"]):
                hidden += 1
                continue
            name = any_name(r["item"])
            where = vendor_where(r["item"])
            if needle and not matches(name, where):
                continue
            listed = listed_of(r["item"])
            sold, order = selling(r["item"])
            market_rows[market_tab.add(
                (name, altdata.price_text(r["charges"]), altdata.price_text(r["sells"]), altdata.price_text(r["profit"]),
                 "%d%%" % round(r["markup"] * 100),
                 "" if listed is None else format(listed, ","), sold, where),
                {"Item": name.lower(), "Vendor charges": r["charges"],
                 "Usual price": r["sells"], "Profit each": r["profit"],
                 "Markup": r["markup"], "Listed": listed or 0, "Selling?": order,
                 "Where": where.lower()},
                tags=("gain",) if order >= 2 else ())] = (r["item"], None)
        unpriced = 0
        if market_unpriced.get():
            db, _zones = questie_db()
            if db is not None:
                for item_id, record in market.items():
                    if item_id in vendor_prices or white(item_id):
                        continue
                    sells = altdata.usual_price(record)
                    if not sells or sells * (1 - altdata.AH_CUT) < min_profit:
                        continue
                    # Most vendors charge about four times what they pay, so
                    # skip items whose likely price already rules them out.
                    pays = sell_prices().get(item_id)
                    if pays and (sells / (4 * pays) - 1 < markup or
                                 sells * (1 - altdata.AH_CUT) - 4 * pays < min_profit):
                        continue
                    try:
                        if not db.item_sources(item_id).get("vendors"):
                            continue
                    except Exception:
                        continue
                    name = any_name(item_id)
                    where = vendor_where(item_id)
                    if needle and not matches(name, where):
                        continue
                    listed = listed_of(item_id)
                    sold, order = selling(item_id)
                    unpriced += 1
                    market_rows[market_tab.add(
                        (name, "?", altdata.price_text(sells), "?", "?",
                         "" if listed is None else format(listed, ","), sold, where),
                        {"Item": name.lower(), "Vendor charges": 0, "Usual price": sells,
                         "Profit each": sells - 1e9, "Markup": -1, "Listed": listed or 0,
                         "Selling?": order, "Where": where.lower()},
                        tags=("unpriced",))] = (item_id, None)
        text = ("%d %s a vendor sells usually %s at the auction house for at least "
                "%d%% more and %s profit each   ·   vendor prices known for %d items "
                "(change the limits in View > Settings)" % (
                    len(found), "item" if len(found) == 1 else "items",
                    "sells" if len(found) == 1 else "sell",
                    round(markup * 100), altdata.price_text(min_profit), len(vendor_prices)))
        if unpriced:
            text += "   ·   %d in grey: no vendor price seen yet" % unpriced
        if hidden:
            text += "   ·   %d white items hidden" % hidden
        market_tab.footer.configure(text=text)

    def show_chart(item_id, craft=None):
        chart_state.update(item=item_id, craft=craft)
        draw_chart()

    def draw_chart(*_):
        chart.delete("all")
        item_id, craft = chart_state["item"], chart_state["craft"]
        record = market.get(item_id) if item_id else None
        if not record:
            chart_title.configure(text="Price history")
            chart_note.configure(text="Click a row for its price history.")
            return
        days = record.get("days") or []
        pays = sell_prices().get(item_id)
        chart_title.configure(text="%s  -  usually %s, %s when last seen%s" % (
            any_name(item_id), theme.money(altdata.usual_price(record)),
            theme.money(record["m"]),
            ("  -  a vendor pays %s%s" % (theme.money(pays), ", more than the auction "
                                          "house" if under_vendor(item_id) else ""))
            if pays else ""))
        chart_who.configure(state="normal")
        chart_who.delete("1.0", "end")
        if craft:
            for label, people in (("Made by ", craft["makers"]),
                                  ("Could learn ", craft.get("learners") or [])):
                if not people:
                    continue
                chart_who.insert("end", label, "label")
                for n, (who, colour) in enumerate(by_colour(people)):
                    chart_who.insert("end", (", " if n else "") + who,
                                     "c%d" % colour if colour in COLOUR_WORD else ())
                chart_who.insert("end", "    ")
            if not craft["makers"]:
                how = craft.get("source") or "trainer"
                if how == "unknown":
                    how = "not in AtlasLoot or SkillUp Forever (a Forever recipe)"
                elif how == "trainer" and craft.get("fee"):
                    how = "trainer, %s" % altdata.price_text(craft["fee"])
                if craft.get("recipe_item"):
                    recipe = market.get(craft["recipe_item"])
                    recipe_name = market_name(craft["recipe_item"])
                    named = not recipe_name.startswith("item ")
                    where = item_where(craft["recipe_item"])[1]
                    bits = [where[0][0].lower() + where[0][1:]] if where else \
                        [how] if named and how != "a recipe item" else []
                    hint = drop_hint(skillup.load(game_addons), craft["recipe_item"])
                    if hint:
                        bits.append(hint)
                    if vendor_prices.get(craft["recipe_item"]):
                        bits.append("%s from the vendor" %
                                    altdata.price_text(vendor_prices[craft["recipe_item"]]))
                    if recipe:
                        bits.append("%s at the auction house" % altdata.price_text(altdata.usual_price(recipe)))
                    how = (recipe_name if named else "a recipe item") + (
                        " (%s)" % ", ".join(bits) if bits else "")
                chart_who.insert("end", "How to learn ", "label")
                chart_who.insert("end", how + "    ")
        # Linking is free under wow-forever.gg's licence (automatic lookups
        # would need their written permission), so the page opens in the browser.
        chart_who.insert("end", "Look it up on wow-forever.gg", "link")
        chart_who.pack(side="top", fill="x", before=chart_note)
        chart_who.configure(state="disabled")
        if craft:
            bits = []
            for reagent, qty, each, source in craft["reagents"]:
                where = {"vendor": "vendor", "ah": "auction"}.get(source, "no price")
                bits.append("%d x %s (%s%s)" % (
                    qty, market_name(reagent), where,
                    ", %s each" % altdata.price_text(each) if each is not None else ""))
            chart_note.configure(text="Reagents: " + ("; ".join(bits) or "none known"))
        else:
            chart_note.configure(text="%d days of scans" % len(days))
        width, height = chart.winfo_width(), chart.winfo_height()
        if len(days) < 1 or width < 50 or height < 50:
            return
        font = theme.font(-1)
        left, right, top, bottom = px(70), width - px(60), px(10), height - px(22)
        first, last = days[0][0], days[-1][0]
        span = max(1, (last - first).days)
        lo = min(d[1] for d in days)
        hi = max(d[2] for d in days)
        if hi == lo:
            lo, hi = lo * 0.9, hi * 1.1 + 1
        most = max((d[3] or 0) for d in days) or 1

        def x_of(day):
            return left + (right - left) * ((day - first).days / span if span else 0.5)

        def y_of(price):
            return bottom - (bottom - top) * (price - lo) / (hi - lo)

        bar_w = max(2, min(px(14), (right - left) / max(span, 1) * 0.6))
        for day, _, _, listed in days:
            if listed:
                x = x_of(day)
                bar_h = (bottom - top) * 0.35 * listed / most
                chart.create_rectangle(x - bar_w / 2, bottom - bar_h, x + bar_w / 2, bottom,
                                       fill=theme.FAINT, outline="")
        for price in (lo, (lo + hi) / 2, hi):
            y = y_of(price)
            chart.create_line(left, y, right, y, fill=theme.BORDER, dash=(2, 3))
            chart.create_text(left - px(6), y, anchor="e", fill=theme.DIM, font=font,
                              text=altdata.price_text(price))
        band = [(x_of(d[0]), y_of(d[1])) for d in days] + \
            [(x_of(d[0]), y_of(d[2])) for d in reversed(days)]
        if len(days) > 1 and any(d[1] != d[2] for d in days):
            chart.create_polygon(*[c for point in band for c in point],
                                 fill=theme.HEAD_ACTIVE, outline="")
        points = [(x_of(d[0]), y_of(d[2])) for d in days]
        if len(points) > 1:
            chart.create_line(*[c for point in points for c in point], fill=theme.GOLD,
                              width=2)
        for x, y in points:
            chart.create_oval(x - 3, y - 3, x + 3, y + 3, fill=theme.GOLD, outline="")
        chart.create_text(left, bottom + px(4), anchor="nw", fill=theme.DIM, font=font,
                          text=first.strftime("%d %b"))
        if span:
            chart.create_text(right, bottom + px(4), anchor="ne", fill=theme.DIM,
                              font=font, text=last.strftime("%d %b"))
        chart.create_text(right + px(6), bottom, anchor="sw", fill=theme.DIM, font=font,
                          text="%s listed" % format(most, ",") if most > 1 else "")

        def hover(event):
            nearest = min(days, key=lambda d: abs(x_of(d[0]) - event.x))
            chart.delete("hover")
            x = x_of(nearest[0])
            chart.create_line(x, top, x, bottom, fill=theme.DIM, tags="hover")
            text = "%s: %s" % (nearest[0].strftime("%a %d %b"), altdata.price_text(nearest[2]))
            if nearest[1] != nearest[2]:
                text += " (as low as %s)" % altdata.price_text(nearest[1])
            if nearest[3]:
                text += ", %s listed" % format(nearest[3], ",")
            chart.create_text(min(max(x, left + px(90)), right - px(90)), top,
                              anchor="n", fill=theme.TEXT, font=font, text=text,
                              tags="hover")
        chart.bind("<Motion>", hover)
        chart.bind("<Leave>", lambda e: chart.delete("hover"))

    chart.bind("<Configure>", draw_chart)
    market_box.bind("<<ComboboxSelected>>", lambda e: (
        market_tab.__setattr__("last_sort", None), chart_state.update(item=None),
        fill_market()))
    # Refill once typing pauses, not on every key press.
    find_wait = {"job": None}

    def find_typed(*_):
        if find_wait["job"]:
            root.after_cancel(find_wait["job"])
        find_wait["job"] = root.after(250, fill_market)

    market_query.trace_add("write", find_typed)

    market_tab.tree.bind("<<TreeviewSelect>>", lambda e: (
        market_tab.tree.focus() in market_rows and
        show_chart(*market_rows[market_tab.tree.focus()])), add="+")

    # ---- Market tooltips: the item, the crafting skill, the recipe --------
    def recipe_info(craft):
        """The catalog entry for a crafting row (AtlasLoot / SkillUp Forever)."""
        for info in (catalog or {}).values():
            if info["item"] == craft["item"] and info["profession"] == craft["profession"]:
                return info
        return None

    def profession_lines(craft):
        prof = craft["profession"]
        info = recipe_info(craft)
        colours = dict(craft["makers"] + craft.get("learners", []))
        lines = recipe_lines(craft, wowhead=False) + ["", prof]
        heading = len(lines)
        for who in visible():
            rank = (prof_rows.get(who) or {}).get(prof)
            if not rank:
                continue
            colour = colours.get(who)
            if colour is None and info and who not in colours:
                colour = altdata._colour_at(info["levels"], rank[0])
            lines.append("%s  %d / %d%s" % (
                who, rank[0], rank[1],
                "  (%s for this recipe)" % COLOUR_WORD[colour] if colour in COLOUR_WORD
                else ""))
        if len(lines) == heading:
            lines.append("None of your shown characters has it")
        return lines

    def recipe_lines(craft, wowhead=True):
        info = recipe_info(craft) or {}
        recipe_item = craft.get("recipe_item") or info.get("recipe_item")
        title = market_name(recipe_item) if recipe_item else ""
        if not title or title.startswith("item "):
            title = "Recipe: %s" % (craft.get("recipe") or market_name(craft["item"]))
        lines = [title]
        if info.get("skill"):
            lines.append("Requires %s (%d)" % (craft["profession"], info["skill"]))
        if info.get("levels"):
            lines.append("Skill-up: orange %d, yellow %d, green %d, grey %d" % info["levels"])
        how = craft.get("source") or info.get("source")
        if how == "trainer":
            fee = craft.get("fee") or info.get("fee")
            lines.append("Learned from a trainer" + (", %s" % altdata.price_text(fee) if fee else ""))
        elif how == "unknown":
            lines.append("Not in AtlasLoot or SkillUp Forever")
        elif how:
            what = market_name(recipe_item) if recipe_item else "a recipe item"
            if what.startswith("item "):
                what = "a recipe item"
            if recipe_item and item_where(recipe_item)[0]:
                how = "a recipe item"         # the lines below say where
            lines.append("Learned from %s%s" % (what, "" if how == "a recipe item"
                                                else " (%s)" % how))
            if recipe_item:
                lines += ["  " + line for line in item_where(recipe_item)[1]]
                if vendor_prices.get(recipe_item):
                    lines.append("  Vendor price: %s" % altdata.price_text(vendor_prices[recipe_item]))
            record = market.get(recipe_item) if recipe_item else None
            if record and altdata.usual_price(record):
                lines.append("Recipe at the auction house: %s" %
                             altdata.price_text(altdata.usual_price(record)))
        lines.append("Makes %s%s" % ("%s x " % craft["made"] if craft["made"] != 1 else "",
                                     market_name(craft["item"])))
        if craft["reagents"]:
            lines.append("Reagents:")
            lines += ["  %d x %s" % (qty, market_name(reagent))
                      for reagent, qty, _, _ in craft["reagents"]]
        # Wowhead's own tooltip for the recipe item, when it has been fetched.
        cached = ((art["cache"] or {}).get(str(recipe_item)) or {}) \
            if recipe_item and wowhead else {}
        if len(cached.get("lines") or []) > 1:
            lines += [""] + tidy_tooltip(cached["lines"][1:])
        return lines

    def open_market_item(item_id, craft=None):
        """A Market row in the details panel: the item's tooltip, then its
        auction prices and vendor prices, then (for a crafting row) the
        profit and the recipe with each shown character's skill."""
        key = ("market", item_id, craft["profession"] if craft else None)
        text = detail_window(key, any_name(item_id),
                             lambda: open_market_item(item_id, craft))
        if text is None:
            return
        text.tag_configure("q", foreground=item_colour(item_id), font=theme.font(3, True))
        lines = item_lines(item_id)
        title = lines[0] if lines and not lines[0].startswith("item ") else any_name(item_id)
        parts = [(title + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]

        record = market.get(item_id) or {}
        parts.append(("\nAt the auction house\n", "sub"))
        if record.get("m") is not None:
            days = record.get("days") or []
            basis = altdata.price_basis(record)
            parts.append(("Usual price %s" % altdata.price_text(basis["price"]), ""))
            if basis["stale"]:
                parts.append(("  (not listed lately: its cheapest listing when last seen, "
                              "%s)\n" % basis["seen"].strftime("%d %b"), "bad"))
            elif basis["days"]:
                parts.append(("  (the middle of the cheapest listing on %d scan day%s, "
                              "%s to %s)\n" % (
                                  basis["days"], "" if basis["days"] == 1 else "s",
                                  basis["first"].strftime("%d %b"),
                                  basis["last"].strftime("%d %b")), "dim"))
            else:
                parts.append(("\n", ""))
            if basis["seen"]:
                parts.append(("Cheapest listing when last seen (%s): %s\n" % (
                    basis["seen"].strftime("%d %b"), altdata.price_text(basis["ask"])), ""))
            if days and days[-1][3] is not None:
                parts.append(("%s listed when last seen (%s)\n" % (
                    format(days[-1][3], ","), days[-1][0].strftime("%d %b")), "dim"))
            change = altdata.price_change(days)
            if change is not None:
                parts.append(("%s on the week before\n" % change_text(change), "dim"))
            word, scans = altdata.turnover(days)
            if word:
                parts.append(({"yes": "Listings move: the cheapest price keeps "
                                      "changing and the count listed drops (Auctionator "
                                      "sees listings, not sales)",
                               "slowly": "Some movement: the listings change now and then",
                               "no sign": "No movement: the same cheapest price in "
                                          "every scan"}[word]
                              + " (%d scans this week)\n" % scans,
                              "gain" if word == "yes" else "dim"))
        else:
            parts.append(("No auction price in Auctionator's data\n", "dim"))
        pays, charges = sell_prices().get(item_id), vendor_prices.get(item_id)
        if pays or charges:
            parts.append(("\nVendors\n", "sub"))
        if pays:
            cheap = record.get("m") is not None and record["m"] < pays
            parts.append(("A vendor pays %s%s\n" % (
                altdata.price_text(pays), ", more than the cheapest listing" if cheap else ""),
                "gain" if cheap else ""))
        if charges:
            where = vendor_where(item_id)
            parts.append(("A vendor charges %s%s\n" % (
                altdata.price_text(charges), " (%s)" % where if where else ""), ""))
            if record.get("m") is not None and record["m"] < charges:
                parts.append(("Cheaper at the auction house by %s\n" % altdata.price_text(
                    charges - record["m"]), "gain"))
            sells = altdata.usual_price(record) if record.get("m") is not None else None
            if sells and sells * (1 - altdata.AH_CUT) > charges:
                parts.append(("Bought there and sold at the auction house: %s profit "
                              "each after the 5%% cut\n" % altdata.price_text(
                                  sells * (1 - altdata.AH_CUT) - charges), "gain"))
        elif not pays:
            kind, where_lines = item_where(item_id)
            if kind == "vendor":
                parts.append(("\nVendors\n", "sub"))
                parts += [(line + "\n", "") for line in where_lines]
                parts.append(("Price not seen yet (visit with the Forever Alt Status "
                              "addon on)\n", "dim"))

        if craft:
            parts.append(("\nCrafting\n", "sub"))
            profit = craft.get("profit")
            parts.append(("Sells for %s, reagents %s" % (
                altdata.price_text(craft["sells"]),
                "?" if craft["cost"] is None else altdata.price_text(craft["cost"])), ""))
            if profit is not None:
                parts.append((", profit %s%s\n" % ("-" if profit < 0 else "",
                                                    altdata.price_text(abs(profit))),
                              "bad" if profit < 0 else "gain"))
            else:
                parts.append(("\n", ""))
            parts.append(("\n", ""))
            for line in profession_lines(craft):
                parts.append((line + "\n", "sub" if line == craft["profession"] else ""))
            info = recipe_info(craft) or {}
            recipe_item = craft.get("recipe_item") or info.get("recipe_item")
            if recipe_item:
                parts.append(("\n", ""))
                parts.append((market_name(recipe_item) if not market_name(
                    recipe_item).startswith("item ") else "The recipe item",
                              "", ("item", recipe_item)))
                parts.append(("\n", ""))

        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("   ", ""), ("Look it up on wow-forever.gg", "",
                                ("url", FOREVER_GG_ITEM % item_id))]
        rich_text(text, parts)
        add_item_picture(text, item_id, key)

    market_hover = {"key": None}

    def market_leave(_event=None):
        market_hover["key"] = None
        hide_tip()

    def market_motion(event):
        if not market_tips_var.get():
            return
        tree = market_tab.tree
        iid, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if (iid, column) == market_hover["key"]:
            return
        market_leave()
        market_hover["key"] = (iid, column)
        if iid not in market_rows or not column.startswith("#"):
            return
        if column == "#0":
            craft = market_rows[iid][1]
            lines = []
            for label, people in (("Made by", craft["makers"] if craft else []),
                                  ("Could learn", craft.get("learners") if craft else [])):
                if people:
                    lines.append(label + ":")
                    lines += ["  %s%s" % (who, " (%s)" % COLOUR_WORD[c] if c in COLOUR_WORD
                                          else "") for who, c in by_colour(people)]
            if lines:
                show_tip(event, [market_name(market_rows[iid][0])] + lines,
                         item_colour(market_rows[iid][0]))
            return
        index = int(column[1:]) - 1
        if not 0 <= index < len(market_tab.columns):
            return
        name = market_tab.columns[index]
        item_id, craft = market_rows[iid]
        if name == "Item":
            show_tip(event, item_lines(item_id), item_colour(item_id))
        elif craft and name == "Profession":
            lines = profession_lines(craft)
            if lines:
                show_tip(event, lines, theme.GOLD)
        elif craft and name == "How to learn" and tree.set(iid, "How to learn"):
            show_tip(event, recipe_lines(craft), theme.GOLD)

    market_tab.tree.bind("<Motion>", market_motion, add="+")
    market_tab.tree.bind("<Leave>", market_leave, add="+")
    market_tab.tree.bind("<ButtonPress>", market_leave, add="+")

    def market_column_resized(event):
        # Made by's names are drawn to fit its width, so redraw after a drag.
        if market_tab.tree.identify_region(event.x, event.y) == "separator" or \
                market_hover.get("dragging"):
            market_hover["dragging"] = False
            root.after(10, fill_market)

    market_tab.tree.bind("<ButtonPress-1>", lambda e: market_hover.__setitem__(
        "dragging", market_tab.tree.identify_region(e.x, e.y) == "separator"), add="+")
    market_tab.tree.bind("<ButtonRelease-1>", market_column_resized, add="+")

    # ---- going from one tab to another ------------------------------------
    # ---- Account Legacy ---------------------------------------------------
    import legacy
    import legacydata
    from legacyui import LegacyPage

    def return_to_legacy(account=None):
        if combined and account:
            legacy_account.set(account)
            change_legacy()
        clear_alert_return()
        close_drawer()
        notebook.select(legacy_page)
        legacy_page.tree.focus_set()

    def follow_legacy(target):
        kind, value = target[:2]
        close_drawer()
        clear_alert_return()
        nav["stack"].append((("legacy",), "Legacy", return_to_legacy))
        if kind == "zone":
            open_outdoor(zone=value, who=current_character())
        elif kind == "instance":
            open_dungeon_named(value, target[2])
        elif kind == "reputation":
            open_reputation(value, None, target[2])
        elif kind == "plan":
            open_plan(value, target[2])
        elif kind == "character":
            go_to(chars_tab.frame, value)
            select_row(chars_tab, value)
        if notebook.select() != str(legacy_page):
            nav["stack"].clear()
            nav["alert_tab"] = notebook.select(), return_to_legacy
            alert_back.configure(text="‹  Back to Legacy")
            alert_back.pack(before=main_split, anchor="w", padx=8)

    legacy_page = LegacyPage(notebook, follow_legacy)
    legacy_page.show_unlisted.set(bool(settings.get("legacy_show_unlisted", False)))

    def remember_unlisted(*_args):
        settings["legacy_show_unlisted"] = legacy_page.show_unlisted.get()
        persist_settings()

    legacy_page.show_unlisted.trace_add("write", remember_unlisted)
    notebook.add(legacy_page, text="Legacy")
    add_help(legacy_page, "Account Legacy",
             "Update ForeverAltStatus to 1.6.0, log in and log out or /reload, then press F5. "
             "The client lists one reward set. Show unlisted reveals the other variants. A plus means "
             "the record is incomplete. Missing points are never treated as zero.")
    add_help(legacy_page, "Quickest points next",
             "Click a heading to sort within groups. The shortlist follows your filters. "
             "It compares remaining criteria, not play time. The suggested character is the "
             "highest matching level or profession rank among the characters in view. "
             "Choose a link for details and use Back or Alt+Left to return.")
    legacy_dirty = True
    anchor_name = next((n for n, p in folders if os.path.normcase(os.path.abspath(p))
                        == os.path.normcase(os.path.abspath(sv_dir))), folders[0][0])
    legacy_account = tk.StringVar(value=anchor_name)

    def change_legacy(_event=None):
        nonlocal legacy_dirty
        legacy_dirty = True
        legacy_page.character.set("All characters")
        fill_legacy()

    if combined:
        legacy_bar = ttk.Frame(legacy_page)
        legacy_bar.pack(before=legacy_page.score, fill="x", pady=(0, 5))
        ttk.Label(legacy_bar, text="Account").pack(side="left", padx=(0, 7))
        legacy_box = ttk.Combobox(legacy_bar, state="readonly", textvariable=legacy_account,
                                  values=[n for n, _ in folders], width=20)
        legacy_box.pack(side="left")
        legacy_box.bind("<<ComboboxSelected>>", change_legacy)
        ttk.Label(legacy_bar, text="Legacy progress belongs to this account.",
                  foreground=theme.DIM).pack(side="left", padx=10)

    def fill_legacy():
        nonlocal legacy_dirty
        if not legacy_dirty or notebook.select() != str(legacy_page):
            return
        try:
            data, source = legacydata.catalogue(game_addons)
        except (OSError, ValueError):
            legacy_page.info.configure(text="Legacy catalogue unavailable. Restore data/legacy and refresh.")
            return
        dungeons = dungeon_list()
        instances = {e["name"]: False for e in dungeons}
        instances.update({r[0]: True for r in instanceref.RAIDS.values()})
        account = legacy_account.get()
        people = {name: by_name[name] for name in visible() if by_name[name]["account"] == account}
        state = loaded["legacies"][account] if combined else legacy_state
        if state and "backups" not in state:
            if combined:
                roster = [r for r in characters if r["account"] == account]
                state["backups"] = accounts.backups(dict(folders)[account], roster, loaded["labels"][account])
            else:
                state["backups"] = altdata.legacy_backups(sv_dir)
        rows = legacy.challenges(data, state, people, prof_rows, factions, instances)
        plan = quest_planner() if state.get("achievements") else None
        if plan:
            def quest_zone(qid):
                quest = plan.db._safe("Quest-%d-S" % qid)
                return plan.zones.get(quest.get(17)) if isinstance(quest, dict) else None

            ranges = {e["name"]: e["levels"][1:] for e in dungeons}
            legacy.dungeon_evidence(rows, people, plan.completed, quest_zone, ranges)
        legacy_page.load(rows, state, f"{source} {data['snapshot']}", people)
        legacy_dirty = False

    def go_to(frame, who):
        """Show `who` on a character-aware tab."""
        choose_character(who)
        if notebook.select() == str(frame):
            on_tab_changed()
        else:
            notebook.select(frame)

    def on_tab_changed(_event=None):
        tab = notebook.select()
        if nav.get("alert_tab") and nav["alert_tab"][0] != tab:
            clear_alert_return()
        who = current_character()
        if tab == str(legacy_page):
            fill_legacy()
        elif tab == str(zone_frame):
            if who and who != zone_picked():
                select_in(zone_chooser, who)
            if zone_picked() != focus["zones"]:
                show_zones()
        elif who and tab == str(equip_frame) and who != focus["equip"]:
            select_in(chooser, who)
            show_character(who)
        elif who and tab == str(bag_frame) and who != bag_state["who"]:
            fill_bags()
        elif who and tab == str(chars_tab.frame):
            select_row(chars_tab, who)
        elif who and tab == str(prof_frame):
            follow_profession(who)
        elif tab == str(rep_frame) and who and rep_who.get() not in ("Everyone", who):
            fill_reputation()
        if tab == str(bag_frame) and bag_state.get("widen"):
            root.after(250, bag_state["widen"])     # after the saved divider is put back

    notebook.bind("<<NotebookTabChanged>>", on_tab_changed, add="+")

    # ---- single click opens the details panel ------------------------------
    def on_click(table, show, *, new_trail=True):
        """Clicking a row (or moving onto one with the arrow keys while the
        panel is open) starts a new trail unless the selection stays in the tab."""
        tree = table.tree

        def clicked(event):
            if tree.identify_region(event.x, event.y) not in ("cell", "tree"):
                return
            iid = tree.identify_row(event.y)
            if iid:
                if new_trail:
                    nav["stack"].clear()
                show(iid)

        def keyed(_event):
            iid = tree.focus()
            if iid and nav["open"]:
                if new_trail:
                    nav["stack"].clear()
                show(iid)
        tree.bind("<ButtonRelease-1>", clicked, add="+")
        for key in ("<KeyRelease-Up>", "<KeyRelease-Down>", "<KeyRelease-Prior>",
                    "<KeyRelease-Next>"):
            tree.bind(key, keyed, add="+")

    def open_upgrade(iid):
        if iid not in upgrade_details:
            return
        r, _notes, sources, _rep, _pct = upgrade_details[iid]
        who = picked_character()
        item = r["item"]
        text = detail_window(("upgrade", who, iid), item_name(item),
                             lambda: open_upgrade(iid))
        if text is None:
            return
        text.tag_configure("q", foreground=item_colour(item), font=theme.font(3, True))
        lines = upgrade_lines(iid)[:-1]          # all but the double-click hint
        parts = [(lines[0] + "\n", "q")]
        for line in lines[1:]:
            parts.append((line + "\n", "sub" if line == "From:" else ""))
        quests = [s for s in sources if s.get("kind") == "quest" and s.get("id")]
        if quests:
            parts.append(("\nQuest details: ", "dim"))
            for n, s in enumerate(quests):
                parts.append((", " if n else "", ""))
                parts.append((s.get("name") or "quest %d" % s["id"], "", ("quest", s["id"])))
            parts.append(("\n", ""))
        parts += [("\n", ""), ("Compare with what is worn", "", ("compare", iid)),
                  ("     ", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item)),
                  ("\n(Wowhead's View in 3D button shows what it looks like)", "dim")]
        rich_text(text, parts)
        add_item_picture(text, item, ("upgrade", who, iid))

    def open_place_row(iid):
        p, who = place_rows.get(iid), picked_character()
        if p and who:
            show_place_details(p, who)

    SKILL_UP = {0: "always gives a skill point", 1: "usually gives a skill point",
                2: "sometimes gives a skill point", 3: "no longer gives skill points"}

    def open_recipe(iid):
        if iid not in recipe_rows:
            return
        r, who, prof = recipe_rows[iid]
        text = detail_window(("recipe", who, prof, r["name"]), r["name"],
                             lambda: open_recipe(iid))
        if text is None:
            return
        colour = r["colour"]
        text.tag_configure("q", foreground=DIFFICULTY_FG.get(colour, theme.TEXT),
                           font=theme.font(3, True))
        parts = [(r["name"] + "\n", "q")]
        sub = [x for x in (prof, r["category"]) if x]
        parts.append(("  \u00b7  ".join(sub) + "\n", "dim"))
        if colour is not None:
            parts.append(("%s for %s%s\n" % (
                SKILL_UP[colour][0].upper() + SKILL_UP[colour][1:], who,
                " (grey at %d)" % r["grey"] if r.get("grey") else ""), ""))
        if r["item"]:
            parts.append(("Makes: ", "sub"))
            parts.append((("%d x " % r["made"]) if r["made"] > 1 else "", ""))
            parts.append((item_name(r["item"]), "", ("item", r["item"])))
            parts.append(("\n", ""))
        if r["can_make"] is not None:
            parts.append(("%s can make %d now (bags and bank)\n" % (who, r["can_make"]),
                          "gain" if r["can_make"] else "dim"))
        parts.append(("\nReagents\n", "sub"))
        total, known = 0, True
        if not r["reagents"]:
            parts.append(("Not recorded yet: open the profession window in game.\n", "dim"))
        for item_id, qty, have in r["reagents"]:
            parts.append(("\t%d x\t" % qty, ""))
            parts.append((item_name(item_id), "", ("item", item_id)))
            parts.append(("   have %d" % have, "gain" if have >= qty else "bad"))
            if item_id in vendor_ids:
                each = vendor_prices.get(item_id)
                if each is None:
                    known = False
                    parts.append(("   vendor, price not seen yet", "dim"))
                else:
                    total += each * qty
                    parts.append(("   vendor %s each" % coin(each), "dim"))
            parts.append(("\n", ""))
        if any(i in vendor_ids for i, _q, _h in r["reagents"]):
            parts.append(("\nVendor reagents cost %s per craft\n" %
                          altdata.recipe_vendor_cost(total, known), ""))
        if r["item"]:
            parts += [("\n", ""), ("Open what it makes on Wowhead", "",
                                   ("url", WOWHEAD_ITEM_PAGE % r["item"]))]
        rich_text(text, parts)
        if r["item"]:
            add_item_picture(text, r["item"], ("recipe", who, prof, r["name"]))

    on_click(recipe_tab, open_recipe)
    on_click(upgrade_tab, open_upgrade)
    on_click(places_tab, open_place_row)
    on_click(zone_quests, lambda iid: quest_rows.get(iid) and open_quest(quest_rows[iid]))
    on_click(items_tab, lambda iid: item_rows.get(iid) and open_item(item_rows[iid]))
    for table, show in dj_clicks:
        local = table in (dj_boss_tab, dj_quest_tab)
        on_click(table, show, new_trail=not local)
        if local:
            for key in ("Up", "Down", "Prior", "Next"):
                table.tree.bind("<KeyRelease-%s>" % key,
                                lambda ev, t=table, cb=show: cb(t.tree.focus())
                                if not nav["open"] and t.tree.focus() else None, add="+")
        table.tree.bind("<Return>", lambda ev, t=table, cb=show: cb(t.tree.focus())
                        if t.tree.focus() else None, add="+")
    on_click(market_tab, lambda iid: iid in market_rows and open_market_item(
        *market_rows[iid]))

    # ---- right-click menus -------------------------------------------------
    def wowhead_link(page, value):
        def go():
            import webbrowser
            webbrowser.open(page % value)
        return go

    def char_menu(iid):
        who = chars_tab.tree.set(iid, "Character")
        return [("Summary and quest log", lambda: (nav["stack"].clear(),
                                                    open_character(who))),
                ("Equipment and upgrades", lambda: go_to(equip_frame, who)),
                ("Best zones to quest", lambda: go_to(zone_frame, who)),
                (bag_label, lambda: open_baganator(who))]
    chars_tab.context_menu(char_menu)
    on_click(chars_tab, lambda iid: open_character(chars_tab.tree.set(iid, "Character")))

    def character_keyed(_event):
        iid = chars_tab.tree.focus()
        if iid and iid in chars_tab.tree.selection():
            choose_character(chars_tab.tree.set(iid, "Character"))

    for key in ("Up", "Down", "Prior", "Next", "Home", "End", "space"):
        chars_tab.tree.bind("<KeyRelease-%s>" % key, character_keyed, add="+")
    chars_tab.tree.bind("<Double-1>", lambda e: chars_tab.tree.identify_row(e.y) and go_to(
        equip_frame, chars_tab.tree.set(chars_tab.tree.identify_row(e.y), "Character")), add="+")

    def upgrade_menu(iid):
        if iid not in upgrade_details:
            return []
        item = upgrade_details[iid][0]["item"]
        return [("Item details", lambda: open_item(item)),
                ("Compare with what is worn", compare_selected),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    upgrade_tab.context_menu(upgrade_menu)
    places_tab.context_menu(lambda iid: [("Details", open_place)]
                            if iid in place_rows else [])

    def quest_menu(iid):
        qid = quest_rows.get(iid)
        if not qid:
            return []
        return [("Quest details", lambda: open_quest(qid)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_QUEST_PAGE, qid))]
    zone_quests.context_menu(quest_menu)
    zone_tab.context_menu()
    prof_tab.context_menu()
    recipe_tab.context_menu()
    skill_tab.context_menu()

    def open_weapon_skills(who):
        """A character's weapon skills in the details panel, with where to
        learn the ones their class can use but hasn't trained."""
        row = by_name.get(who)
        if not row:
            return
        text = detail_window(("weapons", who), "%s's weapon skills" % who,
                             lambda: open_weapon_skills(who))
        if text is None:
            return
        mine = skills.get(who) or {}
        parts = [("%s's weapon skills\n" % who, "head"),
                 ("Level %d %s\n" % (row["level"], row["class"]), "dim")]
        known = [k for k in SKILL_ORDER if k in mine]
        if known:
            parts.append(("\nTrained\n", "sub"))
            for k in known:
                rank, top = mine[k]
                parts.append(("%s  %d / %d\n" % (SKILL_NAMES[k], rank, top),
                              "dim" if top and rank >= top else ""))
        can = gearplan.class_weapon_skills(row["class"]) if gearplan else set()
        missing = [k for k in SKILL_ORDER if k in can and k not in mine and k != 228]
        if not mine:
            parts.append(("\nNo skills recorded yet: log in with the Forever Alt Status "
                          "addon on.\n", "dim"))
        elif missing:
            parts.append(("\nNot trained yet\n", "sub"))
            for k in missing:
                parts.append((SKILL_NAMES[k] + "\n", ""))
                hint = weapon_hint(who, k)
                parts.append(("   %s\n" % (hint[len("Learn %s " % SKILL_NAMES[k]):]
                                           if hint else "no trainer known"), "dim"))
        else:
            parts.append(("\nEvery weapon skill %s can use is trained.\n" % row["class"],
                          "gain"))
        parts.append(("\nWho teaches what is from Warcraft Tavern's Forever weapon "
                      "trainer guide; where they stand is from Questie.\n", "dim"))
        rich_text(text, parts)

    on_click(skill_tab, lambda iid: open_weapon_skills(skill_tab.tree.item(iid, "values")[0]))

    item_rows = {}                       # Items tab row -> item id

    def items_menu(iid):
        item = item_rows.get(iid)
        if not item:
            return []
        return [("Item details", lambda: open_item(item)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    items_tab.context_menu(items_menu)

    def market_menu(iid):
        if iid not in market_rows:
            return []
        item = market_rows[iid][0]
        return [("Item details", lambda: (nav["stack"].clear(),
                                          open_market_item(*market_rows[iid]))),
                ("Look it up on wow-forever.gg", wowhead_link(FOREVER_GG_ITEM, item)),
                ("Open on Wowhead", wowhead_link(WOWHEAD_ITEM_PAGE, item))]
    market_tab.context_menu(market_menu)

    # ---- wire the picker up -----------------------------------------------
    # When a tab has nothing to show, say which addon it needs rather than
    # leave it blank.
    empty_notes = {}
    EMPTY = {
        "professions": "No professions yet.\n\nThey come from Altoholic (or AltsForever or "
                       "Skillet). Log each character in and out once after installing it.",
        "recipes": "No recipes yet.\n\nOpen each profession window once in game "
                   "with the Forever Alt Status addon on (it's in the addon folder of "
                   "this download). Altoholic with Skillet works too.",
        "reputation": "No reputations yet.\n\nThey come from Altoholic (or AltsForever). "
                      "Log each character in and out once after installing it.",
        "skills": "No weapon skills yet.\n\nThey come from the Forever Alt Status "
                  "addon (in the addon folder of this download). Log each character "
                  "in and out once after installing it.",
        "bags": "No bags yet.\n\nThey come from Altoholic (or Baganator). Log each "
                "character in and out once after installing it.",
        "items": "No items yet.\n\nBags, bank and mail come from Altoholic (or Baganator). "
                 "Log each character in and out once after installing it.",
        "market": "No auction prices yet.\n\nThey come from Auctionator. Do a full scan "
                  "at the auction house, then log out or /reload.",
    }

    def show_empty(widget, key):
        """Lay a note over widget (key into EMPTY), or take it away (None)."""
        note = empty_notes.get(widget)
        if key is None:
            if note is not None:
                note.place_forget()
            return
        if note is None:
            note = tk.Label(widget, bg=theme.PANEL, fg=theme.DIM, justify="center",
                            font=theme.font(0, False, True), padx=18, pady=14)
            empty_notes[widget] = note
        note.configure(text=EMPTY[key] + "\n\nHelp > Setup check shows what was found.",
                       wraplength=px(420))
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()

    def mark_empty_tabs():
        show_empty(prof_tab.body, None if prof_rows else "professions")
        show_empty(recipe_tab.body, None if any(recipes.values()) else "recipes")
        show_empty(rep_canvas, None if reps or voidquest.VENDORS else "reputation")
        show_empty(skill_tab.body, None if skills else "skills")
        show_empty(bag_canvas, None if bags or mail else "bags")
        show_empty(items_tab.body, None if items else "items")
        show_empty(market_tab.body, None if market else "market")

    def refresh():
        nonlocal legacy_dirty
        legacy_dirty = True
        who = current_character()
        if who:
            focus["key"] = char_key(who)  # upgrade a provisional name after Refresh
        fill_characters()
        if who:
            select_row(chars_tab, who)
        fill_equipment()
        fill_zones()
        planner.pop("dungeon_quests", None)
        dungeon_state["epoch"] = dungeon_state.get("epoch", 0) + 1
        dj_fits.clear()
        dj_later.clear()
        dj_scored.clear()
        loot_gains.clear()
        dungeon_state["journal_tried"] = False
        dungeon_state.pop("named", None)
        dungeon_state["journal"] = None
        flush_notes()                       # your notes aren't game data: kept
        fill_dungeons()
        fill_professions()
        fill_reputation()
        fill_bags()
        fill_items()
        fill_market()
        fill_legacy()
        mark_empty_tabs()

    def set_all(value):
        for variable in shown.values():
            variable.set(value)
        refresh()

    def build_picker():
        """(Re)build the Characters menu. A new character starts ticked; the
        ones already there keep whatever you chose."""
        for name in order:
            if name not in shown:
                shown[name] = tk.BooleanVar(value=True)
        picker.delete(0, "end")
        for name in order:
            picker.add_checkbutton(label="%s (%d)" % (name, by_name[name]["level"]),
                                   variable=shown[name], command=refresh)
        picker.add_separator()
        picker.add_command(label="Show all", command=lambda: set_all(True))
        picker.add_command(label="Show none", command=lambda: set_all(False))

    build_picker()

    # ---- Data menu: fill the icon and tooltip cache from Wowhead ----------
    data_menu = tk.Menu(menubar, tearoff=False)
    menubar.add_cascade(label="Data", menu=data_menu)

    # ---- which WoW folder and account -------------------------------------
    reopen = {"sv": None}

    account_var = None

    def switch_to(new_sv):
        """Close and reopen on another folder, unless closing was called off
        (dungeon notes that couldn't be saved)."""
        if not new_sv:
            return
        if isinstance(new_sv, accounts.Combined):
            if combined and new_sv.anchor in dict(folders).values():
                return
        elif not combined and os.path.normcase(new_sv) == os.path.normcase(sv_dir):
            return
        if not on_close(next_sv=new_sv) and account_var is not None:
            account_var.set(active_account)

    def choose_folder():
        start = os.path.normpath(os.path.join(sv_dir, *[os.pardir] * 5))
        switch_to(choose_sv(root, start))

    data_menu.add_command(label="Choose WoW folder...", command=choose_folder)

    def bring_settings():
        """Settings, notes, caches and pictures from another copy (an older
        unzipped download, say), then open again with them."""
        import carryover
        from tkinter import filedialog, messagebox
        source = filedialog.askdirectory(parent=root, title="The folder of your other copy "
                                         "(where its Forever Alt Status.exe is)")
        if not source:
            return
        names = carryover.found(source)
        if not names:
            messagebox.showinfo("Bring settings", "That folder has none of this program's "
                                "settings or notes.", parent=root)
            return
        if not messagebox.askyesno(
                "Bring settings",
                "Copy these into this copy's folder, replacing what's here?\n\n%s\n\n%s then "
                "opens again with them." % ("\n".join(names), theme.APP_NAME), parent=root):
            return
        if not flush_notes() or not retry_writes():
            return
        try:
            carryover.carry_over(source, HERE)
        except (OSError, ValueError, RecursionError) as err:
            say("Couldn’t bring settings. Check the source and retry.", [str(err)])
            return
        dungeon_state["carried"] = True       # don't save this copy's notes over them
        settings.clear()
        settings.update(load_settings())
        on_close(next_sv=accounts.restored(settings, settings.get("sv_path") or sv_dir))

    data_menu.add_command(label="Bring settings from another copy...", command=bring_settings)
    data_menu.add_command(label="Check Altoholic installation", command=partial(check_required, True))
    data_menu.add_command(label="Install companion addon", command=install_companion)
    available = accounts.siblings(sv_dir)
    active_account = accounts.COMBINED if combined else os.path.normcase(sv_dir)
    if len(available) > 1 or (show_account and available):
        account_menu = tk.Menu(data_menu, tearoff=False)
        account_var = tk.StringVar(value=active_account)
        for account, folder in available:
            account_menu.add_radiobutton(
                label=account, value=os.path.normcase(folder), variable=account_var,
                command=lambda f=folder: switch_to(f))
        if len(available) > 1:
            account_menu.add_separator()
            account_menu.add_radiobutton(label=accounts.ALL, value=accounts.COMBINED, variable=account_var,
                                         command=lambda: switch_to(accounts.Combined(sv_dir)))
        data_menu.add_cascade(label="Account", menu=account_menu)
    data_menu.add_separator()

    def notes_sheet(sharing=True):
        from questnotesui import Share, Review, embed
        title = "Share my notes" if sharing else "Import notes"
        text = detail_window(("quest-notes", sharing), title, lambda: notes_sheet(sharing))
        if text is None:
            return
        rich_text(text, [(title + "\n", "head")])
        if sharing:
            try:
                folders = list(available)
                if sv_dir and not any(p == sv_dir for _, p in folders):
                    folders.append((os.path.basename(os.path.dirname(sv_dir)), sv_dir))
                names = questnotes.aliases(folders, by_name)
            except (OSError, ValueError, TypeError, AttributeError):
                rich_text(text, [(title + "\n", "head"),
                                 ("Cannot check local names. Check access to SavedVariables.", "dim")])
                return
            options = []
            plan = rank_planner()
            zx = quest_zone_xp()
            personal = quest_book.personal["notes"]
            for qid in sorted(set(map(int, personal)) | quest_spots.keys()):
                info = quest_record(qid, plan, zx)
                label = f"#{qid} · {info['name']}"
                if str(qid) in personal:
                    options.append(("Personal · " + label, qid, None))
                for spot in quest_book.suggestions(qid, quest_spots.get(qid), zx, info["targets"]):
                    options.append((spot["kind"].title() + " · " + label, qid, spot))
            sheet = Share(text, quest_book, names, options)
        else:
            sheet = Review(text, quest_book)
        atlas_widgets.append(sheet)
        embed(text, sheet)

    data_menu.add_command(label="Share my notes…", command=notes_sheet)
    data_menu.add_command(label="Import notes…", command=lambda: notes_sheet(False))
    data_menu.add_separator()

    # ---- View menu: text size ----------------------------------------------
    view_menu = tk.Menu(menubar, tearoff=False)
    menubar.add_cascade(label="View", menu=view_menu)
    size_var = tk.IntVar(value=theme.SIZE)

    def set_text_size(size):
        size = min(theme.SIZES, key=lambda s: abs(s - size))
        size_var.set(size)
        if size == theme.SIZE:
            return
        old = theme.SIZE
        theme.set_size(root, size)
        fit_tabs()
        for reflow in (wrap_roles, wrap_sources, wrap_zones):
            root.after_idle(reflow)
        for table in all_tables:
            table.rescale(size / float(old))
        settings["text_size"] = size
        persist_settings()
        refresh()                        # the canvases redraw at the new size
        say("Text size %d." % size)

    def step_text_size(step):
        sizes = theme.SIZES
        i = sizes.index(theme.SIZE) if theme.SIZE in sizes else 1
        set_text_size(sizes[max(0, min(len(sizes) - 1, i + step))])
        return "break"

    view_menu.add_command(label="Larger text", accelerator="Ctrl++",
                          command=lambda: step_text_size(1))
    view_menu.add_command(label="Smaller text", accelerator="Ctrl+-",
                          command=lambda: step_text_size(-1))
    view_menu.add_command(label="Normal text size", accelerator="Ctrl+0",
                          command=lambda: set_text_size(9))
    view_menu.add_separator()
    for size in theme.SIZES:
        view_menu.add_radiobutton(label="Text size %d" % size, variable=size_var,
                                  value=size, command=lambda s=size: set_text_size(s))
    for key in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
        root.bind(key, lambda e: step_text_size(1))
    for key in ("<Control-minus>", "<Control-KP_Subtract>"):
        root.bind(key, lambda e: step_text_size(-1))
    root.bind("<Control-Key-0>", lambda e: set_text_size(9))

    # ---- Help menu: version and updates -----------------------------------
    help_menu = tk.Menu(menubar, tearoff=False)
    menubar.add_cascade(label="Help", menu=help_menu)
    REPO_PAGE = "https://github.com/%s" % theme.REPO

    def version_tuple(text):
        return tuple(int(x) for x in re.findall(r"\d+", text)[:3])

    INSTALLED = getattr(sys, "frozen", False) and os.path.exists(os.path.join(HERE, "unins000.exe"))
    update = {"latest": None, "setup": None, "page": None}

    notes_check = {"active": False}

    def check_notes():
        if not auto_var.get() or notes_check["active"]:
            return
        notes_check["active"] = True

        def apply_notes(data):
            notes_check["active"] = False
            if not data or not auto_var.get() or data["version"] <= quest_book.shared["version"]:
                return
            quest_book.shared = data
            planner.pop("nearby", None)
            if nav["open"] and nav["stack"] and nav["stack"][-1][0][0] == "quest":
                if not any(getattr(w, "form", None) is not None for w in atlas_widgets):
                    nav["stack"].pop()[2]()

        def worker():
            data = None
            try:
                data = questnotes.refresh(quest_book.folder, True)
            finally:
                root.after(0, apply_notes, data)

        threading.Thread(target=worker, daemon=True).start()

    def check_updates(quiet=False):
        """Ask GitHub for the newest published release (not the code on main,
        which can be ahead of what's released)."""
        check_notes()
        if not quiet:
            say("Checking GitHub for a newer version...")

        def work():
            import urllib.request
            try:
                url = "https://api.github.com/repos/%s/releases/latest" % theme.REPO
                request = urllib.request.Request(url, headers={
                    "User-Agent": theme.APP_NAME, "Accept": "application/vnd.github+json"})
                import updater
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = response.read(2**20 + 1)
                    if len(payload) > 2**20 or response.geturl() != url:
                        raise ValueError("Unexpected release metadata")
                    latest, setup, page = updater.offer(json.loads(payload))
            except Exception as err:
                errlog.note()
                root.after(0, lambda e=err: quiet or say(
                    "Couldn't check for updates (offline?).", [str(e)]))
                return
            root.after(0, lambda: done(latest, setup, page))

        def done(latest, setup, page):
            settings["last_update_check"] = time.time()
            persist_settings()
            if not latest:
                if not quiet:
                    say("Couldn't read the latest version on GitHub.")
                return
            if version_tuple(latest) > version_tuple(theme.VERSION):
                update.update(latest=latest, setup=setup, page=page)
                help_menu.entryconfigure(1, label="Update to version %s" % latest
                                         if INSTALLED and setup else
                                         "Open the download page (%s is out)" % latest)
                # A version skipped from the bar stays quiet at startup;
                # asking from the Help menu always shows it.
                if quiet and settings.get("skip_version") == latest:
                    return
                show_update_bar()
            elif not quiet:
                say("You have the latest version (%s)." % theme.VERSION)

        threading.Thread(target=work, daemon=True).start()

    def hide_update_bar():
        update_bar.clear(update_bar.APP)

    def show_update_bar():
        latest = update["latest"]
        one_step = INSTALLED and update["setup"]

        def now():
            hide_update_bar()
            if one_step:
                install_update()
            else:
                open_download_page()

        def skip():
            settings["skip_version"] = latest
            persist_settings()
            hide_update_bar()
            say("Version %s skipped. Help > Check for updates still offers it." % latest)

        message = "Version %s is available (you have %s)." % (latest, theme.VERSION)
        actions = [("Update now" if one_step else "Open the download page", now),
                   ("Not now", hide_update_bar), ("Skip this version", skip)]
        hint = None
        if not one_step:
            hint = ("Run ForeverAltStatus-Setup.exe from the page, or unzip the portable zip over "
                    "this folder (your settings stay)." if getattr(sys, "frozen", False) else
                    "On the page: Code > Download ZIP, then copy the files over these.")
        link = ("What's new", open_download_page) if update["page"] else None
        update_bar.show(update_bar.APP, message, actions, link=link, hint=hint)

    def install_update():
        import updater
        if update.get("busy"):
            return
        latest, tag = update["latest"], update["setup"]
        if tag != "v" + latest:
            open_download_page()
            return
        update["busy"] = True
        say("Downloading and checking version %s before closing..." % latest)

        def fallback(message):
            update["busy"] = False
            update_bar.show(update_bar.APP, message,
                            [("Open download page", open_download_page), ("Not now", hide_update_bar)])

        def work():
            try:
                target = updater.download(tag)
            except Exception:
                errlog.note()
                root.after(0, lambda: fallback("Update could not be verified. Nothing installed."))
                return
            try:
                root.after(0, lambda: run(target))
            except (RuntimeError, tk.TclError):
                updater.cleanup(target)

        def run(target):
            update["busy"] = False
            if update["setup"] != tag:
                updater.cleanup(target)
                fallback("The available version changed. Check for updates again.")
                return
            try:
                if not updater.finish(target, on_close):
                    fallback("Update cancelled. Save your changes before updating.")
            except Exception:
                errlog.note()
                fallback("Could not start the installer. The app is still open.")

        threading.Thread(target=work, daemon=True).start()

    def open_download_page():
        import webbrowser
        webbrowser.open(update["page"] or
                        REPO_PAGE + ("/releases/latest" if getattr(sys, "frozen", False) else ""))

    def open_repo():
        if update["latest"] and INSTALLED and update["setup"]:
            hide_update_bar()
            install_update()
            return
        # The .exe comes from the Releases page; the scripts from the code.
        open_download_page()

    def startup_update_check():
        """Every start, when "Check for updates when it starts" is on."""
        if not settings.get("check_updates_on_start", True):
            return
        check_updates(quiet=True)

    startup_jobs = [root.after(8000, startup_update_check)]

    help_menu.add_command(label="Check for updates", command=check_updates)
    help_menu.add_command(label="Open the download page", command=open_repo)

    def open_error_log():
        if not os.path.exists(errlog.LOG_FILE):
            say("Nothing has gone wrong: the error log is empty.")
        elif sys.platform == "win32":
            os.startfile(errlog.LOG_FILE)
        else:
            import webbrowser
            webbrowser.open("file://" + errlog.LOG_FILE)
    help_menu.add_command(label="Open the error log", command=open_error_log)

    def report_problem():
        """Open a new GitHub issue with the version filled in, and the newest
        error log entry (home folder hidden) for the reporter to look over."""
        import platform
        import urllib.parse
        import webbrowser
        kind = ".exe" if getattr(sys, "frozen", False) else "scripts"
        lines = ["**What happened?**", "", "", "**What did you expect?**", "", "", "---",
                 "%s %s (%s), %s, Python %s" % (theme.APP_NAME, theme.VERSION, kind,
                                                platform.platform(terse=True),
                                                platform.python_version())]
        try:
            with open(errlog.LOG_FILE, encoding="utf-8", errors="replace") as fh:
                entries = fh.read().strip().split("\n\n")
            last = entries[-1].replace(os.path.expanduser("~"), "~")[-1500:]
            lines += ["", "Newest entry in altstatus-error.log (check it before sending):",
                      "```", last, "```"]
        except OSError:
            pass
        query = urllib.parse.urlencode({"title": "", "body": "\n".join(lines)})
        webbrowser.open("%s/issues/new?%s" % (REPO_PAGE, query))
        say("Opened a new problem report on GitHub (you need a free GitHub account to send it).")
    help_menu.add_command(label="Report a problem...", command=report_problem)

    def text_window(title, width=92, height=30):
        """A child window holding a read-only text area. -> (window, text)."""
        win = child_window(title)
        height = min(height, max(12, (root.winfo_screenheight() - 160) // theme.row_height()))
        box = ttk.Frame(win)
        box.pack(fill="both", expand=True, padx=10, pady=10)
        text = tk.Text(box, width=width, height=height, wrap="word", bg=theme.PANEL,
                       fg=theme.TEXT, relief="flat", padx=14, pady=10,
                       font=theme.font(), cursor="arrow", highlightthickness=0)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD,
                           spacing1=10, spacing3=4)
        text.tag_configure("ok", foreground=theme.GOOD)
        text.tag_configure("bad", foreground=theme.BAD)
        text.tag_configure("dim", foreground=theme.DIM)
        text.tag_configure("b", font=theme.font(0, True))
        return win, text

    setup_expanded = set()

    def toggle_setup(title):
        y = drawer_text.yview()[0]
        setup_expanded.symmetric_difference_update({title})
        open_setup_check()
        drawer_text.yview_moveto(y)

    def open_setup_check(first=False):
        """Which addons the window can use, which were found, and which
        characters have saved data for each part of the window."""
        import capabilities
        addons = companion.addons_dir(sv_dir)
        required = companion.altoholic(sv_dir)
        text = detail_window(("setup",), "Setup check", open_setup_check)
        if text is None:
            text = drawer_text
        parts = [("What you can do now\n", "head"),
                 ("Show opens the list of characters with missing data.\n", "dim")]
        if first:
            parts.append(("Welcome. Reopen this list under Help → Setup check.\n", "dim"))
        states = {"Ready": ("✓ Ready", "gain"), "Partial": ("~ Partial", "sub"),
                  "Missing": ("– Missing", "bad")}
        text.tag_configure("cap", tabs=(px(184),), spacing1=6, font=theme.font(0, True))
        for cap in capabilities.rows(addons, loaded, by_name, trainer_data, required):
            parts.extend([(cap.title + "\t", "cap"), states[cap.state]])
            if cap.gaps:
                toggle = "Hide" if cap.title in setup_expanded else "Show"
                parts.append((f"   {toggle} {len(cap.gaps)}", "link",
                              ("call", partial(toggle_setup, cap.title))))
            parts.append(("\n" + cap.source + "\n", "dim"))
            if cap.hint:
                parts.append((cap.hint + ("\n" if cap.action else "  "), ""))
                if cap.action == "companion":
                    parts.append(("Install / update addon", "link", ("call", install_companion)))
                elif cap.action:
                    parts.append(("Open download page", "link", ("url", capabilities.PAGES[cap.action])))
                else:
                    parts.append(("Recheck (F5)", "link", ("call", lambda: reload())))
                parts.append(("\n", ""))
            if cap.title in setup_expanded:
                previous = None
                for account, who in cap.gaps:
                    if combined and previous != account:
                        parts.append(("  " + account + "\n", "b"))
                        previous = account
                    parts.append(("    " + who + " · no record yet\n", "dim"))
        parts.append(("\nSource details\n", "head"))
        rich_text(text, parts)
        text.configure(state="normal")
        text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD, spacing1=10)
        text.tag_configure("ok", foreground=theme.GOOD)
        text.tag_configure("b", font=theme.font(0, True))
        text.tag_configure("addon", tabs=(px(170), px(330)))
        text.tag_configure("chars", tabs=(px(170), px(290), px(390), px(470),
                                          px(570), px(640)))
        text.insert("end", "Completed quests\n", "h")
        text.insert("end", "Each completed quest counts once.\n", "dim")
        for name in order:
            sources = loaded.get("completion_sources", {}).get(name, {})
            total = len(loaded.get("completed", {}).get(name, ()))
            if sources:
                counts = " · ".join(f"{key} {sources[key]:,}" for key in ("Companion", "Questie")
                                    if key in sources)
                text.insert("end", f"{name}    {total:,} total    ", "b")
                text.insert("end", counts + "\n", "dim")
            else:
                text.insert("end", f"{name}    No history recorded yet\n", "dim")
        text.insert("end", "Addons\n", "h")
        for name, folder, saved, need, what in ADDONS:
            installed = capabilities.installed(addons, folder)
            if need == "Older" and not installed:
                continue
            files = [(n, os.path.join(p, saved)) for n, p in folders
                     if saved and os.path.isfile(os.path.join(p, saved))]
            has_data = bool(files)
            if name == "Altoholic":
                mark = required["message"].split(" · ", 1)[-1]
                tag = "ok" if required["state"] == "installed" else "bad"
                if has_data and required["state"] == "missing":
                    mark += " · saved data from an earlier install"
            elif has_data and not installed:
                mark, tag = "saved data from an earlier install", "dim"
            elif has_data or (installed and not saved):
                mark, tag = "\u2713 found", "ok"
            elif installed:
                mark, tag = "installed, nothing saved yet", "dim"
            else:
                mark, tag = "not found", "bad" if need == "Required" else "dim"
            text.insert("end", name, ("b", "addon"))
            text.insert("end", "\t%s\t" % need, ("dim", "addon"))
            text.insert("end", mark + "\n", (tag, "addon"))
            line = what
            if name == "Altoholic" and tag == "bad":
                line += "\n" + required["hint"] + "\nUse Data > Check Altoholic installation."
            if has_data:
                stamps = [(n + " " if combined else "") +
                          dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d %b %H:%M")
                          for n, path in files]
                line += " (saved %s)" % ", ".join(stamps)
            text.insert("end", "    %s\n" % line, "dim")
        addon = companion.status(sv_dir)
        words = {"missing": "not installed: Data > Install companion addon installs it",
                 "older": "version %s installed: Data > Install companion addon updates it "
                          "to %s" % (addon["installed"], addon["bundled"]),
                 "same": "version %s, up to date" % addon["installed"],
                 "newer": "version %s installed, newer than this program's %s"
                          % (addon["installed"], addon["bundled"]),
                 "linked": "version %s, linked to another copy (left alone)" % addon["installed"],
                 "no-game": "the game's AddOns folder wasn't found next to your saved data",
                 "no-bundle": "this copy of the program doesn't carry it"}
        text.insert("end", "Companion addon: %s\n" % words.get(addon["state"], "?"),
                    "bad" if addon["state"] in ("missing", "older") else "dim")
        text.insert("end", "Characters\n", "h")
        text.insert("end", "Log each character in and out once after installing an addon, "
                    "and its data appears here.\n\n", "dim")
        text.insert("end", "Character\tLast logout\tProfessions\tRecipes\t"
                    "Reputations\tBags\tSkills\n", ("b", "chars"))
        for name in order:
            row = by_name[name]
            when = dt.datetime.fromtimestamp(logout_time(name)).strftime("%d %b %Y")
            text.insert("end", "%s (%d)\t%s" % (name, row["level"], when), "chars")
            for data in (prof_rows, recipes, reps, bags, skills):
                got = bool(data.get(name))
                text.insert("end", "\t" + ("\u2713" if got else "\u2013"),
                            ("ok" if got else "dim", "chars"))
            text.insert("end", "\n", "chars")
        text.insert("end", "Bags, bank and mail\n", "h")
        text.insert("end", "Baganator's copy is used where it has one; otherwise "
                    "Altoholic's (no soulbound counts there).\n", "dim")
        sources = defaultdict(lambda: defaultdict(set))
        for row in items:
            sources[row["character"]][row.get("source") or "?"].add(row["where"])
        for name in order:
            got = sources.get(name)
            if not got:
                text.insert("end", "    %s: nothing saved\n" % name, "dim")
                continue
            parts = ["%s from %s" % (", ".join(b for b in BUCKETS if b in places), src)
                     for src, places in sorted(got.items())]
            text.insert("end", "    %s: %s\n" % (name, "; ".join(parts)), "dim")
        newest = max((r["today"] for r in market.values() if r.get("today")),
                     default=None)
        if newest:
            text.insert("end", "Auction prices\n", "h")
            text.insert("end", "    Newest Auctionator scan: %s. Usual prices are the "
                        "median of the daily lows in the 7 days up to it.\n"
                        % newest.strftime("%d %b %Y"),
                        "dim")
        text.insert("end", "\nReading from\n", "h")
        for _, path in folders:
            text.insert("end", path + "\n", "dim")
        text.insert("end", "Wrong place? Data > Choose WoW folder...\n", "dim")
        text.configure(state="disabled")
        if first:
            settings["setup_shown"] = True
            persist_settings()
        text.focus_set()

    def open_about():
        win, text = text_window("About", width=72, height=14)
        text.insert("end", "%s %s\n" % (theme.APP_NAME, theme.VERSION), "h")
        for label, value in (("Account", scope), ("Saved data", "\n    ".join(p for _, p in folders)),
                             ("Settings", SETTINGS_FILE), ("Error log", errlog.LOG_FILE),
                             ("Home page", REPO_PAGE)):
            text.insert("end", "%s\n" % label, "b")
            text.insert("end", "    %s\n" % value, "dim")
        text.insert("end", "\nFree to use, change and share under the MIT licence.\n", "dim")
        text.configure(state="disabled")

    help_menu.add_command(label="Setup check", command=open_setup_check)
    help_menu.add_separator()
    help_menu.add_command(label="About %s %s" % (theme.APP_NAME, theme.VERSION),
                          command=open_about)

    def recipe_item_ids():
        """Every reagent and crafted item in the recipe lists."""
        ids = []
        for professions in recipes.values():
            for entry in professions.values():
                for r in entry["recipes"]:
                    ids.extend(item_id for item_id, _, _ in r["reagents"])
                    if r["item"]:
                        ids.append(r["item"])
        return list(dict.fromkeys(ids))

    def market_item_ids():
        """Items the Market tab lists (crafts your characters know or could
        learn, their reagents and recipe items), so they can be named."""
        ids = []
        for row in altdata.crafting_profit(recipes, market, vendor_ids, vendor_prices,
                                           catalog, prof_rows):
            ids.append(row["item"])
            ids.extend(i for i, _, _, _ in row["reagents"])
            if row.get("recipe_item"):
                ids.append(row["recipe_item"])
        return list(dict.fromkeys(ids))

    arrived = {"ids": {}, "queued": False}

    def icon_arrived(item_id, info):
        """Called on a worker thread as each item lands: batch them and
        redraw the open bag windows at most a few times a second."""
        arrived["ids"][item_id] = info
        if not arrived["queued"]:
            arrived["queued"] = True
            root.after(300, show_arrived)

    def show_arrived():
        arrived["queued"] = False
        # The cache file is only written every so often, so take the new
        # entries straight from the fetch rather than re-reading it.
        cache = dict(art["cache"] or {})
        doll_stale = False
        for item_id, info in list(arrived["ids"].items()):
            cache[str(item_id)] = info
            if bag_photos.get(item_id) is None:
                bag_photos.pop(item_id, None)       # try the icon file again
            if item_id in photos and photos[item_id] is None:
                photos.pop(item_id)
                doll_stale = True
            elif item_id not in photos:
                doll_stale = doll_stale or False
        arrived["ids"].clear()
        art["cache"] = cache
        draw_inventory()
        for win in list(compare_windows):
            if win.winfo_exists():
                win.draw()
            else:
                compare_windows.remove(win)
        # The paper doll too, if it is showing an item that just arrived.
        if doll_stale and doll_shown["name"]:
            draw_doll(doll_shown["name"])

    def drain_fetch_queue():
        """Start the next fetch that was asked for while another ran."""
        if fetching.get("queue") and not fetching["busy"]:
            run_fetch(*fetching["queue"].pop(0))

    def run_fetch(ids, with_icons, quiet, refresh=None, spells=False):
        """Fill the Wowhead cache for `ids` on a worker thread so the window
        stays responsive. Every Tk call goes back through root.after, because
        Tk is not thread-safe. One fetch at a time, since both write the cache.
        `quiet` (the automatic name lookup) keeps failures out of the way: no
        network just leaves the "item 1234" fallback showing."""
        if refresh and not auto_var.get():
            root.after(0, drain_fetch_queue)
            return
        if not ids:
            return
        if fetching["busy"]:
            fetching.setdefault("queue", []).append((ids, with_icons, quiet, refresh, spells))
            return
        fetching["busy"] = True
        show_recipes()                  # the hint says a lookup is running

        def say_later(text):
            root.after(0, lambda: say(text))

        def work():
            def progress(done, total, item_id):
                say_later("Wowhead: item %d of %d..." % (done, total))
            try:
                got, bad, had = wowhead.prime(ids, progress=None if spells else progress,
                                              with_icons=with_icons, spells=spells,
                                              on_item=None if spells else icon_arrived)
            except Exception as err:
                errlog.note()
                root.after(0, lambda e=err: finish(None, e))
                return
            root.after(0, lambda: finish((got, bad, had), None))

        def finish(counts, err):
            fetching["busy"] = False
            root.after(0, drain_fetch_queue)
            if spells:
                show_recipes()
                if refresh:
                    refresh()
                return
            if err is not None:
                say("Wowhead fetch failed (offline?).", [str(err)])
                show_recipes()
                return
            got, bad, had = counts
            art["cache"] = wowhead.load_cache()
            photos.clear()
            # Only fill gaps: a name already known came from the saved files.
            for key, entry in art["cache"].items():
                if isinstance(entry, dict) and entry.get("name"):
                    if not item_names.get(int(key)):
                        item_names[int(key)] = entry["name"]
            detail = None
            if quiet:
                text = "Named %d item%s from Wowhead." % (got, "" if got == 1 else "s")
                if bad:
                    text += " %d failed (offline?)." % bad
                    detail = ["Data > Fetch icons and tooltips from Wowhead tries again."]
            else:
                text = "Wowhead: %d new, %d cached, %d failed." % (got, had, bad)
                detail = ["Cached in %s" % wowhead.CACHE_FILE]
            say(text, detail)
            fill_equipment()
            show_recipes()
            fill_market()
            redraw_bag_windows()
            rename_loot_rows()
            if refresh:
                refresh()

        threading.Thread(target=work, daemon=True).start()

    def fetch_art():
        ids = [item["item_id"] for gear in equipment.values()
               for item in gear["slots"].values()]
        # Plus every reagent and crafted item, so the recipe list can name them.
        run_fetch(list(dict.fromkeys(ids + recipe_item_ids())), True, False)

    def fetch_missing_names():
        """Look up just the recipe items no saved file names - typically
        vendor reagents nobody has carried yet. Each is fetched once and then
        cached, so after the first time this finds nothing to do."""
        if not wowhead or not auto_var.get():
            return
        missing = [i for i in recipe_item_ids() + market_item_ids()
                   if not item_names.get(i)]
        if missing:
            run_fetch(missing, False, True)

    if wowhead:
        data_menu.add_command(label="Fetch icons and tooltips from Wowhead",
                              command=fetch_art)

        def toggle_auto():
            settings["auto_download"] = bool(auto_var.get())
            persist_settings()
            say("Automatic downloads %s." % ("on" if auto_var.get() else "off"),
                ["Saved in %s" % os.path.basename(SETTINGS_FILE)])
        data_menu.add_checkbutton(label="Download icons, names and quest notes automatically",
                                  variable=auto_var, command=toggle_auto)
    else:
        data_menu.add_command(label="wowhead.py not found", state="disabled")
    if armory:
        data_menu.add_checkbutton(label="Show character pictures from the armory",
                                  variable=portrait_var, command=toggle_portraits)
    if not ImageTk:
        data_menu.add_command(
            label="Pillow missing - run: python -m pip install pillow",
            state="disabled")

    # ---- Refresh: re-read every file without restarting -------------------
    busy = {"loading": False}

    def describe_load(prefix):
        newest = newest_logout(characters)
        loaded_label.configure(text="Data read %s" % dt.datetime.now().strftime("%H:%M:%S"))
        text = prefix
        if newest:
            text += " Newest logout %s." % dt.datetime.fromtimestamp(newest).strftime(
                "%a %d %b %H:%M")
        say(text, ["Everything here comes from the game's saved files,",
                   "so the game doesn't need to be running.",
                   *("Reading %s" % path for _, path in folders)])

    def apply(fresh):
        nonlocal trainer_data, loaded
        nonlocal characters, equipment, prof_names, prof_rows, items, by_name, order
        nonlocal prof_from_skillet, recipes, item_names, vendor_ids, vendor_prices
        nonlocal vendor_seen
        nonlocal factions, reps, faction_groups, skills, bags, quest_logs, mail, market
        nonlocal quest_progress, taxi, legacy_state, positions, quest_spots
        nonlocal catalog, journeys
        old_profs = prof_names
        loaded = fresh
        characters = fresh["characters"]
        altstatus.set_roster(r["name"] for r in characters)
        equipment = fresh["equipment"]
        prof_names, prof_rows = fresh["prof_names"], fresh["prof_rows"]
        prof_from_skillet = fresh["prof_from_skillet"]
        recipes, item_names = fresh["recipes"], fresh["item_names"]
        vendor_ids, vendor_prices = fresh["vendor"]
        vendor_seen = fresh.get("vendor_seen") or {}
        market = fresh["market"]
        catalog = fresh["catalog"]
        items = fresh["items"]
        trainer_data = whatstraining.load(game_addons)
        factions, reps, faction_groups = fresh["reputation"]
        skills = fresh["skills"]
        bags = fresh["bags"]
        quest_logs = fresh["quest_logs"]
        quest_progress = fresh.get("quest_progress") or {}
        quest_spots = fresh.get("quest_spots") or {}
        positions = fresh.get("positions") or {}
        taxi = fresh.get("taxi") or {}
        legacy_state = fresh.get("legacy") or {}
        journeys = fresh.get("journeys") or {}
        mail = fresh["mail"]
        by_name = {accounts.display(r): r for r in characters}
        migrate_saved()
        plan_data["data"] = load_plan_data()     # names shown may have changed
        order = ordered_names()
        if prof_names != old_profs:
            prof_tab.set_columns(("Character",) + tuple(prof_names),
                                 (150,) + (105,) * len(prof_names), set(prof_names))
        planner["obj"] = None             # completed quests may have changed
        planner.pop("nearby", None)
        planner.pop("rank_hints", None)   # trainer distances depend on the last position
        zone_state["obj"] = None
        zone_state.pop("atlas", None)
        zone_state["pace"] = None
        zone_state["cache"].clear()
        hearth_cache.clear()
        zone_state["tried"].clear()
        planner["catalog"] = None
        planner["results"].clear()        # and gear, and levels
        build_picker()
        refresh()
        if nav["open"] and nav["stack"]:
            key, _, reopen = nav["stack"][-1]
            if key[0] == "quest" and not any(getattr(w, "form", None) is not None for w in atlas_widgets):
                nav["stack"].pop()
                reopen()
            elif key[0] in ("levelling", "outdoor"):
                nav["stack"].pop()
                reopen()
            elif key[0] in ("world", "setup"):
                reopen()
            elif key[0] in ("sets", "char", "next", "prep", "training", "trainer", "recipe_source", "rank", "reputation"):
                # A logout may change both standings and learned ranks.
                person = key[2] if key[0] == "reputation" else key[1]
                if person and person not in by_name:
                    close_drawer()
                else:
                    nav["stack"].pop()
                    reopen()
        describe_load("Refreshed.")
        fetch_missing_names()

    def sv_stamp():
        return accounts.stamp(folders)

    watch = {"loaded": sv_stamp(), "seen": None, "new": False}
    autorefresh_var = tk.BooleanVar(value=bool(settings.get("auto_refresh", True)))

    def mark_new_data(new):
        watch["new"] = new
        refresh_button.configure(text="New data: Refresh (F5)" if new else "Refresh (F5)",
                                 style="Accent.TButton" if new else "TButton")

    def watch_files():
        """When the saved files change and then sit still for a few seconds
        (the game has finished writing), refresh, or light up the button."""
        stamp = sv_stamp()
        if stamp != watch["loaded"] and not busy["loading"]:
            if stamp == watch["seen"]:
                if autorefresh_var.get():
                    reload()
                elif not watch["new"]:
                    mark_new_data(True)
                    say("The game saved new data: press Refresh to see it.")
            watch["seen"] = stamp
        watch["job"] = root.after(4000, watch_files)

    def toggle_autorefresh():
        settings["auto_refresh"] = bool(autorefresh_var.get())
        persist_settings()

    def reload(_event=None):
        """Parse on a worker thread (Syndicator's file can be large), then
        swap the data in on Tk's thread. A file caught half-written by the
        game raises here, and the window simply keeps the previous data."""
        if busy["loading"]:
            return
        busy["loading"] = True
        refresh_button.state(["disabled"])
        say("Reading the saved files...")

        stamp = sv_stamp()

        def work():
            try:
                fresh = accounts.load(folders, load_all)
            except (Exception, SystemExit) as err:  # incl. a missing file
                errlog.note()
                root.after(0, lambda e=err: done(None, e))
                return
            root.after(0, lambda: done(fresh, None))

        def done(fresh, error):
            busy["loading"] = False
            refresh_button.state(["!disabled"])
            watch["loaded"] = stamp          # a broken file isn't retried until it changes
            mark_new_data(bool(error))
            addon_notice.refresh()
            check_required()
            if error:
                say("Refresh failed; still showing the previous data.",
                    [str(error), "A file the game was still saving? Try again."])
            else:
                apply(fresh)

        threading.Thread(target=work, daemon=True).start()

    refresh_button.configure(command=reload)
    root.bind("<F5>", reload)
    data_menu.insert_command(0, label="Refresh from the saved files", accelerator="F5",
                             command=reload)
    data_menu.insert_checkbutton(1, label="Refresh when the game saves new data",
                                 variable=autorefresh_var, command=toggle_autorefresh)
    data_menu.insert_separator(2)

    # ---- Settings window: every setting in one place -----------------------
    def toggle_market_tips():
        settings["market_tooltips"] = bool(market_tips_var.get())
        persist_settings()
        market_leave()

    def map_cache_controls(parent):
        from pathlib import Path

        summary = ttk.Label(parent, text="Measuring game map pictures…")
        summary.pack(anchor="w", pady=(5, 2))
        actions = ttk.Frame(parent)
        actions.pack(anchor="w")

        def size(n):
            if n < 1024:
                return f"{n} B"
            if n < 1024 ** 2:
                return f"{n / 1024:.1f} KiB"
            return f"{n / 1024 ** 2:.1f} MiB"

        def reset():
            for child in actions.winfo_children():
                child.destroy()

        def button(label, command):
            b = ttk.Button(actions, text=label, command=command)
            b.pack(side="left", padx=(0, 6))
            return b

        def confirm(info):
            reset()
            ttk.Label(actions, text="Clear all game map pictures? They rebuild on next view.").pack(
                side="left", padx=(0, 8))
            button("Clear all", lambda: start("all"))
            button("Cancel", lambda: show(info)).focus_set()

        def show(info):
            if not actions.winfo_exists():
                return
            reset()
            if info is None:
                summary.configure(text="Could not check or clear game map pictures. See the log.")
                button("Retry", start)
                return
            total = sum(f.size for f in info.folders)
            current = sum(f.size for f in info.folders if f.current)
            if info.active:
                detail = (f"{size(current)} current ({info.active.name})   ·   "
                          f"{size(total - current)} other builds or languages")
            else:
                detail = f"{size(total)} total   ·   Current game version unavailable"
            summary.configure(text="Game map pictures   " + detail)
            if info.active and any(not f.current for f in info.folders):
                button("Clear old versions", lambda: start("old"))
            clear = button("Clear all…", lambda: confirm(info))
            if not info.folders:
                clear.state(["disabled"])
            if info.incomplete:
                ttk.Label(actions, text="Some items were skipped. See the log.").pack(side="left")
            elif info.removed:
                ttk.Label(actions, text=f"Removed {size(info.removed)}.").pack(side="left")

        def start(mode=None):
            def work():
                if game_addons:
                    game = Path(game_addons).resolve().parents[2]
                elif sv_dir:
                    game = Path(sv_dir).resolve().parents[4]
                else:
                    raise ValueError("Cannot locate the game directory")
                if mode is None:
                    return gamemaps.cache_info(HERE, game)
                return gamemaps.clear_cache(HERE, game, all_versions=mode == "all")

            def done(info):
                if mode:
                    # Even if Settings closed or only part of the cache was cleared,
                    # retry on the next view. Keep any displayed source and route.
                    j = dungeon_state.get("journal")
                    if j:
                        j.game_requests = set()
                show(info)

            reset()
            if mode:
                ttk.Label(actions, text="Clearing game map pictures…").pack(side="left")
            map_task(work, done)

        start()

    def open_settings():
        win = child_window("Settings")
        win.resizable(False, False)
        body = ttk.Frame(win, padding=(18, 14, 18, 16))
        body.pack(fill="both", expand=True)

        def section(text):
            ttk.Label(body, text=text, foreground=theme.GOLD,
                      font=theme.font(1, True)).pack(anchor="w", pady=(10, 4))

        def tick(text, variable, command):
            ttk.Checkbutton(body, text=text, variable=variable,
                            command=command).pack(anchor="w", pady=2)

        section("Data")
        tick("Refresh when the game saves new data", autorefresh_var, toggle_autorefresh)
        updates_var = tk.BooleanVar(value=bool(settings.get("check_updates_on_start", True)))

        def toggle_updates():
            settings["check_updates_on_start"] = bool(updates_var.get())
            persist_settings()
        tick("Check for a new version when it starts", updates_var, toggle_updates)
        account_show_var = tk.BooleanVar(value=bool(settings.get("show_account")))

        def toggle_show_account():
            settings["show_account"] = bool(account_show_var.get())
            persist_settings()
            if not combined:
                # The Characters columns are built when the window opens.
                on_close(next_sv=accounts.restored(settings, sv_dir))
        tick("Show the account even when there is only one (reopens the window)",
             account_show_var, toggle_show_account)
        if wowhead:
            tick("Download icons, names and quest notes automatically", auto_var, toggle_auto)
        if armory:
            tick("Show character pictures from the armory", portrait_var,
                 toggle_portraits)
        section("Market tab")
        tick("Show tooltips when hovering over Item, Profession and How to learn",
             market_tips_var, toggle_market_tips)
        ttk.Label(body, text="Above vendor price shows items whose auction price is:",
                  padding=(0, 6, 0, 2)).pack(anchor="w")
        markup_now, profit_now = flip_limits()
        markup_var = tk.StringVar(value="%g" % round(markup_now * 100))
        profit_var = tk.StringVar(value="%g" % (profit_now / 100))

        def save_flip(*_):
            try:
                settings["flip_markup"] = max(0.0, float(markup_var.get()))
                settings["flip_min_profit"] = max(0.0, float(profit_var.get()))
            except ValueError:
                return                        # half-typed number: wait for the rest
            persist_settings()
            if market_view.get() == "Above vendor price":
                fill_market()

        for label, variable, unit, top in (
                ("at least", markup_var, "% above the vendor's price", 500),
                ("and makes at least", profit_var, "silver profit each (after the 5% cut)",
                 100000)):
            row = ttk.Frame(body)
            row.pack(anchor="w", pady=2, padx=(20, 0))
            ttk.Label(row, text=label).pack(side="left")
            ttk.Spinbox(row, from_=0, to=top, increment=10 if top == 500 else 5,
                        textvariable=variable, width=7,
                        command=save_flip).pack(side="left", padx=6)
            ttk.Label(row, text=unit).pack(side="left")
            variable.trace_add("write", save_flip)
        section("Outdoor maps")
        style_var = tk.StringVar(value=map_style())
        styles = ttk.Frame(body)
        styles.pack(anchor="w")
        for value, text in (("game", "Game (in-game map)"),
                            ("clean", "Clean (drawn, easy to read)"),
                            ("terrain", "Terrain (OpenMap's painted terrain)")):
            ttk.Radiobutton(styles, text=text, value=value, variable=style_var,
                            command=lambda v=value: set_map_style(v)).pack(side="left", padx=(0, 12))
        map_cache_controls(body)
        section("Dungeon maps")
        prefer_var = tk.StringVar(value=gamemaps.preference(settings))
        prefers = ttk.Frame(body)
        prefers.pack(anchor="w")
        for value, text in (("game", "Game maps first"),
                            ("journal", "Dungeon Journal's maps first"),
                            ("atlas", "Atlas maps first")):
            ttk.Radiobutton(prefers, text=text, value=value, variable=prefer_var,
                            command=lambda v=value: set_map_prefer(v)).pack(side="left", padx=(0, 12))
        ttk.Label(body, text="Pick another map for one dungeon with Map on its Map page.",
                  foreground=theme.FAINT, font=theme.font(-1)).pack(anchor="w")
        section("Strategy for new dungeons and raids")
        first = tk.StringVar(value=settings.get("first_strategy", "Personal"))
        choices = ttk.Frame(body)
        choices.pack(anchor="w")

        def first_strategy():
            settings["first_strategy"] = first.get()
            persist_settings()

        for value, label in (("Personal", "Personal"), ("Default", "Default when available")):
            ttk.Radiobutton(choices, text=label, value=value, variable=first,
                            command=first_strategy).pack(side="left", padx=(0, 12))
        section("Text size")
        sizes = ttk.Frame(body)
        sizes.pack(anchor="w")
        for size in theme.SIZES:
            ttk.Radiobutton(sizes, text=str(size), value=size, variable=size_var,
                            command=lambda s=size: set_text_size(s)).pack(
                side="left", padx=(0, 12))
        ttk.Label(body, text="Saved in %s" % os.path.basename(SETTINGS_FILE),
                  foreground=theme.FAINT, font=theme.font(-1)).pack(anchor="w",
                                                                    pady=(14, 0))
        ttk.Button(body, text="Close", command=win.destroy).pack(anchor="e", pady=(10, 0))
        win.focus_set()

    view_menu.add_separator()
    view_menu.add_command(label="World map", command=lambda: open_world(who=zone_picked()))
    view_menu.add_command(label="Settings...", accelerator="Ctrl+,", command=open_settings)
    root.bind("<Control-comma>", lambda e: open_settings())

    # ---- remember where the window was ------------------------------------
    saved_tab = (settings.get("window") or {}).get("tab")
    for tab_id in notebook.tabs():
        if notebook.tab(tab_id, "text") == (bag_label if saved_tab == "Bags" else saved_tab):
            notebook.select(tab_id)

    def on_close(next_sv=None, *, discard=False, before_destroy=None):
        """Do not lose edits on close, automatic restart or account switch."""
        if not discard:
            if not flush_notes() or not retry_writes(closing=True):
                discard_button.pack(side="right")
                return False
        saved = dict(settings.get("window") or {})
        try:
            zoomed = root.state() == "zoomed"
        except tk.TclError:
            zoomed = False
        saved["zoomed"] = zoomed
        if not zoomed and root.state() == "normal":
            # The size without the details panel's extra width, if it is open.
            # The window manager's own numbers, so it opens exactly here again.
            width, height, x, y = wm_geometry()
            if nav["open"] and nav.get("grown"):
                width, x = width - nav["grown"], nav["moved_from"]
            saved["geometry"] = "%dx%d+%d+%d" % (width, height, x, y)
        try:
            saved["tab"] = notebook.tab(notebook.select(), "text")
        except tk.TclError:
            pass
        saved["sashes"] = sash_positions()
        settings["window"] = saved
        if not dungeon_state.get("carried"):
            keep = next_sv is None or combined or isinstance(next_sv, accounts.Combined)
            if keep and focus["key"]:
                settings["current_character"] = focus["key"]
            elif next_sv is not None:
                settings.pop("current_character", None)
            if not discard:
                proposed = dict(settings)
                if next_sv is not None:
                    accounts.remember(proposed, next_sv)
                if save_settings(proposed) is False:
                    track_save("settings", settings, save_settings, False)
                    discard_button.pack(side="right")
                    return False
        if next_sv is not None:
            reopen["sv"] = accounts.remember(settings, next_sv)
        if before_destroy:
            before_destroy()
        # Another account reopens Tk in this process. Its event loop must
        # not try to run scheduled callbacks from the destroyed window.
        for job in startup_jobs + [watch["job"]]:
            root.after_cancel(job)
        root.destroy()
        return True

    root.protocol("WM_DELETE_WINDOW", on_close)

    # ---- Search: items, quests, recipes, spells, dungeons, characters --------
    search_box = ttk.Frame(toolbar)
    search_box.pack(side="right", padx=(0, 12))
    search_var = tk.StringVar()
    search_entry = ttk.Entry(search_box, textvariable=search_var, width=26)
    search_label = ttk.Label(search_box, text="Search", style="Dim.TLabel",
                             padding=(0, 0, 6, 0))
    search_label.pack(side="left")
    search_entry.pack(side="left", fill="x", expand=True)
    for control in (search_label, search_entry):
        bind_tip(control, ["Search items, quests and recipes (Ctrl+K)"])
    search_state = {"quests": None}

    def quest_names():
        """{questID: name} from Questie, read once."""
        if search_state["quests"] is None:
            out = {}
            db, _zones = questie_db()
            if db is not None:
                for key in db.meta:
                    m = re.match(r"Quest-(\d+)-S$", key)
                    if m:
                        try:
                            q = db.quest(int(m.group(1)))
                        except Exception:
                            q = None
                        if q and q.get("name"):
                            out[int(m.group(1))] = q["name"]
            search_state["quests"] = out
        return search_state["quests"]

    def item_entries():
        names = dict(item_names)
        for key, entry in (art["cache"] or {}).items():
            if isinstance(entry, dict) and entry.get("name"):
                names.setdefault(int(key), entry["name"])
        db = item_db()
        if db:
            for item_id, entry in db.items.items():
                if entry.get("name"):
                    names.setdefault(item_id, entry["name"])
        return names

    def open_dungeon_named(name, raid=False):
        dungeon_only.set(False)
        if dj_search.get():
            dj_search.set("")
        notebook.select(raid_frame if raid else dungeon_frame)
        if raid != dungeon_state.get("raids", False):
            dungeon_tab_shown()
        # Let show_dungeon detect the change and reset the floor and route.
        dungeon_state["dirty"] = True
        fill_dungeons(True, requested=name)

    def open_search(query=None, _event=None):
        query = search_var.get() if query is None else query
        key = ("search", query.strip().lower())
        text = detail_window(key, "Search: %s" % query.strip() if query.strip()
                             else "Search", lambda: open_search(query))
        if text is None:
            return
        parts = []
        goals = goal_list()
        if goals:
            parts.append(("Goals\n", "sub"))
            for g in sorted(goals, key=lambda g: (g["who"], item_name(g["item"]))):
                has = goal_has(g["who"], g["item"])
                parts.append(("%s: " % g["who"], ""))
                parts.append((item_name(g["item"]), "", ("item", g["item"])))
                parts.append(("  %s, pinned %s\n" % (
                    {"worn": "wearing it", "held": "has it"}.get(has, "not yet"),
                    g.get("added", "?")), "gain" if has else "dim"))
            parts.append(("\n", ""))
        if not query.strip():
            parts.append(("Type a name or ID in the search box and press Enter: items, "
                          "quests, recipes (by name or spell ID), dungeons and characters. "
                          "Open an item to pin it as a goal for a character.\n", "dim"))
            rich_text(text, parts)
            return
        found_any = False

        def section(title, rows, make):
            nonlocal found_any
            if not rows:
                return
            found_any = True
            parts.append(("%s\n" % title, "sub"))
            for row in rows:
                parts.extend(make(row))
                parts.append(("\n", ""))
            parts.append(("\n", ""))

        section("Characters", finder.rank(query, [(n, n) for n in by_name], 10),
                lambda r: [(r[1], "", ("char", r[0])),
                           ("  level %d %s" % (by_name[r[0]]["level"],
                                               by_name[r[0]]["class"]), "dim")])
        section("Items", finder.rank(query, item_entries().items(), 20),
                lambda r: [(r[1], "", ("item", r[0])), ("  #%d" % r[0], "dim")])
        made_names = {}
        recipe_rows = []
        for spell, rec in (catalog or {}).items():
            name = rec.get("recipe_name") or (item_name(rec["item"]) if rec.get("item")
                                              else "")
            made_names[spell] = rec
            recipe_rows.append((spell, name))
        section("Recipes", finder.rank(query, recipe_rows, 15),
                lambda r: [(r[1], "", ("item", made_names[r[0]]["item"]))
                           if made_names[r[0]].get("item") else (r[1], ""),
                           ("  %s %s, %s (spell %d)" % (
                               made_names[r[0]].get("profession") or "",
                               made_names[r[0]].get("skill") or "?",
                               made_names[r[0]].get("source") or "?", r[0]), "dim")])
        quests = finder.rank(query, quest_names().items(), 20)
        section("Quests", quests,
                lambda r: [(r[1], "", ("quest", r[0])), ("  #%d" % r[0], "dim")])
        try:
            dungeons = [(e["name"], e["name"]) for e in dungeon_list()]
        except Exception:
            errlog.note()
            dungeons = []
        section("Dungeons", finder.rank(query, dungeons, 10),
                lambda r: [(r[1], "", ("call", lambda n=r[0]: open_dungeon_named(n)))])
        if not found_any:
            parts.append(("Nothing found for '%s'.\n" % query.strip(), "dim"))
        rich_text(text, parts)

    def run_search(_event=None):
        if quests_needed() and planner.get("obj") is None and gearplan:
            say("Reading Questie for quest names...")
            root.update_idletasks()
        open_search()
        say("Searched for '%s'." % search_var.get().strip())
        return "break"

    def quests_needed():
        return search_state["quests"] is None

    search_entry.bind("<Return>", run_search)

    def focus_search(_event=None):
        search_entry.focus_set()
        search_entry.select_range(0, "end")
        return "break"
    root.bind("<Control-k>", focus_search)
    root.bind("<Control-K>", focus_search)

    # ---- keyboard shortcuts ------------------------------------------------
    def tab_number(n):
        tabs = notebook.tabs()
        if n < len(tabs):
            notebook.select(tabs[n])

    for n in range(9):
        root.bind("<Control-Key-%d>" % (n + 1), lambda e, n=n: tab_number(n))

    def find_items(_event=None):
        notebook.select(items_tab.frame)
        box.focus_set()
        box.select_range(0, "end")
        return "break"
    root.bind("<Control-f>", find_items)
    root.bind("<Control-F>", find_items)

    refresh()
    addon_notice.refresh()
    check_required()
    describe_load("Read the saved files.")
    startup_jobs.append(root.after(500, fetch_missing_names))
    watch["job"] = root.after(4000, watch_files)
    tabpark.install(root)       # hidden tabs out of the way: quick window drags
    if not settings.get("setup_shown"):
        startup_jobs.append(root.after(1200, lambda: open_setup_check(first=True)))
    try:
        root.mainloop()
    finally:
        map_worker.shutdown(wait=False, cancel_futures=True)
    return reopen["sv"]


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
