"""Your own flights: read from the addon, kept, judged, summed up and used."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.maps import flightlog as fl, flightsui, flighttimes as ft, outdoor, travel
from forever_app.program import ownfiles
from forever_app.saved import luasv
from forever_app.window import theme
from tests.window_fixture import opened

SAVED = """ForeverAltStatusDB = { ["flights"] = { ["skipped"] = { ["early"] = 2, ["loading"] = 1 }, ["rows"] = {
{ ["at"] = 1000, ["from"] = 5, ["to"] = 3276, ["hops"] = 1, ["via"] = {}, ["seconds"] = 132.4, ["side"] = 1,
  ["flier"] = false, ["build"] = "1.60.1.70245", ["land"] = { ["map"] = 1433, ["x"] = 0.5, ["y"] = 0.5 } },
{ ["at"] = 2000, ["from"] = 2, ["to"] = 6, ["hops"] = 2, ["via"] = { 4 }, ["seconds"] = 200, ["side"] = 1 },
{ ["at"] = "x" }, 7, { ["at"] = 3000, ["from"] = 2, ["to"] = 2, ["seconds"] = 50 },
{ ["at"] = 3000, ["from"] = 2, ["to"] = 6, ["seconds"] = 9999 },
} } }"""


class Flights(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.path = self.home / fl.FILE
        for module, name in ((fl, fl.FILE), (ft, ft.FILE)):
            moved = patch.object(module, "PATH", self.home / name)
            moved.start()
            self.addCleanup(moved.stop)
        self.om = travel.OpenMap(None)

    def stop(self, node):
        """A landing right at a flight master."""
        _, continent, x, y, _ = self.om.nodes[node]
        for mid, (_, (c, south, east, north, west)) in outdoor.ZONES.items():
            if c == continent and south <= x <= north and east <= y <= west:
                return mid, (west - y) / (west - east), (north - x) / (north - south)

    def flight(self, at=1000, start=5, end=3276, seconds=132.0, **changes):
        values = dict(side=1, hops=1, via=(), flier=False, build="1.60.1.1", land=self.stop(end))
        return fl.Flight(at, start, end, seconds=seconds, **{**values, **changes})

    def total(self, *flights):
        return fl.summarise(self.om, flights)

    def test_only_understandable_rows_are_read(self):
        found = fl.collect(luasv.load(SAVED)["ForeverAltStatusDB"])
        self.assertEqual([(f.at, f.via, f.flier) for f in found["flights"]], [(1000, (), False), (2000, (4,), None)])
        self.assertEqual((found["skipped"], found["off"]), (3, False))
        for nothing in (None, {}, {"flights": 5}, {"flights": {"rows": 5, "skipped": 2}}):
            self.assertEqual(fl.collect(nothing), dict(flights=(), skipped=0, off=False))
        both = fl.combine([found, None, dict(flights=(self.flight(),), skipped=1, off=True)])
        self.assertEqual((len(both["flights"]), both["skipped"], both["off"]), (3, 4, False))

    def test_reading_again_adds_nothing_and_the_file_outlasts_the_addon(self):
        three = [self.flight(at=n, seconds=132 + n/10) for n in (1, 2, 3)]
        self.assertEqual(fl.keep([]), 0)
        self.assertFalse(self.path.exists())
        self.assertEqual(fl.keep(three), 3)
        written = self.path.stat().st_mtime_ns
        self.assertEqual(fl.keep(three), 0)
        self.assertEqual(self.path.stat().st_mtime_ns, written)
        self.assertEqual(fl.keep([self.flight(at=4)]), 1)           # the addon let the older ones go
        self.assertEqual([f.at for f in fl.stored()], [1, 2, 3, 4])
        self.assertEqual(fl.stored()[0], three[0])

    def test_a_damaged_file_is_never_written_over(self):
        self.path.write_text("{")
        with self.assertRaises(ValueError):
            fl.keep([self.flight()])
        self.assertEqual(self.path.read_text(), "{")
        self.path.write_text(json.dumps(dict(version=1, flights=[dict(at=1, who="Ada")])))
        with self.assertRaises(ValueError):
            fl.stored()

    def test_repeats_count_and_each_direction_is_its_own(self):
        found, left_out = self.total(*(self.flight(at=n, seconds=s) for n, s in enumerate((131.8, 132, 132.4), 1)),
                                     self.flight(at=9, start=3276, end=5, seconds=140))
        self.assertEqual(left_out, {})
        there, back = found[1, 5, 3276, ()], found[1, 3276, 5, ()]
        self.assertEqual((there.seconds, there.words, there.unusual), (132, "3 flights, 132 s", 0))
        self.assertEqual(back.words, "1 flight, 140 s")

    def test_the_perk_is_taken_out_once(self):
        found, _ = self.total(self.flight(at=1, seconds=100, flier=True), self.flight(at=2, seconds=120))
        self.assertEqual(found[1, 5, 3276, ()].samples, (120, 120))

    def test_uncertain_flights_change_nothing(self):
        good = self.flight()
        for changes, why in ((dict(flier=None), "Frequent Flier"), (dict(via=None), "stops"), (dict(land=None), "landing"),
                             (dict(land=self.stop(2)), "somewhere else"), (dict(land=(1, .5, .5)), "landing"),
                             (dict(side=None), "unknown"), (dict(end=999999, land=self.stop(2)), "unknown")):
            with self.subTest(changes):
                found, left_out = self.total(replace(good, **changes))
                self.assertEqual(found, {})
                self.assertIn(why, next(iter(left_out)))

    def test_outliers_and_a_new_game_version(self):
        times = [self.flight(at=n, seconds=s) for n, s in enumerate((132, 133, 131, 190), 1)]
        found = self.total(*times)[0][1, 5, 3276, ()]
        self.assertEqual((found.seconds, found.unusual), (132.5, 1))
        same = self.total(*times[:3], self.flight(at=9, seconds=133, build="1.60.2.5"))[0][1, 5, 3276, ()]
        self.assertEqual((len(same.samples), same.changed), (4, False))
        moved = self.total(*times[:3], self.flight(at=9, seconds=160, build="1.60.2.5"))[0][1, 5, 3276, ()]
        self.assertEqual((moved.samples, moved.changed), ((160,), True))

    def test_what_to_time_next(self):
        every = fl.coverage(self.om, 1, None, {})
        self.assertTrue(every and all(r.estimated and not r.times for r in every))
        self.assertIn((5, 3276), [(r.start, r.end) for r in every])
        self.assertEqual([(r.start, r.end) for r in fl.coverage(self.om, 1, {5, 3276}, {})],
                         sorted([(5, 3276), (3276, 5)], key=lambda p: self.om.flight(*p, 1)[0]))
        flights = [self.flight(at=n) for n in (1, 2, 3)] + [self.flight(at=5, start=3276, end=5, seconds=130)]
        flights.append(self.flight(at=6, start=2, end=5, hops=2, via=(6,), seconds=400))
        rows = fl.coverage(self.om, 1, {5, 3276}, self.total(*flights)[0])
        self.assertEqual([r.advice for r in rows],
                         ["One or two more would settle it", "Timed", "Whole journey, for interest"])

    def test_your_times_are_used_without_inflight(self):
        nothing = self.home / "InFlight"
        with self.assertRaises(ft.Unsupported):
            ft.check(self.om, nothing)
        known = self.om.times[2, 6][0]
        flown, _ = self.total(self.flight(), self.flight(at=2, start=2, end=6, seconds=round(known * 1.12)),
                              self.flight(at=3, start=3276, end=5, seconds=20),
                              self.flight(at=4, start=2, end=5, hops=2, via=(6,), seconds=400))
        ft.PATH.write_text(json.dumps(dict(version=1, source={"addon": "InFlight"}, times={"2:21:3203": 128, "1:5:3276": 1000},
                                           choices={})))
        report = ft.check(self.om, nothing, None, flown)
        advice = {r.key: r.advice for r in report.rows}
        self.assertEqual(advice, {"1:5:3276": ft.USE, "1:2:6": ft.REVIEW, "1:3276:5": ft.REVIEW})
        ft.save(report, {})
        self.assertEqual(ft.stored()["times"], {"2:21:3203": 128, "1:5:3276": 132})     # InFlight's old time stays
        self.assertEqual(ft.stored()["source"], {"addon": "InFlight"})
        self.assertEqual(travel.OpenMap(None).flight(5, 3276, 1), (132, False))
        twice, _ = self.total(*(self.flight(at=n, start=2, end=6, seconds=round(known * 1.12)) for n in (1, 2)))
        self.assertEqual(ft.check(self.om, nothing, None, twice).rows[0].advice, ft.USE)

    def test_the_window(self):
        rows = "".join('{at=%d,from=5,to=3276,hops=1,via={},seconds=132,side=1,flier=false,build="1",'
                       'land={map=%d,x=%f,y=%f}},' % (n, *self.stop(3276)) for n in (1000, 2000, 3000))
        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False)
        with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=str(self.home), SETTINGS_FILE=str(self.home / "s.json"),
                               ROLES_FILE=str(self.home / "r.json"), load_settings=lambda: opts):
            (self.home / "DataStore_Characters.lua").write_text('DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            (self.home / "ForeverAltStatus.lua").write_text(
                "ForeverAltStatusDB = {flights={off=true,rows={%s}}}" % rows)
            with opened(self, self.home) as ui:
                self.assertEqual(len(fl.stored()), 3)               # kept as soon as the data is read
                window = flightsui.open_window(ui.app)
                self.assertIn("/fas flights on", window.next.note.cget("text"))
                lines = [window.next.list.item(i, "values") for i in window.next.list.get_children()]
                self.assertIn("Timed", [line[-1] for line in lines])
                window.save()
                self.assertEqual(ft.stored()["times"], {"1:5:3276": 132})
        self.assertNotIn("Ada", self.path.read_text())


if __name__ == "__main__":
    unittest.main()
