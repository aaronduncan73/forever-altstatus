"""How long there is for What next?, and the stops done or skipped. It is kept when the program closes."""
from dataclasses import replace
import datetime as dt
from functools import partial
import time

from forever_altstatus.journeys import casts
from forever_altstatus.quests import chains, refine, sitting
from forever_altstatus.wording import listed, plural, spell
from forever_app.quests import droplines
from forever_app.quests.routeui import title

SAVED, MINUTES = "route_sittings", "route_minutes"          # settings


class Evening:
    """One character's sitting, and the links on the page that change it."""

    def __init__(self, routes, who, row):
        self.routes, self.app, self.who = routes, routes.app, who
        self.owner = self.app.who.char_key(who)
        self.minutes = sitting.chosen(self.app.settings.get(MINUTES))
        self.sitting = sitting.read(self.kept().get(self.owner), row.get("zone_at") or 0, time.time())

    def kept(self):
        saved = self.app.settings.get(SAVED)
        return saved if isinstance(saved, dict) else {}

    def over(self):
        return self.sitting.over(self.minutes)

    def head(self, parts):
        """The choice of time, and what became of the stops so far."""
        now = self.sitting
        parts.append(("\nTime to play   ", "dim"))
        for n, (minutes, label) in enumerate(sitting.CHOICES):
            parts.append(("  ·  " if n else "", "dim"))
            parts.append((label, "head") if minutes == self.minutes else
                         (label, "link", ("call", partial(self.choose, minutes))))
        parts.append(("\n", ""))
        if now.stops:
            left = self.minutes - now.used
            parts += [("%s done, %s. " % (plural(now.stops, "stop"), "your time is up" if self.over()
                                                 else "about %s left" % spell(left)), "gain"),
                      ("Another " + dict(sitting.CHOICES)[self.minutes], "link", ("call", partial(self.keep, now.again()))),
                      ("  ·  ", "dim"), ("Untick them", "link", ("call", partial(self.keep, now.restart()))), ("\n", "")]
        if waiting := now.waiting(time.time()):
            parts.append(("Not ready yet, going by your stops: %s.\n" % listed(
                ["%s for about %s" % (casts.NAMES.get(cast, "the transporter"), spell(max(1, minutes))) for cast, minutes in waiting.items()]), "dim"))
        if now.skipped:
            parts += [("Skipped: %s. " % ", ".join(name for name, _ids, _until in now.skipped), "dim"),
                      ("Bring back", "link", ("call", partial(self.keep, now.bring_back()))), ("\n", "")]

    def in_log(self):
        """The quests in the log by now: with what the stops they ticked took along, and without
        what those handed in."""
        now = self.sitting
        return set(self.app.quest_logs.get(self.who, ())).union(now.taken).difference(now.done).union(now.worked)

    def log(self, parts, route):
        """That the quest log is nearly full, and what they could drop."""
        label = partial(self.routes.quest_label, self.app.reference.zones, self.app.by_name[self.who])
        droplines.on_route_page(parts, len(self.in_log()), route.get("drop"), label,
                                partial(self.app.characters_tab.open_character, self.who, show_log=True))

    def after(self, hub):
        """The sitting with this stop done, and with it skipped. The stops after it stay ahead."""
        planned = self.routes.plans.get(self.who)
        stops = planned.route["stops"] if planned and planned.route else ()
        now = replace(self.sitting, ahead=tuple(stop.ids() for stop in refine.outline([stop for stop in stops if stop is not hub])))
        return now.ticked(hub, time.time()), now.skip(hub, title(hub), dt.date.today())

    def links(self, hub):
        """For one stop, beside its map."""
        done, skipped = self.after(hub)
        return [("  Done", "link", ("call", partial(self.keep, done))),
                ("  Skip", "link", ("call", partial(self.keep, skipped)))]

    def follow(self, quest):
        """Put the chain of this quest first. 0: go back to the suggested route."""
        self.keep(replace(self.sitting, following=quest, ahead=()))

    def steps(self, zx):
        """The open steps of the chain they follow."""
        if not self.sitting.following:
            return frozenset()
        row = self.app.by_name[self.who]
        done = self.app.reference.plan.completed.get(self.who, set()) | set(self.sitting.done)
        alone = [(self.sitting.following, 1, "")]           # a chain of one quest
        return chains.open_steps(zx.chain_line(self.sitting.following, row["class"], row["race"]) or alone, done,
                                 self.app.quest_logs.get(self.who, ()))

    def chain(self, parts, zx, stops):
        """That the route follows a chain, and the way back."""
        steps = self.steps(zx)
        if not steps:
            self.app.characters_tab.class_quests.on_route_page(parts, self.who, self.sitting.done)
            return
        parts += [("\nFollowing the chain of ", "sub"), (zx.records[self.sitting.following]["name"], "", ("quest", self.sitting.following)),
                  (" (your choice)  ·  ", "sub"), ("Back to the suggested route", "link", ("call", partial(self.follow, 0))), ("\n", "")]
        if not any(q["id"] in steps for hub in stops for q in hub["quests"]):
            parts.append(("None of its steps fits this route: they take too long for the time you have, or are too hard for now.\n", "dim"))

    def choose(self, minutes):
        self.app.settings[MINUTES] = minutes
        self.keep(replace(self.sitting, ahead=()))

    def keep(self, changed):
        """Save it and plan again."""
        self.app.settings[SAVED] = {**self.kept(), self.owner: changed.saved()}
        self.app.saving.persist_settings()
        self.routes.route_first.pop(self.owner, None)
        self.routes.again(self.who)
