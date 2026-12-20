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
from functools import partial

# Beside the scripts, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)

import safefile  # noqa: E402
import voidquest                                        # noqa: E402
import accounts                                     # noqa: E402
import altstatus                                        # noqa: E402
import theme                                            # noqa: E402
import errlog                                           # noqa: E402
import companion                                        # noqa: E402
from altdata import BAGS_WARN_FREE, MAIL_WARN_DAYS, load_all, next_rank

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

def _size_window(root, settings):
    # Big enough for the Equipment tab, but never larger than the screen.
    width = min(1360, root.winfo_screenwidth() - 40)
    height = min(820, root.winfo_screenheight() - 80)
    root.geometry("%dx%d+%d+%d" % (width, height,
                                   max(0, (root.winfo_screenwidth() - width) // 2),
                                   max(0, (root.winfo_screenheight() - height) // 3)))
    root.minsize(900, 560)
    restore_window(root, settings.get("window"))


def _build_window(window, root, callbacks):
    marker = os.getenv("ALTSTATUS_SMOKE")
    if marker:
        root.report_callback_exception = lambda *_: errlog.note("packaged startup")
    window.build()
    if marker:
        callbacks.after_idle(_smoke_close, window, marker)


def _smoke_close(window, marker):
    """Only the isolated packaging check asks for this startup receipt."""
    tabs = [window.notebook.tab(tab, "text") for tab in window.notebook.tabs()]
    names = sorted(window.app.by_name)
    if window.on_close():
        import json
        with open(marker, "x", encoding="utf-8") as output:
            json.dump({"characters": names, "tabs": tabs}, output)


def launch(sv_dir, session=None):
    try:
        import tkinter as tk
    except ImportError:
        raise SystemExit(
            "--gui needs tkinter, which is missing from this Python install.\n"
            "On Windows, re-run the python.org installer and tick 'tcl/tk and IDLE'.\n"
            "Everything else in altstatus.py works without it.")

    from mainwindow import MainWindow
    from operator import attrgetter

    from appcore import App

    settings = load_settings()
    folders = accounts.folders_for(sv_dir, settings)
    combined = len(folders) > 1
    # Settings can show the account even when this install has only one.
    show_account = combined or bool(settings.get("show_account"))
    from snapshot import Callbacks, Snapshot
    snapshot = Snapshot(accounts.load(folders, load_all, publish_roster=False))
    app = App(snapshot)
    app.read_data()
    app.combined = combined
    app.folders = folders
    app.settings = settings
    app.show_account = show_account
    app.sv_dir = sv_dir
    app.session = session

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
    _size_window(root, settings)
    window = MainWindow(app)
    _build_window(window, root, callbacks)

    # Retain the launch-time handles used by window integrations.
    (notebook, picker, data_menu, view_menu, help_menu, search_entry, commands, change_plan,
     save_role, apply, plan_target, load_roles, save_warning, on_close, retry_writes,
     drawer_text, open_next, nav, open_setup_check, save_preferences, preferences,
     char_key, open_preferences, drawer_back, close_drawer, plan_data, open_link,
     open_plan, alerts_for, follow_alert, recipe_places, busy, choose_character,
     fill_items, group_var, items_tab) = attrgetter(
        "notebook", "picker", "data_menu", "view_menu", "help_menu", "search_entry",
        "commands", "change_plan", "save_role", "apply", "plan_target", "load_roles",
        "save_warning", "on_close", "retry_writes", "drawer_text", "open_next", "nav",
        "open_setup_check", "save_preferences", "preferences", "char_key", "open_preferences",
        "drawer_back", "close_drawer", "plan_data", "open_link", "open_plan", "alerts_for",
        "follow_alert", "recipe_places", "busy", "choose_character", "fill_items",
        "group_var", "items_tab")(window)
    recipes, prof_rows, items = map(snapshot.data.__getitem__, ("recipes", "prof_rows", "items"))
    try:
        root.mainloop()
    finally:
        callbacks.close()
        app.map_worker.shutdown(wait=False, cancel_futures=True)
    return window.reopen["sv"]


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
