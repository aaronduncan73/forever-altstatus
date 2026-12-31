"""The hearthstone and Astral Recall on a route: which one it takes, when each is ready again, and what Done remembers of them."""
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_altstatus.journeys import casts
from forever_altstatus.quests.sitting import Sitting, read
from forever_app.maps import travel
from forever_app.quests.stopjourneys import QuestJourneys
from forever_app.quests.whatnext import Evening
from tests import realistic
from tests.test_planning_catalogue import catalogue
from tests.window_fixture import route_shown

RECALL, HEARTHSTONE, GHOST_WOLF = casts.RECALL, casts.HEARTHSTONE, 2645
SHAMAN = {"class": "Shaman", "bind": "the inn", "bags": {6948: 1}, "known_spells": {RECALL}}
WARRIOR = {**SHAMAN, "class": "Warrior", "known_spells": set()}
MINUTE = 60 * travel.RUN / travel.DETOUR        # yards on the map that take a minute on foot
NOW = 1797930000.0


def land():
    """Open ground with one inn, where nobody flies and either cast takes 10 seconds."""
    return SimpleNamespace(docks={1: []}, stops={}, landings={}, schedule={}, paths=(), times={}, flight_points=lambda _side: (),
                           find=lambda _name: (0, 0, 0), place_name=lambda _spot, reach=0: "the inn", subzones=(),
                           travel={"speeds": [(GHOST_WOLF, 40)], "teleports": [(RECALL, None, None, 10, (), False),
                                                                             (HEARTHSTONE, 6948, None, 10, (), False)]})


def planner(row, **more):
    """`at` in these tests: (zone, 0, minutes on foot to the inn)."""
    made = QuestJourneys(land(), str, 1, 36, set(), {**row, **more})
    made._spot = lambda _zone, _x, y: (0, 0, y * MINUTE)
    return made


def stop(zone, away, minutes=0):
    return {"zone_id": zone, "zone": "Duskwood", "x": 0, "y": away, "minutes": minutes, "travel": 99, "journey": {"legs": ()}}


def follow(ways, start, *stops):
    """What it casts on the way to each stop: R, H, or - for nothing."""
    pos, words = start, ""
    for hub in stops:
        ways.again(pos, hub)
        cast = [leg["spell"] for leg in hub.get("journey", {}).get("legs", ()) if leg["kind"] == "teleport"]
        words += "-" if not cast else "R" if cast == [RECALL] else "H" if cast == [HEARTHSTONE] else "?"
        pos = hub["zone_id"], hub["x"], hub["y"]
    return words


class Worth(unittest.TestCase):
    """What a cast has to save: Astral Recall one minute, the hearthstone five."""

    def cast(self, away, row, **more):
        return follow(planner(row, **more), (1, 0, away), stop(2, 0))

    def test_each_goes_by_its_own(self):
        for away, shaman, warrior in ((1.1, "-", "-"), (1.3, "R", "-"), (5.1, "R", "-"), (5.3, "R", "H"), (9, "R", "H")):
            with self.subTest(away=away):
                self.assertEqual((self.cast(away, SHAMAN), self.cast(away, WARRIOR)), (shaman, warrior))
                self.assertEqual(self.cast(away, SHAMAN, used={RECALL: 9}), warrior)        # then the hearthstone comes second
        self.assertEqual(self.cast(9, SHAMAN, used={RECALL: 9, HEARTHSTONE: 9}), "-")

    def test_what_it_has_to_save_is_not_part_of_the_time(self):
        hub = stop(2, 0)
        planner(SHAMAN).again((1, 0, 9), hub)
        self.assertAlmostEqual(hub["travel"], 10 / 60)

    def test_many_routes_are_compared_with_care(self):
        ways, plain = planner(SHAMAN), planner(WARRIOR)
        self.assertEqual([follow(ways.careful(), (1, 0, away), stop(2, 0)) for away in (3, 9)], ["-", "R"])
        self.assertEqual(follow(ways, (1, 0, 3), stop(2, 0)), "R")      # and the traveller itself stays as it was
        self.assertIs(plain.careful(), plain)


class Clock(unittest.TestCase):
    """The minute of the route decides what they can cast."""

    def test_astral_recall_the_hearthstone_and_astral_recall_again(self):
        """Nine minutes out and back, again and again. Fifteen after the first cast it is ready, and the hearthstone is used once."""
        there_and_back = [stop(1 + n % 2, 0 if n % 2 == 0 else 9) for n in range(7)]
        self.assertEqual(follow(planner(SHAMAN), (2, 0, 9), *there_and_back), "R-H-R--")
        self.assertEqual(follow(planner(WARRIOR), (2, 0, 9), *(dict(hub, journey={"legs": ()}) for hub in there_and_back)), "H------")

    def test_the_work_at_a_stop_counts(self):
        for work, words in ((14, "RH"), (15, "RR")):
            self.assertEqual(follow(planner(SHAMAN), (1, 0, 9), stop(2, 0, work), stop(3, 0)), words[0] + "-")
            ways = planner(SHAMAN)
            ways.again((1, 0, 9), stop(2, 0, work))
            self.assertEqual(follow(ways, (4, 0, 9), stop(5, 0)), words[1], work)

    def test_what_is_not_ready_at_the_start(self):
        ways = planner(SHAMAN, used={RECALL: 4, HEARTHSTONE: 50})
        self.assertEqual(follow(ways, (1, 0, 3), stop(2, 0), stop(3, 3), stop(4, 0)), "--R")

    def test_a_fork_and_a_new_level_go_on_from_the_same_minute(self):
        ways = planner(SHAMAN)
        ways.again((1, 0, 9), stop(2, 0, 10))
        for other in (ways.fork(), ways.at_level(37)):
            self.assertEqual((other.now, other.character["used"]), (ways.now, ways.character["used"]))
            other.accept(stop(3, 0, 60))
        self.assertAlmostEqual(ways.now, 10 + 10 / 60)
        self.assertEqual([*ways.character["used"]], [RECALL])


class Inside(unittest.TestCase):
    """A stop in the zone they are in already."""

    def test_only_what_is_more_than_a_walk_gets_directions(self):
        for away, cast in ((1, "-"), (4, "R")):
            hub = stop(1, 0)
            self.assertEqual(follow(planner(SHAMAN), (1, 0, away), hub), cast)
            self.assertEqual("journey" in hub, cast == "R")
        self.assertAlmostEqual(hub["travel"], 10 / 60)

    def test_a_walk_goes_as_fast_as_they_can(self):
        """As a ghost wolf 40% faster. It used to be timed on foot."""
        for spells, minutes in ((set(), 4), ({GHOST_WOLF}, 4 / 1.4)):
            ways, hub = planner(WARRIOR, known_spells=spells), stop(1, 0)
            ways.nets = {1: None}
            self.assertAlmostEqual(ways.by_road((1, 0, 4), hub), minutes)
            ways.again((1, 0, 4), hub)
            self.assertAlmostEqual(hub["travel"], minutes)

    def test_where_they_stand_already(self):
        hub = dict(stop(1, 4), travel=0)
        planner(SHAMAN).again((1, 0, 4), hub)
        self.assertEqual(hub["travel"], 0)


class Routes(unittest.TestCase):
    def test_the_route_that_is_shown_uses_it(self):
        """The routes are compared as if it had to save five minutes. Those that are left are planned once more, by the clock."""
        zx, careful = catalogue(), set()
        leg = dict(kind="teleport", cooldown=True, spell=RECALL, reagents=[])

        def way(*_args, character, **_more):
            careful.add(bool(character.get("careful")))
            cast = RECALL not in character["used"] and not character.get("careful")
            return dict(seconds=60 if cast else 240, legs=[leg if cast else {"kind": "walk"}])
        with patch.object(travel, "plan", side_effect=way):
            ways = QuestJourneys(land(), zx.zone_name, 1, 20, set(), SHAMAN)
            stops = zx.plan_route("Mage", "Human", 20, set(), {9}, where=(7, 10, 20), journey=ways)["stops"]
        self.assertEqual(careful, {True, False})
        elapsed, ready = 0, 0
        for hub in stops:
            self.assertAlmostEqual(hub["start"], elapsed)
            self.assertEqual((hub["travel"], hub["journey"]["legs"] == [leg]), (1, True) if elapsed >= ready else (4, False))
            ready = elapsed + 15 if elapsed >= ready else ready
            elapsed += hub["travel"] + hub["minutes"]
        self.assertGreater(ready, 30)               # it was cast more than once
        self.assertEqual(ways.character["used"], {})


HUB = {"zone_id": 40, "x": 12.5, "y": 30.0, "minutes": 25, "travel": 5, "quests": [{"id": 7}]}


def by(*spells):
    return {**HUB, "journey": {"legs": [{"kind": "walk"}, *({"kind": "teleport", "cooldown": spell != 3561, "spell": spell} for spell in spells)]}}


class Remembered(unittest.TestCase):
    """What the stops that are done have cast, until it is ready again."""

    def waits(self, done, now=NOW):
        return {spell: round(minutes, 2) for spell, minutes in done.waiting(now).items()}

    def test_they_set_out_half_an_hour_ago(self):
        self.assertEqual(self.waits(Sitting().ticked(by(HEARTHSTONE), NOW)), {HEARTHSTONE: 30})
        self.assertEqual(self.waits(Sitting().ticked(by(RECALL), NOW)), {})
        self.assertEqual(self.waits(Sitting().ticked(by(23442), NOW)), {23442: 210})         # an engineer's transporter
        self.assertEqual(self.waits(Sitting().ticked(by(3561), NOW)), {})                    # a mage's teleport takes a rune

    def test_or_when_they_ticked_the_stop_before(self):
        for minutes, left in ((40, 20), (59, 1), (0, 30), (20, 30), (61, 30), (300, 30)):    # ticked late, or a long break
            done = Sitting(when=NOW - 60 * minutes).ticked(by(HEARTHSTONE), NOW)
            self.assertEqual(self.waits(done), {HEARTHSTONE: left}, minutes)

    def test_the_game_does_not_say_so_itself(self):
        """Unlike the quests that are done, it is kept when the game saves the character."""
        done = Sitting(seen=5).ticked(by(HEARTHSTONE), NOW).ticked(HUB, NOW)
        for seen in (5, 6):
            self.assertEqual(self.waits(read(done.saved(), seen, NOW + 600), NOW + 600), {HEARTHSTONE: 20}, seen)
        self.assertEqual(read(done.saved(), 5, NOW + 1800).cast, ())
        self.assertEqual((done.again().cast, done.restart().cast), (done.cast, ()))

    def test_damaged_settings(self):
        saved = Sitting(seen=5).ticked(by(HEARTHSTONE), NOW).saved()
        for damaged in (None, 7, "x", [None, 3, ["x", 1], [8690], [8690, NOW + 86400 * 9]]):
            self.assertEqual(read({**saved, "cast": damaged}, 5, NOW).cast, ())
        self.assertEqual(read({name: value for name, value in saved.items() if name != "cast"}, 5, NOW).cast, ())     # from 1.96

    def test_on_the_page(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app = ui.app
            ui.notebook.select(ui.zones.zone_frame)
            app.root.update()
            app.routes.open_next("Dora")
            route_shown(ui)
            started, made = [], app.routes.quest_journey

            def spy(zx, row, who, roads=True):
                started.append(row.get("used"))
                return made(zx, row, who, roads)
            with patch.object(app.routes, "quest_journey", spy):
                evening = Evening(app.routes, "Dora", app.by_name["Dora"])
                evening.keep(evening.sitting.ticked(by(HEARTHSTONE), time.time()))
                route_shown(ui)
            self.assertEqual({spell: round(minutes) for spell, minutes in started[-1].items()}, {HEARTHSTONE: 30})
            self.assertIn("Not ready yet, going by your stops: the hearthstone for about 30 minutes.", app.panel.drawer_text.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
