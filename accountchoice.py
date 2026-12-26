"""Finding WoW's saved data: the folder and account choices, and the window for a first start."""
import os
import sys

import accounts
import gamefolder
import companion
import errlog
import macos
import onecopy
import ownfiles
import theme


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
        found = [p for p in gamefolder.resolve_sv(folder) if sv_usable(p)]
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
    settings = ownfiles.load_settings()
    path = accounts.remember(settings, sv_dir)
    ownfiles.save_settings(settings)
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


class FirstRun:
    """A small window for when WoW's saved data can't be found."""

    def __init__(self, sv_dir):
        self.location, self.picked = sv_dir, None

    def run(self):
        """-> the folder chosen, or None"""
        import tkinter as tk
        set_windows_app_id()
        self.root = root = tk.Tk()
        root.title(theme.APP_NAME)
        macos.prepare(root)
        theme.apply(root, ownfiles.load_settings().get("text_size"))
        try:
            root.app_icon = theme.icon_image(root)
            root.iconphoto(True, root.app_icon)
        except tk.TclError:
            pass
        theme.window_chrome(root)
        self.build()
        self.explain(self.location)
        root.bind("<F5>", self.check)
        root.update_idletasks()
        root.geometry("+%d+%d" % ((root.winfo_screenwidth() - root.winfo_reqwidth()) // 2,
                                  (root.winfo_screenheight() - root.winfo_reqheight()) // 3))
        onecopy.listen(root)
        root.mainloop()
        return self.picked

    def build(self):
        from tkinter import ttk
        frame = ttk.Frame(self.root, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=theme.APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Connect your characters", padding=(0, 10, 0, 0)).pack(anchor="w")
        self.status = ttk.Label(frame, wraplength=530, justify="left", foreground=theme.GOLD)
        self.status.pack(anchor="w", pady=(10, 0))
        self.guidance = ttk.Label(frame, wraplength=540, justify="left")
        self.guidance.pack(anchor="w", pady=6)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Open download page", command=altoholic_page).pack(side="left", padx=4)
        ttk.Button(buttons, text="Check again", command=self.check).pack(side="left", padx=4)
        ttk.Button(buttons, text="Choose folder...", command=self.choose).pack(side="left")
        ttk.Button(buttons, text="Quit", command=self.root.destroy).pack(side="right")

    def choose(self):
        found = choose_sv(self.root, missing=self.show_install)
        if found:
            self.picked = found
            self.root.destroy()

    def show_install(self, folder):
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
        self.location = os.path.join(game, "WTF", "Account", "_pending_", "SavedVariables")
        self.check()

    def check(self, _event=None):
        path = self.location or gamefolder._default_sv()
        if path:
            found = [p for p in gamefolder.resolve_sv(os.path.dirname(os.path.dirname(path))) if sv_usable(p)]
            if found:
                self.picked = found[0] if len(found) == 1 else pick_account(self.root, found)
                if self.picked:
                    self.root.destroy()
                return
        self.explain(path)

    def explain(self, path):
        status, guidance = self.status, self.guidance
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


def first_run(sv_dir=None):
    """Ask for the folder. -> folder or None"""
    return FirstRun(sv_dir).run()
