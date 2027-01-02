"""The to-do list under the table on the Characters tab: everyone's next jobs, the most pressing first."""
import datetime as dt
from functools import partial
import sys
import tkinter as tk
from tkinter import ttk

from forever_app.saved.accounts import display
from forever_altstatus import todo
from forever_altstatus.professions.training import NEXT_RANK
from forever_ui import textlinks
from forever_app.start.gamelist import GameList
from forever_app.characters.lockboxes import LockedBoxes
from forever_app.characters.nextsteps import NextSteps
from forever_app.market.pricewatch import PriceWatch
from forever_app.characters.questfinds import QuestFinds
from forever_app.characters.reminderui import Reminders
from forever_app.characters.savingup import SavingUp
from forever_app.characters.sending import Sending
from forever_app.maps.services import place_words
from forever_app.characters.supplies import Supplies
from forever_app.characters.talentpoints import TalentPoints
from forever_app.characters import trainingcost
from forever_app.window import theme, widgets

HIDDEN, CLOSED = "todo_hidden", "todo_closed"       # settings
THEN = ",  then "
ABOUT = {todo.MAIL: "mail running out", todo.BAGS: "full bags", todo.SPELLS: "spells to learn",
         todo.GEAR: "gear they could wear",
         todo.PRICE: "this price", todo.SUPPLIES: "this supply", todo.SEND: "what they could send",
         todo.HAND_IN: "quests to hand in", todo.NEXT: "the next stops", todo.BEGIN: "this quest item", todo.SAVED: "this saving",
         todo.LOCKED: "locked boxes", todo.RESTED: "full rested XP", todo.POINTS: "points to spend", todo.NOTE: "this reminder"}


def named(task):
    """What a task is about, for the menus that hide it."""
    return ABOUT.get(task.kind) or (task.about + " ranks" if task.kind == todo.RANK else "this goal")


class TodoList:
    """Own the list, its heading and what was hidden. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.tasks, self.hidden, self.lines = [], [], {}
        # Whose tasks they are, and the one character the list shows if it isn't everyone. Somebody left out a moment ago is
        # still among the names, because the list is filled again a little later.
        self.names, self.drawn = (), None
        self.reminders = Reminders(tab)
        self.watch = PriceWatch(tab)
        self.sending, self.supplies = Sending(self.app), Supplies(self.app)
        self.quests, self.boxes, self.savings = QuestFinds(self.app), LockedBoxes(self.app), SavingUp(tab)
        self.points = TalentPoints(self.app)
        self.steps = NextSteps(self)
        self.game = GameList(self)              # the same list in the game
        self.waiting = []                       # lines whose nearest trainer or quest giver isn't worked out yet
        self.money = trainingcost.NOTHING       # whose gold pays for what, as the lines say it

    def build(self, parent):
        self.frame = ttk.Frame(parent)
        head = ttk.Frame(self.frame)
        head.pack(fill="x", pady=(8, 4))
        self.title = ttk.Label(head, text="To do", font=theme.font(1, True), foreground=theme.GOLD)
        self.title.pack(side="left", padx=(8, 10))
        self.build_switch(head)
        self.toggle = ttk.Button(head, command=self.fold)
        self.toggle.pack(side="right", padx=(6, 4))
        self.trip = ttk.Button(head, text="Errands", command=lambda: self.for_picked(self.app.routes.errands.open))
        self.trip.pack(side="right", padx=(6, 0))
        self.route = ttk.Button(head, text="What next?", command=lambda: self.for_picked(self.app.routes.open_next))
        self.route.pack(side="right", padx=(6, 0))
        self.put_away = ttk.Button(head, command=self.hidden_menu)
        self.advice = tk.Text(head, height=1, bg=theme.BG, fg=theme.TEXT, relief="flat", wrap="none", padx=2, pady=2,
                              highlightthickness=0, cursor="arrow", font=theme.font())
        self.advice.tag_configure("who", font=theme.font(0, True), underline=True)
        self.advice.tag_configure("dim", foreground=theme.DIM)
        self.advice.pack(side="left", fill="x", expand=True)
        widgets.on_width(self.advice, lambda _width: self.advise())
        self.links = textlinks.of(self.advice)
        self.table = self.app.layout.Table("To do", ("Character", "To do", "Where"), (110, 330, 420), set(),
                                           parent=self.frame, stretch=("To do", "Where"))
        self.table.identity = "Character", "Task"
        self.table.footer.pack_forget()
        self.table.full_names(self.app.tooltip)
        self.table.tree.configure(height=1)
        for style, colour in (("bad", theme.BAD), ("warn", theme.TEXT), ("gain", theme.GOOD)):
            self.table.tree.tag_configure(style, foreground=colour)
        self.table.context_menu(self.menu)
        self.table.tree.bind("<ButtonRelease-1>", self.clicked, add="+")
        self.frame.pack(side="top", fill="both", expand=True)
        self.app.who.followers.append(self.follow)

    def for_picked(self, page):
        """A new page about the character that the window follows."""
        self.app.panel.nav["stack"].clear()
        page(self.app.who.picked())

    def build_switch(self, head):
        self.only = tk.BooleanVar(value=False)
        self.app.layout.remember_choice("todo_only", self.only)
        self.switch = ttk.Frame(head)
        self.everyone, self.just_one = (ttk.Radiobutton(self.switch, value=value, variable=self.only, command=self.choose)
                                        for value in (False, True))
        self.everyone.configure(text="Everyone")
        self.everyone.pack(side="left")
        self.just_one.pack(side="left", padx=(8, 14))

    # ---- What there is to do ---------------------------------------------------------
    def fill(self, names, alerts):
        """`alerts`: character -> their Alerts, as worked out for the table above."""
        self.waiting, self.names = [], names
        self.app.held.look(self.gear_found)
        self.money = self.budget()
        found = [self.task(name, a) for name in names for a in alerts[name]] + self.goals(names) + self.gear(names)
        for more in (self.reminders, self.watch, self.savings, self.quests, self.steps, self.boxes, self.points, self.supplies,
                     self.sending):
            found += more.tasks(names)
        self.hidden = self.app.settings[HIDDEN] = todo.still_hidden(self.app.settings.get(HIDDEN), dt.date.today())
        self.tasks = self.kept(found)
        self.draw()
        self.game.follow()
        if self.waiting:
            self.app.callbacks.after(30, self.find_trainer, name="todo-trainers")

    def kept(self, tasks):
        """In order, without what was put away."""
        away = self.away()
        return todo.in_order(t for t in tasks if (self.app.who.char_key(t.who), t.group) not in away)

    def replace(self, who, kind, tasks):
        """Their lines of one kind were worked out a moment later than the rest."""
        self.tasks = self.kept([t for t in self.tasks if (t.who, t.kind) != (who, kind)] + tasks)
        self.draw()
        self.tab.fit_rows()
        self.game.follow()

    def away(self):
        """The (character key, line) of everything that was put away and still is."""
        return {(h["char"], h["task"]) for h in todo.still_hidden(self.app.settings.get(HIDDEN), dt.date.today())}

    def alerts(self, who):
        """Their alerts, without what was put away here."""
        away, key = self.away(), self.app.who.char_key(who)
        return [a for a in self.tab.found_for(who) if (key, self.plain(who, a).key) not in away]

    def budget(self):
        """Everyone's savings and training against everyone's gold, from the top of the list down. What was put away asks
        for nothing. Errands, Saving up and the training page ask here too, so that each coin is promised once."""
        training = [self.plain(who, a) for who in self.app.who.visible() for a in self.alerts(who) if a.kind in trainingcost.KINDS]
        return trainingcost.budget(self.app, todo.in_order(training), self.savings.reserved(self.away()))

    @staticmethod
    def plain(who, alert):
        """The line for an alert, as far as the alert tells."""
        pressing = -alert.amount if alert.kind == todo.SPELLS else alert.amount
        return todo.Task(alert.kind, who, alert.what, alert.where, alert.link, pressing, alert.about, alert.style)

    def task(self, who, alert):
        task = self.plain(who, alert)
        where, link = alert.where, alert.link
        if alert.kind == todo.SPELLS:
            where = "Any %s trainer" % self.app.by_name[who]["class"]
            self.waiting.append(task)
        elif alert.kind == todo.CLASS:
            where = ""
            self.waiting.append(task)
        elif alert.kind == todo.RANK:
            place = self.app.panel.rank_trainer(who, alert.about, NEXT_RANK[alert.amount][0])
            where = place_words(place) if place else where[:1].upper() + where[1:]
        else:
            where = "Parked: " + self.tab.parked(self.app.by_name[who])[0]
        if alert.kind == todo.BAGS:
            link = "call", partial(self.app.bags_tab.room.open, who)
        return task._replace(what=alert.what + self.money.words(task), where=where, link=link)

    def goals(self, names):
        """Pinned items they don't wear yet."""
        out, panel = [], self.app.panel
        for goal in panel.goal_list():
            who, item = goal["who"], goal["item"]
            has = panel.goal_has(who, item) if who in names else "worn"
            if has == "worn":
                continue
            row = panel.upgrade_row(who, item)
            sources = [s["name"] for s in (row or {}).get("sources", ()) if s.get("name")]
            out.append(todo.Task(
                todo.GOAL, who, ("Put on %s: they have it" if has else "Get %s, a goal") % panel.item_name(item),
                "In their bags, bank or mail" if has else " or ".join(sources[:2]) or "Click for where it comes from",
                ("item", item), 0 if has else 1, str(item), "gain" if has else "warn"))
        return out

    def gear_found(self):
        """What the characters hold was scored, a moment after the list was filled."""
        self.tab.fill_characters()

    def gear(self, names):
        """Better gear that is already in somebody's bags, bank or mail."""
        out, held = [], self.app.held
        for who in names:
            rows = held.shared.get(who)
            if rows:
                first = "%s, in %s" % (held.name(rows[0]), held.places(rows[0]))
                more = ", ".join(held.name(r) for r in rows[1:3]) + (" and %d more" % (len(rows) - 3) if rows[3:] else "")
                out.append(todo.Task(
                    todo.GEAR, who, "Put on something better you have" if not more else
                    "Put on %d better things you have" % len(rows), first + ("  ·  " + more if more else ""),
                    ("call", partial(held.open, who)), -sum(r["gain"] for r in rows), style="gain"))
        return out

    def nearest(self, who, service):
        place = self.app.routes.nearby(who)[0].get(service)
        return place_words(place) if place else ""

    def find_trainer(self):
        """One character at a time, so that the window opens without waiting for the routes."""
        if not self.waiting:
            return
        lacking = self.waiting.pop(0)
        where = self.tab.class_quests.where(lacking.who, lacking.about) if lacking.kind == todo.CLASS else \
            self.nearest(lacking.who, self.app.by_name[lacking.who]["class"])
        if where:
            self.tasks = [self.at(task, lacking, where) for task in self.tasks]
            for iid, task in self.lines.items():
                if (found := self.at(task, lacking, where)) is not task:
                    self.lines[iid] = found
                    self.table.tree.set(iid, "Where", where)
                    self.table.keys[iid]["Where"] = where.lower()
        if self.waiting:
            self.app.callbacks.after(10, self.find_trainer, name="todo-trainers")
        else:
            self.game.follow()

    @staticmethod
    def at(task, lacking, where):
        return task._replace(where=where) if (task.who, task.key) == (lacking.who, lacking.key) else task

    # ---- In the window ---------------------------------------------------------------
    def whose(self):
        """The one character the list is for, or None for everyone."""
        if len(self.names) == 1:
            return self.names[0]
        who = self.app.who.picked()
        return who if self.only.get() and who in self.names else None

    def follow(self):
        """Another character may have been picked."""
        self.just_one.configure(text="Only %s" % self.app.who.picked())
        if self.whose() != self.drawn:
            self.turn_to()

    def turn_to(self):
        """The list is for somebody else now, so it needs their next stops."""
        self.tasks = self.kept([t for t in self.tasks if t.kind != todo.NEXT] + self.steps.tasks(self.names))
        self.draw()

    def choose(self):
        self.turn_to()
        self.tab.fit_rows()

    def theirs(self, who):
        """Their page, and what they have to do in the list, unless it is folded away."""
        self.only.set(self.only.get() or not self.app.settings.get(CLOSED))
        self.tab.pick(who)
        self.tab.fit_rows()

    def draw(self):
        closed = bool(self.app.settings.get(CLOSED)) or not self.tasks
        who, alone = self.whose(), len(self.names) == 1
        self.drawn = who
        self.table.clear(who)
        if self.table.hidden != (("Character",) if alone else ()):
            self.table.hide_columns(*(["Character"] if alone else []))
        self.lines = {}
        shown = todo.lines(self.tasks, self.names, who)
        for n, task in enumerate(shown):
            iid = self.table.add((task.who, task.what, task.where),
                                 {"Character": task.who.lower(), "To do": n, "Task": task.what, "Where": task.where.lower()}, (task.style,))
            self.lines[iid] = task
        if who and not shown:
            self.table.add((who, "Nothing needs doing", ""), {"Character": who.lower(), "To do": 0, "Where": ""}, ("dim",))
        self.table.resort()
        self.title.configure(text="To do  ·  %d" % len(shown) if shown else "To do")
        self.toggle.configure(text="Show the list" if self.app.settings.get(CLOSED) else "Fold the list")
        self.put_away.configure(text="Hidden (%d)" % len(self.hidden))
        if self.hidden:
            self.put_away.pack(side="right", before=self.advice)
        else:
            self.put_away.pack_forget()
        if closed:
            self.table.frame.pack_forget()
            self.switch.pack_forget()
        else:
            self.table.frame.pack(fill="both", expand=True)
            if alone:
                self.switch.pack_forget()
            else:
                self.switch.pack(side="left", after=self.title)
        self.advise()

    def advise(self):
        text = self.advice
        text.configure(state="normal")
        text.delete("1.0", "end")
        self.links.clear()
        best = todo.suggestion(self.tasks)
        if len(self.names) == 1 or best and self.room(best[0]) < 0:
            pass                            # there is nobody else to log in on, or no room to say it
        elif best:
            who, reasons = best
            text.insert("end", "Log in on ")
            self.links.insert(who, "who", partial(self.theirs, who))
            text.insert("end", " next:  " + self._fitting(who, [r.what[0].lower() + r.what[1:] for r in reasons]), "dim")
        else:
            text.insert("end", "Nothing needs doing for the characters shown.", "dim")
        text.configure(state="disabled")

    def room(self, who):
        """How much of the line is left for the reasons, once it says whom to log in on."""
        width = self.advice.winfo_width()
        return width - self.app.layout.measure("Log in on %s next:  " % who, bold=True) if width > 1 else sys.maxsize

    def _fitting(self, who, said):
        """As many reasons as go on the line, rather than a line that stops halfway."""
        while len(said) > 1 and self.app.layout.measure(THEN.join(said)) > self.room(who):
            said.pop()
        return THEN.join(said)

    def rows(self):
        """How many rows the list would like. For one character that is as many as anybody needs, so that the table above
        it doesn't change its height when another is picked."""
        if self.app.settings.get(CLOSED):
            return 0
        return max((len(todo.lines(self.tasks, self.names, who)) for who in (self.names if self.drawn else (None,))), default=0)

    def fold(self):
        self.app.settings[CLOSED] = not self.app.settings.get(CLOSED)
        self.app.saving.persist_settings()
        self.draw()
        self.tab.fill_alerts()
        self.tab.fit_rows()

    # ---- Using it --------------------------------------------------------------------
    def clicked(self, event):
        if self.table.tree.identify_region(event.x, event.y) == "cell":
            self.open(self.table.tree.identify_row(event.y))

    def open(self, iid):
        task = self.lines.get(iid)
        if task and task.kind == todo.NOTE:             # it opens nothing, so a click offers what can be done with it
            self.table.popup(iid, self.menu)
        elif task and task.people:
            self.app.panel.nav["stack"].clear()
            {todo.RESTED: self.open_rested, todo.POINTS: self.points.open}[task.kind]()
        elif task:
            self.app.panel.follow_alert(task.who, task.link)

    def open_rested(self):
        """Everyone whose rested XP is full."""
        panel = self.app.panel
        text = panel.detail_window(("rested",), "Full rested XP", self.open_rested)
        if text is None:
            return
        parts = [("Full rested XP\n", "head"),
                 ("Monsters give double XP until it is used up. Nothing more builds up while it is full.\n\n", "dim")]
        full = {task.who for task in self.tasks if task.kind == todo.RESTED}
        for row in (self.app.by_name[who] for who in self.app.who.visible() if who in full):
            who = display(row)
            parts += [(who, "", ("char", who)), ("   level %d %s\n" % (row["level"], row["class"]), ""),
                      ("\tParked: %s\n" % self.tab.parked(row)[0], "dim")]
        panel.rich_text(text, parts)

    def menu(self, iid):
        task = self.lines.get(iid)
        if task is None:                                        # the line that says there is nothing to do
            return []
        whose = "all %d" % len(task.people) if task.people else task.who
        first = self.reminders.entries(task) if task.kind == todo.NOTE else [("Open", partial(self.open, iid))]
        if task.kind == todo.NEXT:
            first += self.steps.entries(task)
        entries = [*first, None,
                   ("Hide %s for %s %s" % (named(task), whose, "until tomorrow" if task.kind == todo.MAIL else "for a week"),
                    partial(self.hide, task, True))]
        if task.kind not in (todo.MAIL, todo.NOTE):              # mail is lost when it runs out, so it always comes back
            entries.append(("Never show %s for %s" % (named(task), whose), partial(self.hide, task, False)))
        if task.people:
            return entries
        if task.kind in (todo.RANK, todo.SPELLS, todo.BAGS):
            entries.insert(1, ("All %s's errands in one trip" % task.who, partial(self.app.routes.errands.open, task.who)))
        entries.append(("Add a reminder for %s" % task.who, partial(self.reminders.ask, task.who)))
        return [*entries, None, *self.app.item_links.tabs(task.who)]

    def hide(self, task, for_a_week):
        hidden = self.hidden
        for who in task.people or (task.who,):
            hidden = todo.put_away(hidden, self.app.who.char_key(who), task.group, dt.date.today() if for_a_week else None)
        self.keep(hidden)
        self.app.say("Hidden. The Hidden button above the list brings it back.")

    def keep(self, hidden):
        self.app.settings[HIDDEN] = hidden
        self.app.saving.persist_settings()
        self.tab.fill_characters()

    def hidden_menu(self):
        menu = widgets.fresh_menu(self.put_away)
        for entry in self.hidden:
            who = self.app.who.owner_of(entry["char"]) or "someone not read here"
            kind, _, about = entry["task"].partition(":")
            what = self.app.panel.item_name(int(about)) if kind == todo.GOAL and about.isdigit() else \
                named(todo.Task(kind, who, "", about=about))
            until = "for good" if entry["until"] == todo.FOR_GOOD else \
                "until " + dt.date.fromisoformat(entry["until"]).strftime("%d %b")
            menu.add_command(label="Show %s for %s again (hidden %s)" % (what, who, until), command=partial(
                self.keep, todo.brought_back(self.hidden, entry["char"], entry["task"])))
        menu.add_separator()
        menu.add_command(label="Show everything again", command=partial(self.keep, []))
        widgets.show_menu(menu, self.put_away.winfo_rootx(), self.put_away.winfo_rooty() + self.put_away.winfo_height())
