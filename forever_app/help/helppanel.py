"""Help for the page that is showing, in the details panel."""
from functools import partial
from operator import attrgetter
import tkinter as tk
from tkinter import ttk

from forever_app.help import buttontips, helptopics
from forever_app.panel import panelpages
from forever_app.window import search as finder, theme, widgets

KEY = ("help",)


class Pointer:
    """A gold outline around a control for a moment, to show where it is."""

    def __init__(self, root, callbacks):
        self.root, self.callbacks = root, callbacks
        self.sides = [tk.Frame(root, bg=theme.GOLD) for _ in range(4)]

    def show(self, widget):
        x, y = widget.winfo_rootx() - self.root.winfo_rootx(), widget.winfo_rooty() - self.root.winfo_rooty()
        wide, high, edge = widget.winfo_width(), widget.winfo_height(), theme.dense(3)
        for side, box in zip(self.sides, ((x - edge, y - edge, wide + 2 * edge, edge), (x - edge, y + high, wide + 2 * edge, edge),
                                          (x - edge, y, edge, high), (x + wide, y, edge, high))):
            side.place(x=box[0], y=box[1], width=box[2], height=box[3])
            side.lift()
        self.callbacks.after(3000, self.hide, name="help-pointer")

    def hide(self):
        for side in self.sides:
            side.place_forget()


class HelpPanel:
    """Follows the tab and page on show for as long as it is open."""

    def __init__(self, app, window):
        self.app, self.window = app, window
        self.texts = {}             # tab frame -> [(section, paragraph)], the long description
        self.more = False           # "More about this tab" is open
        self.shown = None           # (tab, page) in the panel now
        self.buttons = []
        self.pointer = Pointer(app.root, app.callbacks)
        app.help = self

    def add(self, frame, section, text):
        self.texts.setdefault(str(frame), []).append((section, text))

    def follow(self):
        """Call once the tabs exist."""
        window = self.window
        for book in (window.notebook, window.dungeons.dj_pages):
            book.bind("<<NotebookTabChanged>>", self.moved, add="+")
        window.market.market_view.trace_add("write", self.moved)

    # ---- What is showing ---------------------------------------------------------
    def where(self):
        """(tab, page) on show. The page is "" on a tab that has only one."""
        window = self.window
        tab = window.notebook.tab(window.notebook.select(), "text")
        if tab in ("Dungeons", "Raids"):
            return tab, window.dungeons.dj_pages.tab(window.dungeons.dj_pages.select(), "text")
        return tab, window.market.market_view.get() if tab == "Market" else ""

    def is_open(self):
        nav = self.app.panel.nav
        return bool(nav["open"] and nav["stack"] and nav["stack"][-1][0] == KEY)

    def moved(self, *_):
        self.app.callbacks.after_idle(self.refresh, name="help-follow")

    def refresh(self):
        if self.is_open() and self.where() != self.shown:
            self.pointer.hide()
            self.open()

    # ---- The panel ---------------------------------------------------------------
    def toggle(self):
        if self.is_open():
            self.app.panel.close_drawer()
            return
        self.more = False
        self.open()
        self.buttons[0].focus_set()

    def open(self):
        inside = self.app.root.focus_get() in self.buttons
        text = self.app.panel.detail_window(KEY, "Help", self.open, refresh=True, after=panelpages.in_place)
        self.window.details.clear_atlas()
        self.shown = tab, page = self.where()
        topic = helptopics.find(tab, page)
        text.tag_configure("help", lmargin1=0, lmargin2=0, spacing3=theme.dense(8))
        text.tag_configure("help_note", lmargin1=theme.dense(4), lmargin2=theme.dense(4), spacing1=theme.dense(2),
                           spacing3=theme.dense(10), foreground=theme.DIM)
        text.tag_configure("help_key", tabs=(self.app.layout.px(110),), lmargin2=self.app.layout.px(110))
        title = tab if not page or topic is not helptopics.TOPICS[tab].get(page) else "%s  ›  %s" % (tab, page)
        self.app.panel.rich_text(text, [(title + "\n", "head"), (topic.about + "\n", "help"), ("What you can do here\n", "sub")])
        text.configure(state="normal")
        self.buttons = [self.task(text, *task) for task in topic.tasks]
        self.app.panel.keep_widgets(self.buttons)
        self.links(text)
        text.configure(state="disabled")
        text.yview_moveto(0)
        if inside:
            self.buttons[0].focus_set()

    def task(self, text, label, kind, target, note):
        run = partial(self.run, kind, target, note)
        if target in helptopics.MAPS:
            button = widgets.map_button(text, label, run, width=0)
        else:
            button = ttk.Button(text, text=label, command=run, width=0)
        self.place(text, button)
        text.insert("end", "\n" + note + "\n", "help_note")
        return button

    def place(self, text, button):
        """Put a button in the text. Enter presses it, Tab brings it into view and the wheel still scrolls."""
        button.bind("<Return>", lambda _e: button.invoke())
        button.bind("<FocusIn>", lambda _e: text.see(button))
        button.bind("<MouseWheel>", lambda e: text.yview_scroll(-2 if e.delta > 0 else 2, "units"))
        text.window_create("end", window=button)

    def links(self, text):
        """The long description, the keys and the setup check, behind buttons the keyboard can reach."""
        def button(label, command):
            made = ttk.Button(text, text=label, command=command, width=0)
            self.app.panel.keep_widget(made)
            self.buttons.append(made)
            self.place(text, made)
            text.insert("end", "\n", "help_note")
            return made

        text.insert("end", "\n")
        self.more_button = button(("Less" if self.more else "More") + " about this tab", self.toggle_more)
        if self.more:
            parts = self.texts.get(self.window.notebook.select(), ())
            for section, paragraph in sorted(parts, key=lambda part: part[0] != self.shown[1]):     # this page first
                text.insert("end", (section or self.shown[0]) + "\n", "sub")
                text.insert("end", paragraph + "\n", "help")
        text.insert("end", "\nNot sure what something is?\n", "sub")
        button("What's this?", self.window.ask.start)
        text.insert("end", "\nKeys\n", "sub")
        for key, what in helptopics.KEYS:
            text.insert("end", "%s\t%s\n" % (key, what), "help_key")
        text.insert("end", "\nSomething missing or empty?\n", "sub")
        button("Open Setup check", partial(self.app.commands.run, "setup"))

    def toggle_more(self):
        text = self.window.details.drawer_text
        top = text.yview()[0]
        self.more = not self.more
        self.open()
        text.update_idletasks()
        text.yview_moveto(top)
        self.more_button.focus_set()

    # ---- From Search -------------------------------------------------------------
    def matches(self, query):
        """What Search says under Help: [(label, note, action)]."""
        tasks = helptopics.tasks()
        entries = [(i, task[0]) for i, (_tab, _page, task) in enumerate(tasks)]
        found = finder.rank(query, entries, 8)
        found += [r for r in finder.rank(query, [(i, "%s %s %s %s" % (tab, page, task[0], task[3]))
                                                 for i, (tab, page, task) in enumerate(tasks)], 8)
                  if r[0] not in {f[0] for f in found}]
        out = []
        for i, _text in found[:8]:
            tab, page, (label, kind, target, note) = tasks[i]
            place = tab if not page else "%s › %s" % (tab, page)
            out.append((label, "%s. %s" % (place, note), partial(self.do_there, tab, page, kind, target, note)))
        labels = {label for label, _note, _action in out}
        said = finder.rank(query, [(name, name) for name in buttontips.TIPS if name not in labels], 10)
        return out, [(name, buttontips.TIPS[name]) for name, _text in said]

    def do_there(self, tab, page, kind, target, note):
        """Go to the page a task belongs to, then do it."""
        self.app.commands.run("tab:" + tab)
        if page:
            self.run("view" if tab == "Market" else "page", page)
        self.app.root.update_idletasks()
        self.app.callbacks.after(60, partial(self.run, kind, target, note), name="help-from-search")

    # ---- Doing it ----------------------------------------------------------------
    def run(self, kind, target, note=""):
        self.pointer.hide()
        window = self.window
        if kind == "do":
            action = self.app.commands.actions[target]
            if action.enabled():
                action.handler()
            else:
                self.app.say("Choose a character first.")
        elif kind == "call":
            attrgetter(target)(window)()
        elif kind == "page":
            window.dungeons.index.dungeon_tab_shown()       # Raids calls the first page Readiness
            pages = window.dungeons.dj_pages
            pages.select(next(t for t in pages.tabs() if pages.tab(t, "text") == target))
        elif kind == "view":
            window.notebook.select(window.market.market_frame)
            window.market.market_view.set(target)
            window.market.market_box.event_generate("<<ComboboxSelected>>")
        else:
            self.point(attrgetter(target)(window), note)

    def point(self, widget, note):
        self.app.root.update_idletasks()
        if not widget.winfo_viewable():
            self.app.say("There is nothing to show there at the moment. " + note)
            return
        self.pointer.show(widget)
        widget.focus_set()
