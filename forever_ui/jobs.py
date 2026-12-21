"""Window-scoped scheduling primitives. No widgets or business policy."""
from collections import deque
from threading import Lock, get_ident


class Slot:
    """Only the current request can finish. All changes happen on the UI thread."""

    def __init__(self):
        self.owner = None

    def start(self, request):
        self.owner = request

    def finish(self, request):
        if self.owner is not request:
            return False
        self.owner = None
        return True

    def clear(self):
        self.owner = None


class Mailbox:
    """Producers enqueue only. Drain a bounded batch per visit to the event loop."""

    def __init__(self):
        self._thread = get_ident()
        self._lock = Lock()
        self._messages = deque()
        self._closed = False

    def post(self, handler, *args, on_drop=None):
        with self._lock:
            if not self._closed:
                self._messages.append((handler, args, on_drop))
                return
        if on_drop:
            on_drop()

    def drain(self, limit=64):
        if get_ident() != self._thread:
            raise RuntimeError("Only the window thread can drain messages")
        for _ in range(limit):
            with self._lock:
                if not self._messages:
                    break
                handler, args, _ = self._messages.popleft()
            handler(*args)

    def close(self):
        with self._lock:
            self._closed = True
            remaining, self._messages = self._messages, deque()
        for _, _, on_drop in remaining:
            if on_drop:
                on_drop()
