"""What the window shows before there is anything to show: that your characters are being read."""
import _tkinter
from functools import partial
from tkinter import ttk

from forever_app.program import background
from forever_app.saved.snapshot import Callbacks
from forever_app.window import widgets

SLOW = 3000                 # ms until it says what may be holding it up
DONE = "altstatus_read"     # a Tcl variable
DRAWING = _tkinter.WINDOW_EVENTS | _tkinter.IDLE_EVENTS | _tkinter.DONT_WAIT


class LoadingView(ttk.Frame):
    """Fills the window until the pages are there."""

    def __init__(self, root):
        super().__init__(root)
        words = ttk.Frame(self)
        words.place(relx=.5, rely=.45, anchor="center")
        ttk.Label(words, text="Reading your characters…", style="Title.TLabel").pack()
        self.reason = ttk.Label(words, style="Dim.TLabel")
        self.reason.pack(pady=(8, 0))
        self.place(relwidth=1, relheight=1)

    def wait(self, work):
        """What `work()` returns, while the window can be moved and closed. None when it was closed."""
        answer = {}
        callbacks = Callbacks(self)
        callbacks.on_close(partial(self.setvar, DONE))

        def came(kind, value):
            answer[kind] = value
            callbacks.close()
        background.start(callbacks, work, partial(came, "found"), partial(came, "failed"))
        callbacks.poll()
        callbacks.after(SLOW, self.explain)
        while not callbacks.closed:         # a quick reader may have answered already
            self.wait_variable(DONE)
        if "failed" in answer:
            raise answer["failed"]
        return answer.get("found")

    def make_way(self):
        """Draw the pages before any timer runs, because the first ones are busy for a second. Then go."""
        self.update_idletasks()
        while self.tk.dooneevent(DRAWING):
            pass
        if widgets.is_open(self):           # the window may just have been closed
            self.destroy()

    def explain(self):
        self.reason.configure(text="The game may still be saving them. This goes on by itself.")
