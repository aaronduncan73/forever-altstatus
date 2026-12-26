"""Saving up: gold a character puts by for something, how far along it is and how long the rest should take."""
from functools import partial
from tkinter import simpledialog

import altdata
from forever_altstatus import savings, todo
from forever_altstatus.market import watch
from forever_altstatus.savings import Goal
from forever_altstatus.wording import plural
import heldgear

SETTING = "savings"


class SavingUp:
    """Own the saved goals and their page. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.app.commands.add("savings", "Saving up", self.open, aliases=("gold goal", "save gold", "mount", "savings"))

    def goals(self):
        """[(character, Goal)] for those shown."""
        found = [(self.app.who.owner_of(g.owner), g) for g in savings.read(self.app.settings.get(SETTING))]
        return [(who, g) for who, g in found if who in self.app.who.visible()]

    def money(self, who):
        """(their own copper, with what the others could send)"""
        return self.app.by_name[who]["copper"] or 0, heldgear.purse(self.app, who)

    def tasks(self, names):
        out = []
        for who, goal in self.goals():
            own, together = self.money(who)
            if who in names and together >= goal.price:
                out.append(todo.Task(todo.SAVED, who, "Pay for %s: %s is there" % (goal.what, altdata.coin(goal.price)),
                                     "They have it all" if own >= goal.price else "They have %s, and the others can send the rest" %
                                     altdata.coin(own), ("call", self.open), about=goal.what, style="gain"))
        return out

    # ---- The page ---------------------------------------------------------------------
    def open(self):
        panel = self.app.panel
        text = panel.detail_window(("savings",), "Saving up", self.open, refresh=True)
        if text is None:
            return
        parts = [("Saving up\n", "head"),
                 ("Gold to put by for something, such as a mount or a recipe. The to-do list says when there is enough.\n", "directions")]
        records = self.tab.progress.stored()
        for who, goal in self.goals():
            self.lines(parts, who, goal, savings.pace(records.get(self.app.who.char_key(who), [])))
        who = panel.detail_who()
        if who:
            parts += [("\n", ""), ("Save up for something with %s…" % who, "link", ("call", partial(self.ask, who))), ("\n", "")]
        parts.append(("\nThe time left is a guess from the gold a character gained over the last two weeks of logouts. "
                      "Gold sent between your characters counts too.\n", "dim"))
        panel.rich_text(text, parts)

    def lines(self, parts, who, goal, per_day):
        own, together = self.money(who)
        parts += [("\n%s  " % goal.what, "sub"), (who, "", ("char", who)), ("\n", ""),
                  (savings.bar(own / goal.price), "gain"), ("  %d%%\n" % min(100, 100 * own // goal.price), ""),
                  ("%s of %s" % (altdata.coin(own), altdata.coin(goal.price)), "gain" if own >= goal.price else "")]
        if own < goal.price:
            parts.append((", %s to go" % altdata.coin(goal.price - own), ""))
            if together > own:
                parts.append(("  ·  with everyone's gold %s" % altdata.coin(together), "gain" if together >= goal.price else "dim"))
            days = savings.days_left(goal.price - own, per_day)
            if days:
                parts.append(("\nAbout %s at %s a day" % (plural(days, "day"), altdata.coin(round(per_day))), "dim"))
        parts += [("\n", ""), ("Change it", "link", ("call", partial(self.ask, who, goal))), ("   ·   ", "dim"),
                  ("Remove it", "link", ("call", partial(self.remove, goal))), ("\n", "")]

    def ask(self, who, before=None):
        """How much and what for, in one line."""
        said = simpledialog.askstring(
            "Saving up", "What is %s saving for, and how much does it cost? For example: 90g for a mount" % who,
            initialvalue="%s for %s" % (altdata.coin(before.price), before.what) if before else "", parent=self.app.root)
        if not said:
            return
        amount, _, what = said.partition(" for ")
        price, what = watch.copper(amount), " ".join(what.split())[:savings.LONGEST]
        if not price or not what:
            self.app.say("Write it like: 90g for a mount.")
            return
        goals = savings.read(self.app.settings.get(SETTING))
        self.keep(savings.changed(goals, Goal(self.app.who.char_key(who), price, what), before))

    def remove(self, goal):
        self.keep([g for g in savings.read(self.app.settings.get(SETTING)) if g != goal])

    def keep(self, goals):
        self.app.settings[SETTING] = savings.written(goals)
        self.app.saving.persist_settings()
        self.tab.fill_characters()
        self.open()
