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
                 the usual price in Auctionator's scans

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
import traceback

import accountchoice
import companion
import accounts
import gamefolder
import errlog
from forever_altstatus.saved.reader import Unusable
import macos
import onecopy
import ownfiles
import theme


def run(sv_dir=None):
    """Open the window, or bring forward the one that is open already."""
    if not onecopy.take():
        print("%s is already open. Its window came to the front." % theme.APP_NAME)
        return
    try:
        keep_open(sv_dir or gamefolder.DEFAULT_SV)
    finally:
        onecopy.release()


def keep_open(sv_dir):
    """Ask for the WoW folder first if it can't be found, and open the window again
    when another folder or account is chosen in it."""
    session = {}  # Shared by windows reopened for another folder or account.
    while True:
        if not accountchoice.sv_usable(sv_dir):
            sv_dir = accountchoice.first_run(sv_dir)
            if not sv_dir:
                return
            sv_dir = accountchoice.remember_sv(sv_dir)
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
        except (AttributeError, OSError, OverflowError):
            errlog.note()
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
        from tkinter import TclError
        try:
            root.state("zoomed")
        except TclError:                  # not every window manager has it
            pass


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


def log_failures(root, say):
    """A click that fails is logged and said at the bottom of the window, not lost."""
    import widgets

    def failed(_kind, _error, tb):
        place = traceback.extract_tb(tb)[-1]
        errlog.note("%s:%d %s" % (os.path.basename(place.filename), place.lineno, place.name))
        if widgets.is_open(root):                 # what failed may have closed the window
            say("That didn't work. Help > Open the error log has the details.")
    root.report_callback_exception = failed


# Drawing means hundreds of short calls, and after each one the window may have to wait for a busy worker to let go.
# At the usual 5 ms a list then takes seconds to fill.
TURN = 0.0001


def launch(sv_dir, session=None):
    try:
        import tkinter as tk
    except ImportError as err:
        raise SystemExit(
            "--gui needs tkinter, which is missing from this Python install.\n"
            "On Windows, re-run the python.org installer and tick 'tcl/tk and IDLE'.\n"
            "Everything else in altstatus.py works without it.") from err

    sys.setswitchinterval(TURN)
    accountchoice.set_windows_app_id()
    root = tk.Tk()
    try:
        try:
            window, close = create_window(root, sv_dir, session)
        except Unusable as problem:
            raise SystemExit(str(problem)) from problem
        log_failures(root, window.say)
        macos.connect(root, window.on_close)
        onecopy.listen(root)
        try:
            root.mainloop()
        finally:
            close()
        return window.reopen["sv"]
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def create_window(root, sv_dir, session=None):
    """Build on the caller's Tk root and return the controller and resource cleanup."""
    import tkinter as tk
    from mainwindow import MainWindow
    from appcore import App

    settings = ownfiles.load_settings()
    folders = accounts.folders_for(sv_dir, settings)
    combined = len(folders) > 1
    # Settings can show the account even when this install has only one.
    show_account = combined or bool(settings.get("show_account"))
    from snapshot import Callbacks, Snapshot
    snapshot = Snapshot(accounts.load_settled(folders))
    app = App(snapshot)
    app.read_data()
    app.combined = combined
    app.folders = folders
    app.settings = settings
    app.show_account = show_account
    app.sv_dir = sv_dir
    app.game_addons = companion.addons_dir(sv_dir)
    app.session = session

    app.root = root
    callbacks = Callbacks(root)
    app.callbacks = callbacks
    from auctions import Auctions
    from inventoryfacts import InventoryFacts
    from referencedata import ReferenceData
    app.reference = ReferenceData(app)
    app.inventory = InventoryFacts(app)
    app.auctions = Auctions(app)
    scope = "Combined" if combined else accounts.account(sv_dir)
    app.scope = scope
    root.title(f"{theme.APP_NAME}  ·  {scope}")
    macos.prepare(root)
    theme.apply(root, settings.get("text_size"))
    try:
        root.app_icon = theme.icon_image(root)
        root.iconphoto(True, root.app_icon)
    except tk.TclError:
        pass
    _size_window(root, settings)
    window = MainWindow(app)
    try:
        _build_window(window, root, callbacks)
        callbacks.poll()
    except BaseException:
        window.dispose()
        raise
    return window, window.dispose


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
