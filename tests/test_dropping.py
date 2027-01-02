"""Which quests What next? says to abandon when the quest log is nearly full (invented quests)."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_altstatus.quests import dropping, logroom
from forever_altstatus.quests.dropping import AWAY, FAILED, GOODS, HARD, INSIDE, NEAR, NOWHERE, SPENT, Advice, Candidate, Drop
from forever_altstatus.quests.headway import Goal, Headway, Need, Stock
from forever_app.quests import droplines
from forever_app.quests.whatnext import Evening
from tests import realistic
from tests.test_first_page import until


def entry(number, status="take", ready=False, later=False):
    return dict(id=number, name="Quest %d" % number, status=status, ready=ready, later=later)


def stop(*quests, xp=1000, zone=1):
    return dict(quests=list(quests), zone_id=zone, zone="Westfall", x=5, y=5, xp=xp, kills=0, rested=0, minutes=50, travel=10)


def route(*stops, **more):
    return {"stops": list(stops), "chosen": False, **more}


def could(number, **more):
    return Candidate(number, "Quest %d" % number, **{"zone_id": 1, "zone": "Westfall", "pace": 50, **more})


class Room(unittest.TestCase):
    def test_along_a_route(self):
        stops = [stop(entry(1, "log", ready=True), entry(2), entry(3, later=True)), stop(entry(3, "log", ready=True), entry(4), entry(5))]
        self.assertEqual(logroom.along(stops, 39), [(40, 39), (40, 38)])
        self.assertEqual([logroom.over(stops, count) for count in (39, 41)], [0, 2])
        self.assertEqual(logroom.over([], 40), 0)

    def test_the_stops_after_it_come_first(self):
        stops = [stop(entry(1, "log", ready=True)), stop(entry(4), entry(5))]
        self.assertEqual([logroom.spare(stops, 37, number) for number in (1, 2)], [2, 4])


class Order(unittest.TestCase):
    def test_who_goes_first(self):
        planned = route(stop(entry(9, "log")), dungeon=[(7, "", "")], tough=[(5, "", 44, 44)], waiting=[(4, "")], group=[{"id": 6}])
        found = dropping.ranked(planned, [
            could(8), could(7), could(6), could(5), could(4), could(3, zone_id=2), could(2, why=GOODS, goods="Silk"), could(1, why=SPENT),
            could(10, why=FAILED), could(9)])
        self.assertEqual([(d.quest, d.why) for d in found], [
            (1, SPENT), (10, FAILED), (2, GOODS), (3, AWAY), (4, NOWHERE), (5, HARD), (6, HARD), (7, INSIDE), (8, NEAR)])

    def test_little_xp_for_the_time_first_and_upgrades_last(self):
        found = dropping.ranked(route(), [could(1, upgrade=True, pace=1), could(2), could(3, pace=20), could(4, pace=float("inf"))])
        self.assertEqual([d.quest for d in found], [3, 2, 4, 1])


CANDIDATES = range(21, 29)


class Advise(unittest.TestCase):
    def advise(self, count, other, candidates=CANDIDATES, now=None):
        self.asked = []
        return dropping.advise(now or route(stop(entry(1, "log"))), [could(n) for n in candidates], count, 60,
                               lambda quests: self.asked.append(quests) or other)

    def test_only_as_many_as_the_better_route_needs(self):
        better = route(stop(entry(1, "log"), entry(2), entry(3), xp=3000))
        advice = self.advise(39, better)
        self.assertEqual(self.asked, [frozenset(range(21, 26))])
        self.assertEqual([d.quest for d in advice.drops], [21])
        self.assertEqual([quest for quest, _name, _hub in advice.makes_room], [2, 3])
        self.assertEqual(advice.gain, 2000)
        self.assertEqual(len(self.advise(40, better).drops), 2)

    def test_a_route_that_is_hardly_better_is_not_worth_it(self):
        for other in (route(stop(entry(2), xp=1020)), route(stop(entry(1, "log"), xp=3000)), route(stop(entry(2), xp=3000), chosen=True)):
            advice = self.advise(40, other)
            self.assertEqual((len(advice.drops), advice.makes_room), (5, ()))

    def test_enough_to_have_some_room(self):
        self.assertEqual(len(self.advise(37, route()).drops), 2)
        self.assertEqual(len(self.advise(37, route(), [21]).drops), 1)

    def test_nothing_to_drop_plans_nothing(self):
        self.assertIsNone(self.advise(40, route(), []))
        self.assertEqual(self.asked, [])


class Files(unittest.TestCase):
    """What a character's files say about one quest."""

    def setUp(self):
        self.record = dict(name="Old Saws", zone=1, classes=0, special=False, req=1)
        self.details = {"starts": [("npc", 1, "Ada", "")], "level": 20}
        self.headway, self.spent, self.item, self.keep = Headway(0), False, {"class": 7}, ()
        self.sources = dict(drops=[], objects=[], quests=[], vendors=[3])

    def candidate(self, quest=5, log=(5,)):
        db = SimpleNamespace(item_sources=lambda _item: self.sources, item=lambda _item: self.item)
        places = dict(start=(1, 1, 1, "Ada"), do=None, end=(2, 1, 1, "Bram"))
        zones = SimpleNamespace(info=lambda _quest: self.record, quest_places=lambda _quest: places, top_zone=lambda zone: zone,
                                zone_name=lambda zone: "Zone %d" % zone, xp_at=lambda _quest, _level: 500)
        reading = SimpleNamespace(zones=zones, details=lambda _quest: self.details, row={"level": 20}, wanted={5},
                                  spent=lambda *_: self.spent, upgrades=lambda: {5},
                                  progress=SimpleNamespace(uncertain=False, horde=False, db=db, quest=lambda *_: self.headway))
        app = SimpleNamespace(zones_tab=SimpleNamespace(zone_pace=lambda: {"quests": {}, "zones": {}, "count": 0}))
        self.reading = reading
        with patch.object(droplines, "QuestLog", lambda *_: reading):
            return next((found for found in droplines.candidates(app, "Ada", log, set(), self.keep) if found.quest == quest), None)

    def test_not_started(self):
        found = self.candidate()
        self.assertEqual((found.quest, found.why, found.zone_id, found.pace, found.upgrade), (5, None, 2, 500, True))

    def test_what_stays(self):
        self.assertIsNone(self.candidate(6607, (6607,)))                         # Artisan Fishing
        for change in ({"classes": 4}, {"special": True}, {"pre_all": [77]}, {"max_level": 10}, {"exclusive": [6]}):
            with self.subTest(change), patch.dict(self.record, change):
                self.assertIsNone(self.candidate(log=(5, 6)))
        for starts in ([("item", 1, "Torn Page", "")], []):
            with patch.dict(self.details, starts=starts):
                self.assertIsNone(self.candidate())
        self.keep = (5,)
        self.assertIsNone(self.candidate())

    def test_nothing_ready_or_started(self):
        part = Need("Chapter", 1, 1, made_by=(1, "Pages", (Need("Page", 2, 1, bags=1),)))
        for headway in (Headway(1), Headway(0, goals=(Goal("monster", "Wolf", 2, 8),)), Headway(0, (Need("Silk", 1, 5, bank=1),)),
                        Headway(0, (Need("Silk", 1, 5, mail=1),)), Headway(0, (part,)), Headway(0, other_work=True)):
            self.headway = headway
            self.assertIsNone(self.candidate())
        self.headway = Headway(0, goals=(Goal("monster", "Wolf", 0, 8),))
        self.assertIsNotNone(self.candidate())

    def test_failed_and_spent(self):
        self.headway = Headway(-1, goals=(Goal("monster", "Wolf", 2, 8),))
        self.assertEqual(self.candidate().why, FAILED)
        self.spent = True
        self.assertEqual(self.candidate().why, SPENT)
        self.details["starts"] = [("item", 1, "Torn Page", "")]
        self.assertIsNone(self.candidate())

    def test_goods_that_nobody_has(self):
        self.headway = Headway(0, (Need("Silk", 1, 5), Need("Wool", 2, 5)))
        self.assertEqual((self.candidate().why, self.candidate().goods), (GOODS, "Silk and Wool"))
        self.sources["drops"] = [4]
        self.assertIsNone(self.candidate().why)
        self.sources["drops"], self.item = [], {"class": 12}
        self.assertIsNone(self.candidate().why)
        self.headway, self.item = Headway(0, (Need("Silk", 1, 5, others=(Stock("Bram", "bank", 5, 5),)),)), {"class": 7}
        self.assertIsNone(self.candidate().why)


class Words(unittest.TestCase):
    def said(self, count, advice):
        droplines.on_route_page(parts := [], count, advice, lambda _quest, name: name, print)
        return "".join(part[0] for part in parts)

    def test_room_enough(self):
        self.assertEqual(self.said(35, Advice((Drop(1, "Old", AWAY),))), "")

    def test_nothing_to_name(self):
        self.assertTrue(self.said(36, None).endswith("room for it. See the quest log\n"))

    def test_reasons(self):
        words = self.said(38, Advice(tuple(Drop(n, "Q%d" % n, why, "Silk", "Duskwood") for n, why in enumerate(
            (SPENT, FAILED, GOODS, AWAY, NOWHERE, HARD, INSIDE, NEAR)))))
        self.assertIn("This route fits. To take other quests as well, abandon these 8 first:\n", words)
        for line in ("Q0  gives half its XP, and nothing higher comes after it", "Q1  failed, so it has to be taken again anyway",
                     "Q2  nobody has any Silk: take it again once you do", "Q3  not started, off the route in Duskwood, can be taken again",
                     "Q4  not started, no known place to work on it, can", "Q5  not started, too hard for now, can",
                     "Q6  not started, done in a dungeon, can", "Q7  not started, in Duskwood, can"):
            self.assertIn("\t" + line, words)

    def test_what_the_room_is_for(self):
        more = tuple((n, "New %d" % n, stop(zone=1) if n < 3 else dict(stop(), zone="Duskwood")) for n in range(1, 8))
        words = self.said(40, Advice((Drop(1, "Old", AWAY),), more, 1234))
        self.assertIn("Abandon this one to make room for New 1 and New 2 in ", words)
        self.assertIn(", New 3, New 4 and New 5 in ", words)
        self.assertIn(" and 2 more. That route gives about 1,230 XP an hour more:\n", words)


class InTheWindow(unittest.TestCase):
    def test_the_page_and_the_quest_log_agree(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app, plans = ui.app, ui.routeui.plans
            app.quest_logs["Dora"] = set(range(900001, 900038)) | set(app.quest_logs.get("Dora") or ())
            going = [Candidate(900001, "Saws", zone_id=-5, zone="Far Away")]
            self.assertEqual(droplines.in_quest_log(app, "Dora"), [])
            with patch.object(droplines, "candidates", return_value=going):
                plans.want(["Dora"])
                until(ui, lambda: plans.get("Dora"))
            route = plans.get("Dora").route
            self.assertEqual([drop.name for drop in route["drop"].drops], ["Saws"])
            Evening(app.routes, "Dora", app.by_name["Dora"]).log(page := [], route)
            for parts in (page, app.panel.quest_log_parts("Dora")):
                self.assertIn("Saws  not started, off the route in Far Away, can be taken again", "".join(part[0] for part in parts))

    def test_every_real_reading_works(self):
        with realistic.window(self) as ui:
            for who, log in ui.app.quest_logs.items():
                done = ui.app.reference.plan.completed.get(who, set())
                named = {c.quest for c in droplines.candidates(ui.app, who, log, done, ())}
                self.assertLessEqual(named, set(log))


if __name__ == "__main__":
    unittest.main()
