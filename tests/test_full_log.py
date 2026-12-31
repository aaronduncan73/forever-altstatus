"""What next? with a quest log that is nearly full, and where the people of a stop are (invented quests)."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from forever_altstatus.quests import ranking, routes
from forever_app.quests import routeui
from forever_app.quests.whatnext import Evening
from forever_app.saved.questlog import QuestLog
from tests import realistic
from tests.test_route_rules import ids, plan, quest


def pick(number, xp, status="take", **more):
    return dict(id=number, status=status, xp=xp, minutes=5, **more)


def chosen(quests, free):
    return [q["id"] for q in ranking.select_quests(quests, 45, lambda *_: False, free=free)]


class Room(unittest.TestCase):
    def test_the_best_take_what_room_there_is(self):
        quests = [pick(1, 100), pick(2, 300), pick(3, 200)]
        self.assertEqual([chosen(quests, free) for free in (0, 2, 3)], [[], [2, 3], [2, 3, 1]])

    def test_only_a_hand_in_makes_room(self):
        self.assertEqual(chosen([pick(1, 100), pick(2, 100, "log", ready=True)], 0), [2, 1])
        self.assertEqual(chosen([pick(1, 100), pick(2, 100, "log", ready=False)], 0), [2])

    def test_a_chain_they_chose_to_follow_stays(self):
        self.assertEqual(chosen([pick(1, 100, wanted=True), pick(2, 300)], 0), [1])

    def test_a_route_frees_room_as_it_goes(self):
        """Quest 1 is in the log and done at the first stop, which makes room for quest 2 at the next one."""
        places = {1: quest(1, 50, 50, xp=100), 2: quest(6, 50, 50, xp=9000, zone=6)}
        with patch.object(routes, "LOG", 1):
            self.assertEqual(ids(plan(places, {6: 1}, active={1}, counted={2})), [[1], [2]])
            self.assertEqual(ids(plan(places, {6: 1}, active={1, 77}, counted={2})), [[1]])     # nobody knows 77, but it is in the log

    def test_what_is_carried_to_a_later_stop_still_takes_room(self):
        places = {1: quest(1, 50, 50, xp=100), 2: quest(1, 50, 50, xp=200)}
        with patch.object(routes, "LOG", 1):
            self.assertEqual(ids(plan(places, active=set(), counted={1, 2})), [[2], [1]])


class Spots(unittest.TestCase):
    HUB = {"x": 63, "y": 81}

    def test_only_far_from_the_stop(self):
        self.assertEqual(routeui.spot({"where": (60.4, 63.6)}, self.HUB), " at 60,64")
        self.assertEqual(routeui.spot({"where": (62, 82)}, self.HUB), "")
        self.assertEqual(routeui.spot({"where": None}, self.HUB), "")

    def test_the_page_names_them(self):
        common = dict(level=38, xp=100, kills=0, upgrade=0, hard=False, later=False, where=(60, 64), to="Bram", **{"from": "Ada"})
        rows = [dict(common, id=1, name="New", status="take", ready=False), dict(common, id=2, name="Old", status="log", ready=False),
                dict(common, id=3, name="Done", status="log", ready=True)]
        progress = SimpleNamespace(uncertain=False, quest=lambda _q: SimpleNamespace(hand_in=None, state=1, summary=lambda: "2 of 8"))
        with patch.object(routeui, "fights", lambda _e: ""), patch.object(routeui.chainlines, "lines"), patch.object(routeui.chainlines, "leads_on"):
            routeui.quests(parts := [], dict(self.HUB, quests=rows), progress)
        text = "".join(part[0] for part in parts)
        for words in ("from Ada at 60,64)", "in the log, 2 of 8, work at 60,64)", "hand in to Bram at 60,64)"):
            self.assertIn(words, text)


class Page(unittest.TestCase):
    def test_it_says_when_the_log_is_nearly_full(self):
        with realistic.window(self) as ui:
            app = ui.app

            def said(count, drop):
                app.quest_logs["Dora"] = set(range(900001, 900001 + count))
                with patch.object(QuestLog, "to_drop", lambda _log: drop):
                    Evening(app.routes, "Dora", app.by_name["Dora"]).log(parts := [])
                return "".join(part[0] for part in parts)
            self.assertEqual(said(35, ["Old"]), "")
            self.assertIn("Quest log: 36 of 40.", said(36, []))
            self.assertNotIn("drop", said(36, []))
            self.assertIn("One has little left to gain, so you could drop it: Old. ", said(40, ["Old"]))
            self.assertIn("4 have little left to gain, so you could drop them: A, B, C and 1 more. ", said(40, ["A", "B", "C", "D"]))

    def test_what_to_drop(self):
        with realistic.window(self) as ui:
            ui.app.quest_logs["Ada"] = {176, 2}
            log = QuestLog(ui.app, "Ada")
            with patch.object(QuestLog, "spent", lambda _log, quest, _details: quest == 176):
                self.assertEqual(len(log.to_drop()), 1)
            log.plan = None
            self.assertEqual(log.to_drop(), [])


if __name__ == "__main__":
    unittest.main()
