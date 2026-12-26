"""The to-do list under the table on the Characters tab: everyone's next jobs, the most pressing first."""
import datetime as dt
from functools import partial
import tkinter as tk
from tkinter import ttk

from alerts import AlertLinks
from forever_altstatus import todo
from forever_altstatus.professions.training import NEXT_RANK
from lockboxes import LockedBoxes
from pricewatch import PriceWatch
from questfinds import QuestFinds
from reminderui import Reminders
from savingup import SavingUp
from sending import Sending
from services import place_words
from supplies import Supplies
import theme
import trainingcost
import widgets

HIDDEN, CLOSED = "todo_hidden", "todo_closed"       # settings
ABOUT = {todo.MAIL: "mail running out", todo.BAGS: "full bags", todo.SPELLS: "spells to learn",
         todo.GEAR: "gear they could wear",
         todo.PRICE: "this price", todo.SUPPLIES: "this supply", todo.SEND: "what they could send",
         todo.HAND_IN: "quests to hand in", todo.BEGIN: "this quest item", todo.SAVED: "this saving",
         todo.LOCKED: "locked boxes", todo.RESTED: "full rested XP", todo.NOTE: "this reminder"}


def named(task):
    """What a task is about, for the menus that hide it."""
    return ABOUT.get(task.kind) or (task.about + " ranks" if task.kind == todo.RANK else "this goal")


class TodoList:
    """Own the list, its heading and what was hidden. `tab` is the Characters tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.tasks, self.hidden, self.lines = [], [], {}
        self.reminders = Reminders(tab)
        self.watch = PriceWatch(tab)
        self.sending, self.supplies = Sending(self.app), Supplies(self.app)
        self.quests, self.boxes, self.savings = QuestFinds(self.app), LockedBoxes(self.app), SavingUp(tab)
        self.waiting = []                       # characters whose nearest class trainer isn't worked out yet
        self.money = trainingcost.NOTHING       # whose gold pays for what, as the lines say it

    def build(self, parent):
        self.frame = ttk.Frame(parent)
        head = ttk.Frame(self.frame)
        head.pack(fill="x", pady=(8, 4))
        self.title = ttk.Label(head, text="To do", font=theme.font(1, True), foreground=theme.GOLD)
        self.title.pack(side="left", padx=(8, 10))
        self.toggle = ttk.Button(head, command=self.fold)
        self.toggle.pack(side="right", padx=(6, 4))
        self.trip = ttk.Button(head, text="Errands", command=lambda: self.app.routes.errands.open(self.app.who.picked()))
        self.trip.pack(side="right", padx=(6, 0))
        self.put_away = ttk.Button(head, command=self.hidden_menu)
        self.advice = tk.Text(head, height=1, bg=theme.BG, fg=theme.TEXT, relief="flat", wrap="none", padx=2, pady=2,
                              highlightthickness=0, cursor="arrow", font=theme.font())
        self.advice.tag_configure("who", font=theme.font(0, True), underline=True)
        self.advice.tag_configure("dim", foreground=theme.DIM)
        self.advice.pack(side="left", fill="x", expand=True)
        self.links = AlertLinks(self.advice)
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
        self.table.tree.bind("<Return>", lambda _e: self.open(self.table.tree.focus()), add="+")
        self.frame.pack(side="top", fill="both", expand=True)

    # ---- What there is to do ---------------------------------------------------------
    def fill(self, names, alerts):
        """`alerts`: character -> their Alerts, as worked out for the table above."""
        self.waiting = []
        self.app.held.look(self.gear_found)
        self.money = self.budget()
        found = [self.task(name, a) for name in names for a in alerts[name]] + self.goals(names) + self.gear(names)
        for more in (self.reminders, self.watch, self.savings, self.quests, self.boxes, self.supplies, self.sending):
            found += more.tasks(names)
        self.hidden = self.app.settings[HIDDEN] = todo.still_hidden(self.app.settings.get(HIDDEN), dt.date.today())
        away = self.away()
        self.tasks = todo.in_order(t for t in found if (self.app.who.char_key(t.who), t.key) not in away)
        self.draw()
        if self.waiting:
            self.app.callbacks.after(30, self.find_trainer, name="todo-trainers")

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
            self.waiting.append(who)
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
        who = self.waiting.pop(0)
        where = self.nearest(who, self.app.by_name[who]["class"])
        for iid, task in self.lines.items():
            if where and task.who == who and task.kind == todo.SPELLS:
                self.table.tree.set(iid, "Where", where)
                self.table.keys[iid]["Where"] = where.lower()
        if self.waiting:
            self.app.callbacks.after(10, self.find_trainer, name="todo-trainers")

    # ---- In the window ---------------------------------------------------------------
    def draw(self):
        closed = bool(self.app.settings.get(CLOSED))
        self.table.clear()
        self.lines = {}
        for n, task in enumerate(self.tasks):
            iid = self.table.add((task.who, task.what, task.where),
                                 {"Character": task.who.lower(), "To do": n, "Task": task.what, "Where": task.where.lower()}, (task.style,))
            self.lines[iid] = task
        self.table.resort()
        self.title.configure(text="To do  ·  %d" % len(self.tasks) if self.tasks else "To do")
        self.toggle.configure(text="Show the list" if closed else "Fold the list")
        self.put_away.configure(text="Hidden (%d)" % len(self.hidden))
        if self.hidden:
            self.put_away.pack(side="right", before=self.advice)
        else:
            self.put_away.pack_forget()
        if closed or not self.tasks:
            self.table.frame.pack_forget()
        else:
            self.table.frame.pack(fill="both", expand=True)
        self.advise()

    def advise(self):
        text = self.advice
        text.configure(state="normal")
        text.delete("1.0", "end")
        self.links.reset()
        best = todo.suggestion(self.tasks)
        if best:
            who, reasons = best
            said = [r.what[0].lower() + r.what[1:] for r in reasons]
            text.insert("end", "Log in on ")
            self.links.insert(who, "who", partial(self.tab.pick, who))
            text.insert("end", " next:  " + ",  then ".join(said), "dim")
        else:
            text.insert("end", "Nothing needs doing for the characters shown.", "dim")
        text.configure(state="disabled")

    def rows(self):
        """How many rows the list would like."""
        return 0 if self.app.settings.get(CLOSED) else len(self.tasks)

    def fold(self):
        self.app.settings[CLOSED] = not self.app.settings.get(CLOSED)
        self.app.saving.persist_settings()
        self.draw()
        self.tab.fit_rows()

    # ---- Using it --------------------------------------------------------------------
    def clicked(self, event):
        if self.table.tree.identify_region(event.x, event.y) == "cell":
            self.open(self.table.tree.identify_row(event.y))

    def open(self, iid):
        task = self.lines.get(iid)
        if task and task.kind == todo.NOTE:             # it opens nothing, so a click offers what can be done with it
            self.table.popup(iid, self.menu)
        elif task:
            self.app.panel.follow_alert(task.who, task.link)

    def menu(self, iid):
        task = self.lines[iid]
        first = self.reminders.entries(task) if task.kind == todo.NOTE else [("Open", partial(self.open, iid))]
        entries = [*first, None,
                   ("Hide %s for %s %s" % (named(task), task.who, "until tomorrow" if task.kind == todo.MAIL else "for a week"),
                    partial(self.hide, task, True))]
        if task.kind not in (todo.MAIL, todo.NOTE):              # mail is lost when it runs out, so it always comes back
            entries.append(("Never show %s for %s" % (named(task), task.who), partial(self.hide, task, False)))
        if task.kind in (todo.RANK, todo.SPELLS, todo.BAGS):
            entries.insert(1, ("All %s's errands in one trip" % task.who, partial(self.app.routes.errands.open, task.who)))
        entries.append(("Add a reminder for %s" % task.who, partial(self.reminders.ask, task.who)))
        return [*entries, None, *self.app.item_links.tabs(task.who)]

    def hide(self, task, for_a_week):
        owner = self.app.who.char_key(task.who)
        self.keep(todo.put_away(self.hidden, owner, task.key, dt.date.today() if for_a_week else None))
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
