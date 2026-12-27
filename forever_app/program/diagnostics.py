"""A problem report that is safe to post: versions, addons, switches and recent errors. And the form it goes with.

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
import webbrowser

from forever_app.program import about, errlog, folders, macos, network
from forever_app.quests import questnotes
from forever_app.saved import addonsource
from forever_app.start import capabilities, companion
from forever_app.window import theme, widgets

ERRORS = 5
TAIL = 200_000
WIDEST = 200        # of a line in the form's address
# Settings that are a plain choice: shown only when they hold a true/false, a number or a listed word.
CHOICES = ("auto_download", "auto_refresh", "check_updates_on_start", "portraits", "text_size",
           "show_account", "market_tooltips", "button_tooltips")
WORDS = {"map_style": ("game", "clean", "terrain"), "map_prefer": ("game", "journal", "atlas"),
         "first_strategy": ("Personal", "Default"), "update_offers": ("weekly",)}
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


def this_copy():
    kind = ".exe" if getattr(sys, "frozen", False) else "scripts"
    return (f"{about.APP_NAME} {about.VERSION} ({kind}), {platform.platform(terse=True)}, "
            f"Python {platform.python_version()}")


def system():
    """Where this copy runs, as the form calls it."""
    if folders.MAC_APP:
        return "Mac app"
    if folders.FROZEN:
        return "Windows (installer)" if folders.installed() else "Windows (portable)"
    return "From source"


def form(error="", copied=False):
    """The address of the project's form, with this copy's details and as much of the end of `error` as fits."""
    heading, *lines = error.split("\n")
    lines = [line[:WIDEST] for line in lines if line.strip(" ^~")]      # without Python's marks under its code
    paste = ["", "(Cut short. The whole report is on your clipboard: paste it here too.)"] if copied else []
    address = ""
    for start in range(len(lines) + 1):
        report = "\n".join([this_copy(), "", heading, *lines[start:], *paste]).rstrip()
        address = about.issue(template="problem.yml", report=report, system=system())
        if len(address) <= about.LONGEST:
            break
    return address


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


def errors(app, most=ERRORS):
    """The newest ones, without folders and local names."""
    mask = masker(app.local_names())
    return [mask(entry) for entry in recent_errors(most=most)]


def report(app):
    """The whole text. `app` is the window's shared state."""
    lines = [this_copy(), "", "Internet"]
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
    rows = capabilities.rows(addons, app.loaded, app.by_name, app.trainer_data)
    lines += [f"{row.title}: {row.state}" for row in rows]
    lines += ["", f"Newest errors (up to {ERRORS})"]
    lines += [entry + "\n" for entry in errors(app)] or ["None"]
    return "\n".join(lines).rstrip() + "\n"


class ReportWindow:
    def __init__(self, app, text_window):
        self.text, self.error = report(app), "".join(errors(app, 1))
        self.win, self.box = text_window("Report a problem", 92, 26)
        self.box.insert("end", self.text)
        self.box.configure(state="disabled")
        self.line("This says which version and addons you have, and what went wrong lately. Folders and your account, "
                  "character and realm names are taken out. Read it through before you send it.",
                  before=self.box.master, pady=(10, 0))
        self.note = self.line("The form opens in your browser. You need a free GitHub account to send it.", pady=(0, 6))
        row = ttk.Frame(self.win, padding=(10, 0, 10, 10))
        row.pack(fill="x")
        for label, command in (("Copy it and open the form", self.send), ("Open the form without it", self.open),
                               ("Copy", self.copy), ("Save file…", self.choose), ("Close", self.win.destroy)):
            ttk.Button(row, text=label, command=command).pack(side="left", padx=(0, 6))

    def line(self, text, **place):
        label = ttk.Label(self.win, text=text, foreground=theme.DIM, justify="left", wraplength=self.box.winfo_reqwidth())
        label.pack(fill="x", padx=12, **place)
        widgets.on_width(label, lambda width: label.configure(wraplength=width))
        return label

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.text)
        self.note.configure(text="Copied.")

    def send(self):
        self.copy()
        self.open(copied=True)

    def open(self, copied=False):
        if not webbrowser.open(form(self.error, copied)):
            said = f"Your browser didn't open. The form is at github.com/{about.REPO}/issues."
        elif copied:
            said = (f"Copied. Paste it into \"Diagnostic report\" on the form ({macos.shortcut('Ctrl+V')}). "
                    "You need a free GitHub account to send it.")
        else:
            said = "The form has your version and the newest error. You need a free GitHub account to send it."
        self.note.configure(text=said)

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
        webbrowser.open(form())
        app.say("Your names couldn't be checked, so there is no report to copy. The form in your browser has only your version.")
        return None
