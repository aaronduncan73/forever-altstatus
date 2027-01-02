"""What next? in the to-do list: the first stops of a character's route, to do, tick off or skip without opening its page."""
from functools import partial

from forever_altstatus import todo
from forever_altstatus.quests.experience import MAX_LEVEL
from forever_altstatus.quests.handins import taken_along
from forever_altstatus.wording import plural
from forever_app.quests.chainlines import to_pick_up
from forever_app.quests.killwords import in_all
from forever_app.quests.routeui import title, travel
from forever_app.quests.whatnext import Evening

STOPS = 3           # of a character's route in their own list
NAMES = 3           # of the quests at a stop


def way(hub):
    """How far it is from the stop before, or from where they are."""
    minutes = hub["travel"]
    if minutes is None:
        return "across the sea"
    if minutes < 1:
        return "close by"
    return travel(hub) if (hub.get("journey") or {}).get("legs") else "about %d min away" % round(minutes)


def line(who, place, hub, open_page):
    """One stop as a task. `place`: how many come before it."""
    quests = hub["quests"]
    ready = all(q.get("ready") for q in quests)
    take = all(taken_along(q) for q in quests)
    what = "%s %s" % ("Hand in" if ready else "Pick up" if take else "Do", plural(len(quests), "quest"))
    if hub["xp"] or hub.get("later") or hub.get("kills"):
        what += ": " + in_all(hub)
    names = [q.get("label") or q["name"] for q in quests]
    more = " and %d more" % (len(names) - NAMES) if names[NAMES:] else ""
    where = "  ·  ".join((title(hub), way(hub), ", ".join(names[:NAMES]) + more, *filter(None, [to_pick_up(hub)])))
    return todo.Task(todo.NEXT, who, what, where, ("call", open_page), place, title(hub), "gain" if ready else "")


class NextSteps:
    """`todo_list` is the TodoList that shows them."""

    def __init__(self, todo_list):
        self.list, self.app = todo_list, todo_list.app
        self.last = {}              # character -> their lines, which stay while a new route is worked out

    def follow(self):
        """Call once every tab is there."""
        self.app.routes.plans.followers.append(self.arrived)

    def wanted(self, names):
        """Whose steps are shown: everybody's when they are few or when the game shows the list too, otherwise those of the
        one character it is for. Quests give no XP at the highest level, and without a record of what is done the route may
        lead to quests that are finished: its page says that, but a line here has no room for it."""
        everyone = len(names) <= todo.FEW or self.list.game.on()
        whose = names if everyone else filter(None, [self.list.whose()])
        quests = self.app.reference.zones is not None and self.app.reference.plan is not None
        return [who for who in whose if quests and self.app.by_name[who]["level"] < MAX_LEVEL and self.app.reference.knows_done(who)]

    def tasks(self, names):
        """[todo.Task] of the routes that are known. The others are worked out, and arrive one by one."""
        wanted = self.wanted(names)
        self.last = {who: lines for who, lines in self.last.items() if who in wanted}
        self.app.routes.plans.want(wanted)
        return [task for who in wanted for task in self.of(who)]

    def of(self, who):
        planned = self.app.routes.plans.get(who)
        if planned:
            stops = planned.route["stops"][:STOPS] if planned.route else ()
            self.last[who] = [line(who, n, hub, partial(self.app.routes.open_next, who)) for n, hub in enumerate(stops)]
        return self.last.get(who, [])

    def arrived(self, who):
        """Their route was worked out, a moment after the list was filled."""
        if who in self.wanted(self.list.names):
            self.list.replace(who, todo.NEXT, self.of(who))

    # ---- In the menu of a line ---------------------------------------------------------
    def entries(self, task):
        """What the page of the route has beside each stop."""
        planned = self.app.routes.plans.get(task.who)
        hub = next((h for h in planned.route["stops"] if title(h) == task.about), None) if planned and planned.route else None
        if hub is None:
            return []
        evening = Evening(self.app.routes, task.who, self.app.by_name[task.who])
        done, skipped = evening.after(hub)
        return [("Done, on to the next stop", partial(evening.keep, done)), ("Skip this stop for a week", partial(evening.keep, skipped))]
