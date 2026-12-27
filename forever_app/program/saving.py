"""Writing settings and plans, and the bar that offers another try when a write fails."""
from tkinter import ttk

from forever_app.program import errlog, ownfiles
from forever_app.window import theme


class Saving:
    """Own the writes that have not reached the disk. `close` ends the window."""

    def __init__(self, app, close):
        self.app = app
        # Pending values use disk keys (GUIDs), so F5 can relabel them safely.
        self.pending_writes = {}
        self.save_bar = ttk.Frame(app.root)
        self.save_warning = ttk.Label(self.save_bar, foreground=theme.BAD, padding=(12, 3))
        self.save_warning.pack(side="left")
        self.discard_button = ttk.Button(self.save_bar, text="Discard and close",
                                         command=lambda: close(discard=True))
        self.retry_button = ttk.Button(self.save_bar, text="Retry save", command=self.retry_writes)
        self.retry_button.pack(side="right")

    def track_save(self, label, data, writer, ok):
        if ok is False:
            self.pending_writes[label] = (data, writer)
        else:
            self.pending_writes.pop(label, None)
        if self.pending_writes:
            self.save_warning.configure(text="Couldn’t save " + ", ".join(self.pending_writes) +
                                   ". Changes kept here. Retry before closing.")
            self.save_bar.pack(side="bottom", fill="x", before=self.app.layout.main_split)
        else:
            self.discard_button.pack_forget()
            self.save_bar.pack_forget()
        return ok is not False

    def persist(self, label, data, writer):
        try:
            result = writer(data)
        except OSError:
            errlog.note()
            result = False
        return self.track_save(label, data, writer, result)

    def retry_writes(self, *, closing=False):
        for label, (data, writer) in list(self.pending_writes.items()):
            if closing and label == "dungeon notes":  # already flushed
                continue
            self.persist(label, data, writer)
        return not self.pending_writes

    @staticmethod
    def write_settings(data):
        return ownfiles.save_settings(data)

    def persist_settings(self):
        return self.persist("settings", self.app.settings, self.write_settings)
