"""What happens when a tab is visited or a row is opened."""
from functools import partial
import webbrowser

from forever_app.window.emptypages import EmptyPages
from forever_app.window.listkeys import holder
from forever_app.online import weblinks


class Navigation:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

        self.visits = {}
        self.empty_checks = []
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed, add="+")
        self.notes = EmptyPages(app)
        self.show_empty = self.notes.show

    def visit(self, page, callback):
        self.visits[str(page)] = callback

    def empty(self, check):
        self.empty_checks.append(check)

    def mark_empty_tabs(self):
        for check in self.empty_checks:
            check(self.show_empty)

    def go_to(self, frame, who):
        """Show `who` on a character-aware tab."""
        self.app.who.choose_character(who)
        if self.notebook.select() == str(frame):
            self.on_tab_changed()
        else:
            self.notebook.select(frame)

    def on_tab_changed(self, _event=None):
        tab = self.notebook.select()
        if self.app.panel.nav.get("alert_tab") and self.app.panel.nav["alert_tab"][0] != tab:
            self.app.panel.clear_alert_return()
        at = holder(self.app.root)
        if at is not None and not at.winfo_viewable():      # the keyboard would be on a page out of sight
            self.notebook.focus_set()
        visit = self.visits.get(tab)
        if visit:
            visit(self.app.who.picked())

    def on_click(self, table, show, *, new_trail=True):
        """A click on a row shows what it is about. So do Enter, and an arrow key while the panel is open. It starts
        a new trail unless the selection stays in the tab."""
        tree = table.tree

        def opened(iid):
            if iid:
                if new_trail:
                    self.app.panel.nav["stack"].clear()
                show(iid)

        def clicked(event):
            if tree.identify_region(event.x, event.y) in ("cell", "tree"):
                opened(tree.identify_row(event.y))
        tree.bind("<ButtonRelease-1>", clicked, add="+")
        for key in ("Up", "Down", "Prior", "Next"):
            tree.bind("<KeyRelease-%s>" % key, lambda _e: self.app.panel.nav["open"] and opened(tree.focus()), add="+")
        if new_trail:
            self.on_enter(table, opened)
        else:
            table.keyboard.open = opened

    def on_enter(self, table, show):
        """Enter opens the row's page. With that page on show already, the keyboard goes into it."""
        def entered(iid):
            panel = self.app.panel
            before = panel.showing()
            show(iid)
            if before and panel.showing() == before:
                panel.enter()
        table.keyboard.open = entered

    def wowhead_link(self, page, value):
        return lambda: webbrowser.open(page % value)

    def item_menu(self, item):
        return [("Item details", partial(self.app.panel.open_item, item)),
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_ITEM_PAGE, item))]

    def quest_menu(self, quest):
        return [("Quest details", partial(self.app.panel.open_quest, quest)),
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_QUEST_PAGE, quest))]
