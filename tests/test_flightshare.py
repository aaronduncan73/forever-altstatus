"""Flight times swapped with other players: what leaves, what comes in, and what the planner makes of it."""
from functools import partial
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import patch

from forever_app.maps import bundledflights, flightlog as fl, flightshare as fs, flightsui, flighttimes as ft
from forever_app.maps import journeyshare, travel
from forever_app.quests import questnotes
from forever_app.saved import swaps
from forever_app.window import swapui
from tools import make_flights as review

BOSUN, CLEO = "a" * 32, "b" * 32


def record(seconds=(132,), start=5, end=3276, sender=BOSUN, by="Bosun", **more):
    return fs.Record(1, start, end, tuple(seconds), **{**dict(month="2026-12", build="1.60.1.1", sender=sender, by=by,
                                                              reuse=True), **more})


def packed(*records, sender=BOSUN, by="Bosun", reuse=True):
    return fs.SWAP.pack(records or (record(),), sender, by, reuse)


class Home(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for owner, name, file in ((fl, "PATH", fl.FILE), (ft, "PATH", ft.FILE), (fs.SWAP, "path", fs.SWAP.file)):
            moved = patch.object(owner, name, self.home / file)
            moved.start()
            self.addCleanup(moved.stop)
        self.om = travel.OpenMap(None)

    def flown(self, *seconds, start=5, end=3276, via=()):
        flights = [fl.Flight(1_766_000_000 + n, start, end, 1, s, 1, via, False, "1.60.1.1") for n, s in enumerate(seconds)]
        return {(1, start, end, via): fl.total((1, start, end, via), flights)}

    def states(self, *records):
        return [state for _, state in fs.SWAP.offers(records, partial(fs.against, self.om))]

    def check(self, flown=None):
        return ft.check(self.om, self.home / "InFlight", None, flown, fs.together(fs.SWAP.load()[1]))


class Files(Home):
    def test_only_the_flight_itself_leaves(self):
        chosen = fs.mine(self.om, {**self.flown(140, 132.44, 130), **self.flown(400, start=2, end=5, via=(6,))})
        doc = fs.SWAP.pack(chosen, fs.SWAP.sender(), "", False)
        self.assertEqual([sorted(row) for row in doc["flights"]], [["build", "from", "month", "seconds", "side", "to"]])
        self.assertEqual(doc["flights"][0]["seconds"], [130, 132.4, 140])
        self.assertRegex(doc["flights"][0]["month"], r"^20\d\d-\d\d$")
        self.assertEqual((doc["licence"], doc["by"]), ("", ""))
        self.assertEqual(fs.SWAP.sender(), doc["sender"])                # the same number next time
        with self.assertRaises(ValueError):
            fs.SWAP.pack([], fs.SWAP.sender(), "", False)

    def test_there_and_back(self):
        path = self.home / "x.flights.json"
        journeyshare.write(path, packed())
        self.assertEqual(fs.SWAP.read(path), [record()])
        with self.assertRaises(ValueError):
            journeyshare.write(path, packed())                      # never over a file

    def test_bad_files_are_refused(self):
        flight = dict(packed()["flights"][0])
        for change in (dict(format="x"), dict(version=2), dict(version=True), dict(who="Ada"), dict(sender="Ada"), dict(by=5),
                       dict(by="a\nb"), dict(licence="mine"), dict(flights=[]), dict(flights=[flight, flight]),
                       *(dict(flights=[{**flight, **bad}]) for bad in (
                           dict(side=3), {"to": 5}, {"from": True}, dict(seconds=[]), dict(seconds=[1]), dict(seconds=["9"]),
                           dict(seconds=[60] * 51), dict(month="2026-13"), dict(build="a b"), dict(who="Ada")))):
            with self.subTest(change), self.assertRaises(ValueError):
                fs.SWAP.unpack({**packed(), **change})
        for doc in ([], None, 5, {}):
            with self.assertRaises(ValueError):
                fs.SWAP.unpack(doc)
        path = self.home / "x.flights.json"
        path.write_text("{")
        with self.assertRaisesRegex(ValueError, "file of flight times"):
            fs.SWAP.read(path)


class Kept(Home):
    def test_the_same_file_twice_counts_once_and_a_newer_one_replaces(self):
        self.assertEqual(self.states(record()), [swaps.NEW])
        fs.SWAP.add([record()])
        fs.SWAP.add([record()])
        self.assertEqual(len(fs.SWAP.load()[1]), 1)
        more = record((131, 132, 133))
        self.assertEqual(self.states(record()), [swaps.SAME])
        self.assertEqual(self.states(more), [swaps.NEWER])
        fs.SWAP.add([more])
        self.assertEqual(fs.SWAP.load()[1], (more,))
        self.assertEqual(self.states(record()), [swaps.OLDER])
        fs.SWAP.add([record(sender=CLEO, by="Cleo")])
        self.assertEqual(fs.together(fs.SWAP.load()[1]), {(1, 5, 3276): (132, "From 2 players: 4 flights, 131–133 s")})
        fs.SWAP.remove({more.key})
        self.assertEqual([r.by for r in fs.SWAP.load()[1]], ["Cleo"])

    def test_odd_unknown_and_your_own(self):
        self.assertEqual(self.states(record((20,)), record(end=999999), record(start=2, end=43)), [fs.ODD, fs.UNKNOWN, fs.UNKNOWN])
        with self.assertRaisesRegex(ValueError, "yourself"):
            self.states(record(sender=fs.SWAP.sender()))

    def test_a_damaged_file_is_never_written_over(self):
        fs.SWAP.path.write_text("{")
        with self.assertRaises(ValueError):
            fs.SWAP.add([record()])
        self.assertEqual(fs.SWAP.path.read_text(), "{")

    def test_they_fill_gaps_after_your_own(self):
        known = self.om.times[2, 6][0]
        fs.SWAP.add([record((140,)), record((round(known * 1.12),) * 3, start=2, end=6)])
        rows = {r.key: r for r in self.check().rows}
        self.assertEqual({k: r.advice for k, r in rows.items()}, {"1:5:3276": ft.USE, "1:2:6": ft.REVIEW})
        self.assertEqual(rows["1:5:3276"].reason, "From Bosun: 1 flight, 140 s")
        own = {r.key: r for r in self.check(self.flown(132)).rows}["1:5:3276"]
        self.assertEqual((own.seconds, own.reason), (132, "Yours: 1 flight, 132 s"))

    def test_removing_them_takes_their_time_out_of_use(self):
        fs.SWAP.add([record((140,))])
        ft.save(self.check(), {})
        self.assertEqual(ft.load(), {(1, 5, 3276): 140})
        ft.valid(ft.PATH)
        fs.SWAP.remove({record().key})
        own = self.flown(130, start=3276, end=5)
        ft.save(self.check(own), {})
        self.assertEqual(ft.stored()["times"], {"1:3276:5": 130})
        self.assertNotIn("others", ft.stored()["source"])


class Windows(Home):
    def setUp(self):
        super().setUp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        self.addCleanup(self.root.destroy)
        self.app = SimpleNamespace(settings={}, saving=SimpleNamespace(persist_settings=lambda: None), game_addons=None, equipment={},
                                   local_names=lambda: {"Ada"}, loaded={}, combined=False, sv_dir=self.home, taxi={}, by_name={},
                                   who=SimpleNamespace(picked=lambda: None),
                                   layout=SimpleNamespace(child_window=lambda _: tk.Toplevel(self.root)))
        self.window = flightsui.FlightTimes(self.app)

    def test_import_use_and_remove(self):
        page = self.window.others
        path = self.home / "theirs.flights.json"
        journeyshare.write(path, packed(record((140,)), record((20,), start=3276, end=5)))
        bring = page.bring()
        with patch.object(swapui.filedialog, "askopenfilename", return_value=str(path)):
            bring.choose()
        self.assertEqual((bring.ticks.picked, fs.SWAP.path.exists()), ({0}, False))      # the odd one waits for a yes
        bring.accept()
        self.assertEqual(len(page.records), 1)
        self.window.save()
        self.assertEqual(ft.stored()["times"], {"1:5:3276": 140})
        page.list.selection_set("0")
        page.remove()
        self.assertEqual((page.records, self.window.report), ((), None))
        self.assertEqual(ft.stored()["times"], {})

    def test_share_what_is_ticked(self):
        self.window.flown = {**self.flown(132), **self.flown(20, start=3276, end=5)}
        share, path = self.window.others.share(), self.home / "mine.flights.json"
        self.assertEqual([r.route for r in share.ticks.chosen], [(1, 5, 3276)])
        share.credit.set("Ada")
        with patch.object(swapui.filedialog, "asksaveasfilename", return_value=str(path)) as asked:
            share.save()
            asked.assert_not_called()                               # a character's name is no credit
            share.credit.set("Fisher")
            share.save()
        self.assertEqual([(r.by, r.reuse, r.samples) for r in fs.SWAP.read(path)], [("Fisher", False, (132,))])
        self.assertEqual(self.app.settings["share_credit"], "Fisher")
        share.ticks.list.selection_set("0")
        share.ticks.list.selection_add("1")
        self.assertTrue(share.buttons["Save file…"].instate(["!disabled"]))


class Review(Home):
    def setUp(self):
        super().setUp()
        self.ledger, self.output = self.home / "ledger.json", self.home / "data/flights.json"

    def run_tool(self, *args):
        with patch("builtins.print"):
            review.main(list(args), self.ledger, self.output)

    def test_only_what_is_approved_ships(self):
        path = self.home / "theirs.flights.json"
        journeyshare.write(path, packed(record((130, 132, 133)), record((131,), start=3276, end=5)))
        self.run_tool("add", str(path))
        self.assertFalse(self.output.exists())
        name = review.key(record())
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            self.run_tool("approve", name)
        self.run_tool("approve", name, "--confirm-redistribution")
        first = self.output.read_bytes()
        self.run_tool("add", str(path))                             # again changes nothing
        self.run_tool("--check")
        self.assertEqual(self.output.read_bytes(), first)
        self.assertNotIn(BOSUN, first.decode())
        shipped = bundledflights.load.__wrapped__(self.output)
        self.assertEqual(shipped, {(1, 5, 3276): 132})
        with patch.object(bundledflights, "load", return_value=shipped):
            om = travel.OpenMap(None)
            self.assertEqual((om.flight(5, 3276, 1), om.flight(5, 3276, 2)), ((132, False), self.om.times[5, 3276]))
            ft.PATH.write_text(json.dumps(dict(version=1, source={}, times={"1:5:3276": 140}, choices={})))
            self.assertEqual(travel.OpenMap(None).flight(5, 3276, 1), (140, False))         # your own choice wins
        self.run_tool("reject", name)
        self.assertFalse(self.output.exists())

    def test_no_permission(self):
        path = self.home / "x.flights.json"
        path.write_text(json.dumps(packed(reuse=False)))
        with self.assertRaises(ValueError):
            review.add(self.ledger, [path])
        self.assertFalse(self.ledger.exists())

    def test_a_credit_is_optional(self):
        path = self.home / "x.flights.json"
        path.write_text(json.dumps(packed(by="")))
        name = review.add(self.ledger, [path])[0].partition(": ")[0]
        self.run_tool("approve", name, "--confirm-redistribution")
        self.assertEqual(bundledflights.load.__wrapped__(self.output), {(1, 5, 3276): 132})


class Names(unittest.TestCase):
    def test_a_scrubber_that_cannot_read_names_stops_the_sharing(self):
        self.assertIsNone(journeyshare.scrubber(SimpleNamespace()))
        self.assertEqual(journeyshare.scrubber(SimpleNamespace(local_names=lambda: {"Ada"}))("Ada"),
                         questnotes.scrubber({"Ada"})("Ada"))


if __name__ == "__main__":
    unittest.main()
