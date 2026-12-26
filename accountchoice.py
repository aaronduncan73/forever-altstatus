"""Which of WoW's saved data to read: the questions about its folder and account."""
import os
import sys

import accounts
import gamefolder
import companion
import errlog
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


def choose_sv(parent, start=None):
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
        wrong = gamefolder.trouble(folder)
        again = messagebox.askretrycancel(
            "No characters there", parent=parent,
            message=wrong or "WoW Forever is there, but Altoholic hasn't saved any characters yet.\n\n"
                             "Install Altoholic, then log each character in and out once.")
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
    settings.pop(gamefolder.CHOSEN, None)               # it has characters now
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
