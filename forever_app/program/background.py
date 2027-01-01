"""Work that would hold up the window: done on a thread of its own, answered on the window's."""
from contextlib import contextmanager
from functools import partial
import sys
from threading import Lock, Thread

from forever_altstatus import turns
from forever_app.program import errlog

# Seconds until a busy thread has to let another one go on. Drawing means hundreds of short calls, and after each one the
# window may have to wait for a worker to let go. At Python's usual 5 ms a list then takes seconds to fill.
TURN = .0001
# Windows counts whole milliseconds, so there the short turn becomes none at all, and both lose most of the time by changing over.
# A worker that rests gives the window its moments anyway.
LONG_TURN = .004 if sys.platform == "win32" else TURN


class Turns:
    """Long turns while every worker is one that rests, and short ones as soon as another is at work."""

    def __init__(self, long=LONG_TURN):
        self.long, self.lock = long, Lock()
        self.resting = self.restless = 0
        self.before = None              # the turn to go back to, while long ones are on
        self.set = 0.0                  # what the long one is known as: whoever changes it meanwhile is left alone

    @contextmanager
    def at_work(self, rests=False):
        self._count(rests, 1)
        try:
            yield
        finally:
            self._count(rests, -1)

    def _count(self, rests, by):
        with self.lock:
            if rests:
                self.resting += by
            else:
                self.restless += by
            long = bool(self.resting and not self.restless)
            if long and self.before is None:
                self.before = sys.getswitchinterval() + 5e-7        # it reads a hair low, and would creep to nothing
                sys.setswitchinterval(max(self.before, self.long))
                self.set = sys.getswitchinterval()
            elif not long and self.before is not None:
                if sys.getswitchinterval() == self.set:
                    sys.setswitchinterval(self.before)
                self.before = None


at_work = Turns().at_work


class _Caught:
    """Whatever goes wrong inside is logged and kept, so a started job always answers."""
    error = None

    def __enter__(self):
        return self

    def __exit__(self, _kind, error, _trace):
        if not isinstance(error, Exception):
            return False
        errlog.note()
        self.error = error
        return True


def start(callbacks, work, done, failed=None, *, dropped=None, rests=False):
    """Run `work()` now, then `done(what it returned)` or `failed(the error)` between two events.

    `work` must not touch a widget. `dropped(result)` clears up when the window closed meanwhile.
    `rests`: it calls `turns.rest` every few milliseconds, all the way through.
    Whether the answer is still wanted is for `done` to check (see forever_ui.jobs.Slot)."""
    job = partial(turns.resting, work) if rests else work

    def run():
        with at_work(rests), _Caught() as caught:
            result = job()
        if caught.error is None:
            callbacks.post(done, result, on_drop=dropped and (lambda: dropped(result)))
        elif failed:
            callbacks.post(failed, caught.error)
    Thread(target=run, daemon=True).start()
