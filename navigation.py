"""What happens when a tab is visited or a row is opened, and what an empty tab says."""
from functools import partial
import tkinter as tk
import webbrowser

from listkeys import holder
import theme
import weblinks


class Navigation:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

        self.visits = {}
        self.empty_checks = []
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed, add="+")
        self.empty_notes = {}
        self.EMPTY = {
            "professions": "No professions yet.\n\nThey come from Altoholic (or AltsForever or "
                           "Skillet). Log each character in and out once after installing it.",
            "recipes": "No recipes yet.\n\nOpen each profession window once in game "
                       "with the Forever Alt Status addon on (it's in the addon folder of "
                       "this download). Altoholic with Skillet works too.",
            "reputation": "No reputations yet.\n\nThey come from Altoholic (or AltsForever). "
                          "Log each character in and out once after installing it.",
            "skills": "No weapon skills yet.\n\nThey come from the Forever Alt Status "
                      "addon (in the addon folder of this download). Log each character "
                      "in and out once after installing it.",
            "bags": "No bags yet.\n\nThey come from Altoholic (or Baganator). Log each "
                    "character in and out once after installing it.",
            "items": "No items yet.\n\nBags, bank and mail come from Altoholic (or Baganator). "
                     "Log each character in and out once after installing it.",
            "market": "No auction prices yet.\n\nThey come from Auctionator. Do a full scan "
                      "at the auction house, then log out or /reload.",
        }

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

    def show_empty(self, widget, key):
        """Lay a note over widget (key into EMPTY), or take it away (None)."""
        note = self.empty_notes.get(widget)
        if key is None:
            if note is not None:
                note.place_forget()
            return
        if note is None:
            note = tk.Label(widget, bg=theme.PANEL, fg=theme.DIM, justify="center",
                            font=theme.font(0, False, True), padx=18, pady=14)
            self.empty_notes[widget] = note
        note.configure(text=self.EMPTY[key] + "\n\nHelp > Setup check shows what was found.",
                       wraplength=self.app.layout.px(420))
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()
