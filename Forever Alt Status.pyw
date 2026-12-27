"""Opens the Forever Alt Status window with no console behind it.

Double-click this file, or the shortcut Install-Shortcut.ps1 makes. It does
what `Get-AltStatus.ps1` (or altstatus-cmdline.exe) does with no options; any problem that would have been printed
in the console is shown in a message box instead, and written to
altstatus-error.log beside the scripts.
"""

import os
import sys
import traceback

# Beside this file, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
sys.path.insert(0, HERE)
from forever_app.program import folders  # noqa: E402  (needs the path above)
LOG = os.path.join(folders.HERE, "altstatus-error.log")


def complain(title, text):
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(text + "\n\n")
    except OSError:
        pass
    if os.getenv("ALTSTATUS_SMOKE"):
        raise SystemExit(1)
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, text)
        root.destroy()
    except Exception:
        pass


def main():
    # pythonw has no console: give print() somewhere harmless to go.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        import altgui
        # run() asks for the WoW folder when it can't be found.
        altgui.run()
    except SystemExit as stop:
        if stop.code not in (None, 0):
            complain("Forever Alt Status", str(stop.code))
    except Exception:
        complain("Forever Alt Status - something went wrong",
                 "The window could not open:\n\n%s\nThis is also saved in %s."
                 % (traceback.format_exc(), LOG))


if __name__ == "__main__":
    main()
