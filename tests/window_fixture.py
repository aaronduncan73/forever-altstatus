"""A real Tk controller in a caller-owned root. No mainloop interception."""
from contextlib import ExitStack, contextmanager
import time
import gc
from pathlib import Path
import sys
import tkinter as tk
import traceback
from unittest.mock import patch

import altgui
from forever_app.characters import progressui
from forever_app.maps import flightlog, flightshare, flighttimes
from forever_app.program import errlog, folders, ownfiles
from forever_app.quests import questshare
from forever_app.saved import playshare
from forever_app.window import tabfills, theme, widgets
from forever_altstatus import screen


YOURS = ownfiles.SETTINGS_FILE
WRITE = errlog.note
EXPECTED = (OSError, ImportError)          # no network, no Windows, no optional addon
FAULTS = []             # what the open window put in its error log and nobody looked at


PRIVATE = [(owner, name, getattr(owner, name)) for owner, name in (
    (questshare.SWAP, "path"), (flightshare.SWAP, "path"), (playshare.SWAP, "path"), (flightlog, "PATH"), (flighttimes, "PATH"))]


@contextmanager
def own_files(folder):
    """What the window writes beside itself goes beside its characters, unless the test has another place for it. Nothing goes to
    your Downloads, and no folder opens."""
    with ExitStack() as patches:
        for owner, name, usual in PRIVATE:
            if getattr(owner, name) == usual:
                patches.enter_context(patch.object(owner, name, Path(folder) / usual.name))
        patches.enter_context(patch.object(folders, "downloads", lambda: str(folder)))
        patches.enter_context(patch.object(folders, "reveal"))
        yield


@contextmanager
def opened(test, folder):
    """Fonts belong to a root, so the next test must not find this one's. An update draws the hidden tabs too. The window's
    settings are saved beside its characters, unless the test has another place for them: never over your own."""
    settings = str(folder) + "/altstatus-settings.json" if ownfiles.SETTINGS_FILE == YOURS else ownfiles.SETTINGS_FILE
    with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
            patch.object(screen, "DENSITY", screen.DENSITY), \
            patch.object(tabfills, "PAUSE", 0), patch.object(ownfiles, "SETTINGS_FILE", settings), \
            patch.object(progressui, "path", lambda: str(folder) + "/progress.json"), \
            own_files(folder), quiet_faults():
        yield from _opened(test, folder)
        if FAULTS:
            raise AssertionError("The window only logged this, and the page it was for stayed empty or old:\n\n" + "\n".join(FAULTS))


@contextmanager
def quiet_faults():
    """What the program puts in its error log fails the test. One that breaks something on purpose patches errlog.note, or empties FAULTS."""
    FAULTS.clear()
    if errlog.note is not WRITE:            # patched already
        yield
        return

    def note(where=None):
        error = sys.exc_info()[1]
        if error and not isinstance(error, EXPECTED) and not isinstance(error.__cause__, EXPECTED):
            FAULTS.append((where or "") + "".join(traceback.format_exception(error))[-1500:])
        WRITE(where)
    with patch.object(errlog, "note", note):
        yield


def _opened(test, folder):
    try:
        root = tk.Tk()
    except tk.TclError:
        test.skipTest("Needs a Tk display")
    errors = []
    root.report_callback_exception = lambda kind, error, tb: errors.append(error)
    close = None
    try:
        settings = ownfiles.load_settings()
        altgui.dress(root, settings)
        window, close = altgui.create_window(root, altgui.read(str(folder), settings))
        root.update()
        yield window
        if errors:
            raise errors[0]
    finally:
        if close:
            close()
        widgets.close(root)
        widgets.let_go(root)
        for job in root.tk.call("after", "info"):
            root.tk.call("after", "cancel", job)
        root = window = close = None
        gc.collect()        # here, not later on some worker thread, which Tcl doesn't allow


def until(ui, ready, seconds=60):        # GitHub's Macs can take more than 20 for a route
    """Let the window work until `ready()`."""
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            raise AssertionError("it never came")
        ui.app.root.update()
        time.sleep(.005)


def route_shown(ui):
    """What next? plans on another thread. Wait until its page is there."""
    until(ui, lambda: "Working out the route" not in ui.details.drawer_text.get("1.0", "end"))
