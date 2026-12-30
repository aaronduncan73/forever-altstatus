"""Several errands as one trip."""
import itertools
import random
import time
import unittest
from unittest.mock import patch

from forever_altstatus.journeys import errands
from forever_altstatus.journeys.errands import Option
from forever_altstatus.makeroom import SELL, SEND, Item, Line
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
                    page.mail(parts, "Ada")
                return "".join(part[0] for part in parts)
            self.assertEqual(words([send("Bram", trip=False), Line(SELL, Item(1, "Thing", 1, 1), "")]), "")
            both = [send("Dora"), send("Bram"), send("Bram")]
            self.assertEqual(words(both), "\nOn the way\n\tSend 3 items to Bram and Dora  at any mailbox\n")
            self.assertEqual(words(both, [{"item_id": 1}]).count("On the way"), 1)
            self.assertIn("\nOn the way\n\tCollect 1 mail item", words([], [{"item_id": 1}]))
            app.bags.pop("Ada")
            self.assertEqual(words(both), "")


if __name__ == "__main__":
    unittest.main()
