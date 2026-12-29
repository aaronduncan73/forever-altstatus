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
from functools import partial
import gc
import os
from pathlib import Path
import re
import sys
from typing import NamedTuple

from forever_app.program import errlog, folders
from forever_app.saved import accounts
from forever_app.start import accountchoice, companion, example, firstrun, gamefolder
from forever_altstatus.saved.reader import Unusable
from forever_app.program import macos, macupdate, network, ownfiles
from forever_app.quests import referencedata
from forever_app.start import onecopy
from forever_app.window import density, theme


def run(sv_dir=None):
    """Open the window, or bring forward the one that is open already."""
    density.draw_sharply()
    if not onecopy.take():
        print("%s is already open. Its window came to the front." % theme.APP_NAME)
        return
    try:
        keep_open(example.write() if folders.EXAMPLE else sv_dir or gamefolder.DEFAULT_SV)
        if folders.MAC_APP and not folders.EXAMPLE:
            macupdate.settle()          # it was closed before its window could do this
    finally:
        network.configure({"work_offline": True})       # a long list of downloads ends with the window, not a minute later
        onecopy.release()
        if folders.EXAMPLE:
            example.clear()


def keep_open(sv_dir):
    """Ask for the WoW folder first if it can't be found, and open the window again
    when another folder or account is chosen in it."""
    session = {}  # Shared by windows reopened for another folder or account.
    while True:
        if not accountchoice.sv_usable(sv_dir):
            sv_dir = firstrun.FirstRun(sv_dir).run()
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
        width, height, x, y = (theme.dense(int(v.replace("+", ""))) for v in match.groups())
        if width >= theme.dense(600) and height >= theme.dense(400) and _point_on_screen(root, x + 60, y + 10) \
                and _point_on_screen(root, x + width - 60, y + 10):
            root.geometry("%dx%d+%d+%d" % (width, height, x, y))
    if saved.get("zoomed"):
        from tkinter import TclError
        try:
            root.state("zoomed")
        except TclError:                  # not every window manager has it
            pass


def _size_window(root, settings):
    # Big enough for the Equipment tab, but never larger than the screen without the taskbar, the title and the menu.
    width = min(theme.dense(1360), root.winfo_screenwidth() - theme.dense(40))
    height = min(theme.dense(820), root.winfo_screenheight() - theme.dense(160))
    root.geometry("%dx%d+%d+%d" % (width, height,
                                   max(0, (root.winfo_screenwidth() - width) // 2),
                                   max(0, (root.winfo_screenheight() - height) // 3)))
    root.minsize(min(theme.dense(900), width), min(theme.dense(560), height))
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
        log = Path(errlog.LOG_FILE)             # the example's own is gone a moment later
        with open(marker, "x", encoding="utf-8") as output:
            json.dump({"characters": names, "tabs": tabs, "log": log.read_text(encoding="utf-8") if log.exists() else ""}, output)


def log_failures(root, say):
    """A click that fails is logged and said at the bottom of the window, not lost."""
    from forever_app.window import widgets

    def failed(*_):
        errlog.note()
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

    from forever_app.start.loadingview import LoadingView
    from forever_app.window import widgets
    sys.setswitchinterval(TURN)
    accountchoice.set_windows_app_id()
    settings = ownfiles.load_settings()
    root = tk.Tk()
    try:
        dress(root, settings)
        onecopy.listen(root)
        gc.collect()                    # Tcl aborts the program when the last window ends on the thread that reads for this one
        view = LoadingView(root)
        try:
            found = view.wait(partial(read, sv_dir, settings))
        except Unusable as problem:
            raise SystemExit(str(problem)) from problem
        if not found:                   # it was closed
            return None
        window, close = create_window(root, found, session)
        log_failures(root, window.say)
        macos.connect(root, window.on_close)
        try:
            view.make_way()
            root.mainloop()
        finally:
            close()
        if window.reopen["sv"]:         # another window follows in this process
            widgets.let_go(root)
        return window.reopen["sv"]
    finally:
        widgets.close(root)


def dress(root, settings):
    """What a window has before anything is known: its look, its icon, and its size and place."""
    theme.dress(root, settings.get("text_size"))
    _size_window(root, settings)


class Found(NamedTuple):
    """What the window opens with."""
    sv_dir: str
    settings: dict
    folders: list                       # [(account, its SavedVariables)], more than one when they are combined
    data: dict
    reading: referencedata.Reading


def read(sv_dir, settings):
    """Takes a second or two and touches no widget, so it can be done on another thread. -> Found"""
    folders = accounts.folders_for(sv_dir, settings)
    data = accounts.without(accounts.load_settled(folders), settings.get("removed") or {})
    return Found(sv_dir, settings, folders, data, referencedata.read(sv_dir, data))


def create_window(root, found, session=None):
    """Build on a root that is dressed. -> the controller, and what cleans up after it"""
    from forever_app.start.mainwindow import MainWindow
    from forever_app.start.appcore import App
    from forever_app.market.auctions import Auctions
    from forever_app.saved.inventoryfacts import InventoryFacts
    from forever_app.saved.snapshot import Callbacks, Snapshot

    app = App(Snapshot(found.data))
    app.read_data()
    app.sv_dir, app.settings, app.folders = found.sv_dir, found.settings, found.folders
    app.combined = len(app.folders) > 1
    # Settings can show the account even when this install has only one.
    app.show_account = app.combined or bool(app.settings.get("show_account"))
    app.game_addons = companion.addons_dir(app.sv_dir)
    app.session = session

    app.root = root
    app.callbacks = callbacks = Callbacks(root)
    app.reference = referencedata.ReferenceData(app, found.reading)
    app.inventory = InventoryFacts(app)
    app.auctions = Auctions(app)
    app.scope = "Combined" if app.combined else accounts.account(app.sv_dir)
    root.title(f"{theme.APP_NAME}  ·  {app.scope}")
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
