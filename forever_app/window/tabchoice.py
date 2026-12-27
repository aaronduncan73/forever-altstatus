"""Which tabs there are. One that somebody doesn't use can be hidden, and a link or the search still opens it."""
from functools import partial
import tkinter as tk

from forever_app.window import widgets

HIDDEN = "hidden_tabs"          # settings: their names
ALWAYS = "Characters"


class TabChoice:
    """`notebook` is the window's own, with every tab in it. One that is opened although it is hidden (ttk shows it
    then) stays until another tab is opened."""

    def __init__(self, app, notebook):
        self.app, self.notebook = app, notebook
        self.names = [name for page in notebook.tabs() if (name := notebook.tab(page, "text")) != ALWAYS]
        self.ticks = {}             # name -> its tick in the menu
        self.app.commands.add("tabs", "Show or hide tabs", self.choose, aliases=("hidden tabs", "hide a tab"))
        notebook.bind("<<NotebookTabChanged>>", self.tidy, add="+")
        notebook.bind("<Button-3>", self.clicked, add="+")

    def hidden(self):
        kept = self.app.settings.get(HIDDEN)
        return [name for name in self.names if name in kept] if isinstance(kept, list) else []

    def tidy(self, _event=None):
        """Every tab as chosen, but for the one in view."""
        hidden, book, changed = self.hidden(), self.notebook, False
        for page in book.tabs():
            state = "hidden" if book.tab(page, "text") in hidden and page != book.select() else "normal"
            if str(book.tab(page, "state")) != state:
                book.tab(page, state=state)
                changed = True
        if changed:
            self.app.layout.fit_tabs(book)

    # ---- Choosing --------------------------------------------------------------------
    def fill(self, menu):
        """A tick for each tab that can be hidden, as things are when the menu opens."""
        menu.delete(0, "end")
        hidden = self.hidden()
        self.ticks = {name: tk.BooleanVar(menu, value=name not in hidden) for name in self.names}
        for name, tick in self.ticks.items():
            menu.add_checkbutton(label=name, variable=tick, command=partial(self.chosen, name, tick))
        return menu

    def chosen(self, name, tick):
        if tick.get():
            self.keep(set(self.hidden()) - {name})
        else:
            self.hide(name)

    def hide(self, name):
        self.keep({*self.hidden(), name})
        if self.notebook.tab(self.notebook.select(), "text") == name:
            self.notebook.select(0)
        self.app.say("%s is hidden. View > Tabs brings it back. Links and the search still open it." % name)

    def keep(self, hidden):
        self.app.settings[HIDDEN] = [name for name in self.names if name in hidden]
        self.app.saving.persist_settings()
        self.tidy()

    def clicked(self, event):
        """Right-click on a tab."""
        try:
            name = self.notebook.tab("@%d,%d" % (event.x, event.y), "text")
        except tk.TclError:                 # beside the tabs, or below them
            return
        menu = widgets.fresh_menu(self.notebook)
        if name != ALWAYS:
            menu.add_command(label="Hide %s" % name, command=partial(self.hide, name))
            menu.add_separator()
        menu.add_cascade(label="Tabs", menu=self.fill(tk.Menu(menu, tearoff=False)))
        widgets.show_menu(menu, event.x_root, event.y_root)

    def choose(self):
        """From the search: the ticks, under the tabs."""
        book = self.notebook
        widgets.show_menu(self.fill(widgets.fresh_menu(book)), book.winfo_rootx() + 20, book.winfo_rooty() + 40)
