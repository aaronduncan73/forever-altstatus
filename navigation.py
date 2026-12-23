"""Navigation controls and actions for one Forever Alt Status window."""
import theme
import tkinter as tk


class Navigation:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

        self.visits = {}
        self.empty_checks = []
        self.app.go_to = self.go_to
        self.app.mark_empty_tabs = self.mark_empty_tabs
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
        self.app.choose_character(who)
        if self.notebook.select() == str(frame):
            self.on_tab_changed()
        else:
            self.notebook.select(frame)

    def on_tab_changed(self, _event=None):
        tab = self.notebook.select()
        if self.app.nav.get("alert_tab") and self.app.nav["alert_tab"][0] != tab:
            self.app.clear_alert_return()
        visit = self.visits.get(tab)
        if visit:
            visit(self.app.current_character())

    def on_click(self, table, show, *, new_trail=True):
        """Clicking a row (or moving onto one with the arrow keys while the
        panel is open) starts a new trail unless the selection stays in the tab."""
        tree = table.tree

        def clicked(event):
            if tree.identify_region(event.x, event.y) not in ("cell", "tree"):
                return
            iid = tree.identify_row(event.y)
            if iid:
                if new_trail:
                    self.app.nav["stack"].clear()
                show(iid)

        def keyed(_event):
            iid = tree.focus()
            if iid and self.app.nav["open"]:
                if new_trail:
                    self.app.nav["stack"].clear()
                show(iid)
        tree.bind("<ButtonRelease-1>", clicked, add="+")
        for key in ("<KeyRelease-Up>", "<KeyRelease-Down>", "<KeyRelease-Prior>",
                    "<KeyRelease-Next>"):
            tree.bind(key, keyed, add="+")

    def wowhead_link(self, page, value):
        def go():
            import webbrowser
            webbrowser.open(page % value)
        return go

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
                       wraplength=self.app.px(420))
        note.place(relx=0.5, rely=0.3, anchor="n")
        note.lift()


def follow_character(nav, who, text, open_next, open_character):
    """Replace only a visible character-dependent page, preserving prior history."""
    stack = nav["stack"]
    if not nav["open"] or not stack:
        return
    key = stack[-1][0]
    if key[0] not in ("next", "char") or key[1] == who:
        return
    log = key[0] == "char" and "quest_log" in text.mark_names() and (
        nav.get("show_log", False) or
        text.compare("@0,0", ">=", "quest_log") or
        (text.yview()[0] > 0 and text.dlineinfo("quest_log") is not None))
    stack.pop()
    if stack and stack[-1][0] == (key[0], who):
        stack.pop()  # Repaint even if the entry below already points there.
    if key[0] == "next":
        open_next(who)
    else:
        open_character(who, show_log=log)
