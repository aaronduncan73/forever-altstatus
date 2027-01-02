"""The route of What next? for each character, worked out once for its page and for the to-do list."""
from dataclasses import replace
from functools import partial
import time
from typing import Any, NamedTuple

from forever_altstatus.quests import chains, dropping, logroom
from forever_altstatus.quests.ranking import LOG
from forever_altstatus.quests.routes import Finished, Journey
from forever_app.equipment.gearplan import HORDE_RACES
from forever_app.program import background, errlog
from forever_ui.jobs import Slot
from forever_app.saved.questheadway import Progress
from forever_app.saved.questlog import ODD_DATA
from forever_app.saved.snapshot import worker_view
from forever_app.quests import droplines
from forever_app.quests.whatnext import Evening
from forever_app.saved import whereabouts


class Planned(NamedTuple):
    """One character's route, or what went wrong with it."""
    where: tuple | None = None              # (zone ID, x, y) it starts from
    journeys: Any = None                    # the ways to its stops
    route: dict[str, Any] | None = None
    error: Exception | None = None


class RoutePlans:
    """One route is worked out at a time, on another thread: it takes a second or two. `routes` is the RoutePanel."""

    def __init__(self, routes):
        self.routes, self.app = routes, routes.app
        self.known = {}             # character -> (what the route was made from, Planned)
        self.wanted = {}            # character -> what to call with it. The first of them is next
        self.working = Slot()
        self.roads = False          # whether the walking routes were read once
        self.followers = []         # called with a character whenever their route is ready
        self.app.snapshot.on_reset(self.forget)

    def forget(self):
        """The saved files were read again, so whoever wants a route asks again."""
        self.known.clear()
        self.wanted.clear()
        self.working.clear()

    # ---- Asking for one --------------------------------------------------------------
    def get(self, who):
        """Their route, if it is worked out and nothing that it was made from has changed."""
        made_from, planned = self.known.get(who, (None, None))
        return planned if planned and made_from == self.made_from(who) else None

    def ask(self, who, answer):
        """`answer(Planned)`: now if it is known, otherwise as soon as it is, before anybody else's."""
        planned = self.get(who)
        if planned:
            answer(planned)
        else:
            self.wanted = {who: [*self.wanted.pop(who, ()), answer], **self.wanted}
            self.next()

    def want(self, names):
        """Have these worked out as well, one after another. The followers hear of each."""
        for who in names:
            if who not in self.wanted and not self.get(who):
                self.wanted[who] = []
        self.next()

    # ---- One after another -----------------------------------------------------------
    def next(self):
        who = next(iter(self.wanted), None)
        if who is None or self.working.owner is not None:
            return
        request = object()
        self.working.start(request)
        begin = partial(self.begin, request, who)
        if self.roads:
            begin()
        else:                       # the first time they take half a second to read
            background.start(self.app.callbacks, partial(self.app.zones_tab.walking, self.app.game_addons, self.app.by_name[who]), begin, begin)

    def begin(self, request, who, _roads=None):
        if self.working.owner is not request:
            return
        self.roads, made_from = True, self.made_from(who)
        finish = partial(self.finish, request, who, made_from)
        try:
            work = self.prepare(who)
        except (*ODD_DATA, ArithmeticError) as error:
            errlog.note()
            finish(Planned(error=error))
        else:
            background.start(self.app.callbacks, work, finish, lambda error: finish(Planned(error=error)), rests=True)

    def finish(self, request, who, made_from, planned):
        if not self.working.finish(request):
            return                                      # the saved files were read again meanwhile
        if made_from == self.made_from(who):            # otherwise something was chosen meanwhile: once more
            self.label(who, planned.route)
            self.known[who] = made_from, planned
            for answer in self.wanted.pop(who, ()):
                answer(planned)
            for follow in self.followers:
                follow(who)
        self.next()

    # ---- What a route is made from ---------------------------------------------------
    def made_from(self, who):
        """What it depends on that can change without the saved files being read again."""
        zones, evening = self.app.zones_tab, Evening(self.routes, who, self.app.by_name[who])
        return (self.app.reference.zones, evening.minutes, evening.sitting, self.routes.route_first.get(evening.owner),
                zones.zone_above(), self.rewards(who), zones.book, self.app.settings.get("journeys_off"))

    def rewards(self, who):
        """{quest: how much its best reward improves what they wear}"""
        best = {}
        for zone in (self.app.zones_tab.zone_upgrades(who)[0] or {}).values():
            for quest, gives in zone["quests"].items():
                best[quest] = max([gain for _item, gain, _source in gives] + [best.get(quest, 0)])
        return best

    def prepare(self, who):
        """Read what the window knows now. -> the work left for another thread, which gives what was Planned"""
        app, routes, evening = self.app, self.routes, Evening(self.routes, who, self.app.by_name[who])
        zx, row = app.reference.zones, evening.sitting.reached(app.by_name[who])
        zx.quests()
        where = evening.sitting.at or routes.where_is(who)
        done = app.reference.plan.completed.get(who, set()) | set(evening.sitting.done)
        log, now = app.quest_logs.get(who, ()), evening.in_log()
        worked = set(evening.sitting.worked)                    # and still to be handed in
        finished = Progress(app, who).finished(log)
        journeys = routes.quest_journey(zx, dict(row, used=evening.sitting.waiting(time.time())), who)
        plan_route = partial(
            worker_view(zx).plan_route, row["class"], row["race"], row["level"], done, pace=app.zones_tab.zone_pace(), where=whereabouts.middle(where),
            rewards=self.rewards(who), above=app.zones_tab.zone_above(),
            finished=Finished(finished | worked, finished.short - worked, finished.left),
            journey=journeys, skills=app.prof_rows.get(who), reputations=app.reps.get(who), spells=row.get("known_spells"),
            factions=app.factions, first=routes.route_first.get(evening.owner), lockouts=app.loaded.get("lockouts", {}).get(who))
        read = replace(self.reader(who, zx, frozenset(done), journeys), held=len(now - done))
        time_left = replace(evening.sitting.time(evening.minutes), into=row.get("xp") or 0, rested=row.get("rest_xp_est") or 0,
                            follow=evening.steps(zx))
        could_go = droplines.candidates(app, who, now - done, done, time_left.follow | worked) if LOG - read.held < logroom.TIGHT else ()

        def without(dropped):
            return plan_route(in_log=now - dropped, time=replace(time_left, skipped=time_left.skipped | dropped))

        def work():
            route = chains.explain(without(frozenset()), read)
            route["drop"] = dropping.advise(route, could_go, read.held, time_left.budget, without)
            if journeys:
                journeys.let_go()
            return Planned(where, journeys, route)
        return work

    def reader(self, who, zx, done, journeys):
        """What the answers about quest chains are made from."""
        row, view = self.app.by_name[who], worker_view(zx)
        return chains.Reader(view, partial(view.chain_line, cls=row["class"], race=row["race"]), done, self.rewards(who),
                             max(self.app.zones_tab.zone_above(), 3), "H" if row["race"] in HORDE_RACES else "A",
                             Journey.bind(view.travel_minutes, journeys))

    def label(self, who, route):
        """Tell quests of one name apart, for as long as the route is shown."""
        name = partial(self.routes.quest_label, self.app.reference.zones, self.app.by_name[who])
        for hub in (*route["stops"], *route["others"]) if route else ():
            for quest in hub["quests"]:
                quest["label"] = name(quest["id"], quest["name"])
            hub["unlocks"] = [(quest, name(quest, given)) for quest, given in hub["unlocks"]]
            hub["chains"] = [replace(chain, name=name(chain.quest, chain.name)) for chain in hub.get("chains", ())]
