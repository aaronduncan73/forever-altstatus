"""What next? says whether to carry on with a quest chain or to move on, and lets somebody follow one."""
from functools import partial
from types import SimpleNamespace
import datetime
import unittest
from unittest.mock import patch

from forever_altstatus.quests import chains, routes, sitting
from forever_app.characters import nextsteps
from forever_app.quests import chainlines, routeui, whatnext
from tests import realistic
from tests.test_first_page import until
from tests.test_planning_catalogue import catalogue



def world(quests):
    """{ID: (zone and x of the giver, zone and x of who takes it, XP, changes to its record)}"""
    zx = catalogue()
    zx.records = zx._quests = {
        i: {**zx.records[1], "name": "Quest %d" % i, "zone": q[0], "pre_all": [], **(q[5] if q[5:] else {})} for i, q in quests.items()}
    zx.base_xp = {i: (20, q[4]) for i, q in quests.items()}
    zx.quest_places = lambda i: dict(start=(quests[i][0], quests[i][1], 20, "Ada"), end=(quests[i][2], quests[i][3], 20, "Bram"), do=None)
    return zx


def after(*before, **changes):
    return {"pre_all": list(before), **changes}


def plan(zx, rewards=None, journey=None, done=(), held=1, **time):
    route = zx.plan_route("Mage", "Human", 20, set(done), {1}, where=(1, 10, 20), finished={1}, rewards=rewards, journey=journey,
                          time=routes.Time(**time))
    read = chains.Reader(zx, partial(zx.chain_line, cls="Mage", race="Human"), frozenset(done), rewards or {}, 3, "A",
                         routes.Journey.bind(zx.travel_minutes, journey), held)
    return chains.explain(route, read)


def told(route, number=1):
    parts = []
    chainlines.lines(parts, route["stops"][number - 1], (), print)
    return "".join(part[0] for part in parts)


# Quest 1 is handed in here. It opens 2, which goes to Duskwood and back, before two more here. Better things wait at 80.
LONG = {1: (1, 10, 1, 10, 900), 2: (1, 10, 2, 50, 100, after(1)), 3: (2, 50, 1, 10, 100, after(2)),
        4: (1, 10, 1, 10, 100, after(3)), 8: (1, 80, 1, 80, 9000)}


class Answers(unittest.TestCase):
    def test_carry_on_names_the_stop(self):
        zx = world({1: (1, 10, 1, 10, 900), 2: (1, 50, 1, 50, 900, after(1)), 3: (1, 90, 1, 90, 900, after(2))})
        route = plan(zx)
        chain, = route["stops"][0]["chains"]
        self.assertEqual((chain.quest, chain.answer, chain.stop, chain.step, chain.steps), (2, chains.NOW, 2, 2, 3))
        self.assertIn("Quest 2  (step 2 of 3)  Carry on: stop 2", told(route))
        self.assertEqual(route["stops"][1]["chains"], [])           # only its last step is left: a link will do

    def test_pick_it_up_and_do_it_later(self):
        way = lambda _start, _goal: {"seconds": 840, "legs": [{"kind": "walk"}]}        # noqa: E731
        route = plan(world(LONG), rewards={4: 5.1}, journey=way, budget=20)
        chain, = route["stops"][0]["chains"]
        self.assertEqual((chain.answer, chain.left, chain.xp, chain.zone, chain.minutes, chain.back),
                         (chains.LATER, 3, 300, "Duskwood", 14, True))
        self.assertIn("Pick it up, do it later\n\tIt leads to Duskwood and back, about 14 min each way. "
                      "The 3 steps left give 300 XP and a +5.1 upgrade.  Follow this chain", told(route))
        self.assertTrue(nextsteps.line("Dora", 0, route["stops"][0], print).where.endswith("  ·  Pick up Quest 2 for later"))

    def test_no_room_to_pick_it_up(self):
        """Handing in quest 1 makes room for one more. At stop 2 quest 8 needs that too."""
        for held, answer in ((39, chains.LATER), (40, chains.NO_ROOM)):
            route = plan(world(LONG), budget=20, held=held)
            self.assertEqual(route["stops"][0]["chains"][0].answer, answer)
        self.assertIn("No room for it\n\tYour quest log has no room left for it on this route. It leads to Duskwood", told(route))
        self.assertEqual(chainlines.to_pick_up(route["stops"][0]), "")

    def test_what_is_picked_up_takes_room_from_the_next(self):
        quests = {1: (1, 10, 1, 10, 900), 8: (1, 80, 1, 80, 9000)}
        for first in (10, 20):
            quests[first] = (1, 10, 2, 50, first, after(1))
            quests[first + 1] = (2, 50, 1, 10, first, after(first))
        answers = [[c.answer for c in plan(world(quests), budget=20, held=held)["stops"][0]["chains"]] for held in (38, 39, 40)]
        self.assertEqual(answers, [[chains.LATER] * 2, [chains.LATER, chains.NO_ROOM], [chains.NO_ROOM] * 2])

    def test_the_ways_are_timed_by_road(self):
        """Badlands and Burning Steppes lie side by side, and a straight line crosses the mountains between them."""
        class Ways:
            roads: dict = {1: 60, 2: 540, 3: 200}       # seconds to each zone. 2 looks like two minutes, and 3 like one

            def __call__(self, _start, goal):
                return {"seconds": 120 if goal["zone_id"] == 2 else 60, "legs": [{"kind": "walk"}]}

            def refine(self, _start, goal):
                goal["travel"] = self.roads[goal["zone_id"]] / 60
        zx = world({**LONG, 7: (3, 40, 3, 40, 9000)})
        words = told(plan(zx, journey=Ways(), budget=20))
        self.assertIn("It leads to Duskwood and back, about 9 min each way.", words)
        self.assertIn("Goes well with Elwynn Forest 40,20.", words)
        with patch.dict(Ways.roads, {3: 500}):
            self.assertNotIn("Goes well with", told(plan(zx, journey=Ways(), budget=20)))

    def test_a_way_that_is_only_guessed_gets_no_number(self):
        words = told(plan(world(LONG), budget=20))
        self.assertIn("It leads to Duskwood and back. How long that takes isn't known.", words)
        self.assertNotIn(" min", words)

    def test_somebody_else_starts_it(self):
        route = plan(world({**LONG, 2: (2, 50, 2, 50, 100, after(1))}), budget=20)
        self.assertEqual(route["stops"][0]["chains"][0].answer, chains.NOT_YET)
        self.assertIn("Leave it for now\n\tAda in Duskwood starts it.", told(route))
        self.assertEqual(chainlines.to_pick_up(route["stops"][0]), "")

    def test_a_step_that_is_too_hard(self):
        for step, answer in ((2, chains.NOT_YET), (4, chains.LATER)):
            zx = world({**LONG, step: (*LONG[step][:5], {**LONG[step][5], "req": 21})})
            route = plan(zx, budget=20)
            chain, = route["stops"][0]["chains"]
            self.assertEqual((chain.answer, chain.hurdle), (answer, chains.Hurdle(step, "Quest %d" % step, 21)))
            words = told(route)
            self.assertIn("%s can join the route from level 21." % ("It" if step == 2 else "Quest 4"), words)
            self.assertEqual("Follow this chain" in words, step == 4)       # no use as long as the next step is out of reach

    def test_a_step_that_needs_a_group(self):
        zx = world(LONG)
        zx.db.elites = lambda quest, _friends: [("Hogger", 20)] if quest == 4 else []
        with patch.object(chains.danger, "foes", return_value=None):
            route = plan(zx, budget=20)
        self.assertIn("Quest 4 needs a group.", told(route))

    def test_steps_that_are_done_or_only_send_you_on(self):
        line = [(1, 1, ""), (9, 2, "lead"), (2, 2, ""), (3, 3, ""), (4, 4, "")]
        self.assertEqual(chains.steps_left(line, 2, {3}), [2, 4])
        self.assertEqual(chains.open_steps([(5, 1, "any"), (6, 1, "any"), *line], {1}, {6}), {6, 2, 3, 4})

    def test_a_stop_that_goes_well_with_it(self):
        near = lambda start, goal: {"seconds": 120 if start[0] == 2 else 1800, "legs": [1]}        # noqa: E731
        route = plan(world({**LONG, 7: (3, 40, 3, 40, 9000)}), journey=near, budget=20)
        self.assertIn("Goes well with Elwynn Forest 40,20.", told(route))

    def test_at_most_two_and_the_rest_as_links(self):
        quests = {1: (1, 10, 1, 10, 900), 8: (1, 80, 1, 80, 9000)}
        for first in (10, 20, 30):
            quests[first] = (1, 10, 2, 50, first, after(1))
            quests[first + 1] = (2, 50, 1, 10, first, after(first))
        route = plan(world(quests), budget=20)
        hub = route["stops"][0]
        self.assertEqual([c.quest for c in hub["chains"]], [30, 20])
        chainlines.leads_on(parts := [], hub)
        self.assertEqual("".join(p[0] for p in parts), "\tAlso leads on to: Quest 10\n")

    def test_what_to_do_instead(self):
        progress = SimpleNamespace(uncertain=False, quest=lambda _quest: SimpleNamespace(hand_in=None, state=1))
        routeui.stops(parts := [], plan(world(LONG), budget=20), None, progress, print)
        self.assertIn("\tNow go on to stop 2: 9,000 XP in about 10 min.\n", [p[0] for p in parts])


class Following(unittest.TestCase):
    def test_its_steps_come_first(self):
        zx = world(LONG)
        steps = chains.open_steps(zx.chain_line(2, "Mage", "Human"), set(), {1})
        self.assertEqual(steps, {1, 2, 3, 4})
        order = [q["id"] for stop in plan(zx, follow=steps)["stops"] for q in stop["quests"]]
        self.assertEqual(list(dict.fromkeys(order)), [1, 2, 3, 4, 8])
        self.assertEqual(plan(zx, follow=steps)["stops"][0]["chains"][0].stop, 2)

    def test_a_step_without_xp_is_still_a_step(self):
        zx = world({**LONG, 2: (*LONG[2][:4], 0, after(1))})
        order = [q["id"] for stop in plan(zx, follow=frozenset({1, 2, 3, 4}))["stops"] for q in stop["quests"]]
        self.assertEqual(order[1], 2)

    def test_it_lasts_until_a_step_is_skipped(self):
        now = 1000.0
        state = sitting.Sitting(seen=5, following=2)
        self.assertEqual(sitting.read(state.saved(), 6, now).following, 2)          # also after the next logout
        self.assertEqual(sitting.read({"following": "x"}, 5, now).following, 0)
        self.assertEqual(state.restart().following, 2)
        hub = dict(zone_id=1, x=1, y=1, minutes=1, travel=1, quests=[dict(id=2, wanted=False)])
        self.assertEqual(state.skip(hub, "Westfall", datetime.date(2026, 12, 27)).following, 2)
        hub["quests"][0]["wanted"] = True
        self.assertEqual(state.skip(hub, "Westfall", datetime.date(2026, 12, 27)).following, 0)


class InTheWindow(unittest.TestCase):
    def test_follow_a_chain_and_go_back(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app, plans, page = ui.app, ui.routeui.plans, ui.details

            def shown():
                until(ui, lambda: not plans.wanted and "Your route" in page.drawer_text.get("1.0", "end"))
                return page.drawer_text.get("1.0", "end")
            app.routes.open_next("Dora")
            self.assertNotIn("Following the chain", shown())
            route = plans.get("Dora").route
            now = {q["id"]: q for stop in route["others"] for q in stop["quests"]}         # what could be done first instead
            quest = next(q for stop in route["stops"][1:] for q in stop["quests"] if q["id"] in now)
            evening = whatnext.Evening(app.routes, "Dora", app.by_name["Dora"])
            with patch.object(type(app.reference.zones), "chain_line", return_value=[(quest["id"], 1, "")]):
                evening.follow(quest["id"])
                words = shown()
                self.assertIn("Following the chain of " + quest["name"], words)
                self.assertNotIn("None of its steps", words)
                self.assertIn(quest["id"], [q["id"] for q in plans.get("Dora").route["stops"][0]["quests"]])
            with patch.object(type(app.reference.zones), "chain_line", return_value=[(999999, 1, "")]):
                plans.forget()
                app.routes.again("Dora")
                self.assertIn("None of its steps fits this route", shown())
            evening.follow(0)
            self.assertNotIn("Following the chain", shown())


if __name__ == "__main__":
    unittest.main()
