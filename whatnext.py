"""How long there is for What next?, and the stops done or skipped. It is kept when the program closes."""
import datetime as dt
from functools import partial
import time

from forever_altstatus.quests import sitting
from routeui import title

SAVED, MINUTES = "route_sittings", "route_minutes"          # settings


def spell(minutes):
    return "%.1f hours" % (minutes / 60) if minutes >= 90 else "%d minutes" % round(minutes)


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
            parts += [("%d stop%s done, %s. " % (now.stops, "" if now.stops == 1 else "s", "your time is up" if self.over()
                                                 else "about %s left" % spell(left)), "gain"),
                      ("Another " + dict(sitting.CHOICES)[self.minutes], "link", ("call", partial(self.keep, now.again()))),
                      ("  ·  ", "dim"), ("Untick them", "link", ("call", partial(self.keep, now.restart()))), ("\n", "")]
        if now.skipped:
            parts += [("Skipped: %s. " % ", ".join(name for name, _ids, _until in now.skipped), "dim"),
                      ("Bring back", "link", ("call", partial(self.keep, now.bring_back()))), ("\n", "")]

    def links(self, hub):
        """For one stop, beside its map."""
        done = self.sitting.ticked(hub, time.time())
        skipped = self.sitting.skip(hub, title(hub), dt.date.today())
        return [("  Done", "link", ("call", partial(self.keep, done))),
                ("  Skip", "link", ("call", partial(self.keep, skipped)))]

    def choose(self, minutes):
        self.app.settings[MINUTES] = minutes
        self.keep(self.sitting)

    def keep(self, changed):
        """Save it and plan again."""
        self.app.settings[SAVED] = {**self.kept(), self.owner: changed.saved()}
        self.app.saving.persist_settings()
        self.routes.route_first.pop(self.owner, None)
        self.app.panel.nav["stack"].pop()
        self.routes.open_next(self.who)
