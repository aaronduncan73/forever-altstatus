"""Sharing hazards and journeys: what leaves this computer, what comes in, and what it changes."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.maps import journeyshare, travel
from forever_app.quests import questnotes
from forever_altstatus import messages
from forever_altstatus.journeys import book, exchange
from forever_altstatus.journeys.book import Book, Named
from forever_altstatus.journeys.exchange import ADD, BOTH, CHANGED, NEW, SAME, SKIP, THEIRS
from forever_altstatus.journeys.hazards import BLOCK, CIRCLE, LINE, Rule

SCRUB = questnotes.scrubber({"Ada", "Bram Stone"})


def spot(x, y, zone=1434):
    return travel.to_world(zone, x/100, y/100)


A, B = spot(38, 4), spot(33, 40)
CAMP = Rule("camp", "Ogre camp", CIRCLE, 0, (spot(44, 20)[1:],), 180, BLOCK, 0, (30, 40))
CLIFF = Rule("cliff", "Cliff", LINE, 0, (spot(30, 30)[1:], spot(31, 31)[1:]), way=1, on=False)
WALK = Named("walk", "Fishing run", A, B, "Rebel Camp", "Savage Coast", (spot(37, 25)[1:],), True, 77,
             "Keep left.\nAsk Ada.", (CAMP,))


def packed(*items, credit="Fisher", reuse=True):
    return exchange.pack(items or (CAMP, CLIFF, WALK), credit, reuse, SCRUB, travel.zone_at)


def unpacked(doc):
    return exchange.unpack(json.loads(json.dumps(doc)), travel.zone_at)


class Outgoing(unittest.TestCase):
    def test_only_the_chosen_records_without_local_names(self):
        doc = packed(replace(WALK, start_name="Bram's spot"))
        text = json.dumps(doc)
        self.assertNotIn("Ada", text)
        self.assertNotIn("Bram", text)
        self.assertEqual(doc["hazards"], [])
        sent = doc["journeys"][0]
        self.assertEqual((sent["by"], sent["quest"], sent["points"]), ("Fisher", 77, [list(WALK.points[0])]))
        self.assertEqual((doc["licence"], doc["units"], sent["zone"]), (exchange.LICENCE, exchange.UNITS, travel.zone_at(*A)))
        self.assertNotIn(str(Path.home()), text)

    def test_permission_is_given_only_when_asked(self):
        doc = packed(reuse=False)
        self.assertEqual(doc["licence"], "")
        self.assertFalse(unpacked(doc).hazards[0].reuse)

    def test_someone_elses_work_keeps_their_credit_and_their_wish(self):
        theirs = replace(CAMP, by="Bosun")
        self.assertEqual(unpacked(packed(theirs)).hazards[0].by, "Bosun")
        private = replace(theirs, reuse=False)
        with self.assertRaises(ValueError):
            packed(private)
        self.assertEqual(unpacked(packed(replace(WALK, rules=(private, CLIFF)))).journeys[0].rules[0].id, "cliff")

    def test_nothing_ticked(self):
        with self.assertRaises(ValueError):
            exchange.pack([], "", True, SCRUB, travel.zone_at)


class Incoming(unittest.TestCase):
    def test_the_same_file_twice_adds_nothing(self):
        first = exchange.offers(Book(), unpacked(packed()))
        self.assertEqual({o.state for o in first}, {NEW})
        mine = exchange.accept(Book(), [(o, ADD) for o in first])
        self.assertTrue(all(r.on for r in mine.hazards))
        mine = mine.put("hazards", replace(mine.hazards[0], on=False))      # switched off here: still the same
        self.assertEqual({o.state for o in exchange.offers(mine, unpacked(packed()))}, {SAME})
        copy = Book(tuple(replace(r, id="x" + r.id) for r in mine.hazards), mine.journeys)
        self.assertEqual({o.state for o in exchange.offers(copy, unpacked(packed()))}, {SAME})

    def test_a_conflict_waits_for_a_choice(self):
        mine = Book((replace(CAMP, radius=90, on=False),))
        offer, = exchange.offers(mine, unpacked(packed(CAMP)))
        self.assertEqual((offer.state, offer.choices[0]), (CHANGED, SKIP))
        self.assertEqual(exchange.differences(offer.old, offer.item), ["size"])
        self.assertEqual(exchange.accept(mine, [(offer, SKIP)]), mine)
        theirs = exchange.accept(mine, [(offer, THEIRS)])
        self.assertEqual([(r.radius, r.on, r.by) for r in theirs.hazards], [(180, False, "Fisher")])
        both = exchange.accept(mine, [(offer, BOTH)])
        self.assertEqual([r.radius for r in both.hazards], [90, 180])
        self.assertEqual(len({r.id for r in both.hazards}), 2)
        self.assertEqual(mine.hazards[0].radius, 90)

    def test_bad_files_are_refused(self):
        def changed(change):
            doc = json.loads(json.dumps(packed()))
            change(doc)
            return doc
        bad = [lambda d: d.update(format="other"), lambda d: d.update(version=3), lambda d: d.update(version=True),
               lambda d: d.update(script="x"), lambda d: d.update(units="pixels"), lambda d: d.update(licence="mine"),
               lambda d: d["hazards"][0].update(radius=1e9), lambda d: d["hazards"][0].update(points=[[9e5, 9e5]]),
               lambda d: d["hazards"][0].update(zone="x"), lambda d: d["hazards"][0].pop("zone"),
               lambda d: d["hazards"][0].update(name="a\u202eb"), lambda d: d["hazards"][0].update(id=""),
               lambda d: d["hazards"][0].update(code="run()"), lambda d: d["journeys"][0].update(points=[[0, 0]]*201),
               lambda d: d["journeys"][0].update(notes="a\x00"), lambda d: d["journeys"][0].update(by=5),
               lambda d: d["journeys"][0].update(reuse="yes"), lambda d: d["hazards"].append(d["hazards"][0]),
               lambda d: d.update(hazards=[], journeys=[]), lambda d: d.update(hazards=[d["hazards"][0]]*501)]
        for change in bad:
            with self.assertRaises(ValueError):
                exchange.unpack(changed(change), travel.zone_at)
        for doc in ([], None, 5, {}):
            with self.assertRaises(ValueError):
                exchange.unpack(doc, travel.zone_at)

    def test_a_full_book_is_refused_whole(self):
        full = Book(tuple(replace(CAMP, id=str(i), radius=i + 1) for i in range(book.MOST)))
        offer, = exchange.offers(full, unpacked(packed(CLIFF)))
        with self.assertRaises(ValueError):
            exchange.accept(full, [(offer, ADD)])


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "run.maproutes.json"

    def test_round_trip_never_replaces_a_file(self):
        journeyshare.write(self.path, packed())
        self.assertEqual(journeyshare.read(self.path), unpacked(packed()))
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            journeyshare.write(self.path, packed(CAMP))
        self.assertEqual(self.path.read_bytes(), before)

    def test_unreadable_files(self):
        text = json.dumps(packed(CAMP))
        for data in (b"\xff\xfe", b"{", b"["*100000, text.replace('"radius": 180', '"radius": NaN').encode(),
                     text.replace('"version": 1', '"version": 1, "version": 1').encode()):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                journeyshare.read(self.path)
        self.path.write_text(text)
        with patch.object(messages, "LIMIT", 50), self.assertRaises(ValueError):
            journeyshare.read(self.path)

    def test_your_own_file_looks_as_before_and_credit_is_kept(self):
        self.assertNotIn("reuse", json.dumps(book.document(Book((CAMP,), (WALK,)))))
        self.assertNotIn('"by"', json.dumps(book.document(Book((CAMP,), (WALK,)))))
        shared = Book((replace(CAMP, by="Fisher", reuse=False),), (replace(WALK, by="Fisher"),))
        self.assertEqual(book.parse(json.loads(json.dumps(book.document(shared)))), shared)


class Windows(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        self.addCleanup(self.root.destroy)
        self.tab = SimpleNamespace(book=Book((CAMP,), (WALK,)), app=SimpleNamespace(
            settings={}, saving=SimpleNamespace(persist_settings=lambda: None), local_names=lambda: {"Ada"}))
        self.tab.keep_book = lambda changed: setattr(self.tab, "book", changed)
        self.owner = journeyshare.Sharing(self.tab)
        self.owner.preview = lambda *_: None

    def test_what_is_read_is_what_is_sent(self):
        with patch.object(self.owner, "save", return_value="f") as save:
            window = journeyshare.ShareJourneys(tk.Toplevel(self.root), self.owner)
            self.assertTrue(window.button.instate(["disabled"]))
            window.list.selection_set("walk")
            window.toggle()
            window.credit.set("Ada")
            window.save()
            save.assert_not_called()                        # a character's name is not a public credit
            window.credit.set("Fisher")
            window.read()
            self.assertNotIn("Ada", window.text.get("1.0", "end"))
            self.assertIn("By: Fisher · please don't share it on", window.text.get("1.0", "end"))
            window.save()
        doc = save.call_args[0][1]
        self.assertEqual((len(doc["hazards"]), len(doc["journeys"])), (0, 1))
        self.assertEqual(self.tab.app.settings["share_credit"], "Fisher")

    def test_import_waits_and_can_be_undone(self):
        before = self.tab.book = Book((replace(CAMP, radius=50),))
        window = journeyshare.ImportJourneys(tk.Toplevel(self.root), self.owner)
        window.load("run", unpacked(packed(CAMP, WALK)))
        self.assertEqual(self.tab.book, before)
        self.assertEqual([choice for _, choice in window.rows.values()], [SKIP, ADD])
        window.turn()
        window.accept()
        self.assertEqual((self.tab.book.hazards[0].radius, len(self.tab.book.journeys)), (180, 1))
        window.undo()
        self.assertEqual(self.tab.book, before)

    def test_a_failed_import_changes_nothing(self):
        before = self.tab.book = Book()
        window = journeyshare.ImportJourneys(tk.Toplevel(self.root), self.owner)
        window.load("run", unpacked(packed(CAMP)))
        with patch.object(exchange, "accept", side_effect=ValueError("Invalid import")):
            window.accept()
        self.assertEqual(self.tab.book, before)
        self.owner.choose = lambda _: (_ for _ in ()).throw(ValueError("Not that."))
        window.choose()
        self.assertIn("Nothing was changed", window.note.cget("text"))


if __name__ == "__main__":
    unittest.main()
