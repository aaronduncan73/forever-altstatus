"""Flight times from InFlight: what is trusted, what is stored, and how a journey uses it."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.legacy import legacy
from forever_app.maps import flighttimes as ft, travel
from tools import update_flights

LUA = """local folderName, addon = ...
InFlight.defaults = { global = { ["Alliance"] = { [2] = { [6] = 999 } } } }
local global_classic = {
  ["Horde"] = {
    [13] = { ["name"] = "Tarren Mill", [10] = 99 },
  },
  ["Alliance"] = {
    [2] = { ["name"] = "Stormwind", [6] = %d, [999999] = 50, [43] = 300 },
    [5] = { [3276] = 400 },
  },
}

local global_forever = {
  ["Horde"] = {
    [13] = { [10] = 74 },
    [21] = { [3203] = 128 },
  },
  ["Alliance"] = {
    [5] = { [3276] = 132 },
    [3276] = { [5] = -4 },
    [52] = { [3242] = 81 },
  },
}
"""
MINE = """InFlightDB = {
["version"] = "%s",
["global"] = { ["Alliance"] = { [2] = { [6] = %d }, [5] = { [3276] = 130 } } },
}
"""


class Times(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.addon = self.home / "InFlight"
        self.addon.mkdir()
        self.saved = self.home / "InFlight.lua"
        self.path = self.home / ft.FILE
        moved = patch.object(ft, "PATH", self.path)
        moved.start()
        self.addCleanup(moved.stop)
        self.om = travel.OpenMap(None)
        self.known = round(self.om.times[2, 6][0])
        (self.addon / "InFlight.toc").write_text("## Version: 12.1.005\n")
        self.write(LUA % self.known)

    def write(self, text):
        (self.addon / "Defaults.lua").write_text(text)

    def check(self):
        return ft.check(self.om, self.addon, self.saved)

    def test_forever_times_replace_estimates_only(self):
        report = self.check()
        rows = {r.key: r for r in report.rows}
        self.assertEqual(rows["1:5:3276"].seconds, 132)         # Forever over Classic Era
        self.assertEqual((rows["1:5:3276"].advice, rows["2:21:3203"].advice), (ft.USE, ft.USE))
        self.assertEqual(rows["1:52:3242"].advice, ft.REVIEW)   # far too quick for the distance
        self.assertEqual(rows["2:13:10"].advice, ft.REVIEW)     # conflicts with a measured time
        self.assertEqual((report.agree, report.unknown, report.rejected), (1, 1, 1))
        self.assertEqual(report.longer, 1)                      # Stormwind to Aerie Peak is several flights
        self.assertNotIn("1:2:43", rows)
        self.assertFalse(self.path.exists())                    # a check writes nothing

    def test_saving_twice_choices_and_undo(self):
        self.assertTrue(ft.save(self.check(), {"1:52:3242": True, "2:21:3203": False}))
        before = self.path.read_bytes()
        self.assertFalse(ft.save(self.check(), ft.stored()["choices"]))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(ft.load(), {(1, 5, 3276): 132, (1, 52, 3242): 81})
        self.write((LUA % self.known).replace("= 132", "= 134"))
        ft.save(self.check(), ft.stored()["choices"])
        self.assertEqual(ft.load(), {(1, 5, 3276): 134, (1, 52, 3242): 81})
        ft.undo()
        self.assertEqual(self.path.read_bytes(), before)

    def test_your_own_flights_come_first_and_only_from_this_game(self):
        self.saved.write_text(MINE % ("forever", self.known + 20))
        rows = {r.key: r for r in self.check().rows}
        self.assertEqual([(rows[k].seconds, rows[k].source, rows[k].advice) for k in ("1:5:3276", "1:2:6")],
                         [(130, ft.MINE, ft.USE), (self.known + 20, ft.MINE, ft.USE)])
        self.saved.write_text(MINE % ("retail", self.known + 20))
        self.assertNotIn("1:2:6", {r.key for r in self.check().rows})
        self.saved.write_text('InFlightDB = { ["version"] = "forever" }')
        self.assertEqual(self.check().agree, 1)

    def test_unknown_formats_leave_the_stored_times(self):
        ft.save(self.check(), {})
        before = self.path.read_bytes()
        for text in ("", "local global_classic = {\n [1] = run(),\n}\n",
                     (LUA % 1).replace("global_forever", "global_other")):
            self.write(text)
            with self.assertRaises(ft.Unsupported):
                self.check()
        with patch.object(ft, "LIMIT", 10), self.assertRaises(ft.Unsupported):
            self.check()
        with self.assertRaises(ft.Unsupported):
            ft.check(self.om, self.home / "nothing")
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_text(json.dumps(dict(version=1, source={}, times={"3:1:2": 50}, choices={})))
        self.path.with_name(ft.FILE + ".bak").unlink(missing_ok=True)
        self.assertEqual(ft.load(), {})                          # a bad file is ignored

    def test_the_planner_uses_them_for_one_faction_and_direction(self):
        ft.save(self.check(), {})
        om = travel.OpenMap(None)
        guess = om.times[5, 3276]
        self.assertTrue(guess[1])
        self.assertEqual(om.flight(5, 3276, 1), (132, False))
        self.assertEqual(om.flight(5, 3276, 2), guess)
        self.assertEqual(om.flight(3276, 5, 1), om.times[3276, 5])

    def test_the_command(self):
        out = io.StringIO()
        with redirect_stdout(out):
            update_flights.main([str(self.home)])
            self.assertFalse(self.path.exists())
            update_flights.main([str(self.home), "--update"])
            update_flights.main([str(self.home), "--update"])
            update_flights.main(["--validate"])
        self.assertIn("Lakeshire", out.getvalue())
        self.assertIn("Already up to date", out.getvalue())
        self.assertIn("2 stored times are valid", out.getvalue())


class FrequentFlier(unittest.TestCase):
    def test_only_the_air_gets_faster_and_boarding_is_paid_once(self):
        with patch.object(ft, "load", return_value={(1, 2, 6): 120}):
            om = travel.OpenMap(None)
        plain, perk = (travel.plan(om, om.node_spot(2), om.node_spot(6), 1, 10, character={"flier": flier})
                       for flier in (None, True))
        self.assertAlmostEqual(plain["seconds"], 140)
        self.assertAlmostEqual(perk["seconds"], 120)

    def test_a_through_flight(self):
        with patch.object(ft, "load", return_value={}):
            om = travel.OpenMap(None)
        plain, perk = (travel.plan(om, om.node_spot(6), om.node_spot(16), 1, 10, character={"flier": flier})
                       for flier in (False, True))
        self.assertEqual([[leg["kind"] for leg in trip["legs"]] for trip in (plain, perk)], [["fly"], ["fly"]])
        self.assertTrue(plain["legs"][0]["via"])
        self.assertAlmostEqual(perk["seconds"], (plain["seconds"]-travel.TAKE_OFF)/1.2 + travel.TAKE_OFF)

    def test_the_perk_can_change_the_way(self):
        with patch.object(ft, "load", return_value={}):
            om = travel.OpenMap(None)
        plain, perk = ([leg["kind"] for leg in travel.plan(om, om.node_spot(2), om.node_spot(8), 1, 10,
                                                           character={"flier": flier})["legs"]]
                       for flier in (False, True))
        self.assertIn("tram", plain)
        self.assertEqual(perk, ["fly"])

    def test_the_perk_is_read_from_what_was_recorded(self):
        spent = {"Ada": {"legacySpent": {110300: 1}}, "Bram": {"legacySpent": {110291: 2}}, "Cleo": {}}
        self.assertEqual([legacy.bought(spent, who, legacy.FREQUENT_FLIER) for who in ("Ada", "Bram", "Cleo", "Dot")],
                         [True, False, None, None])
        self.assertIsNone(legacy.bought(None, "Ada", legacy.FREQUENT_FLIER))


if __name__ == "__main__":
    unittest.main()
