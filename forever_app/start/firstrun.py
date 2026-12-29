"""The window for a first start: three steps that tick themselves off, until there are characters to show."""
from functools import partial
import os
import tkinter as tk
from tkinter import filedialog, ttk
from typing import NamedTuple

from forever_app.start.accountchoice import pick_account, set_windows_app_id
from forever_app.program import background, ownfiles
from forever_app.start import companion, example, gamefolder, gamelist, onecopy, plainfacts
from forever_app.saved.snapshot import Callbacks
from forever_app.window import theme, widgets

EVERY = 3000                    # ms from one look to the next
WIDTH = 470                     # of a step's words
WHY = "The game only saves what an addon asks it to. This one comes with the program, and notes each character's level, gear, bags, " \
      "mail and quests."
TOUR = "Opens the whole program with made-up characters."
SAFE = "It reads what the game saves on this computer, asks for no password and uploads nothing."


class Seen(NamedTuple):
    """What one look at the computer found."""
    game: str | None = None             # the _forever_ folder
    trouble: str = "Looking for it…"    # why there is none
    addon: dict = {}                    # as companion.status tells it
    other: bool = False                 # Altoholic is there, and it saves characters too
    saved: tuple = ()                   # the accounts with characters to show


def look(chosen):
    """It reads folders, and a drive that sleeps can take its time over that: not for the window's thread. A copy of the
    game's folder, such as one from another computer, will do as long as it has characters."""
    game = gamefolder.forever(chosen) or (None if chosen else gamefolder.installed())
    saved = tuple(gamefolder.resolve_sv(game or chosen))
    trouble = gamefolder.trouble(chosen) or "It wasn't found in the usual places. Choose your World of Warcraft folder."
    addons = anyone(game)
    return Seen(game or (chosen if saved else None), trouble, companion.status(addons), companion.altoholic(addons), saved)


def anyone(game):
    """What the companion addon is found by, before there is an account: a folder that one could have."""
    return os.path.join(game, "WTF", "Account", "anyone", "SavedVariables") if game else None


class Step:
    """One line of the list: its number or a tick, what to do, and the buttons for it."""

    def __init__(self, parent, number, title, buttons):
        self.number = str(number)
        frame = ttk.Frame(parent)
        frame.pack(fill="x", pady=(16, 0))
        self.mark = ttk.Label(frame, width=3, anchor="center", font=theme.font(3, True))
        self.mark.pack(side="left", anchor="n")
        body = ttk.Frame(frame)
        body.pack(side="left", fill="x", expand=True)
        self.title = ttk.Label(body, text=title, font=theme.font(1, True))
        self.title.pack(anchor="w")
        self.words = ttk.Label(body, wraplength=theme.dense(WIDTH), justify="left")
        self.words.pack(anchor="w", pady=(2, 0))
        self.buttons = ttk.Frame(body)
        for text, command in buttons:
            ttk.Button(self.buttons, text=text, command=command).pack(side="left", padx=(0, 8))

    def show(self, done, now, words, buttons):
        """`now`: this is the step they are at."""
        self.mark.configure(text="✓" if done else self.number, foreground=theme.GOOD if done else theme.GOLD if now else theme.DIM)
        self.title.configure(foreground=theme.TEXT if done or now else theme.DIM)
        self.words.configure(text=words, foreground=theme.TEXT if now else theme.DIM)
        if buttons:
            self.buttons.pack(anchor="w", pady=(6, 0))
        else:
            self.buttons.pack_forget()


class FirstRun:
    """Open while WoW's saved characters can't be found. `sv_dir` is where they should have been, if that is known."""

    def __init__(self, sv_dir):
        self.chosen = sv_dir or ownfiles.load_settings().get(gamefolder.CHOSEN)
        self.seen, self.picked, self.asked, self.failed = Seen(), None, False, ""
        self.request = None                     # the look whose answer counts

    def run(self):
        """-> the folder with the characters, or None"""
        set_windows_app_id()
        self.root = root = tk.Tk()
        theme.dress(root, ownfiles.load_settings().get("text_size"))
        theme.window_chrome(root)
        self.callbacks = Callbacks(root)
        self.build()
        root.bind("<F5>", self.look)
        root.resizable(False, False)            # it grows and shrinks with its words
        root.update_idletasks()
        root.geometry("+%d+%d" % ((root.winfo_screenwidth() - root.winfo_reqwidth()) // 2,
                                  (root.winfo_screenheight() - root.winfo_reqheight()) // 3))
        onecopy.listen(root)
        self.callbacks.poll()
        self.look()
        root.mainloop()
        return self.picked

    def build(self):
        frame = ttk.Frame(self.root, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=theme.APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Three steps, and your characters show here.").pack(anchor="w", pady=(6, 0))
        self.steps = [
            Step(frame, 1, "Find the game", [("Choose folder…", self.choose)]),
            Step(frame, 2, "Add its addon to the game", [("Add the addon", self.add)]),
            Step(frame, 3, "Log your characters in and out", [("Choose the account…", self.open)])]
        ttk.Label(frame, text=SAFE, style="Dim.TLabel", wraplength=theme.dense(WIDTH + 40), justify="left").pack(anchor="w", pady=(20, 0))
        widgets.clickable(frame, plainfacts.TITLE, self.facts).pack(anchor="w")
        end = ttk.Frame(frame)
        end.pack(fill="x", pady=(14, 0))
        ttk.Button(end, text="Look around first", command=self.tour).pack(side="left")
        self.about_tour = ttk.Label(end, text=TOUR, style="Dim.TLabel", wraplength=theme.dense(WIDTH - 160), justify="left")
        self.about_tour.pack(side="left", padx=(12, 16))
        ttk.Button(end, text="Quit", command=self.root.destroy).pack(side="right")
        self.show()

    # ---- Looking ----------------------------------------------------------------------
    def look(self, _event=None):
        self.callbacks.cancel("look")
        self.request = request = object()
        background.start(self.callbacks, partial(look, self.chosen), partial(self.came, request), self.again)

    def again(self, _error=None):
        self.callbacks.after(EVERY, self.look, name="look")

    def came(self, request, seen):
        if request is not self.request:         # another folder was chosen meanwhile
            return
        self.seen = seen
        if seen.saved and not self.asked:
            self.open()
        if not self.picked:
            self.show()
            self.again()

    def show(self):
        """What is done, and what to do next."""
        seen, state = self.seen, self.seen.addon.get("state")
        there = state in ("same", "newer", "linked")
        done = bool(seen.game), there or seen.other, bool(seen.saved)
        third = "If the game is open, type /reload there first, so that it finds the addon. Then log each character in and out once: " \
                "the game saves them at logout. They show here a few seconds later."
        if done[2]:
            third = "%d accounts have characters to show." % len(seen.saved)
        now = done.index(False) if False in done else 2
        offered = done[0] and state in ("missing", "older")
        for at, (step, words, buttons) in enumerate(zip(
                self.steps, (seen.game or seen.trouble, self.about_addon(there) if done[0] else WHY, third), (True, offered, done[2]))):
            step.show(done[at] and at <= now, at == now, words, buttons)

    def about_addon(self, there):
        info = self.seen.addon
        if there:
            return "Version %s is in the game's AddOns folder. In the game, /fas shows what each character can do next." % info["installed"]
        if self.failed:
            return "It couldn't be added. " + self.failed
        if self.seen.other:
            return "Altoholic is there, and that is enough to start with. This program's own addon notes more, such as finished quests."
        if info["state"] == "older":
            return "Yours is version %s. Version %s comes with this program, and notes whole characters." % (
                info["installed"], info["bundled"])
        return {"no-game": "The game isn't in that folder, only what it saved. Choose the folder that it is installed in.",
                "no-bundle": "This copy of the program doesn't have it. Download the program again."}.get(info["state"], WHY)

    # ---- What the buttons do ----------------------------------------------------------
    def choose(self):
        folder = filedialog.askdirectory(parent=self.root, mustexist=True, title="Choose your World of Warcraft folder")
        if not folder:
            return
        self.chosen, self.asked = folder, False
        game = gamefolder.forever(folder)
        if game:
            ownfiles.save_settings({**ownfiles.load_settings(), gamefolder.CHOSEN: game})
        self.look()

    def add(self):
        """Copy the companion addon into the game's AddOns folder, with an empty to-do list."""
        try:
            self.failed = ""
            self.seen = self.seen._replace(addon=companion.install(anyone(self.seen.game)))
            gamelist.start(anyone(self.seen.game), ownfiles.load_settings())
        except (OSError, ValueError) as error:
            self.failed = str(error)
        self.show()

    def facts(self):
        """What the program is about to do on this computer, before it does any of it."""
        plainfacts.show(self.root, list(self.seen.saved), companion.addons_dir(anyone(self.seen.game)) if self.seen.game else None)

    def tour(self):
        """Another window with made-up characters. This one goes on looking for theirs."""
        try:
            example.look_around()
        except OSError as error:
            self.about_tour.configure(text="It couldn't be opened. %s" % error)

    def open(self):
        """Go on to the characters. With more than one account, ask once which: closing that question must not bring it back."""
        saved = list(self.seen.saved)
        self.asked = True
        self.picked = saved[0] if len(saved) == 1 else pick_account(self.root, saved)
        if self.picked:
            self.root.destroy()
