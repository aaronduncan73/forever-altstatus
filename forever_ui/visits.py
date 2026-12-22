"""One opening of a map or drawer page, and everything that must stop with it."""
from threading import Event


class Visit:
    """Every opening is a new visit, even when Back shows the same place again.

    `active` belongs to the window thread. `ended` can also be read by a worker.
    """

    def __init__(self, current=None, subject=None):
        self.subject = subject
        self._current = current
        self._ended = Event()
        self._cleanup = []

    @property
    def ended(self):
        return self._ended.is_set()

    def active(self):
        return not self.ended and (self._current is None or bool(self._current()))

    def on_end(self, release):
        if self.ended:
            release()
        else:
            self._cleanup.append(release)

    def end(self):
        if self.ended:
            return
        self._ended.set()
        cleanup, self._cleanup = self._cleanup, []
        for release in cleanup:
            release()


class Visits:
    """The current visit to one place on screen. Starting another ends it."""

    def __init__(self):
        self.current = None

    def begin(self, current=None, subject=None):
        self.end()
        self.current = Visit(current, subject)
        return self.current

    def end(self):
        visit, self.current = self.current, None
        if visit is not None:
            visit.end()
