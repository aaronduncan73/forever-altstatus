"""The window for a first start: three steps that tick themselves off, until there are characters to show."""
from functools import partial
import os
import tkinter as tk
from tkinter import filedialog, ttk
from typing import NamedTuple

from accountchoice import altoholic_page, pick_account, set_windows_app_id, sv_usable
import background
import companion
import folders
import gamefolder
import onecopy
import ownfiles
from snapshot import Callbacks
import theme

EVERY = 3000                    # ms from one look to the next
WIDTH = 470                     # of a step's words
HOW = "Download the build for WoW Forever, and unzip its folders straight into the game's AddOns folder."


class Seen(NamedTuple):
    """What one look at the computer found."""
    game: str | None = None             # the _forever_ folder
    trouble: str = "Looking for it…"    # why there is none
    altoholic: dict = {}                # as companion.altoholic tells it
    saved: tuple = ()                   # the accounts with characters to show


def look(chosen):
    """It reads folders, and a drive that sleeps can take its time over that: not for the window's thread. A copy of the
    game's folder, such as one from another computer, will do as long as it has characters."""
    game = gamefolder.forever(chosen) or (None if chosen else gamefolder.installed())
    saved = tuple(filter(sv_usable, gamefolder.resolve_sv(game or chosen)))
    trouble = gamefolder.trouble(chosen) or "It wasn't found in the usual places. Choose your World of Warcraft folder."
    anyone = os.path.join(game, "WTF", "Account", "anyone", "SavedVariables") if game else None
    return Seen(game or (chosen if saved else None), trouble, companion.altoholic(anyone), saved)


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
        self.words = ttk.Label(body, wraplength=WIDTH, justify="left")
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
        self.seen, self.picked, self.asked = Seen(), None, False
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
            Step(frame, 2, "Install Altoholic", [("Get Altoholic", altoholic_page), ("Open the AddOns folder", self.open_addons)]),
            Step(frame, 3, "Log your characters in and out", [("Choose the account…", self.open)])]
        end = ttk.Frame(frame)
        end.pack(fill="x", pady=(20, 0))
        ttk.Button(end, text="Quit", command=self.root.destroy).pack(side="right", padx=(16, 0))
        ttk.Label(end, text="This window looks again every few seconds, and opens your characters once the game has saved them.",
                  style="Dim.TLabel", wraplength=WIDTH - 60, justify="left").pack(side="left")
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
        seen, state = self.seen, self.seen.altoholic.get("state")
        done = bool(seen.game), state in ("empty", "installed", "linked"), bool(seen.saved)
        second = "A free addon that saves your characters for this window to read."
        if done[0]:
            second = seen.altoholic["message"] + ("" if done[1] else "\n" + HOW)
        third = "Tick Altoholic under AddOns on the character screen. Then log each character in and out once, because the game saves " \
                "them at logout. A /reload saves too."
        if done[2]:
            third = "%d accounts have characters to show." % len(seen.saved)
        now = done.index(False) if False in done else 2
        for at, (step, words, buttons) in enumerate(zip(self.steps, (seen.game or seen.trouble, second, third), (True, now == 1, done[2]))):
            step.show(done[at] and at <= now, at == now, words, buttons)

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

    def open_addons(self):
        """Or the folder it will be in, as long as the game hasn't made it."""
        folder = self.seen.altoholic["target"]
        while not os.path.isdir(folder):
            folder = os.path.dirname(folder)
        folders.show(folder)

    def open(self):
        """Go on to the characters. With more than one account, ask once which: closing that question must not bring it back."""
        saved = list(self.seen.saved)
        self.asked = True
        self.picked = saved[0] if len(saved) == 1 else pick_account(self.root, saved)
        if self.picked:
            self.root.destroy()
