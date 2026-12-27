"""A log of the problems the window works around quietly.

Many things here are allowed to fail without stopping the window: an icon
that won't open, a quest Questie has no details for, an addon that isn't
installed. Each of those is written to altstatus-error.log beside the
scripts (or beside the .exe), so a real problem can still be tracked down.
An entry starts with the time, the version, and the place it came from. The log
is kept small: when it passes about 200 KB the older half goes.
"""
import datetime
import os
import sys
import traceback

from forever_app.program.about import VERSION
from forever_app.program.folders import HERE

LOG_FILE = os.path.join(HERE, "altstatus-error.log")
LIMIT = 200 * 1024
OTHERS = {*sys.stdlib_module_names, "PIL"}      # code that isn't ours
_seen = set()


def _origin(tb, asked):
    """The last of our own lines on the way to what went wrong, or else the one that `asked` for the note."""
    ours = asked, asked.f_lineno
    for frame, line in traceback.walk_tb(tb):
        if frame.f_globals.get("__name__", "").partition(".")[0] not in OTHERS:
            ours = frame, line
    frame, line = ours
    return "%s:%d %s" % (os.path.basename(frame.f_code.co_filename), line, frame.f_code.co_name)


def note(where=None):
    """Write the exception being handled, once per run for each place it comes from.
    `where` is a name for the place. Call it from inside an except block; it never raises."""
    try:
        kind, value, tb = sys.exc_info()
        origin = _origin(tb, sys._getframe(1))
        key = (where, kind, origin)
        if key in _seen:
            return
        _seen.add(key)
        text = "%s  %s  %s\n%s\n" % (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), VERSION, where or origin,
            "".join(traceback.format_exception(kind, value, tb)).rstrip())
        _trim()
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except Exception:                         # the log must never be the problem
        pass


def _trim():
    try:
        if os.path.getsize(LOG_FILE) > LIMIT:
            with open(LOG_FILE, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            with open(LOG_FILE, "w", encoding="utf-8") as fh:
                fh.write(text[len(text) // 2:])
    except OSError:
        pass
