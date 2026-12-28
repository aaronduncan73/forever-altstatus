"""When each tab is drawn again: the one in view at once, the others as they are opened or, one by one, in spare moments."""

from forever_app.program import background

PAUSE = 40          # milliseconds between two hidden tabs, so that a click or a key is answered in between


class TabFills:
    """Every tab's own way of drawing itself, and which tabs still show what was read before."""

    def __init__(self, app, notebook):
        self.app, self.notebook = app, notebook
        self.fills = {}                 # page -> what draws it. Two pages can share one.
        self.when_opened = []           # those that only draw what is in view
        self.waiting = []
        self.held = False               # while something they all need is read
        notebook.opened = self.catch_up
        # The first of the tab's callbacks, so that none of the others finds an old page.
        notebook.bind("<<NotebookTabChanged>>", self.catch_up)

    def add(self, page, fill, *, ahead=True):
        """`ahead`: draw it before it is opened. Not for one that takes long, or that starts a search."""
        self.fills[str(page)] = fill
        if not ahead:
            self.when_opened.append(fill)

    def again(self, *pages):
        """These tabs show something that is out of date. All of them do when none is named."""
        fills = [self.fills[str(page)] for page in pages] or self.fills.values()
        self.waiting = list(dict.fromkeys([*self.waiting, *fills]))
        self.app.callbacks.after(PAUSE, self.next, name="tab-fills")
        self.catch_up()

    def catch_up(self, _event=None):
        """The page in view must not show what is out of date."""
        fill = self.fills.get(self.notebook.select())
        if fill and fill in self.waiting:
            self.waiting.remove(fill)
            fill()

    def after(self, work):
        """Do this on another thread first, and only then draw the hidden tabs, which would stop the window to do it."""
        self.held = True
        background.start(self.app.callbacks, work, self.go_on, self.go_on)

    def go_on(self, _answer):
        self.held = False
        self.app.callbacks.after(PAUSE, self.next, name="tab-fills")

    def next(self):
        """Draw one hidden tab, and the next one a little later."""
        if self.held:
            return
        fill = next((fill for fill in self.waiting if fill not in self.when_opened), None)
        if fill:
            self.app.callbacks.after(PAUSE, self.next, name="tab-fills")
            self.waiting.remove(fill)
            fill()
