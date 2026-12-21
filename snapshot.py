"""Per-window lifetime of saved data, derived caches and Tk timers."""


from copy import copy

from forever_ui.jobs import Mailbox


def worker_view(source):
    """Share immutable metadata, isolate planner scratch fields and Questie caches."""
    view = copy(source)
    db = getattr(source, "db", None)
    if db is not None:
        view.db = copy(db)
        for name in ("_items", "_quests", "_factions", "_starters"):
            cache = getattr(db, name, None)
            if isinstance(cache, dict):
                setattr(view.db, name, cache.copy())
    return view


class Snapshot:
    def __init__(self, data):
        self.data = data
        self.epoch = 0
        self._resets = []
        self._view_resets = []
        self._refills = {}

    def register_cache(self, cache, *, view=False):
        self.on_reset(cache.clear, view=view)

    def on_reset(self, reset, *, view=False):
        # A changed character filter also invalidates roster-dependent caches.
        (self._view_resets if view else self._resets).append(reset)

    def publish(self, data):
        """Only called on Tk's thread, after a successful load."""
        self.data = data
        self.epoch += 1
        for reset in self._resets + self._view_resets:
            reset()

    def register_tab(self, name, refill):
        self._refills[name] = refill

    def refill(self, *, published=False):
        if not published:
            for reset in self._view_resets:
                reset()
        for fill in self._refills.values():
            fill()

    def guard(self, handler):
        """Capture the generation before starting a worker, not on completion."""
        epoch = self.epoch

        def current(*args):
            if epoch == self.epoch:
                return handler(*args)
        return current


class Callbacks:
    """Own one window's pending after and idle jobs, including named timers."""
    def __init__(self, root):
        self.root = root
        self.mailbox = Mailbox()
        self.post = self.mailbox.post
        self._jobs = set()
        self._named = {}
        self._cleanup = []
        self.closed = False
        root.bind("<Destroy>", self._destroyed, add="+")

    def poll(self):
        try:
            self.mailbox.drain()
        finally:
            self.after(20, self.poll, name="worker-messages")

    def _destroyed(self, event):
        if event.widget is self.root:
            self.close()

    def after(self, delay, handler, *args, name=None):
        if self.closed:
            return None
        if name is not None:
            self.cancel(name)
        job = None
        ran = False

        def invoke():
            nonlocal ran
            ran = True
            self._jobs.discard(job)
            if name is not None and self._named.get(name) == job:
                self._named.pop(name, None)
            if not self.closed:
                return handler(*args)

        from tkinter import TclError
        try:
            job = self.root.after(delay, invoke)
        except (RuntimeError, TclError):
            if not self.closed:
                raise
            return None
        if not ran and not self.closed:
            self._jobs.add(job)
            if name is not None:
                self._named[name] = job
        return job

    def after_idle(self, handler, *args, name=None):
        return self.after("idle", handler, *args, name=name)

    def cancel(self, name):
        self.after_cancel(self._named.pop(name, None))

    def after_cancel(self, job):
        if job in self._jobs:
            self._jobs.remove(job)
            for key, value in tuple(self._named.items()):
                if value == job:
                    del self._named[key]
            self.root.after_cancel(job)

    def on_close(self, callback):
        self._cleanup.append(callback)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.mailbox.close()
        for job in tuple(self._jobs):
            self.after_cancel(job)
        for release in self._cleanup:
            release()
        self._cleanup.clear()
