"""Save as a web page: your characters in one file, for your phone or a friend. It can be kept up to date by itself."""
import base64
import datetime as dt
from functools import lru_cache, partial
import io
import os
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, ttk

from forever_app.online import armory
from forever_app.program import background
from forever_app.saved.charread import dur
from forever_app.program import errlog, folders
from forever_altstatus import webpage
from forever_altstatus.webpage import Line, Person
from forever_altstatus.wording import money, plural
from forever_app.equipment.gearplan import SLOT_LABEL
from forever_app.program import safefile
from forever_app.window import pictures, theme
from forever_app.online.weblinks import WOWHEAD_ITEM_PAGE

SETTING = "web_page"            # {"parts": [...], "file": the one that is kept up to date, or None, "accounts": whose it is, "without": [keys]}
TITLE = "Save as a web page"
PARTS = (("todo", "What there is to do"), ("gear", "Gear"), ("skills", "Professions"), ("gold", "Gold and time played"),
         ("pictures", "Their pictures"))
WAIT = 2000                     # milliseconds, for the tabs to show the new data first
ABOUT = ("One file with the characters that are shown here. It opens on a phone or any computer, without the internet. "
         "Nobody sees it unless you give it to them.")
KEEP = "Write it again whenever the game has saved something new"
WHERE = "In a folder that your phone sees too, such as iCloud Drive, OneDrive or Dropbox, it stays up to date there as well."


def day(moment):
    return "%d %s" % (moment.day, moment.strftime("%B"))


# ---- On another thread -------------------------------------------------------
@lru_cache(maxsize=64)
def figure(path, _changed):
    """The armory's picture without the empty space around it, small enough for a phone, as a data: address."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            whole = image.convert("RGBA")
        whole = whole.crop(whole.getchannel("A").point([255 * (alpha > 24) for alpha in range(256)]).getbbox())
        whole.thumbnail((320, 480), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        whole.save(out, "WEBP", quality=80)
    except (OSError, ValueError, KeyError):
        errlog.note()
        return ""
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def write(path, people, seen):
    """Finish the pictures and write the page, unless the file has exactly this already."""
    people = [who._replace(picture=figure(who.picture, os.path.getmtime(who.picture)) if who.picture else "") for who in people]
    safefile.write_text(path, webpage.page(people, seen, theme.VERSION))


class SavePage:
    def __init__(self, app):
        self.app = app
        app.commands.menu(app.data_menu, "webpage", label=TITLE + "…", command=self.open, aliases=("phone", "html", "share", "export"))
        app.snapshot.on_reset(self.soon)
        self.soon()

    # ---- What is in it -----------------------------------------------------
    def saved(self):
        kept = self.app.settings.get(SETTING)
        return kept if isinstance(kept, dict) else {}

    def accounts(self):
        return sorted(account for account, _path in self.app.folders)

    def wanted(self, kept):
        """Who goes on the page when it is written again. The ticks in the Characters menu don't last until the next start, so
        whoever was left out is remembered, and another account's characters never take their place."""
        if kept.get("accounts", self.accounts()) != self.accounts():
            return []
        without = kept.get("without")
        return self.app.who.visible() if without is None else [
            who for who in self.app.order if self.app.who.char_key(who) not in without]

    def start(self, path, parts, names, done, failed):
        newest = max(self.app.by_name[who]["logout"] or 0 for who in names)
        seen = dt.datetime.fromtimestamp(newest).strftime("%d %B %Y, %H:%M")
        people = [self.person(who, parts, [other for other in self.app.order if other not in names]) for who in names]
        background.start(self.app.callbacks, partial(write, path, people, seen), done, failed)

    def person(self, who, parts, left_out=()):
        """Their `picture` is still the name of a file. What there is to do doesn't name whoever was left out."""
        row, gear = self.app.by_name[who], self.app.equipment.get(who) or {}
        lists = (("todo", "To do on " + day(dt.date.today()), partial(self.tasks, left_out)), ("gear", "Gear", self.gear), ("skills", "Professions", self.skills))
        return Person(who, theme.class_colour(row["class"]), "%d %s %s" % (row["level"], row["race"], row["class"]),
                      tuple((label, words) for label, words in self.facts(who, row, gear, "gold" in parts) if words),
                      tuple((heading, tuple(entries(who))) for key, heading, entries in lists if key in parts),
                      armory.cached(gear["full"]) or "" if "pictures" in parts and pictures.Image and gear.get("full") else "")

    def facts(self, who, row, gear, purse):
        """With days instead of how long ago, as nobody knows when it will be read."""
        rested = row.get("rest_full_seconds")
        if row.get("max_xp"):
            yield "Level", "%.0f%% done, %s XP to go" % (row["xp_pct"] or 0, format(row["max_xp"] - row["xp"], ","))
        if rested is not None:
            yield "Rested", "full on " + day(dt.datetime.now() + dt.timedelta(seconds=rested)) if rested else "full"
        yield "Item level", "%.1f" % gear["ail"] if gear.get("ail") else ""
        yield "Guild", gear.get("guild") or ""
        yield "Parked", self.app.characters_tab.parked(row)[0]
        yield "Last played", day(dt.datetime.fromtimestamp(row["logout"])) if row.get("logout") else ""
        if purse:
            yield "Gold", money(row["copper"])
            yield "Time played", dur(row["played"]) if row.get("played") else ""

    def tasks(self, left_out, who):
        names = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, sorted(left_out, key=len, reverse=True))) if left_out else "$^")
        return [Line(*(names.sub("another character", words) for words in (task.what, task.where)))
                for task in self.app.characters_tab.todo.tasks if task.who == who]

    def gear(self, who):
        worn = (self.app.equipment.get(who) or {}).get("slots") or {}
        return [Line(worn[slot].get("name") or "Item %d" % worn[slot]["item_id"], label, theme.QUALITY.get(worn[slot].get("quality"), ""),
                     WOWHEAD_ITEM_PAGE % worn[slot]["item_id"]) for slot, label in SLOT_LABEL.items() if worn.get(slot)]

    def skills(self, who):
        return [Line("%s %d/%d" % (name, rank, most)) for name, (rank, most) in sorted((self.app.prof_rows.get(who) or {}).items())]

    # ---- Kept up to date ---------------------------------------------------
    def soon(self):
        if self.saved().get("file"):
            self.app.callbacks.after(WAIT, self.again, name="web-page")

    def again(self):
        kept = self.saved()
        names = self.wanted(kept)
        if kept.get("file") and names:
            self.start(Path(kept["file"]), kept.get("parts") or (), names, lambda _done: None,
                       partial(self.failed, Path(kept["file"]).name))

    def failed(self, name, error):
        self.app.say("Couldn’t write %s: %s." % (name, getattr(error, "strerror", None) or error),
                     ["Data > Save as a web page… is where you choose another place for it, or stop it."])

    # ---- Asking for it -----------------------------------------------------
    def open(self):
        if not self.app.who.visible():
            self.app.say("There is nobody to put on a web page yet.")
            return
        window = self.app.layout.child_window(TITLE)
        window.resizable(False, False)
        body = ttk.Frame(window, padding=16)
        body.pack()
        kept, wide = self.saved(), self.app.layout.px(420)
        ttk.Label(body, text=ABOUT, wraplength=wide, justify="left").pack(anchor="w", pady=(0, 10))
        wanted = {key: tk.BooleanVar(window, key in kept.get("parts", [key])) for key, _ in PARTS}
        for key, label in PARTS:
            ttk.Checkbutton(body, text=label, variable=wanted[key]).pack(anchor="w")
        keep = tk.BooleanVar(window, bool(kept.get("file")))
        ttk.Checkbutton(body, text=KEEP, variable=keep).pack(anchor="w", pady=(12, 0))
        ttk.Label(body, text="Now it is " + kept["file"] if kept.get("file") else WHERE, foreground=theme.FAINT, font=theme.font(-1),
                  wraplength=wide, justify="left").pack(anchor="w", padx=(22, 0))
        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(14, 0))
        ttk.Button(buttons, text="Close", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Save…", style="Accent.TButton",
                   command=lambda: self.save(window, [key for key, _ in PARTS if wanted[key].get()], keep.get())).pack(side="right", padx=8)
        if kept.get("file"):
            ttk.Button(buttons, text="Stop updating it", command=partial(self.stop, window)).pack(side="right")

    def save(self, window, parts, keep):
        before = Path(self.saved().get("file") or "My WoW characters.html")
        path = filedialog.asksaveasfilename(parent=window, title=TITLE, defaultextension=".html", filetypes=[("Web page", "*.html")],
                                            initialfile=before.name, initialdir=before.parent if before.is_absolute() else None)
        if path:
            window.destroy()
            names = self.app.who.visible()
            choice = {"parts": parts, "file": str(path) if keep else None, "accounts": self.accounts(),
                      "without": [self.app.who.char_key(who) for who in self.app.order if who not in names]}
            self.start(Path(path), parts, names, lambda _done: self.finished(path, choice, names), partial(self.failed, Path(path).name))

    def finished(self, path, choice, names):
        self.remember(choice)
        self.app.say("Saved %s, with %s.%s" % (Path(path).name, plural(len(names), "character"),
                                               " It is written again whenever the game has saved something new." if choice["file"] else ""))
        folders.show(path)

    def stop(self, window):
        self.app.say("%s stays as it is now." % Path(self.saved()["file"]).name)
        self.remember(dict(self.saved(), file=None))
        window.destroy()

    def remember(self, choice):
        self.app.settings[SETTING] = choice
        self.app.saving.persist_settings()
