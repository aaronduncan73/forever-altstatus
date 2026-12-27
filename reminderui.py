"""Reminders you write yourself, in the to-do list on the Characters tab."""
import datetime as dt
from functools import partial
from tkinter import simpledialog

from forever_altstatus import todo

SAVED = "reminders"                                 # setting


class Reminders:
    """Own the saved reminders. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.app.commands.add("reminder", "Add a reminder", self.ask, aliases=("note", "remember", "to do"))

    def tasks(self, names):
        out = []
        self.done_in_the_game()
        for n, r in enumerate(todo.reminders(self.app.settings.get(SAVED))):
            who = self.app.who.owner_of(r["char"])
            if who in names:
                out.append(todo.Task(todo.NOTE, who, r["text"], "Your reminder" + self.since(r), pressing=n, about=r["text"], style="warn"))
        return out

    @staticmethod
    def since(reminder):
        try:
            return ", added " + dt.date.fromisoformat(reminder.get("added") or "").strftime("%d %b")
        except (TypeError, ValueError):
            return ""

    def done_in_the_game(self):
        """What was ticked off on /fas is done here too."""
        saved, ticks = todo.reminders(self.app.settings.get(SAVED)), self.app.loaded.get("ticked", {})
        left = [r for r in saved if not todo.ticked_off(r, ticks.get(self.app.who.owner_of(r["char"]), {}))]
        if len(left) < len(saved):
            self.app.settings[SAVED] = left
            self.app.saving.persist_settings()

    def ask(self, who=None, before=""):
        """Ask for the words. `before` is the reminder being changed."""
        who = who or self.app.who.picked() or self.app.who.current_character()
        if not who:
            return
        text = simpledialog.askstring("Reminder for " + who, "What should %s do? It stays on the to-do list until you mark it done." % who,
                                      initialvalue=before, parent=self.app.root)
        if text and text.strip():
            owner = self.app.who.char_key(who)
            kept = todo.forget(self.app.settings.get(SAVED), owner, before)
            self.keep(todo.remind(kept, owner, text, dt.datetime.now()))

    def done(self, task):
        self.keep(todo.forget(self.app.settings.get(SAVED), self.app.who.char_key(task.who), task.about))
        self.app.say("Done: %s." % task.about.rstrip("."))

    def keep(self, reminders):
        self.app.settings[SAVED] = reminders
        self.app.saving.persist_settings()
        self.tab.fill_characters()

    def entries(self, task):
        """The menu's lines for one of them."""
        return [("Done", partial(self.done, task)), ("Change it", partial(self.ask, task.who, task.about))]
