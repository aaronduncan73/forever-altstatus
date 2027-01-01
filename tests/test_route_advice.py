"""What next? sends nobody the long way round: places, hand-ins, levels, hearthstones."""
import base64
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_altstatus.quests import handins, ranking, routes, sitting
from forever_altstatus.saved import cbor
from forever_app.maps import travel
from forever_app.quests import questiedb, questplaces, routeui
from tests.test_planning_catalogue import catalogue


def source(quests):
    """{ID: (zone, x of the giver, zone and x of who takes it, XP)}, all of level 20"""
    zx = catalogue()
    zx.records = zx._quests = {i: dict(zx.records[1], name="Quest %d" % i, zone=quest[0]) for i, quest in quests.items()}
    zx.base_xp = {i: (20, quest[4]) for i, quest in quests.items()}
    zx.quest_places = lambda i: dict(start=(quests[i][0], quests[i][1], 20, "Ada"),
                                     end=(quests[i][2], quests[i][3], 20, "Bram"), do=None)
    return zx


def plan(zx, level=20, log=(), finished=(), **time):
    return zx.plan_route("Mage", "Human", level, set(), set(log), where=(1, 10, 20), finished=set(finished),
                         time=routes.Time(**time))["stops"]


def ids(stops):
    return [[quest["id"] for quest in stop["quests"]] for stop in stops]


class Places(unittest.TestCase):
    def test_a_table_written_as_a_list(self):
        """Questie numbers the places of Dun Morogh, zone 1, from 1, and that is stored as a list."""
        db = questiedb.QuestieDB.__new__(questiedb.QuestieDB)
        db.npc_meta = {"Npc-5-7": "x"}
        with patch.object(cbor, "loads", return_value=[[[30, 71]]]), patch.object(base64, "b64decode"):
            self.assertEqual(db.npc_places(5), [(1, 30, 71)])

    def places(self, sources, spots):
        db = SimpleNamespace(item_sources=lambda _item: {"vendors": [], "drops": [], "objects": [], **sources},
                             npc_places=lambda n, **_: [spots[n]], npc=lambda n: {1: "Trader"}, starters=lambda _q: [[1]], object_name=str,
                             _safe=lambda key: [None, None, [[77]]] if key.endswith("-10") else [[1]])
        zx = catalogue()
        zx.db = db
        return questplaces.QuestPlaces(zx).of(2)["do"]          # a quest of Duskwood

    def test_an_ordinary_item(self):
        spots = {1: (2, 75, 45), 10: (7, 50, 50), 11: (1, 60, 30), 12: (2, 20, 20), 13: (3, 50, 60), 14846: (3, 41, 70)}
        for sources, zone in (({"drops": [10, 11, 13]}, 3),             # Elwynn is nearer to Darkshire than Dun Morogh
                              ({"drops": [10], "vendors": [13]}, 3),    # a trader before what has to be hunted
                              ({"drops": [10, 12], "vendors": [13]}, 2),        # but nobody leaves the zone for one
                              ({"drops": [10], "vendors": [14846]}, 7)):        # the Darkmoon Faire is rarely there
            self.assertEqual(self.places(sources, spots)[0], zone, sources)

    def test_quests_of_the_gates_of_ahnqiraj_are_over(self):
        from forever_app.equipment import gearplan
        zx = catalogue()
        zx._quests, zx.records = None, {}
        rows = {"Quest-%d-S" % q: {1: "Q", 4: 51, 5: 60, 17: 1} for q in (8857, 8858, 8859, 500)}
        zx.db = SimpleNamespace(meta=rows, _safe=rows.get)
        self.assertEqual({q for q, r in gearplan.ZoneXP.quests(zx).items() if r["special"]}, {8857, 8858, 8859})


class HandIns(unittest.TestCase):
    def test_a_hand_in_does_not_bring_weak_quests_along(self):
        zx = source({1: (1, 12, 1, 12, 1500), 2: (1, 12, 1, 12, 200), 3: (1, 12, 1, 12, 1600)})
        self.assertEqual(ids(plan(zx, log={1}, finished={1})), [[1, 3], [2]])

    def test_weak_quests_alone_and_upgrades_stay(self):
        weak, strong = (dict(id=i, xp=xp, minutes=5, ready=False, upgrade=0) for i, xp in ((1, 100), (2, 1000)))
        self.assertEqual(ranking.worthwhile([weak, strong], 200), [strong])
        self.assertEqual(ranking.worthwhile([weak], 200), [weak])
        self.assertEqual(ranking.worthwhile([dict(weak, upgrade=3), strong], 200), [dict(weak, upgrade=3), strong])

    def test_xp_counts_where_it_is_handed_in(self):
        first, last = plan(source({1: (1, 12, 2, 50, 1000)}))
        self.assertEqual((first["xp"], first["later"], first["quests"][0]["later"]), (0, 1000, True))
        self.assertEqual((last["zone"], last["xp"], last["quests"][0]["ready"]), ("Duskwood", 1000, True))

    def test_a_delivery_far_away_loses_to_one_next_door(self):
        stops = plan(source({1: (1, 12, 1, 14, 900), 2: (1, 60, 3, 12, 1000)}))
        self.assertEqual(ids(stops)[0], [1])

    def test_no_time_is_planned_for_what_cannot_be_handed_in(self):
        """The way to Duskwood takes 15 minutes, which half an hour has room for only once."""
        stops = plan(source({1: (1, 12, 2, 50, 1000), 2: (1, 90, 3, 50, 1000)}), budget=30)
        self.assertEqual(ids(stops), [[1], [1]])

    def test_work_in_another_zone_counts_there_and_back(self):
        quest = dict(id=1, work=5, way=0, alone=700, ready=False, places={"do": (2, 50, 50), "end": (1, 10, 10)})
        hub = dict(zone_id=1, x=10, y=10, quests=[quest])
        handins.reckon(hub, lambda _pos, _goal: 7)
        self.assertEqual((quest["minutes"], quest["kills"], quest["later"]), (19, 700, False))
        handins.reckon(hub, lambda _pos, _goal: None)
        self.assertEqual(hub["quests"], [])

    def test_a_ticked_stop_leaves_its_hand_ins_open(self):
        first, last = plan(source({1: (1, 12, 2, 50, 1000)}))
        now = sitting.Sitting(seen=1).ticked(first, 100.0)
        self.assertEqual((now.done, now.worked), ((), (1,)))
        self.assertEqual(sitting.read(now.saved(), 1, 110.0).worked, (1,))
        after = now.ticked(last, 100.0)
        self.assertEqual((after.done, after.worked), ((1,), ()))

    def test_the_page_says_where(self):
        stops = plan(source({1: (1, 12, 2, 50, 1000)}))
        parts = []
        for hub in stops:
            hub["quests"][0]["label"] = "Quest 1"
        progress = SimpleNamespace(uncertain=False)
        routeui.stops(parts, {"stops": stops}, None, progress, None)
        text = "".join(part[0] for part in parts)
        self.assertIn("1,000 XP when handed in", text)
        self.assertIn("from Ada, hand in at stop 2)", text)
        self.assertIn("(20, hand in to Bram)", text)


class Levels(unittest.TestCase):
    def test_new_quests_open_up_on_the_way(self):
        zx = source({1: (1, 12, 1, 12, 500), 2: (1, 14, 1, 14, 300)})
        for number, need in ((1, 1), (2, 2)):
            zx.records[number].update(level=need, req=need)
            zx.base_xp[number] = need, 500
        first, second = plan(zx, level=1)
        self.assertEqual((ids([first, second]), first["level"], second["level"]), ([[1], [2]], 1, 2))
        self.assertEqual(ids(plan(zx, level=1, into=0, stops=1)), [[1]])

    def test_the_xp_they_have_counts(self):
        route = routes.QuestRoute(None, SimpleNamespace(level=5, time=routes.Time(into=2700)),
                                  routes.RouteQuests({}, {}, set(), set(), set(), None), None)
        route.gain(100)
        self.assertEqual((route.level, route.into), (6, 0))


class Casts(unittest.TestCase):
    def test_a_hearthstone_must_save_five_minutes(self):
        om = travel.OpenMap(None)
        start, home = om.find("Stormwind"), "Booty Bay"
        character = {"class": "Mage", "bags": {6948: 1}, "bind": home, "known_spells": ()}

        def casts(goal, learned):
            way = travel.plan(om, start, om.find(goal), 1, 20, known=learned, character=character)
            return [leg["kind"] for leg in way["legs"]].count("teleport")
        self.assertEqual(casts(home, None), 0)                  # the flight is quick enough
        self.assertEqual(casts(home, set()), 1)                 # and the walk isn't


class HowToGetThere(unittest.TestCase):
    """The few words above a stop name what is cast, where it leads, and a walk that takes most of the time."""

    def words(self, *legs, minutes=8):
        rows = [dict(kind=kind, seconds=seconds, **more) for kind, seconds, more in legs]
        return routeui.travel({"travel": minutes, "journey": {"legs": rows}})

    def test_a_cast_is_named_with_its_place_and_what_follows(self):
        home = "teleport", 10, {"spell": 8690, "action": "Hearth to Lakeshire"}
        self.assertEqual(self.words(home, ("walk", 462, {})), "8 min by hearthstone to Lakeshire, then on foot")
        self.assertEqual(self.words(home, ("walk", 39, {}), ("fly", 153, {})), "8 min by hearthstone to Lakeshire, then by flight")
        self.assertEqual(self.words(home, ("walk", 3, {})), "8 min by hearthstone to Lakeshire")
        for spell, action, said in ((556, "Cast Astral Recall to Ratchet", "Astral Recall to Ratchet"),
                                    (3561, "Teleport to Stormwind", "teleport to Stormwind"),
                                    (23453, "Use the transporter to Gadgetzan", "transporter to Gadgetzan")):
            self.assertEqual(self.words(("teleport", 10, {"spell": spell, "action": action})), "8 min by " + said)

    def test_a_walk_is_named_where_it_is_half_of_the_way(self):
        self.assertEqual(self.words(("walk", 88, {}), ("boat", 240, {}), ("walk", 90, {})), "8 min by boat")
        self.assertEqual(self.words(("fly", 60, {}), ("walk", 300, {})), "8 min by flight and on foot")
        self.assertEqual(self.words(("walk", 30, {}), minutes=.5), "<1 min on foot")
        self.assertEqual(routeui.travel({"travel": 8}), "8 min estimated")


if __name__ == "__main__":
    unittest.main()
