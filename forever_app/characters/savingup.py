"""Saving up: gold a character puts by for something, how far along it is and how long the rest should take."""
from functools import partial
from tkinter import simpledialog

from forever_app.saved import altdata
from forever_altstatus import savings, todo
from forever_altstatus.purses import Saving
from forever_altstatus.savings import Goal
from forever_altstatus.wording import plural

SETTING = "savings"


def line(who, goal):
    """The to-do list's line for a goal that can be paid for."""
    return todo.Task(todo.SAVED, who, "Pay for %s: %s is there" % (goal.what, altdata.coin(goal.price)), about=goal.what, style="gain")


class SavingUp:
    """Own the saved goals and their page. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.app.commands.add("savings", "Saving up", self.open, aliases=("gold goal", "save gold", "mount", "savings"))

    def goals(self):
        """[(character, Goal)] for those shown."""
        found = [(self.app.who.owner_of(g.owner), g) for g in savings.read(self.app.settings.get(SETTING))]
        return [(who, g) for who, g in found if who in self.app.who.visible()]

    def reserved(self, away):
        """The goals as Purses wants them. `away`: the (character key, line) of what was put away in the to-do list."""
        return [Saving(who, g.price, (g.owner, line(who, g).key) not in away) for who, g in self.goals()]

    def tasks(self, names):
        purses, out = self.tab.todo.money.purses, []
        for (who, goal), there, own in zip(self.goals(), purses.there, purses.towards):
            if who in names and there:
                out.append(line(who, goal)._replace(
                    where="They have it all" if own >= goal.price else "They have %s, and the others can send the rest" %
                    altdata.coin(own), link=("call", self.open)))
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
        purses = self.tab.todo.budget().purses
        for (who, goal), there, own in zip(self.goals(), purses.there, purses.towards):
            pace = savings.pace(records.get(self.app.who.char_key(who), []))
            self.lines(parts, who, goal, own, pace, there or purses.spare(who))
        who = panel.detail_who()
        if who:
            parts += [("\n", ""), ("Save up for something with %s…" % who, "link", ("call", partial(self.ask, who))), ("\n", "")]
        parts.append(("\nThe time left is a guess from the gold a character gained over the last two weeks of logouts. "
                      "Gold sent between your characters counts too.\n", "dim"))
        panel.rich_text(text, parts)

    def lines(self, parts, who, goal, own, per_day, others):
        """`others`: whether the others can send the rest, or how much they could."""
        parts += [("\n%s  " % goal.what, "sub"), (who, "", ("char", who)), ("\n", ""),
                  (savings.bar(own / goal.price), "gain"), ("  %d%%\n" % min(100, 100 * own // goal.price), ""),
                  ("%s of %s" % (altdata.coin(own), altdata.coin(goal.price)), "gain" if own >= goal.price else "")]
        if own < goal.price:
            parts.append((", %s to go" % altdata.coin(goal.price - own), ""))
            if others:
                parts.append(("  ·  the others can send it", "gain") if others is True else
                             ("  ·  the others have %s to spare" % altdata.coin(others), "dim"))
            days = savings.days_left(goal.price - own, per_day)
            if days:
                parts.append(("\nAbout %s at %s a day" % (plural(days, "day"), altdata.coin(round(per_day))), "dim"))
        parts += [("\n", ""), ("Change it", "link", ("call", partial(self.ask, who, goal))), ("   ·   ", "dim"),
                  ("Remove it", "link", ("call", partial(self.remove, goal))), ("\n", "")]

    def ask(self, who, before=None):
        """How much and what for, in one line. The question comes back with what was typed until it can be read."""
        question = "What is %s saving for, and how much does it cost? For example: 90g for a mount" % who
        said = "%s for %s" % (altdata.coin(before.price), before.what) if before else ""
        found = None
        while not found:
            said = simpledialog.askstring("Saving up", question, initialvalue=said, parent=self.app.root)
            if not said:
                return
            found = savings.asked(said)
            question = "That can't be read. Write the price and what it is for, like this: 90g for a mount"
        price, what = found
        goals = savings.read(self.app.settings.get(SETTING))
        self.keep(savings.changed(goals, Goal(self.app.who.char_key(who), price, what), before))
        self.app.say("%s saves %s for %s." % (who, altdata.coin(price), what))

    def remove(self, goal):
        self.keep([g for g in savings.read(self.app.settings.get(SETTING)) if g != goal])

    def keep(self, goals):
        self.app.settings[SETTING] = savings.written(goals)
        self.app.saving.persist_settings()
        self.tab.fill_characters()
        self.open()
