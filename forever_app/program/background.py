"""Work that would hold up the window: done on a thread of its own, answered on the window's."""
from threading import Thread

from forever_app.program import errlog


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


def start(callbacks, work, done, failed=None, *, dropped=None):
    """Run `work()` now, then `done(what it returned)` or `failed(the error)` between two events.

    `work` must not touch a widget. `dropped(result)` clears up when the window closed meanwhile.
    Whether the answer is still wanted is for `done` to check (see forever_ui.jobs.Slot)."""
    def run():
        with _Caught() as caught:
            result = work()
        if caught.error is None:
            callbacks.post(done, result, on_drop=dropped and (lambda: dropped(result)))
        elif failed:
            callbacks.post(failed, caught.error)
    Thread(target=run, daemon=True).start()
