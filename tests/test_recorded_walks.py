"""Walks recorded in game: reading them, fitting directions to them, new paths, and the review for release."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.maps import bundledjourneys, journeyshare, maprules, travel
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_altstatus.journeys import book, exchange, recorded, tracks
from forever_altstatus.journeys.book import Book, Named
from forever_altstatus.journeys.edits import Problem
from forever_altstatus.journeys.tracks import Track
from forever_ui.recorded_walks import RecordedWalks
from tests.window_fixture import opened
from tools import make_journeys as review

ZONE = 1434
OX, OY = travel.to_world(ZONE, .4, .2)[1:]


def at(x, y):
    """A spot some yards north and west of one in Stranglethorn."""
    return OX + x, OY + y


def grid():
    """A road north, a road west from its end: the long way round a square."""
    spots = [at(0, 0), at(200, 0), at(400, 0), at(400, 200), at(400, 400)]
    xs, ys = [None, *(p[0] for p in spots)], [None, *(p[1] for p in spots)]
    return travel.WalkNet(xs, ys, [(n, n+1, 200, 200, 15) for n in range(1, 5)])


def leg(*spots, zone=ZONE, gap=None, seconds=20):
    text = ";".join("%.5f,%.5f" % travel.to_zone(zone, 0, *p) for p in spots)
    return {"map": zone, "xy": text, "seconds": seconds, **({"gap": gap} if gap else {})}


def saved(*rows):
    return {"walks": {"rows": dict(enumerate(rows, 1))}}


def row(*legs, **extra):
    return {"at": 1000, "legs": dict(enumerate(legs, 1)), **extra}


CUT = [at(0, 0), at(200, 200), at(400, 400)]        # straight across


class Reading(unittest.TestCase):
    def read(self, *rows):
        return recorded.collect(saved(*rows), travel.to_world)

    def test_a_break_is_never_joined(self):
        walk, = self.read(row(leg(at(0, 0), at(50, 0)), leg(at(52, 0), at(90, 0)), leg(at(95, 0), at(150, 0), gap="paused"),
                              leg(at(-900, 0), at(-950, 0)), name="Run\x07", level=30, side=2, mounted=True))
        self.assertEqual([(len(s.points), s.gap) for s in walk.stretches], [(4, ""), (2, "paused"), (2, "a jump")])
        self.assertEqual((walk.name, walk.level, walk.side, walk.mounted, walk.swam), ("Run", 30, 2, True, False))
        self.assertAlmostEqual(walk.stretches[0].yards, 90, delta=.5)
        self.assertEqual(walk.stretches[0].seconds, 40)

    def test_a_place_without_a_map_breaks_it(self):
        lost = dict(leg(at(50, 0), at(60, 0)), map=999999)
        walk, = self.read(row(leg(at(0, 0), at(50, 0)), lost, leg(at(60, 0), at(90, 0))))
        self.assertEqual([s.gap for s in walk.stretches], ["", "a place without a map"])

    def test_nonsense_is_skipped(self):
        self.assertEqual(self.read(7, {}, row(), row(leg(at(0, 0))), row({"map": ZONE, "xy": "os.exit()"}),
                                   dict(row(leg(at(0, 0), at(9, 0))), at="now")), ())
        for junk in (None, {}, {"walks": 5}, {"walks": {"rows": 5}}):
            self.assertEqual(recorded.collect(junk, travel.to_world), ())

    def test_newest_first(self):
        old, new = row(leg(at(0, 0), at(50, 0))), dict(row(leg(at(0, 0), at(50, 0))), at=2000)
        self.assertEqual([w.at for w in self.read(old, new)], [2000, 1000])


class Trimming(unittest.TestCase):
    def test_both_ends(self):
        part = recorded.trim([(0, 0), (100, 0), (100, 100)], .25, .75)
        self.assertEqual(part, ((50, 0), (100, 0), (100, 50)))

    def test_loops(self):
        walk = [(0, 0), (100, 0), (100, 60), (140, 60), (105, 2), (200, 0)]
        kept, gone = recorded.straighten(walk)
        self.assertEqual(kept, ((0, 0), (100, 0), (105, 2), (200, 0)))
        self.assertGreater(gone, 150)
        self.assertEqual(recorded.straighten(CUT)[1], 0)

    def test_as_few_points_as_keep_the_shape(self):
        wave = [(x, 40*math.sin(x/60)) for x in range(0, 4000, 4)]
        few = recorded.thin(wave)
        self.assertLessEqual(len(few), recorded.MOST)
        self.assertLess(max(recorded.far_from([p], few)[0] for p in wave), 2.2)
        self.assertLessEqual(len(recorded.thin(wave, 20)), 20)


class Fitting(unittest.TestCase):
    def test_new_ground_becomes_a_path_the_way_it_was_walked(self):
        net = grid()
        self.assertEqual(recorded.new_ground([at(0, 0), at(400, 0), at(400, 300)], net, 1), [])
        fresh = recorded.new_ground(CUT, net, 1)
        self.assertEqual(len(fresh), 1)
        with self.assertRaises(Problem):
            recorded.follow(CUT, net, 1)
        track = Track("t", "Cut", 0, fresh[0])
        better = travel.WalkNet(*tracks.join(net, [track]))
        self.assertAlmostEqual(better.route(1, CUT[0], CUT[-1])[0], 566, delta=25)
        self.assertAlmostEqual(better.route(1, CUT[-1], CUT[0])[0], 800, delta=5)      # nobody walked it that way
        both = travel.WalkNet(*tracks.join(net, [track.turned()]))
        self.assertAlmostEqual(both.route(2, CUT[-1], CUT[0])[0], 566, delta=25)
        self.assertEqual(recorded.follow(CUT, better, 1)[0], ())
        self.assertEqual(net.route(1, CUT[0], CUT[-1])[0], 800)                         # the known network is untouched

    def test_waypoints_keep_to_the_walk(self):
        spots = [at(0, 0), at(300, 0), at(300, 300), at(0, 300)]
        net = travel.WalkNet([None, *(p[0] for p in spots)], [None, *(p[1] for p in spots)],
                             [(1, 2, 300, 300, 15), (2, 3, 300, 300, 15), (3, 4, 300, 300, 15), (1, 4, 300, 300, 15)])
        stops, length = recorded.follow(spots, net, 1)
        self.assertTrue(1 <= len(stops) <= 3)
        self.assertAlmostEqual(length, 900, delta=10)

    def test_paths_only_join_their_own_continent(self):
        track = Track("t", "Cut", 1, tuple(CUT))
        nets = {0: grid()}
        with patch.object(travel, "_cached", return_value=nets), patch.object(travel.citystreets, "attach", lambda n, _: n):
            self.assertIs(travel.walknets("x", (track,))[0], nets[0])
            self.assertIsNot(travel.walknets("x", (replace(track, continent=0),))[0], nets[0])


class Kept(unittest.TestCase):
    track = Track("t", "Cut", 0, tuple(CUT))
    walk = Named("w", "Run", (0, *CUT[0]), (0, *CUT[-1]), walked=True)

    def test_older_files_stay_as_they_were(self):
        self.assertEqual(book.document(Book())["version"], 1)
        plain = Book(journeys=(replace(self.walk, walked=False),))
        self.assertNotIn("walked", json.dumps(book.document(plain)))
        full = Book(journeys=(self.walk,), paths=(self.track,))
        doc = json.loads(json.dumps(book.document(full)))
        self.assertEqual((doc["version"], book.parse(doc)), (2, full))
        for change in (dict(version=1), dict(version=3), dict(paths=[dict(doc["paths"][0], way=2)]),
                       dict(paths=[dict(doc["paths"][0], points=[[1, 2]])])):
            with self.assertRaises(ValueError):
                book.parse({**doc, **change})

    def test_the_way_back_was_not_walked(self):
        self.assertFalse(self.walk.back().walked)
        self.assertTrue(self.walk.copy().walked)

    def test_sharing_a_path(self):
        doc = json.loads(json.dumps(exchange.pack([self.track, self.walk], "Bosun", True, str, travel.zone_at)))
        self.assertEqual(doc["version"], 2)
        offers = exchange.offers(Book(), exchange.unpack(doc, travel.zone_at))
        self.assertEqual([o.kind for o in offers], [exchange.JOURNEYS, exchange.PATHS])
        mine = exchange.accept(Book(), [(o, exchange.ADD) for o in offers])
        self.assertEqual((mine.paths[0].by, mine.journeys[0].walked), ("Bosun", True))
        self.assertEqual(exchange.pack([replace(self.walk, walked=False)], "", False, str, travel.zone_at)["version"], 1)


class Review(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.ledger, self.output = self.home / "ledger.json", self.home / "data/journeys.json"

    def share(self, *items, name="a.maproutes.json", credit="Bosun", reuse=True):
        path = self.home / name
        path.unlink(missing_ok=True)
        journeyshare.write(path, exchange.pack(items, credit, reuse, str, travel.zone_at))
        return str(path)

    def run_tool(self, *args, fails=False):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            if fails:
                with self.assertRaises(SystemExit):
                    review.main(list(args), self.ledger, self.output)
            else:
                review.main(list(args), self.ledger, self.output)
        return out.getvalue()

    def test_only_approved_walks_ship(self):
        other = replace(Kept.track, id="u", name="Other")
        drawn = replace(Kept.walk, id="d", walked=False)
        said = self.run_tool("add", self.share(Kept.track, other, Kept.walk, drawn))
        self.assertIn("d  Run: Draft", said)
        self.assertIn("t  Cut: Field-tested", said)
        self.assertFalse(self.output.exists())
        self.run_tool("approve", "t", fails=True)                   # permission has to be confirmed
        self.run_tool("approve", "d", "--confirm-redistribution", fails=True)
        self.run_tool("approve", "t", "--confirm-redistribution")
        self.run_tool("reject", "u")
        shipped = bundledjourneys.load.__wrapped__(self.output)
        self.assertEqual(([p.id for p in shipped.paths], shipped.journeys), (["t"], ()))
        self.assertIn("1 approved", self.run_tool("--check"))
        self.assertIn("already here", self.run_tool("add", self.share(Kept.track)))

        # A changed revision waits. Turning it down leaves the approved one.
        before = self.output.read_bytes()
        moved = replace(Kept.track, points=(*CUT[:2], at(380, 400)))
        self.assertIn("changed since", self.run_tool("add", self.share(moved)))
        self.run_tool("--check")
        self.run_tool("reject", "t")
        self.assertEqual(self.output.read_bytes(), before)
        self.run_tool("add", self.share(moved))
        self.run_tool("approve", "t", "--confirm-redistribution")
        self.assertNotEqual(self.output.read_bytes(), before)
        self.run_tool("recheck", "t")
        self.assertFalse(self.output.exists())
        self.run_tool("--check")

    def test_what_may_not_be_passed_on_is_refused(self):
        self.run_tool("add", self.share(Kept.track, reuse=False), fails=True)
        self.run_tool("add", self.share(Kept.track, credit=""), fails=True)
        self.assertFalse(self.ledger.exists())

    def test_the_repository_matches_its_approvals(self):
        review.check(review.LEDGER, review.OUTPUT)


class Bundled(unittest.TestCase):
    def rules(self, mine=Book()):
        tab = maprules.MapRules()
        tab.app = SimpleNamespace(settings={}, saving=SimpleNamespace(
            persist_settings=lambda: True, persist=lambda *_: True))
        tab.book = mine
        return tab

    def test_switching_one_off_and_replacing_it(self):
        with patch.object(bundledjourneys, "load", lambda: Book(paths=(Kept.track,), journeys=(Kept.walk,))):
            tab = self.rules()
            path, = tab.shown("paths")
            self.assertTrue(path.on and tab.given("paths", "t"))
            tab.switch("paths", path)
            self.assertFalse(tab.shown("paths")[0].on)
            self.assertEqual(tab.app.settings, {"journeys_off": ["t"]})
            self.assertEqual(tab.named("w"), Kept.walk)
            tab.keep_book(Book(paths=(replace(Kept.track, name="Mine"),)))
            self.assertEqual([p.name for p in tab.shown("paths")], ["Mine"])
            self.assertFalse(tab.given("paths", "t"))
        with patch.object(bundledjourneys, "load", Book):        # withdrawn: yours stays, and so does your choice
            self.assertEqual([p.name for p in tab.shown("paths")], ["Mine"])
            self.assertEqual(tab.app.settings, {"journeys_off": ["t"]})


class Window(unittest.TestCase):
    def test_from_the_saved_data_to_a_journey(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        legs = "{map=%d,seconds=80,xy=\"%s\"}" % (ZONE, leg(*CUT)["xy"])
        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        (home / "DataStore_Characters.lua").write_text('DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
        (home / "ForeverAltStatus.lua").write_text(
            'ForeverAltStatusDB = {walks={rows={{at=1000,name="Short cut",side=1,level=30,legs={%s}}}}}' % legs)
        with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=str(home), SETTINGS_FILE=str(home / "s.json"),
                               ROLES_FILE=str(home / "r.json"), load_settings=lambda: opts), \
                opened(self, home) as ui, \
                patch.object(travel, "_cached", side_effect=lambda path, build: {0: NET} if "WalkNet" in str(path) else None), \
                patch.object(journeyshare.Sharing, "preview", lambda *a, **k: None):
            tab = ui.zones
            tab.game_addons = str(home)
            tab.map_task = lambda work, finished, visit=None: finished(work())
            window = tab.open_walks()
            self.assertIsInstance(window, RecordedWalks)
            window.window.update()
            self.assertIn("1 part of it follows", window.note.cget("text"))
            self.assertEqual(round(window.found.suggested[0]), 800)
            window.save()
            self.assertIn("Saved", window.status.cget("text"))
            journey, = tab.book.journeys
            self.assertEqual((journey.name, journey.walked, len(tab.book.paths)), ("Short cut", True, 1))
            window.study()
            self.assertEqual(window.found.fresh, ())
            self.assertLess(window.found.suggested[0], 600)
            window.paths.list.selection_set(tab.book.paths[0].id)
            window.paths.sync()
            window.paths.turn()
            self.assertEqual(tab.book.paths[0].way, 0)
            window.paths.toggle()
            self.assertFalse(tab.book.paths[0].on)
            stored = maprules.load(home)
            self.assertEqual(stored, tab.book)
            self.assertNotIn("Ada", (home / book.FILE).read_text())


NET = grid()


if __name__ == "__main__":
    unittest.main()
