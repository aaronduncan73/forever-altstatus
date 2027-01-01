"""Breathers for long work that runs beside the window.

Python runs one thread at a time. Without these the window waits for its turn after nearly every call it makes."""
import sys
from threading import local
import time

# Seconds. Measured beside a window that is clicked without a pause. Windows takes turns of whole milliseconds and needs more rests.
# Elsewhere these few cost the planning nothing that it hadn't gained.
WORK, REST = .00225 if sys.platform == "win32" else .005, .00025


class _Mine(local):
    due: float | None = None        # when this thread rests next. None: it never does, as on the window's own thread


_mine = _Mine()


def resting(work):
    """Do `work()` with breathers, wherever it calls `rest`."""
    _mine.due = time.perf_counter() + WORK
    try:
        return work()
    finally:
        _mine.due = None


def rest():
    """Called often in long loops. Lets the window have a moment, once every few milliseconds."""
    due = _mine.due
    if due is not None and time.perf_counter() >= due:
        time.sleep(REST)
        _mine.due = time.perf_counter() + WORK
