"""The first time on a tab, one line at its top says what the tab is for. Closed once, it stays closed."""
from functools import partial
from tkinter import ttk

from forever_app.help import helptopics
from forever_app.window import tabchoice, theme

CLOSED = "tab_notes_closed"         # in the settings: the tabs whose line was closed


class TabNotes:
    def __init__(self, app, notebook):
        self.app, self.notebook = app, notebook
        self.bars = {}
        notebook.bind("<<NotebookTabChanged>>", self.show, add="+")

    def closed(self):
        kept = self.app.settings.get(CLOSED)
        return kept if isinstance(kept, list) else []

    def show(self, _event=None):
        """Give the tab on show its line, unless it was closed before."""
        frame = self.notebook.nametowidget(self.notebook.select())
        tab = self.notebook.tab(frame, "text")
        if tab in self.bars or tab in self.closed():
            return
        bar = self.bars[tab] = ttk.Frame(frame, padding=(8, 5))
        ttk.Button(bar, text="Got it", width=0, command=partial(self.close, tab)).pack(side="right", padx=(10, 0))
        if tab != tabchoice.ALWAYS:
            ttk.Button(bar, text="Hide this tab", width=0, command=partial(self.hide, tab)).pack(side="right", padx=(10, 0))
        words = ttk.Label(bar, text=helptopics.VISITS[tab] + " Press F1 for what you can do here.", anchor="w", justify="left")
        words.pack(side="left", fill="x", expand=True)
        words.bind("<Configure>", lambda e: words.configure(wraplength=max(200, e.width - theme.dense(8))))
        there = frame.pack_slaves()
        bar.pack(side="top", fill="x", **({"before": there[0]} if there else {}))

    def close(self, tab):
        self.bars.pop(tab).destroy()
        self.app.settings[CLOSED] = sorted({*self.closed(), tab})
        self.app.saving.persist_settings()

    def hide(self, tab):
        """Its line says what it is for, and not everybody has a use for that."""
        self.close(tab)
        self.app.tab_choice.hide(tab)

    def bring_back(self):
        """Settings: show every tab's line again."""
        self.app.settings.pop(CLOSED, None)
        self.app.saving.persist_settings()
        self.show()
