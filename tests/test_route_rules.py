"""The rules of What next?, each by itself: the time there is, how long a quest takes, what follows, and the order (invented quests)."""
import unittest

from forever_altstatus.quests import effort, routes
from forever_altstatus.quests.experience import XP_TO_LEVEL, Took

FAR = {"do": None, "end": None, "start": None}


class Land:
    """Quests at the places the test gives them. A way costs `ways[zone]` minutes, one inside a zone nothing."""
    STOP_MINUTES, HUB_RADIUS, NEAR_HAND_IN = 45, 15, 5

    def __init__(self, places, ways, instances=()):
        self.places, self.ways, self.instances, self.db = places, ways, set(instances), None
        self.instance_names = {zone: f"Dungeon {zone}" for zone in instances}
        self.records = {qid: {"name": f"Quest {qid}", "level": 20, "zone": 1, "req": 1, "exclusive": (), **more} for qid, (more, _spots) in places.items()}

    def quest_places(self, qid):
        return {**FAR, **{kind: (*spot, kind) for kind, spot in self.places[qid][1].items()}}

    def instance_of(self, zone):
        return zone if zone in self.instances else None

    def top_zone(self, zone):
        return zone

    def zone_name(self, zone):
        return f"Zone {zone}"

    def xp_at(self, qid, level):
        return self.records[qid].get("xp", 1000) if level < 25 else 1

    def conflict(self, _a, _b):
        return False

    def estimate(self, pos, hub, journey=None):
        return 0 if pos and pos[0] == hub["zone_id"] else self.ways.get(hub["zone_id"], 5)


def quest(*spot, do=True, **more):
    return more, {"do" if do else "end": spot}


KNOWN = {"active": None, "finished": (), "counted": (), "level": 20, "follow": None, "instances": (), "counted_at": None, "pace": None, "follow_first": ()}


def plan(places, ways=None, **given):
    """All quests are in the log, unless `active` says which, and somebody stands in zone 1. Whatever isn't in KNOWN is a setting of routes.Time."""
    told, time = {**KNOWN, **given}, {name: value for name, value in given.items() if name not in KNOWN}
    land, counted = Land(places, ways or {}, told["instances"]), set(told["counted"])
    options = routes.RouteOptions(told["level"], told["pace"], {}, routes.Time(follow=frozenset(told["follow_first"]), **time), None)
    active = set(places) - counted if told["active"] is None else set(told["active"])
    known = routes.RouteQuests(land.records, told["follow"] or {}, counted, set(), active, set(told["finished"]), told["counted_at"])
    pos = 1, 50, 50
    return routes.QuestRoute(land, options, known, routes.Journey.bind(land.estimate, None)).plan(pos, {})


def ids(route):
    return [[entry["id"] for entry in stop["quests"]] for stop in route["stops"]]


class HowLong(unittest.TestCase):
    PACE = {"quests": {1: [Took(240), Took(60), Took(120)], 2: [Took(60), Took(600)], 3: [Took(6)]},
            "zones": {"Westfall": {"secs": 1500, "quests": 5}, "Duskwood": {"secs": 9, "quests": 4}}, "count": 5, "secs": 3000}

    def test_your_own_times_come_first(self):
        for qid, zone, found in ((1, "Westfall", (2, "timed")), (2, "Westfall", (5.5, "timed")), (3, "Westfall", (.5, "timed")),
                                 (9, "Westfall", (5, "zone")), (9, "Duskwood", (10, "overall"))):
            with self.subTest(qid=qid, zone=zone):
                self.assertEqual(effort.quest_minutes(self.PACE, qid, zone), found)

    def test_a_few_quests_make_no_average(self):
        self.assertEqual(effort.quest_minutes({**self.PACE, "count": 4}, 9, "Duskwood"), (None, None))
        self.assertEqual(effort.quest_minutes(None, 1, "Westfall"), (None, None))

    def test_what_it_asks_for_evens_them_out(self):
        """The more often a quest was done, the more its times weigh. One that nobody has done takes what its work does, not the average."""
        for qid, found in ((1, ((3 * 2 + 2 * 12) / 5, "timed")), (3, ((.5 + 2 * 12) / 3, "timed")), (9, (12, "counted"))):
            with self.subTest(qid=qid):
                self.assertEqual(effort.quest_minutes(self.PACE, qid, "Westfall", 12), found)
        self.assertEqual(effort.quest_minutes(None, 1, "Westfall", 12), (12, "counted"))

    def test_other_players_come_after_your_own_and_before_what_it_asks_for(self):
        """Three players' 4 minutes. They even out the 2 that it took you, in the place of what the quest asks for."""
        pace = {**self.PACE, "others": {1: effort.Others(240, 3), 9: effort.Others(240, 3)}}
        expected = (4 * 3 + 12 * 2) / 5
        for qid, counted, found in ((9, 12, (expected, "players")), (9, None, (4, "players")), (1, 12, ((2 * 3 + expected * 2) / 5, "timed")),
                                    (3, 12, ((.5 + 2 * 12) / 3, "timed")), (8, 12, (12, "counted")), (8, None, (5, "zone"))):
            with self.subTest(qid=qid, counted=counted):
                self.assertEqual(effort.quest_minutes(pace, qid, "Westfall", counted), found)

    def test_a_fight_above_ones_level_takes_half_as_long_again(self):
        easy, hard = ({q["id"]: q for q in plan({1: quest(1, 50, 50, level=level)})["stops"][0]["quests"]}[1] for level in (22, 23))
        self.assertEqual([(q["minutes"], q["hard"]) for q in (easy, hard)], [(5, False), (7.5, True)])


class HowMuch(unittest.TestCase):
    """An evening has an end. Each quest here takes 5 minutes, a look around at a stop 1, and the way to it what `ways` says."""

    def test_a_stop_may_run_a_tenth_over(self):
        for budget, fits in ((93, True), (92, False)):
            route = plan({1: quest(1, 50, 50), 2: quest(2, 50, 50)}, {2: 90}, budget=budget)
            self.assertEqual(ids(route), [[1], [2]] if fits else [[1]], budget)

    def test_no_more_stops_than_asked_for(self):
        places = {zone: quest(zone, 50, 50) for zone in range(1, 9)}
        self.assertEqual([len(plan(places, stops=stops)["stops"]) for stops in (1, 3)], [1, 3])
        self.assertEqual(len(plan(places, stops=8, budget=35)["stops"]), 3)       # 6 minutes for the first, 11 for each other

    def test_each_stop_starts_when_the_one_before_it_ends(self):
        route = plan({1: quest(1, 50, 50), 2: quest(2, 50, 50, xp=500), 3: quest(3, 50, 50, xp=100)}, {2: 7})
        self.assertEqual([stop["start"] for stop in route["stops"]], [0, 6, 19])

    def test_a_quest_is_done_once(self):
        places = {qid: quest(1 + qid % 3, 50, 50) for qid in range(1, 10)}
        done = [qid for stop in ids(plan(places)) for qid in stop]
        self.assertEqual(sorted(done), list(places))

    def test_somebody_gains_levels_on_the_way(self):
        """What comes later is planned for the level they will have then, with the quests that this opens."""
        asked = []

        def counted_at(level, done):
            asked.append((level, set(done)))
            return {3}
        places = {1: quest(1, 50, 50, xp=9000), 2: quest(2, 50, 50, xp=10), 3: quest(3, 50, 50, req=21)}
        need = XP_TO_LEVEL[19]
        for into, levels in ((need - 9000, [20, 21]), (need - 9011, [20, 20])):
            asked.clear()
            route = plan(places, active={1, 2}, counted_at=counted_at, into=into)
            self.assertEqual([stop["level"] for stop in route["stops"]][:2], levels, into)
            self.assertEqual((21, {1}) in asked, levels[-1] == 21)
            self.assertEqual({level for level, _done in asked}, {21} if levels[-1] == 21 else set())
            self.assertEqual(3 in sum(ids(route), []), levels[-1] == 21)


class HandIns(unittest.TestCase):
    def test_done_here_and_handed_in_there(self):
        """It counts for the stop where the work is, and is handed in on the way when there is time for it."""
        places = {1: ({"xp": 3000}, {"do": (1, 50, 50), "end": (2, 50, 50)}), 2: quest(2, 50, 50, xp=2500)}
        route = plan(places, {2: 12})
        self.assertEqual(ids(route), [[1], [1, 2]])
        first, last = route["stops"]
        self.assertEqual((first["xp"], first["later"], first["onward"]), (0, 3000, 12))
        self.assertEqual([(q["ready"], q["how"], q["minutes"]) for q in last["quests"]], [(True, "hand in", .2), (False, None, 5)])
        self.assertEqual(last["xp"], 5500)

    def test_time_is_kept_for_the_way_to_a_hand_in(self):
        """6 minutes here, 5 + 6 for the second stop, and then 20 + 1.2 to hand the first one in."""
        places = {1: ({"xp": 20000}, {"do": (1, 50, 50), "end": (2, 50, 50)}), 3: quest(3, 50, 50, xp=9000)}
        for budget, stops in ((40, [[1], [3], [1]]), (34, [[1], [1]])):
            self.assertEqual(ids(plan(places, {2: 20}, budget=budget)), stops, budget)

    def test_a_finished_dungeon_quest_is_handed_in_outside(self):
        places = {1: quest(1, 50, 50, do=False, zone=9), 2: quest(9, 50, 50, zone=9)}
        route = plan(places, instances={9}, finished={1})
        self.assertEqual(ids(route), [[1]])
        self.assertEqual(route["dungeon"], [(2, "Quest 2", "Dungeon 9")])

    def test_dungeons_in_order_of_their_names(self):
        places = {3: quest(9, 1, 1, zone=9), 2: quest(8, 1, 1, zone=8), 1: quest(9, 1, 1, zone=9)}
        self.assertEqual([row[0] for row in plan(places, instances={8, 9})["dungeon"]], [2, 1, 3])


class What(unittest.TestCase):
    def test_too_hard_for_now(self):
        """More than three levels above: said, the easiest first, but never planned. What isn't in the log isn't said."""
        places = {1: quest(1, 50, 50, level=30), 2: quest(1, 50, 50, level=24), 3: quest(1, 50, 50, level=23), 4: quest(1, 50, 50, level=24)}
        route = plan(places, counted={4})
        self.assertEqual((ids(route), [row[0] for row in route["tough"]]), ([[3]], [2, 1]))

    def test_what_opens_up(self):
        """The follow-ups of a stop, unless they ask for more than one level more."""
        places = {1: quest(1, 50, 50), 2: quest(1, 50, 50, req=21), 3: quest(1, 50, 50, req=22), 4: quest(1, 50, 50, xp=1)}
        for qid in 2, 3:
            places[qid][0]["pre_any"] = [1]
        route = plan(places, active={1}, counted={2, 3, 4}, follow={1: [3, 2]}, stops=1)
        self.assertEqual(route["stops"][0]["unlocks"], [(2, "Quest 2")])

    def test_the_chain_they_follow_goes_first(self):
        """Also when it is far away and gives little. Of two such stops the nearer one."""
        places = {1: quest(1, 50, 50, xp=9000), 2: quest(2, 50, 50, xp=10), 3: quest(3, 50, 50, xp=10)}
        self.assertEqual(ids(plan(places, {2: 40, 3: 30}))[0], [1])
        self.assertEqual(ids(plan(places, {2: 40, 3: 30}, follow_first={2}))[0], [2])
        self.assertEqual(ids(plan(places, {2: 40, 3: 30}, follow_first={2, 3}))[:2], [[3], [2]])

    def test_what_they_left_out_stays_out(self):
        self.assertEqual(ids(plan({1: quest(1, 50, 50), 2: quest(1, 50, 50)}, skipped=frozenset({1}))), [[2]])

    def test_log_first_and_then_the_most_xp(self):
        places = {1: quest(1, 50, 50, xp=900), 2: quest(1, 50, 50, xp=500), 3: quest(1, 50, 50, xp=600)}
        self.assertEqual(ids(plan(places, counted={1})), [[3, 2, 1]])

    def test_one_that_pays_badly_waits_for_its_own_turn(self):
        """Less than half of what the best stop gives a minute: it only fills the time that is left."""
        for xp, stops in ((295, [[1, 2]]), (294, [[1], [2]])):
            self.assertEqual(ids(plan({1: quest(1, 50, 50, xp=1000), 2: quest(1, 50, 50, xp=xp)})), stops, xp)


if __name__ == "__main__":
    unittest.main()
