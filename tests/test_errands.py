"""Several errands as one trip."""
import itertools
import random
import time
import unittest
from unittest.mock import patch

from forever_app.characters.errands import MAIL, Errand
from forever_altstatus.journeys import errands
from forever_altstatus.journeys.errands import Option
from forever_altstatus.makeroom import AUCTION, SEND, VENDOR, Item, Line
from forever_altstatus.todo import RANK, SPELLS
from tests import realistic


class Planning(unittest.TestCase):
    def test_one_town_beats_two_that_are_nearer(self):
        near = {"train": [Option("t1", "Mill", 60), Option("t2", "City", 100)],
                "sell": [Option("s1", "Port", 60), Option("s2", "City", 100)]}
        apart = {"t1": {"s1": 500, "s2": 90}, "t2": {"s2": 5}, "s1": {"t1": 500, "t2": 90}, "s2": {"t2": 5}}
        trip = errands.shortest(near, apart.__getitem__)
        self.assertEqual((trip.seconds, {done for _p, done in trip.stops}), (105, {("train",), ("sell",)}))

    def test_two_at_one_spot_are_one_stop(self):
        both = {"a": [Option("x", "City", 10)], "b": [Option("x", "City", 10)]}
        self.assertEqual(errands.shortest(both, dict), errands.Trip((("x", ("a", "b")),), 10))

    def test_nothing_to_do_or_no_way(self):
        self.assertIsNone(errands.shortest({}, dict))
        apart = {"a": [Option("x", "City", 10)], "b": [Option("y", "Port", 10)]}
        self.assertIsNone(errands.shortest(apart, lambda _place: {}))

    def test_as_quick_as_trying_every_order(self):
        rng = random.Random(4)
        for _ in range(20):
            spots = {p: (rng.random(), rng.random()) for p in range(8)}

            def far(a, b, spots=spots):
                return abs(spots[a][0] - spots[b][0]) + abs(spots[a][1] - spots[b][1])
            todo = {e: [Option(p, str(p), sum(spots[p])) for p in rng.sample(range(8), 2)] for e in "abc"}
            best = min(sum(spots[order[0].place]) + sum(far(a.place, b.place) for a, b in itertools.pairwise(order))
                       for choice in itertools.product(*todo.values()) for order in itertools.permutations(choice))
            trip = errands.shortest(todo, lambda p, spots=spots: {q: far(p, q) for q in spots})
            self.assertAlmostEqual(trip.seconds, best)

    def test_few_places_but_every_shared_town(self):
        many = [Option(n, "Town %d" % n, n) for n in range(9)]
        kept = errands.worth_trying({"a": many, "b": [Option("z", "Town 7", 1)], "c": []})
        self.assertEqual([o.town for o in kept["a"]], ["Town 0", "Town 1", "Town 2", "Town 7"])
        self.assertNotIn("c", kept)


class OneMoreStop(unittest.TestCase):
    """The mailbox, wherever it adds the least."""
    TRIP = errands.Trip((("bank", (0,)), ("trainer", (1,))), 100)
    APART = {"bank": {"trainer": 60, "square": 10, "gate": 5}, "square": {"trainer": 55}, "gate": {"trainer": 58},
             "trainer": {"gate": 30, "square": 40}}
    START = {"bank": 40, "trainer": 90, "square": 45, "gate": 50}

    def add(self, *options, trip=TRIP, **more):
        return errands.on_the_way(trip, "mail", options, self.START, self.APART.__getitem__, **more)

    def test_the_least_out_of_the_way(self):
        self.assertEqual(self.add("square", "gate"), errands.Trip((("bank", (0,)), ("gate", ("mail",)), ("trainer", (1,))), 103))
        self.assertEqual(self.add("square").seconds, 105)

    def test_only_after_the_stops_that_make_room(self):
        self.assertEqual(self.add("square", "gate", after=2).stops[-1], ("gate", ("mail",)))

    def test_too_far_or_no_way(self):
        self.assertIsNone(self.add("square", most=4))
        self.assertIsNone(self.add("island"))
        self.assertIsNone(self.add())
        self.assertIsNone(errands.on_the_way(errands.Trip((("bank", (0,)),), 5), "mail", ["square"], self.START,
                                             lambda _place: {}, after=1))

    def test_a_trip_for_it_alone(self):
        self.assertEqual(self.add("gate", "square", trip=None), errands.Trip((("square", ("mail",)),), 45))
        self.assertIsNone(self.add(trip=None))


class InTheWindow(unittest.TestCase):
    def test_the_page_names_every_errand(self):
        with patch("forever_app.quests.voidquest.training", return_value={"now": [1, 2], "next": []}), realistic.window(self) as ui, \
                patch.object(ui.app.saving, "persist_settings"):
            page = ui.app.routes.errands
            box = ui.characters.todo
            self.assertEqual(box.trip.cget("text"), "Errands")
            for who in ui.app.by_name:
                page.open(who)
                end = time.monotonic() + 20
                while who not in page.trips and time.monotonic() < end:
                    ui.app.root.update()
                    time.sleep(.01)
                text = ui.app.panel.drawer_text.get("1.0", "end")
                self.assertIn("Errands for " + who, text)
                self.assertNotIn("Working out", text)
                wanted = [a.what for a in ui.characters.found_for(who) if a.kind in (SPELLS, RANK)]
                self.assertTrue(wanted)
                for what in wanted:
                    self.assertIn(what, text)

    def test_a_mailbox_for_what_make_room_sends(self):
        def send(to, **more):
            return Line(SEND, Item(1, "Thing", 1, 1), "to " + to, 1, to=to, **more)
        with realistic.window(self) as ui:
            app, page = ui.app, ui.app.routes.errands

            def words(lines, letters=()):
                parts = []
                app.mail["Ada"] = letters
                with patch.object(ui.bags.room, "lines", return_value=lines):
                    page.on_the_way(parts, "Ada")
                return "".join(part[0] for part in parts)
            self.assertEqual(words([send("Bram", trip=False), Line(AUCTION, Item(1, "Thing", 1, 1), "")]), "")
            both = [send("Dora"), send("Bram"), send("Bram")]
            self.assertEqual(words(both), "\nOn the way\n\tSend 3 items to Bram and Dora  at any mailbox\n")
            self.assertEqual(words(both, [{"item_id": 1}]).count("On the way"), 1)
            junk = [Line(VENDOR, Item(n, "Junk", 1, 1), "junk", 1, 74) for n in (1, 2)]
            self.assertEqual(words(junk), "\nOn the way\n\tVendor 2 items, about 1s 48c  to any vendor\n")
            self.assertEqual(words([*junk, *both], [{"item_id": 1}]).count("On the way"), 1)
            self.assertIn("\nOn the way\n\tCollect 1 mail item", words([], [{"item_id": 1}]))
            app.bags.pop("Ada")
            self.assertEqual(words(both), "")

    def test_the_mailbox_is_a_stop(self):
        """After the bank when the letters don't fit before, and with what there is to do."""
        with realistic.window(self) as ui:
            app, page = ui.app, ui.app.routes.errands
            access = app.routes.access_for("Ada")
            bank = access.serving("Banker")[0]
            box = dict(bank, name="Mailbox", spot=(bank["spot"][0], bank["spot"][1] + 20, bank["spot"][2]))
            todo = [Errand("Put 1 item in the bank", [bank], frees=True)]
            for crowded in (False, True):
                trip, places = page.plan(todo, access, [box], crowded)
                self.assertEqual({done for _spot, done in trip.stops}, {(0,), (MAIL,)})
            self.assertEqual(trip.stops[-1], (box["spot"], (MAIL,)))
            self.assertTrue(app.mail["Ada"])
            page.trips["Ada"] = todo, [], trip, places
            line = Line(SEND, Item(1, "Thing", 1, 1), "to Bram", 1, to="Bram")
            with patch.object(ui.bags.room, "lines", return_value=[line]):
                page.open("Ada")
            text = app.panel.drawer_text.get("1.0", "end")
            self.assertRegex(text, r"Mailbox  [\d.]+, [\d.]+  .*Map\n\tSend 1 item to Bram\n\tCollect \d+ mail items?\n")
            self.assertNotIn("at any mailbox", text)
            self.assertIn("2 things to do", text)


if __name__ == "__main__":
    unittest.main()
