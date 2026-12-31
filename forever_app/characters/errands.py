"""Errands: everything a character has to do in town, as one trip."""
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from forever_app.saved.altdata import money
from forever_app.program import background
from forever_altstatus import bagsize, makeroom, todo
from forever_altstatus.journeys import errands as trips
from forever_altstatus.professions import training
from forever_altstatus.wording import listed, plural
from forever_ui.jobs import Slot
from forever_app.maps import travel
from forever_app.professions import rankquests

SELL_FROM = 1000            # copper: less than this isn't worth a visit to the auction house
MAIL = "mail"               # stands for the mailbox in a trip, where the others have their number
DETOUR = 300                # seconds: a mailbox further out of the way is left to whichever comes along
BOXES = 3                   # how many mailboxes near each place are looked at


class Errand(NamedTuple):
    """One thing to do, and everywhere it can be done."""
    what: str
    places: list
    open: Callable | None = None
    without: str = ""           # what to say when no place is known
    missing: tuple = ()         # what it needs first: ((name, how to get it), ...)
    frees: bool = False         # whether it makes room in the bags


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
        done = Errand(alert.what, [], partial(self.app.routes.open_rank, who, alert.about), alert.where or "no trainer is known")
        db, zones = self.app.reference.quest_db()
        book = training.RANK_BOOKS.get((alert.about, rank))
        quest = rankquests.read(self.app, who, alert.about, rank)
        if quest and quest.step == rankquests.FINISH:
            return done._replace(without="first finish %s: %s" % (quest.name, quest.summary), missing=quest.missing)
        if quest:
            how = "take the quest" if quest.step == rankquests.TAKE else "hand in the quest"
            return done._replace(what=alert.what + ": " + how, places=access.vendors(db, zones, quest.people, trusted=True))
        if db and book:
            sellers = self.app.panel.item_sources(book).get("vendors") or ()
            return done._replace(what=alert.what + ": buy the book", places=access.vendors(db, zones, sellers))
        return done._replace(places=self.app.panel.profession_trainers(who, alert.about, rank))

    def selling(self, who, access):
        """A visit to the auction house, and to the bank, when Make room asks for one."""
        if not self.app.bags.get(who):
            return []
        room = self.app.bags_tab.room
        lines, out = room.lines(who), []
        auction = [line for line in lines if line.action == makeroom.AUCTION]
        worth = sum(line.worth for line in auction)
        if worth >= SELL_FROM:
            out.append(Errand("Sell %s on the AH, about %s" % (
                plural(len(auction), "item"), money(round(worth))),
                access.serving("Auctioneer"), partial(room.open, who), "no auctioneer is known", frees=True))
        bank = [line for line in lines if line.action == makeroom.BANK]
        if bank:
            out.append(Errand("Put %s in the bank" % plural(len(bank), "item"),
                              access.serving("Banker"), partial(room.open, who), "no banker is known", frees=True))
        return out

    # ---- The trip -----------------------------------------------------------------------
    def plan(self, errands, access, boxes=(), crowded=False):
        """The trip with a stop at a mailbox, from `boxes`, when there is one that is hardly out of the way. `crowded`: their letters
        only fit after making room."""
        spots = {place["spot"]: place for place in boxes if place["estimate"] != float("inf")}
        trip, places, start, between, near = self.route(errands, access, spots)
        room = [n for n, (_spot, done) in enumerate(trip.stops, 1) if any(errands[e].frees for e in done)] if trip and crowded else ()
        after = max(room, default=0)
        start.update((spot, place["estimate"]) for spot, place in spots.items())
        longer = trips.on_the_way(trip, MAIL, near, start, between, after, DETOUR if trip else float("inf"))
        places.update(((MAIL, spot), place) for spot, place in spots.items())
        return longer or trip, places

    def route(self, errands, access, boxes):
        """On a thread of its own. -> (Trip or None, {(errand, place): its details}, {place: seconds from here}, between, the
        mailboxes to try)"""
        places, options = {}, {}
        for n, errand in enumerate(errands):
            options[n] = [trips.Option(p["spot"], p["zone"], p["estimate"]) for p in errand.places
                          if p["estimate"] != float("inf")]
            places.update({(n, p["spot"]): p for p in reversed(errand.places)})
        tried = trips.worth_trying(options)
        spots = {o.place for found in tried.values() for o in found}
        start = {o.place: o.seconds for found in tried.values() for o in found}
        near = set(list(boxes)[:BOXES])          # the nearest to where they are now
        near |= {box for spot in {p["spot"] for p in places.values()} & spots for box in sorted((b for b in boxes if b[0] == spot[0]), key=partial(travel.yards, spot))[:BOXES]}
        known = {}

        def between(spot):
            if spot not in known:
                known[spot] = access.seconds(spot, spots | near)
            return known[spot]
        return trips.shortest(tried, between), places, start, between, near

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
        background.start(self.app.callbacks, partial(self.plan, errands, access, *self.boxes(who, access)),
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
        elif not errands and not elsewhere and not self.vendoring(who):
            parts.append(("Nothing to train, sell or put in the bank.\n", ""))
        fees = self.app.characters_tab.todo.budget().total(who)
        if fees:
            parts.append(("\nThe training costs %s.\n" % fees, ""))
        done = {n for _spot, found in trip.stops for n in found} if trip else ()
        self.on_the_way(parts, who, MAIL in done)
        rest = [*elsewhere, *(errand for n, errand in enumerate(errands) if n not in done)]
        if rest:
            parts.append(("\nNot on this trip\n", "sub"))
            for errand in rest:
                parts += [("\t", ""), self.link(errand), ("  " + (errand.without if not errand.places else "no way there is known")
                                                         + "\n", "dim")]
                parts += [part for name, how in errand.missing for part in (("\t\t" + name, ""), ("  " + how + "\n", "dim"))]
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
                parts += self.at_mailbox(who) if n == MAIL else [("\t", ""), self.link(errands[n]), ("\n", "")]

    def map(self, who, access, place):
        stop = place["x"] * 100, place["y"] * 100, access.visit(place)["journey"], place["name"], place["source"]
        self.app.zones_tab.open_outdoor(zone=place["zone"], who=who, stop=stop)

    def sending(self, who):
        """What Make room would send that is worth a stop."""
        lines = self.app.bags_tab.room.lines(who) if self.app.bags.get(who) else ()
        return [line for line in lines if line.action == makeroom.SEND and line.trip]

    def boxes(self, who, access):
        """-> (the mailboxes to choose from, whether the letters only fit after making room). None without anything to do there."""
        letters = self.app.mail.get(who) or ()
        if not letters and not self.sending(who):
            return (), False
        return access.mailboxes, bool(self.room_for(who, self.with_items(letters)))

    @staticmethod
    def with_items(letters):
        return sum(bool(letter.get("item_id")) for letter in letters)

    def at_mailbox(self, who):
        """What there is to do at the mailbox of the trip."""
        send, letters = self.sending(who), self.app.mail.get(who) or ()
        parts = [("\t", ""), self.sends(who, send), ("\n", "")] if send else []
        if letters:
            parts += [("\t", ""), self.collects(who, letters), ("\n", ""), *self.room_for(who, self.with_items(letters))]
        return parts

    def sends(self, who, send):
        return ("Send %s to %s" % (plural(len(send), "item"), listed(sorted({line.to for line in send}))), "",
                ("call", partial(self.app.bags_tab.room.open, who)))

    @staticmethod
    def collects(who, letters):
        return "Collect %s" % plural(len(letters), "mail item"), "", ("mail", who)

    def vendoring(self, who):
        """What Make room gives to a vendor. There is one in every town, so it is no stop of its own."""
        lines = [line for line in self.app.bags_tab.room.lines(who) if line.action == makeroom.VENDOR] if self.app.bags.get(who) else ()
        if not lines:
            return []
        worth = sum(line.worth for line in lines)
        what = "Vendor %s%s" % (plural(len(lines), "item"), ", about " + money(round(worth)) if worth >= 1 else "")
        return [("\t", ""), (what, "", ("call", partial(self.app.bags_tab.room.open, who))), ("  to any vendor\n", "dim")]

    def posting(self, who):
        """What Make room would send, when the trip has no stop at a mailbox."""
        send = self.sending(who)
        return [("\t", ""), self.sends(who, send), ("  at any mailbox\n", "dim")] if send else []

    def on_the_way(self, parts, who, posted=False):
        """What any vendor and any mailbox will do for: selling, sending, and then the letters to collect. Without the last two
        when the trip has `posted`, a stop at a mailbox."""
        passing = self.vendoring(who) + ([] if posted else self.posting(who))
        parts += [("\nOn the way\n", "sub"), *passing] if passing else []
        letters = () if posted else self.app.mail.get(who) or ()
        if not letters:
            return
        room = self.room_for(who, self.with_items(letters))
        parts += [("\nAfter making room\n" if room else "" if passing else "\nOn the way\n", "sub"), ("\t", ""),
                  self.collects(who, letters), ("  at any mailbox\n", "dim"), *room]

    def room_for(self, who, items):
        """What to say when the letters hold more than the bags do. Nothing while they all fit."""
        bag = self.app.bags.get(who)
        free = sum(b["free"] for b in bagsize.ordinary(bag["bags"])) if bag else items
        if free >= items:
            return []
        frees = sum(line.frees for line in self.app.bags_tab.room.lines(who))
        now = "%s free" % (plural(free, "bag slot is", "bag slots are") if free else "No bag slot is")
        make = ("Make room", "", ("call", partial(self.app.bags_tab.room.open, who)))
        if not frees:
            return [("\t\tOnly %d of the %d with an item fit: %s.\n" % (free, items, now), "warn")]
        then = ", enough for all of them." if free + frees >= items else ": %d of the %d with an item fit then." % (free + frees, items)
        return [("\t\t%s, and " % now, "warn"), make, (" frees %d%s%s\n" % (frees, " more" if free else "", then), "warn")]
