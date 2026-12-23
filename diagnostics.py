"""A problem report that is safe to post: versions, addons, switches and recent errors.

Everything listed is chosen here, one fact at a time. Nothing copies the settings file, saved
game data or folder locations. Only the error log is free text, and it is masked twice: folders
are cut down to the file's own name, then local names are taken out.
"""
from pathlib import Path
import os
import platform
import re
import sys
import tkinter as tk
from tkinter import filedialog, ttk

import addonsource
import capabilities
import companion
import errlog
import network
import questnotes
import theme

ERRORS = 5
TAIL = 200_000
# Settings that are a plain choice: shown only when they hold a true/false, a number or a listed word.
CHOICES = ("auto_download", "auto_refresh", "check_updates_on_start", "portraits", "text_size",
           "show_account", "market_tooltips", "button_tooltips")
WORDS = {"map_style": ("game", "clean", "terrain"), "map_prefer": ("game", "journal", "atlas"),
         "first_strategy": ("Personal", "Default")}
QUOTED = re.compile(r"""(["'])(?=[^"'\n]*[\\/])(?:[A-Za-z]:|\\\\|/|~|\.)[^"'\n]*?([^"'\\/\n]*)\1""")
BARE = re.compile(r"(?<![\w:/])(?:[A-Za-z]:[\\/]+|\\\\|~[\\/]+|/(?=[\w.]+/))(?:[^\"'\n:*?<>|]*[\\/]+)?")


def masker(names, home=None):
    """A function that takes folders and local names out of a piece of text."""
    home = Path(home or Path.home())
    known = {n for n in {*names, home.name, os.environ.get("COMPUTERNAME", "")} if n and n.strip()}
    scrub = questnotes.scrubber(known)

    def mask(text):
        text = QUOTED.sub(lambda m: f"{m[1]}{m[2]}{m[1]}", str(text))
        text = BARE.sub("", text)
        return "\n".join(scrub(line) for line in text.split("\n"))

    return mask


def recent_errors(path=None, most=ERRORS):
    try:
        with open(path or errlog.LOG_FILE, "rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - TAIL))
            text = stream.read().decode("utf-8", "replace")
    except OSError:
        return []
    entries = re.split(r"\n\n(?=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  )", text.replace("\r\n", "\n").strip())
    return [e.strip() for e in entries if e.strip()][-most:]


def about():
    kind = ".exe" if getattr(sys, "frozen", False) else "scripts"
    return (f"{theme.APP_NAME} {theme.VERSION} ({kind}), {platform.platform(terse=True)}, "
            f"Python {platform.python_version()}")


def settings_lines(settings):
    lines = []
    for key in CHOICES:
        value = settings.get(key)
        if isinstance(value, (bool, int, float)):
            lines.append(f"{key}: {'on' if value is True else 'off' if value is False else value}")
    for key, words in WORDS.items():
        if settings.get(key) in words:
            lines.append(f"{key}: {settings[key]}")
    return lines


def report(app):
    """The whole text. `app` is the window's shared state."""
    mask = masker(app.local_names())
    lines = [about(), "", "Internet"]
    if network.offline():
        lines.append("Working offline")
    lines += [f"{purpose}: {'allowed' if network.allowed(purpose) else 'off'}" for purpose in network.PURPOSES]
    lines += ["", "Settings", *settings_lines(app.settings)]
    addons = companion.addons_dir(app.sv_dir)
    own = companion.status(app.sv_dir)
    lines += ["", "Addons", f"Companion: {own['state']}, {own['installed'] or 'none'} installed, "
              f"{own['bundled'] or 'none'} bundled"]
    lines += [f"{name}: {'found' if addonsource.installed(addons, folder) else 'not found'}"
              for name, folder, *_ in capabilities.ADDONS]
    lines += ["", "Loaded", f"Accounts: {len(app.folders)}", f"Characters: {len(app.by_name)}"]
    rows = capabilities.rows(addons, app.loaded, app.by_name, app.trainer_data, companion.altoholic(app.sv_dir))
    lines += [f"{row.title}: {row.state}" for row in rows]
    lines += ["", f"Newest errors (up to {ERRORS})"]
    lines += [mask(entry) + "\n" for entry in recent_errors()] or ["None"]
    return "\n".join(lines).rstrip() + "\n"


class ReportWindow:
    def __init__(self, app, text_window):
        self.app = app
        self.win, self.box = text_window("Diagnostic report", 92, 28)
        self.text = report(app)
        self.box.insert("end", self.text)
        self.box.configure(state="disabled")
        row = ttk.Frame(self.win, padding=(10, 0, 10, 10))
        row.pack(fill="x")
        for label, command in (("Copy", self.copy), ("Save file…", self.choose), ("Close", self.win.destroy)):
            ttk.Button(row, text=label, command=command).pack(side="left", padx=(0, 6))
        self.note = ttk.Label(row, foreground=theme.DIM, wraplength=430,
                              text="Folders and your account, character and realm names are taken out. "
                                   "Read it through before you post it.")
        self.note.pack(side="left", padx=(6, 0))

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.text)
        self.note.configure(text="Copied.")

    def choose(self):
        path = filedialog.asksaveasfilename(parent=self.win, title="Save the diagnostic report",
                                            initialfile="altstatus-report.txt", defaultextension=".txt",
                                            filetypes=[("Text", "*.txt")])
        if path:
            self.save(path)

    def save(self, path):
        try:
            Path(path).write_text(self.text, encoding="utf-8")
        except OSError:
            errlog.note()
            self.note.configure(text="Could not save it there. Choose another folder.")
        else:
            self.note.configure(text=f"Saved {Path(path).name}.")


def open_report(app, text_window):
    try:
        return ReportWindow(app, text_window)
    except (OSError, ValueError, TypeError, AttributeError, tk.TclError):
        errlog.note()
        app.say("Could not make the report. Local names could not be checked, so nothing was shown.")
        return None
