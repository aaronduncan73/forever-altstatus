"""One open window for each folder of settings: a second start brings the open window forward.

The claim is a lock that the system lets go of by itself, also after a crash. A second start asks by leaving a
small file, and the open window takes it away when it has come forward.
"""
import os
import sys
import time
from typing import IO

from forever_app.program import errlog, ownfiles
from forever_app.saved.snapshot import Callbacks
from forever_app.window import theme

LOCK, ASK = "altstatus.lock", "altstatus.show"
PATIENCE = 15               # seconds for a copy that is still starting, busy or closing
LOOK = 500                  # milliseconds between looking for a question
_held: dict[str, IO | None] = {"lock": None}


def _file(name):
    return os.path.join(ownfiles.HERE, name)


def _locked(stream):
    """Whether this copy has the lock now. OSError where the folder knows no locks."""
    if sys.platform == "win32":
        import msvcrt
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except PermissionError:
            return False
    else:
        import fcntl
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def _claim():
    """Take the lock, unless another copy has it. A folder without locks never stops a start."""
    try:
        stream = open(_file(LOCK), "a+b")
    except OSError:
        errlog.note()
        return True
    try:
        mine = _locked(stream)
    except OSError:                     # such as a network drive
        errlog.note()
        mine = True
    if mine:
        _held["lock"] = stream          # open for as long as the claim lasts
        _forget()
    else:
        stream.close()
    return mine


def _forget():
    try:
        os.unlink(_file(ASK))
    except FileNotFoundError:
        pass
    except OSError:
        errlog.note()


def _ask():
    """Leave the question, and let the open window take the keyboard from this one on Windows."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    with open(_file(ASK), "wb"):
        pass


def _open_anyway():
    """The open copy hangs. Nobody should be stuck behind it."""
    if os.getenv("ALTSTATUS_SMOKE"):
        return False
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    try:
        return messagebox.askyesno(
            theme.APP_NAME, "%s is already open, but it doesn't answer.\n\nOpen another window anyway?" % theme.APP_NAME,
            icon="warning", parent=root)
    finally:
        root.destroy()


def take(patience=PATIENCE):
    """Whether this start may open a window. When it may not, the open one has come forward."""
    if _claim():
        return True
    try:
        _ask()
    except OSError:
        errlog.note()
    until = time.monotonic() + patience
    while time.monotonic() < until:
        time.sleep(.1)
        if _claim():                    # it was closing, as before an update
            return True
        if not os.path.exists(_file(ASK)):
            return False
    _forget()
    return _open_anyway()


def release():
    stream, _held["lock"] = _held["lock"], None
    if stream:
        stream.close()


def listen(root):
    """Bring this window forward whenever another start asks, for as long as it is open."""
    callbacks = Callbacks(root)

    def look():
        if os.path.exists(_file(ASK)):
            _forget()
            come_forward(root, callbacks)
        callbacks.after(LOOK, look)
    look()


def come_forward(root, callbacks):
    """In front of other programs, also when it was minimised."""
    if root.state() in ("iconic", "withdrawn"):
        root.deiconify()
    root.lift()
    root.attributes("-topmost", True)   # Windows may only flash the taskbar button otherwise
    callbacks.after(200, root.attributes, "-topmost", False)
    root.focus_force()
