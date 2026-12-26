"""Errands: everything a character has to do in town, as one trip."""
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from altdata import money
import background
from forever_altstatus import makeroom, todo
from forever_altstatus.journeys import errands as trips
from forever_altstatus.professions import training
from forever_altstatus.wording import plural
from forever_ui.jobs import Slot
import travel

SELL_FROM = 1000            # copper: less than this isn't worth a visit to the auction house


class Errand(NamedTuple):
    """One thing to do, and everywhere it can be done."""
    what: str
    places: list
    open: Callable | None = None
    without: str = ""           # what to say when no place is known


class Errands:
    """The Errands page of the details panel."""

    def __init__(self, app):
        self.app = app
        self.search = Slot()
        self.trips = {}                 # character -> (their errands, Trip or None, the places)
        app.snapshot.register_cache(self.trips)
        app.callbacks.on_close(self.search.clear)

    def build(self):
        who = self.app.panel.detail_who
        self.app.commands.add("errands", "Errands in one trip", lambda: self.open(who()), aliases=("trainers", "shopping"),
                              enabled=lambda: bool(who()))

    # ---- What there is to do ----------------------------------------------------------
    def gather(self, who):
        """(errands with a place to go to, those that only need a mailbox or have no place known)."""
        found, access = [], self.app.routes.access_for(who)
        cls = self.app.by_name[who]["class"]
        for alert in self.app.characters_tab.todo.alerts(who):
            if alert.kind == todo.SPELLS:
                found.append(Errand(alert.what, access.serving(cls), partial(self.app.panel.open_training, who),
                                    "no %s trainer is known" % cls))
            elif alert.kind == todo.RANK:
                found.append(self.rank(who, alert, access))
        found += self.selling(who, access)
        return [e for e in found if e.places], [e for e in found if not e.places]

    def rank(self, who, alert, access):
        rank = training.NEXT_RANK[alert.amount][0]
        where = self.sellers_or_starters(who, alert.about, rank)
        what = alert.what
        if where:
            kind, npcs = where
            db, zones = self.app.market_tab.questie_db()
            places = access.vendors(db, zones, npcs)
            what += ": " + ("buy the book" if kind == "book" else "take the quest")
        else:
            places = self.app.panel.profession_trainers(who, alert.about, rank)
        return Errand(what, places, partial(self.app.routes.open_rank, who, alert.about),
                      alert.where or "no trainer is known")

    def sellers_or_starters(self, who, profession, rank):
        """("book", its vendors) or ("quest", who gives it) for the ranks that no trainer teaches, or None."""
        db, _zones = self.app.market_tab.questie_db()
        key = profession, rank
        if db and key in training.RANK_BOOKS:
            return "book", self.app.panel.item_sources(training.RANK_BOOKS[key]).get("vendors") or ()
        if db and key in training.RANK_QUESTS:
            side = "H" if self.app.routes.access_for(who).side == 2 else "A"
            starts = db.starters(training.RANK_QUESTS[key].get(side))
            return "quest", starts[0] or () if isinstance(starts, list) and starts else ()
        return None

    def selling(self, who, access):
        """A visit to the auction house, and to the bank, when Make room asks for one."""
        if not self.app.bags.get(who):
            return []
        room = self.app.bags_tab.room
        lines, out = room.lines(who), []
        auction = [line for line in lines if line.action == makeroom.SELL and "auction house" in line.why]
        worth = sum(line.worth for line in auction)
        if worth >= SELL_FROM:
            out.append(Errand("Sell %s at the auction house, about %s" % (
                plural(len(auction), "item"), money(round(worth))),
                access.serving("Auctioneer"), partial(room.open, who), "no auctioneer is known"))
        bank = [line for line in lines if line.action == makeroom.BANK]
        if bank:
            out.append(Errand("Put %s in the bank" % plural(len(bank), "item"),
                              access.serving("Banker"), partial(room.open, who), "no banker is known"))
        return out

    # ---- The trip -----------------------------------------------------------------------
    def plan(self, who, errands, access):
        """On a thread of its own. -> (Trip or None, {place: its details})"""
        places, options = {}, {}
        for n, errand in enumerate(errands):
            options[n] = [trips.Option(p["spot"], p["zone"], p["estimate"]) for p in errand.places
                          if p["estimate"] != float("inf")]
            places.update({(n, p["spot"]): p for p in reversed(errand.places)})
        tried = trips.worth_trying(options)
        spots = {o.place for found in tried.values() for o in found}
        known = {}

        def between(spot):
            if spot not in known:
                known[spot] = access.seconds(spot, spots)
            return known[spot]
        return trips.shortest(tried, between), places

    def look(self, who):
        """Work the trip out beside the window, then show it."""
        errands, elsewhere = self.gather(who)
        access = self.app.routes.access_for(who)
        request = object()
        self.search.start(request)

        def done(result):
            if self.search.finish(request):
                self.trips[who] = errands, elsewhere, *result
                self.again(who)
        background.start(self.app.callbacks, partial(self.plan, who, errands, access),
                         self.app.snapshot.guard(done), self.app.snapshot.guard(lambda _err: done((None, {}))))

    def again(self, who):
        """Show the page anew if it is still there."""
        nav = self.app.panel.nav
        if nav["open"] and nav["stack"] and nav["stack"][-1].key == ("errands", who):
            nav["stack"].pop()
            self.open(who)

    # ---- On the page --------------------------------------------------------------------
    def open(self, who):
        panel = self.app.panel
        if who not in self.app.by_name:
            return
        text = panel.detail_window(("errands", who), "Errands", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        parts = [("Errands for %s\n" % who, "head")]
        if who not in self.trips:
            panel.rich_text(text, [*parts, ("Working out the quickest trip...\n", "dim")])
            self.look(who)
            return
        errands, elsewhere, trip, places = self.trips[who]
        if trip:
            self.show(parts, who, errands, trip, places)
        elif not errands and not elsewhere:
            parts.append(("Nothing to train, sell or put in the bank.\n", ""))
        fees = self.app.characters_tab.todo.budget().total(who)
        if fees:
            parts.append(("\nThe training costs %s.\n" % fees, ""))
        self.mail(parts, who)
        done = {n for _spot, found in trip.stops for n in found} if trip else ()
        rest = [*elsewhere, *(errand for n, errand in enumerate(errands) if n not in done)]
        if rest:
            parts.append(("\nNot on this trip\n", "sub"))
            for errand in rest:
                parts += [("\t", ""), self.link(errand), ("  " + (errand.without if not errand.places else "no way there is known")
                                                         + "\n", "dim")]
        parts.append(("\nTravel times are estimates. Trainers, vendors and prices come from the saved data, so check your "
                      "gold before you go.\n", "directions"))
        panel.rich_text(text, parts)

    @staticmethod
    def link(errand):
        return (errand.what, "", ("call", errand.open)) if errand.open else (errand.what, "")

    def show(self, parts, who, errands, trip, places):
        _found, origin = self.app.routes.nearby(who)
        count = sum(len(done) for _spot, done in trip.stops)
        parts += [("%s to do, %s of travel.\n" % (plural(count, "thing"), travel.minutes(trip.seconds)), ""),
                  ("Starts from: %s.\n" % origin if origin else "", "directions")]
        town = None
        access = self.app.routes.access_for(who)
        for spot, done in trip.stops:
            place = places[done[0], spot]
            if place["zone"] != town:
                town = place["zone"]
                parts.append(("\n%s\n" % town, "sub"))
            parts.append(("\t%s  " % place["name"], ""))
            x, y = place["x"] * 100, place["y"] * 100
            parts += [("%.1f, %.1f  " % (x, y), "dim"), ("Map", "link", ("call", partial(self.map, who, access, place))), ("\n", "")]
            for n in done:
                parts += [("\t", ""), self.link(errands[n]), ("\n", "")]

    def map(self, who, access, place):
        stop = place["x"] * 100, place["y"] * 100, access.visit(place)["journey"], place["name"], place["source"]
        self.app.zones_tab.open_outdoor(zone=place["zone"], who=who, stop=stop)

    def mail(self, parts, who):
        letters = self.app.mail.get(who) or ()
        if letters:
            parts += [("\nOn the way\n", "sub"), ("\t", ""), ("Collect %s" % (
                plural(len(letters), "mail item")), "", ("mail", who)), ("  at any mailbox\n", "dim")]
