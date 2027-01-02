"""Share, at the top of the window: one file with everything, what never gets into it, and bringing one in (invented characters)."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from forever_app.maps import flightshare, flighttimes
from forever_app.program import errlog, folders
from forever_app.quests import questnotes, questshare
from forever_app.saved import bundle, playshare, swaps
from forever_app.start import companion as addon
from forever_app.window import shareui, theme
from forever_altstatus.saved import companion
from tests import realistic
from tests.realistic import lua
from tests.test_large_text import descendants
from tests.window_fixture import until
from tools import make_flights, make_questtimes

ME, BRAM = "a" * 32, "b" * 32
AT = 1798800000
SECRET = "Zanzibar"             # stands for any name that must not leave


def ledger(**more):
    """Everything the companion addon records, with a name wherever there is room for text."""
    row = dict(map=1429, level=12, zone=SECRET, part="Goldshire", kills=40, deaths=1, at=AT, s=dict(fight=3000, way=4000, away=600),
               xp=dict(quest=900, kill=1200, rest=300), money=dict(loot=120, quest=80, vendor=55, mail=7777, auction=8888, training=-99), who=SECRET)
    return {**dict(
        session=dict(start=AT, at=AT, rows={"a": row}), rows={"a": row}, areas={"a": row, "b": {**row, "part": f"{SECRET}'s Rest"}},
        mobs={"a": dict(map=1429, level=11, id=94, n=12, xp=800, part="Goldshire", diff=-1, name=SECRET, at=AT)},
        samples={1: dict(map=1429, level=12, n=6, seconds=180.25, wait=44, part="Goldshire", at=AT, target=SECRET)},
        quests={1: dict(id=33, seconds=300, level=12, at=AT, complete=True, name=SECRET)},
        zones={1429: {"items": {2589: {"name": SECRET, "parts": {"Goldshire": dict(kill=9, other=1)}}}}},
        runs={1: dict(map=36, name=SECRET, start=AT, at=AT + 3600, difficulty=1, bosses={1: 639}, outside=60,
                      parts={1: dict(level=18, party={1: 18, 2: 0}, s=dict(fight=1500), xp=dict(kill=900), kills=80, mobs={17: dict(n=80, xp=900)},
                                     leader=SECRET)})}, note=SECRET), **more}


def characters(*ledgers):
    saved = {"v": 2, "addon": "1.23.0", "game": "1.60.1", "chars": {f"Who {n}": {"class": "MAGE", "ledger": one} for n, one in enumerate(ledgers)}}
    found = companion.recordings(saved)
    return playshare.mine(found["ledgers"], dict.fromkeys(found["ledgers"], "Mage"), questnotes.scrubber({SECRET}), found["diagnostics"][0])


class Home(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for swap in shareui.KINDS:
            moved = patch.object(swap, "path", self.home / swap.file)
            moved.start()
            self.addCleanup(moved.stop)

    def whole(self, play=None, sender=BRAM, by="", reuse=True, quest=33, seconds=300):
        """Everything from another player."""
        records = {questshare.SWAP: [questshare.Record(quest, ((12, seconds),), "2026-12")],
                   flightshare.SWAP: [flightshare.Record(1, 5, 3276, (132,), "2026-12", "1.60.1")],
                   playshare.SWAP: play or characters(ledger())}
        return {"format": swaps.WHOLE, "version": 1, "parts": [swap.pack(found, sender, by, reuse) for swap, found in records.items()]}


class WhatLeaves(Home):
    def test_everything_useful_and_no_name(self):
        record, = characters(ledger())
        text = json.dumps(playshare.SWAP.pack([record], ME, "", True))
        for private in (SECRET, "Who", "mail", "auction", "vendor", "training", "7777", "8888", str(AT)):
            self.assertNotIn(private, text)
        self.assertEqual((record.cls, record.month, record.count, record.kills), ("MAGE", "2027-01", 7000, 40))
        self.assertEqual(record.lists["zones"][0]["money"], {"loot": 120, "quest": 80})
        self.assertEqual([row.get("area") for row in record.lists["areas"]], ["Goldshire", None])        # one was named like a character
        self.assertEqual(record.lists["drops"], [{"map": 1429, "item": 2589, "area": "Goldshire", "amounts": {"kill": 9, "other": 1}}])
        self.assertEqual(record.lists["fights"][0]["seconds"], 180.25)
        run, = record.lists["runs"]
        self.assertEqual((run["seconds"], run["bosses"], run["parts"][0]["mobs"]), (3600, [639], [[17, 80, 900]]))

    def test_only_listed_fields_are_taken_in(self):
        good = playshare.SWAP.pack(characters(ledger()), BRAM, "", False)
        self.assertEqual(len(playshare.SWAP.unpack(good)), 1)
        for change in (lambda c: c.update(name="Ada"), lambda c: c["zones"][0].update(zone="Elwynn"), lambda c: c["zones"][0]["s"].update(nap=3),
                       lambda c: c["kills"][0].update(n=-1), lambda c: c["kills"][0].update(map="x"), lambda c: c["drops"][0].update(area="a\nb"),
                       lambda c: c["runs"][0].update(name="Deadmines"), lambda c: c["runs"][0]["parts"][0].update(level=99),
                       lambda c: c.update({"class": "NINJA"}), lambda c: c["runs"][0].pop("bosses"), lambda c: c["fights"].append(7)):
            doc = json.loads(json.dumps(good))
            change(doc["characters"][0])
            with self.subTest(doc=doc["characters"][0].keys()), self.assertRaises((ValueError, KeyError)) as caught:
                playshare.SWAP.unpack(doc)
            self.assertIs(type(caught.exception), ValueError)

    def test_full_lists_still_fit(self):
        row = dict(map=1429, level=60, n=123456, xp=1234567.25, part="A rather long name of a place")
        full = ledger(mobs={n: {**row, "id": n + 1} for n in range(1000)}, samples={n: row for n in range(500)},
                      zones={z: {"items": {i: {"parts": {f"Place {p}": dict(kill=9) for p in range(8)}} for i in range(1, 121)}} for z in range(1, 41)})
        found = characters(*[full] * 4)
        kept = playshare.fitting(found, 4_000_000)
        self.assertLess(len(kept), 4)
        self.assertGreater(len(kept), 0)
        self.assertLess(len(bundle.encode(self.whole(kept))), swaps.LIMIT)

    def test_a_saved_file_never_replaces_another(self):
        first, second = (bundle.save(self.whole(), self.home) for _ in range(2))
        self.assertNotEqual(first, second)
        self.assertEqual(bundle.read(first, shareui.KINDS), bundle.read(second, shareui.KINDS))


class WhatComesIn(Home):
    def test_a_newer_file_takes_the_place_of_the_older(self):
        play, two = playshare.SWAP, characters(ledger(), ledger())
        sent = play.unpack(play.pack(two, BRAM, "", False))
        self.assertEqual(play.state(sent), swaps.NEW)
        play.add(sent)
        self.assertEqual((play.state(sent), len(play.load()[1])), (swaps.SAME, 2))
        longer = ledger()
        longer["rows"] = {**longer["rows"], "b": {**longer["rows"]["a"], "map": 40, "s": {"fight": 90_000}}}
        newer = play.unpack(play.pack(characters(longer), BRAM, "", False))
        self.assertEqual(play.state(newer), swaps.NEWER)
        play.add(newer)
        self.assertEqual((play.load()[1], play.state(sent)), (tuple(newer), swaps.OLDER))       # the second character is gone

    def test_damaged_and_other_files(self):
        good = self.whole()
        for doc, words in (({**good, "version": 2}, "newer version"), ({**good, "more": 1}, "Unexpected"), ({**good, "parts": []}, "Unexpected"),
                           ({**good, "parts": good["parts"] * 2}, "Unexpected"), ({**good, "parts": [{"format": "x"}]}, "newer version"),
                           ({"format": "x"}, "isn't a file"), ([], "isn't a file")):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                bundle.unpack(json.dumps(doc).encode(), shareui.KINDS)
        for data in (bundle.encode(good)[:-40], b"\xff\x00", b"[" + b" " * swaps.LIMIT + b"]"):
            with self.assertRaises(ValueError):
                bundle.unpack(data, shareui.KINDS)
        alone = bundle.unpack(json.dumps(good["parts"][0]).encode(), shareui.KINDS)             # from one of the older windows
        self.assertEqual(list(alone), [questshare.SWAP])

    def test_the_windows_and_tools_for_one_kind_read_it_too(self):
        path = bundle.save(self.whole(), self.home)
        self.assertEqual([r.quest for r in questshare.SWAP.read(path)], [33])
        self.assertEqual([r.route for r in flightshare.SWAP.read(path)], [(1, 5, 3276)])
        (self.home / "sent").mkdir()
        path = path.rename(self.home / "sent" / path.name)
        records, wrong = make_questtimes.read(self.home / "sent")
        self.assertEqual(([r.quest for r in records], wrong), ([33], []))
        self.assertIn("Waiting", make_flights.add(self.home / "flights.json", [path])[0])
        private = bundle.save(self.whole(reuse=False), self.home)
        with self.assertRaisesRegex(ValueError, "permission"):
            make_flights.add(self.home / "flights.json", [private])
        only = {**self.whole(), "parts": self.whole()["parts"][2:]}
        with self.assertRaisesRegex(ValueError, "There are no quest times"):
            questshare.SWAP.bring(bundle.encode(only))

    def test_other_players_flights_replace_only_estimates(self):
        path = self.home / "times.json"
        rows = [flighttimes.Row(1, 5, n, 100 + n, source, 90, True, 30, advice) for n, source, advice in (
            (1, flighttimes.OTHERS, flighttimes.USE), (2, flighttimes.FOREVER, flighttimes.USE), (3, flighttimes.OTHERS, flighttimes.REVIEW),
            (4, flighttimes.OTHERS, flighttimes.USE), (5, flighttimes.OTHERS, flighttimes.USE))]
        path.write_text(json.dumps(dict(version=1, source={}, times={"1:5:4": 77}, choices={"1:5:5": False})))
        self.assertEqual(flighttimes.fill(flighttimes.Report(rows=rows), path), 1)
        self.assertEqual(flighttimes.stored(path)["times"], {"1:5:4": 77, "1:5:1": 101})
        flighttimes.withdraw({}, path)
        self.assertEqual(flighttimes.stored(path)["times"], {"1:5:4": 77})


def recorded(sv):
    """Ada's addon recorded all kinds of things, named after another character where there is room for a name."""
    saved = realistic._companion()
    saved["chars"]["Ada Lovelace"]["ledger"] = json.loads(json.dumps(ledger()).replace(SECRET, "Bram Stoker"),
                                                          object_hook=lambda d: {int(k) if k.isdigit() else k: v for k, v in d.items()})
    (sv / "ForeverAltStatus.lua").write_text("ForeverAltStatusDB = " + lua(saved), encoding="utf-8")


class Window(Home):
    def opened(self):
        return realistic.window(self, recorded)

    def ready(self, ui):
        until(ui, lambda: ui.app.reference.zones is not None)
        return ui.share_all()

    def test_two_clicks_save_a_file_without_a_name(self):
        with self.opened() as ui:
            until(ui, lambda: ui.app.reference.zones is not None)
            with patch.object(ui, "again"):
                ui.share_button.invoke()
            self.assertTrue(ui.app.root.winfo_children()[-1].title().startswith("Share recordings"))
            page = ui.share_all()
            self.assertIn("Times of 1 quest", page.holds.cget("text"))
            self.assertRegex(page.holds.cget("text"), r"2 hours of play by 4 characters, with \d+ kills and 1 dungeon run")
            with patch.object(folders, "downloads", lambda: str(self.home)):
                page.buttons["Save for everybody"].invoke()
                page.buttons["Save for one person"].invoke()
            everybody, one = sorted(self.home.glob("*" + bundle.ENDING), key=lambda path: len(path.name))
            self.assertIn(one.name, page.note.cget("text"))
            folders.reveal.assert_called_with(str(one))
            for path, allowed in (everybody, True), (one, False):
                found = bundle.read(path, shareui.KINDS)
                self.assertEqual({r.reuse for records in found.values() for r in records}, {allowed})
                text = path.read_text(encoding="utf-8")
                for name in ("Ada", "Lovelace", "Bram", "Stoker", "Cora", "Dora", "Maar", "SAMPLE", "PvE"):
                    self.assertNotIn(name, text)
            self.assertIn('"area": "Goldshire"', page.see().get("1.0", "end"))

    def test_another_place_when_there_is_no_downloads_folder(self):
        with self.opened() as ui:
            page, path = self.ready(ui), self.home / "mine.share.json"
            with patch.object(folders, "downloads", lambda: None), patch.object(shareui.filedialog, "asksaveasfilename", return_value=str(path)):
                page.save(True)
                self.assertTrue(path.is_file())
                with patch.object(errlog, "note"):
                    page.save(True)
            self.assertIn("exists already", page.note.cget("text"))

    def test_one_import_brings_in_every_part(self):
        path = bundle.save(self.whole(by="Fisher", quest=6), self.home)
        with self.opened() as ui:
            page = self.ready(ui)
            before = ui.zones.work.of("Ada", 6, "Elwynn Forest")
            with patch.object(shareui.filedialog, "askopenfilename", return_value=str(path)):
                bring = page.bring()
                self.assertIn("from Fisher", bring.window.winfo_children()[0].winfo_children()[0].cget("text"))
                self.assertEqual(bring.holds.cget("text").count(": new") + bring.holds.cget("text").count(": 1 new"), 3)
                self.assertFalse(any(swap.load()[1] for swap in shareui.KINDS))         # nothing is kept yet
                bring.accept.invoke()
                self.assertEqual([len(swap.load()[1]) for swap in shareui.KINDS], [1, 1, 1])
                self.assertNotEqual(ui.zones.work.of("Ada", 6, "Elwynn Forest"), before)
                self.assertTrue(page.bring().accept.instate(["disabled"]))              # the same file once more
            path.write_bytes(path.read_bytes()[:-30])
            with patch.object(shareui.filedialog, "askopenfilename", return_value=str(path)):
                self.assertIsNone(page.bring())
            self.assertIn("Nothing was changed", page.note.cget("text"))

    def test_your_own_file_and_made_up_characters(self):
        with self.opened() as ui:
            page = self.ready(ui)
            path = bundle.save(page.yours.document(True), self.home)
            with patch.object(shareui.filedialog, "askopenfilename", return_value=str(path)):
                self.assertIsNone(page.bring())
            self.assertIn("You made this yourself", page.note.cget("text"))
            with patch.object(folders, "EXAMPLE", True):
                page = ui.share_all()
            self.assertIn("made up", page.holds.cget("text"))
            self.assertTrue(page.buttons["Save for everybody"].instate(["disabled"]))

    def test_the_button_fits_in_a_small_window_with_large_text(self):
        with self.opened() as ui:
            root = ui.app.root
            root.geometry("900x600")
            ui.layout.set_text_size(14)
            root.update()
            shown = sorted((w for w in ui.toolbar.winfo_children() if w.winfo_ismapped()), key=lambda w: w.winfo_x())
            self.assertIn(ui.share_button, shown)
            for left, right in zip(shown, shown[1:]):
                self.assertLessEqual(left.winfo_x() + left.winfo_width(), right.winfo_x() + 1)
            self.assertGreaterEqual(ui.share_button.winfo_width(), ui.share_button.winfo_reqwidth())

    def test_the_version_is_in_the_title_bar_and_both_are_in_about(self):
        with self.opened() as ui:
            self.assertTrue(ui.app.root.title().startswith(f"{theme.APP_NAME} {theme.VERSION}  ·  "))
            for installed, words in (("9.8.7", "9.8.7"), (None, "Not installed")):
                with self.subTest(installed=installed), patch.object(addon, "status", return_value={"installed": installed}):
                    ui.commands.run("about")
                    text = next(w for w in descendants(ui.app.root.winfo_children()[-1]) if isinstance(w, tk.Text)).get("1.0", "end")
                    self.assertIn(theme.VERSION, text)
                    self.assertIn("Companion addon\n    " + words, text)


if __name__ == "__main__":
    unittest.main()
