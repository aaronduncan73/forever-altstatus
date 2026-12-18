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
import os
import re
import sys
import threading
from functools import partial

# Beside the scripts, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)

import safefile  # noqa: E402
import whatstraining                                    # noqa: E402
import questnotes                                       # noqa: E402
import voidquest                                        # noqa: E402
import accounts                                     # noqa: E402
import altstatus                                        # noqa: E402
import theme                                            # noqa: E402
import widgets                                          # noqa: E402
import errlog                                           # noqa: E402
import companion                                        # noqa: E402
import identity                                         # noqa: E402
import tabpark                                          # noqa: E402
from altdata import BAGS_WARN_FREE, MAIL_WARN_DAYS, load_all, newest_logout, next_rank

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


# These helpers were originally public in altgui.
from details import RichLinks, chain_rewards, quest_record  # noqa: E402

__all__ = ["launch", "run", "RichLinks", "chain_rewards", "quest_record", "char_alerts",
           "AlertCells", "AlertLinks", "CompanionNotice", "summary_alerts", "follow_character",
           "load_settings", "save_settings", "remember_sv"]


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

    from appcore import App

    settings = load_settings()
    folders = accounts.folders_for(sv_dir, settings)
    combined = len(folders) > 1
    # Settings can show the account even when this install has only one.
    show_account = combined or bool(settings.get("show_account"))
    from snapshot import Callbacks, Snapshot
    snapshot = Snapshot(accounts.load(folders, load_all))
    app = App(snapshot)
    app.read_data()
    app.combined = combined
    app.folders = folders
    app.settings = settings
    app.show_account = show_account
    app.sv_dir = sv_dir
    app.session = session

    def ordered_names():
        return sorted(app.by_name, key=lambda n: (-app.by_name[n]["level"], n.lower()))

    app.order = ordered_names()

    # ---- who a saved setting belongs to (identity.py) -------------------
    def char_key(who):
        return identity.key(app.by_name, who)
    app.char_key = char_key

    def owner_of(saved):
        return identity.owner(app.by_name, saved)
    app.owner_of = owner_of

    def by_label(mapping):
        return identity.by_label(app.by_name, mapping)
    app.by_label = by_label

    def by_key(mine, rest):
        return identity.by_key(app.by_name, mine, rest)
    app.by_key = by_key

    set_windows_app_id()
    root = tk.Tk()
    app.root = root
    callbacks = Callbacks(root)
    app.callbacks = callbacks
    scope = "Combined" if combined else accounts.account(sv_dir)
    app.scope = scope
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
    app.auto_var = auto_var

    # ---- which characters are shown, on every tab at once -----------------
    shown = {name: tk.BooleanVar(value=True) for name in app.order}

    from commands import Registry
    commands = Registry(root)
    app.commands = commands
    menubar = widgets.MenuBar(root)          # dark, unlike Windows' own menu bar
    app.menubar = menubar
    menubar.pack(side="top", fill="x")
    picker = tk.Menu(menubar, tearoff=False)
    menubar.add_cascade(label="Characters", menu=picker)

    toolbar = ttk.Frame(root, name="toolbar")
    app.toolbar = toolbar
    toolbar.pack(fill="x", padx=12, pady=(10, 0))
    ttk.Label(toolbar, text=theme.APP_NAME, style="Title.TLabel").pack(side="left")
    loaded_label = ttk.Label(toolbar, padding=(14, 4, 0, 0), style="Dim.TLabel")
    loaded_label.pack(side="left")
    refresh_button = ttk.Button(toolbar, text="Refresh (F5)")
    refresh_button.pack(side="right")
    update_bar = widgets.UpdateBar(root, toolbar)
    app.update_bar = update_bar

    # The status line is packed first, at the bottom, so a tall tab can
    # never push it out of the window.
    status = ttk.Label(root, anchor="w", padding=(12, 4), style="Dim.TLabel")
    status.pack(side="bottom", fill="x")
    status_detail = {"lines": None}

    def say(text, detail=None):
        """One short line at the bottom; anything longer shows on hover."""
        status.configure(text=text)
        status_detail["lines"] = detail
    app.say = say
    # Pending values use disk keys (GUIDs), so F5 can relabel them safely.
    pending_writes = {}
    app.pending_writes = pending_writes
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
    app.track_save = track_save

    def persist(label, data, writer):
        try:
            result = writer(data)
        except OSError:
            errlog.note()
            result = False
        return track_save(label, data, writer, result)
    app.persist = persist

    def retry_writes(*, closing=False):
        for label, (data, writer) in list(pending_writes.items()):
            if closing and label == "dungeon notes":  # already flushed
                continue
            persist(label, data, writer)
        return not pending_writes

    def persist_settings():
        return persist("settings", settings, save_settings)
    app.persist_settings = persist_settings

    # The tabs on the left; the details panel (items, quests, places) opens
    # on the right of the same window rather than in windows of its own.
    main_split = ttk.PanedWindow(root, orient="horizontal")
    app.main_split = main_split
    main_split.pack(fill="both", expand=True, padx=8, pady=(6, 0))
    notebook = ttk.Notebook(main_split, style="Main.TNotebook")

    # Keep all top-level labels readable without compressing nested tabs.
    tab_style = ttk.Style(root)
    tab_padding = None

    def measure(text, size=0, bold=False):
        return int(root.tk.call("font", "measure", theme.font(size, bold), text))
    app.measure = measure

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
    app.child_window = child_window
    tooltip = widgets.Tooltip(root)
    app.tooltip = tooltip
    hide_tip, show_tip, bind_tip = tooltip.hide, tooltip.show, tooltip.bind
    app.bind_tip = bind_tip
    app.hide_tip = hide_tip
    app.show_tip = show_tip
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
    app.add_help = add_help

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
    app.STALE_SECONDS = STALE_SECONDS

    def visible():
        return [n for n in app.order if shown[n].get()]
    app.visible = visible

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
                callbacks.after(50, first_show)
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
        pane.bind("<Map>", lambda e: callbacks.after(50, first_show))
    app.remember_split = remember_split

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
    app.focus = focus

    def choose_character(who, *, follow=True):
        if who in visible():
            focus["key"] = char_key(who)
            if follow:
                follow_character(app.nav, who, app.drawer_text, app.open_next, app.open_character)
    app.choose_character = choose_character

    def current_character(current=None, everyone=None):
        return identity.shared_pick(app.by_name, focus["key"], visible(), current, everyone)
    app.current_character = current_character

    def select_row(table, who):
        tree = table.tree
        for iid in tree.get_children():
            if tree.set(iid, "Character") == who:
                if tree.selection() != (iid,):
                    tree.selection_set(iid)
                    tree.focus(iid)
                    tree.see(iid)
                break
    app.select_row = select_row

    def select_in(listbox, name):
        names = listbox.get(0, "end")
        if name in names:
            at = names.index(name)
            listbox.selection_clear(0, "end")
            listbox.selection_set(at)
            listbox.see(at)
    app.select_in = select_in

    def px(n):
        """A canvas distance scaled to the text size (as drawn at size 9)."""
        return int(round(n * theme.SIZE / 9.0))
    app.px = px

    def Table(*args, **kwargs):
        """A sortable, striped table: a notebook tab of its own, or inside
        another tab when given a parent (widgets.Table)."""
        table = widgets.Table(notebook, *args, **kwargs)
        all_tables.append(table)
        return table
    app.Table = Table

    all_tables = []

    import tab_characters
    alerts_for, = tab_characters.build(app, notebook)

    import tab_equipment
    load_roles, open_preferences, preferences, save_preferences, save_role = tab_equipment.build(app, notebook)

    import details
    close_drawer, drawer_back, drawer_text, follow_alert, nav, open_link = details.build(app, notebook)

    import routeui
    open_next, = routeui.build(app, notebook)

    import tab_zones
    tab_zones.build(app, notebook)

    import tab_dungeons
    tab_dungeons.build(app, notebook)

    import tab_professions
    change_plan, open_plan, plan_data, plan_target = tab_professions.build(app, notebook)

    import tab_reputation
    tab_reputation.build(app, notebook)

    import tab_bags
    tab_bags.build(app, notebook)

    import tab_items
    fill_items, group_var, items_tab = tab_items.build(app, notebook)

    import tab_market
    recipe_places, = tab_market.build(app, notebook)

    # ---- going from one tab to another ------------------------------------
    import tab_legacy
    tab_legacy.build(app, notebook)

    import navigation
    navigation.build(app, notebook)

    def refresh(*, published=False):

        app.legacy_dirty = True
        snapshot.refill(published=published)
        app.mark_empty_tabs()

    def set_all(value):
        for variable in shown.values():
            variable.set(value)
        refresh()

    def build_picker():
        """(Re)build the Characters menu. A new character starts ticked; the
        ones already there keep whatever you chose."""
        for name in app.order:
            if name not in shown:
                shown[name] = tk.BooleanVar(value=True)
        commands.clear(picker)
        for name in app.order:
            commands.menu(picker, "show:" + char_key(name), kind="checkbutton",
                          label="%s (%d)" % (name, app.by_name[name]["level"]),
                                   variable=shown[name], command=refresh)
        picker.add_separator()
        commands.menu(picker, "all", label="Show all", command=lambda: set_all(True))
        commands.menu(picker, "none", label="Show none", command=lambda: set_all(False))

    build_picker()

    # ---- Data menu: fill the icon and tooltip cache from Wowhead ----------
    data_menu = tk.Menu(menubar, tearoff=False)
    app.data_menu = data_menu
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

    commands.menu(data_menu, "folder", label="Choose WoW folder...", command=choose_folder)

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
        if not app.flush_notes() or not retry_writes():
            return
        try:
            carryover.carry_over(source, HERE)
        except (OSError, ValueError, RecursionError) as err:
            say("Couldn’t bring settings. Check the source and retry.", [str(err)])
            return
        app.dungeon_state["carried"] = True       # don't save this copy's notes over them
        settings.clear()
        settings.update(load_settings())
        on_close(next_sv=accounts.restored(settings, settings.get("sv_path") or sv_dir))

    commands.menu(data_menu, "migrate", label="Bring settings from another copy...", command=bring_settings)
    commands.menu(data_menu, "altoholic",
                  label="Check Altoholic installation", command=partial(app.check_required, True))
    commands.menu(data_menu, "install", aliases=("addon", "fas"),
                  label="Install companion addon", command=app.install_companion)
    available = accounts.siblings(sv_dir)
    active_account = accounts.COMBINED if combined else os.path.normcase(sv_dir)
    if len(available) > 1 or (show_account and available):
        account_menu = tk.Menu(data_menu, tearoff=False)
        account_var = tk.StringVar(value=active_account)
        for account, folder in available:
            commands.menu(account_menu, "account:" + folder, kind="radiobutton",
                                          label=account, value=os.path.normcase(folder), variable=account_var,
                command=lambda f=folder: switch_to(f))
        if len(available) > 1:
            account_menu.add_separator()
            commands.menu(account_menu, "combined", kind="radiobutton",
                          label=accounts.ALL, value=accounts.COMBINED, variable=account_var,
                                         command=lambda: switch_to(accounts.Combined(sv_dir)))
        data_menu.add_cascade(label="Account", menu=account_menu)
    data_menu.add_separator()

    def notes_sheet(sharing=True):
        from questnotesui import Share, Review, embed
        title = "Share my notes" if sharing else "Import notes"
        text = app.detail_window(("quest-notes", sharing), title, lambda: notes_sheet(sharing))
        if text is None:
            return
        app.rich_text(text, [(title + "\n", "head")])
        if sharing:
            try:
                folders = list(available)
                if sv_dir and not any(p == sv_dir for _, p in folders):
                    folders.append((os.path.basename(os.path.dirname(sv_dir)), sv_dir))
                names = questnotes.aliases(folders, app.by_name)
            except (OSError, ValueError, TypeError, AttributeError):
                app.rich_text(text, [(title + "\n", "head"),
                                 ("Cannot check local names. Check access to SavedVariables.", "dim")])
                return
            options = []
            plan = app.rank_planner()
            zx = app.quest_zone_xp()
            personal = app.quest_book.personal["notes"]
            for qid in sorted(set(map(int, personal)) | app.quest_spots.keys()):
                info = quest_record(qid, plan, zx)
                label = f"#{qid} · {info['name']}"
                if str(qid) in personal:
                    options.append(("Personal · " + label, qid, None))
                for spot in app.quest_book.suggestions(qid, app.quest_spots.get(qid), zx, info["targets"]):
                    options.append((spot["kind"].title() + " · " + label, qid, spot))
            sheet = Share(text, app.quest_book, names, options)
        else:
            sheet = Review(text, app.quest_book)
        app.atlas_widgets.append(sheet)
        embed(text, sheet)

    commands.menu(data_menu, "share", label="Share my notes…", command=notes_sheet)
    commands.menu(data_menu, "import_notes", label="Import notes…", command=lambda: notes_sheet(False))
    data_menu.add_separator()

    # ---- View menu: text size ----------------------------------------------
    view_menu = tk.Menu(menubar, tearoff=False)
    app.view_menu = view_menu
    menubar.add_cascade(label="View", menu=view_menu)
    size_var = tk.IntVar(value=theme.SIZE)
    app.size_var = size_var

    def set_text_size(size):
        size = min(theme.SIZES, key=lambda s: abs(s - size))
        size_var.set(size)
        if size == theme.SIZE:
            return
        old = theme.SIZE
        theme.set_size(root, size)
        fit_tabs()
        for reflow in (app.wrap_roles, app.wrap_sources, app.wrap_zones):
            callbacks.after_idle(reflow)
        for table in all_tables:
            table.rescale(size / float(old))
        settings["text_size"] = size
        persist_settings()
        refresh()                        # the canvases redraw at the new size
        say("Text size %d." % size)
    app.set_text_size = set_text_size

    def step_text_size(step):
        sizes = theme.SIZES
        i = sizes.index(theme.SIZE) if theme.SIZE in sizes else 1
        set_text_size(sizes[max(0, min(len(sizes) - 1, i + step))])
        return "break"

    commands.menu(view_menu, "larger", keys=("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"),
                  label="Larger text", accelerator="Ctrl++",
                          command=lambda: step_text_size(1))
    commands.menu(view_menu, "smaller", keys=("<Control-minus>", "<Control-KP_Subtract>"),
                  label="Smaller text", accelerator="Ctrl+-",
                          command=lambda: step_text_size(-1))
    commands.menu(view_menu, "normal", keys=("<Control-Key-0>",),
                  label="Normal text size", accelerator="Ctrl+0",
                          command=lambda: set_text_size(9))
    view_menu.add_separator()
    for size in theme.SIZES:
        commands.menu(view_menu, "text:%d" % size, kind="radiobutton",
                      label="Text size %d" % size, variable=size_var,
                                  value=size, command=lambda s=size: set_text_size(s))
    import helpui
    help_menu, open_setup_check = helpui.build(app, notebook)

    import artworkui
    artworkui.build(app, notebook)

    # ---- Refresh: re-read every file without restarting -------------------
    busy = {"loading": False}

    def describe_load(prefix):
        newest = newest_logout(app.characters)
        loaded_label.configure(text="Data read %s" % dt.datetime.now().strftime("%H:%M:%S"))
        text = prefix
        if newest:
            text += " Newest logout %s." % dt.datetime.fromtimestamp(newest).strftime(
                "%a %d %b %H:%M")
        say(text, ["Everything here comes from the game's saved files,",
                   "so the game doesn't need to be running.",
                   *("Reading %s" % path for _, path in folders)])

    def apply(fresh):


        old_profs = app.prof_names
        snapshot.publish(fresh)
        app.read_data()
        altstatus.set_roster(r["name"] for r in app.characters)
        app.trainer_data = whatstraining.load(app.game_addons)


        app.migrate_saved()
        app.plan_data["data"] = app.load_plan_data()     # names shown may have changed
        app.order = ordered_names()
        if app.prof_names != old_profs:
            app.prof_tab.set_columns(("Character",) + tuple(app.prof_names),
                                 (150,) + (105,) * len(app.prof_names), set(app.prof_names))
        build_picker()
        refresh(published=True)
        if app.nav["open"] and app.nav["stack"]:
            key, _, reopen = app.nav["stack"][-1]
            if key[0] == "quest" and not any(getattr(w, "form", None) is not None for w in app.atlas_widgets):
                app.nav["stack"].pop()
                reopen()
            elif key[0] in ("levelling", "outdoor"):
                app.nav["stack"].pop()
                reopen()
            elif key[0] in ("world", "setup"):
                reopen()
            elif key[0] in ("sets", "char", "next", "prep", "training", "trainer", "recipe_source", "rank", "reputation"):
                # A logout may change both standings and learned ranks.
                person = key[2] if key[0] == "reputation" else key[1]
                if person and person not in app.by_name:
                    app.close_drawer()
                else:
                    app.nav["stack"].pop()
                    reopen()
        describe_load("Refreshed.")
        app.fetch_missing_names()

    def sv_stamp():
        return accounts.stamp(folders)

    watch = {"loaded": sv_stamp(), "seen": None, "new": False}
    autorefresh_var = tk.BooleanVar(value=bool(settings.get("auto_refresh", True)))
    app.autorefresh_var = autorefresh_var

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
        callbacks.after(4000, watch_files, name="watch")

    def toggle_autorefresh():
        settings["auto_refresh"] = bool(autorefresh_var.get())
        persist_settings()
    app.toggle_autorefresh = toggle_autorefresh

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
                callbacks.after(0, lambda e=err: done(None, e))
                return
            callbacks.after(0, lambda: done(fresh, None))

        def done(fresh, error):
            busy["loading"] = False
            refresh_button.state(["!disabled"])
            watch["loaded"] = stamp          # a broken file isn't retried until it changes
            mark_new_data(bool(error))
            app.addon_notice.refresh()
            app.check_required()
            if error:
                say("Refresh failed; still showing the previous data.",
                    [str(error), "A file the game was still saving? Try again."])
            else:
                apply(fresh)

        threading.Thread(target=work, daemon=True).start()
    app.reload = reload

    refresh_button.configure(command=reload)
    commands.menu(data_menu, "reload", index=0, keys=("<F5>",), aliases=("reload",),
                  label="Refresh from the saved files", accelerator="F5",
                             command=reload)
    commands.menu(data_menu, "autorefresh", kind="checkbutton", index=1,
                  label="Refresh when the game saves new data",
                                 variable=autorefresh_var, command=toggle_autorefresh)
    data_menu.insert_separator(2)

    import settingsui
    settingsui.build(app, notebook)

    # ---- remember where the window was ------------------------------------
    saved_tab = (settings.get("window") or {}).get("tab")
    for tab_id in notebook.tabs():
        if notebook.tab(tab_id, "text") == (app.bag_label if saved_tab == "Bags" else saved_tab):
            notebook.select(tab_id)

    def on_close(next_sv=None, *, discard=False, before_destroy=None):
        """Do not lose edits on close, automatic restart or account switch."""
        if not discard:
            if not app.flush_notes() or not retry_writes(closing=True):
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
            width, height, x, y = app.wm_geometry()
            if app.nav["open"] and app.nav.get("grown"):
                width, x = width - app.nav["grown"], app.nav["moved_from"]
            saved["geometry"] = "%dx%d+%d+%d" % (width, height, x, y)
        try:
            saved["tab"] = notebook.tab(notebook.select(), "text")
        except tk.TclError:
            pass
        saved["sashes"] = sash_positions()
        settings["window"] = saved
        if not app.dungeon_state.get("carried"):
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
        callbacks.close()
        root.destroy()
        return True
    app.on_close = on_close

    root.protocol("WM_DELETE_WINDOW", on_close)

    import searchui
    search_entry, = searchui.build(app, notebook)

    refresh()
    app.addon_notice.refresh()
    app.check_required()
    describe_load("Read the saved files.")
    callbacks.after(500, app.fetch_missing_names)
    callbacks.after(4000, watch_files, name="watch")
    tabpark.install(root)       # hidden tabs out of the way: quick window drags
    if not settings.get("setup_shown"):
        callbacks.after(1200, lambda: app.open_setup_check(first=True))
    # Retain the launch-time handles used by window integrations.
    recipes, prof_rows, items = map(snapshot.data.__getitem__, ("recipes", "prof_rows", "items"))
    try:
        root.mainloop()
    finally:
        callbacks.close()
        app.map_worker.shutdown(wait=False, cancel_futures=True)
    return reopen["sv"]


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
