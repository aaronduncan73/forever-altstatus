"""A log of the problems the window works around quietly.

Many things here are allowed to fail without stopping the window: an icon
that won't open, a quest Questie has no details for, an addon that isn't
installed. Each of those is written to altstatus-error.log beside the
scripts (or beside the .exe), so a real problem can still be tracked down.
The log is kept small: when it passes about 200 KB the older half goes.
"""
import datetime
import os
import sys
import traceback

if getattr(sys, "frozen", False):             # the PyInstaller .exe
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(HERE, "altstatus-error.log")
LIMIT = 200 * 1024
_seen = set()


def note(where=None):
    """Write the exception being handled, once per place per run.
    Call it from inside an except block; it never raises."""
    try:
        kind, value, tb = sys.exc_info()
        frame = traceback.extract_stack(limit=2)[0]
        place = where or "%s:%d %s" % (os.path.basename(frame.filename), frame.lineno,
                                       frame.name)
        key = (place, kind)
        if key in _seen:
            return
        _seen.add(key)
        text = "%s  %s\n%s\n" % (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), place,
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
