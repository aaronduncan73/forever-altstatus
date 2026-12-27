"""Source and provenance checks, with no installed addons required."""
from pathlib import Path
import tempfile
import unittest

from forever_altstatus.quests.paths import decode, parse
from forever_app.quests import voidquest


class FastPaths(unittest.TestCase):
    def test_all_pinned_paths_decode(self):
        _, doc = voidquest.fast_paths(None)
        self.assertEqual(doc["revision"], "2990f8caa7ff40ef63df23dcef992b9be804341b")
        self.assertEqual(len(doc["routes"]), 56)
        self.assertEqual(sum(len(rows) for rows in doc["routes"].values()), 27247)
        for rows in doc["routes"].values():
            for row in rows:
                decode(row)

    def test_data_fields(self):
        step = decode("d|28|City of Dalaran|1416|85|592|96988,96986|p:567,7321")
        self.assertEqual((step.quests, step.pickups), ((96988, 96986), (567, 7321)))
        self.assertEqual(step.point, (1416, 8.5, 59.2))
        grind = decode("g|14|15.5|1779|1421|442|255|13|Moonrage Glutton")
        self.assertEqual((grind.target, grind.npc, grind.mob_level), ((15, 5), 1779, 13))
        for row in ("q|2|", "d|3|Cave|4|1001|0|3", "q|2|1|x:4", "g|1|1.101|2|3|4|5|6|Mob"):
            with self.assertRaises(ValueError):
                decode(row)

    def test_installed_data_and_broken_update(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "VoidQuest" / "FastLevelData.lua"
            path.parent.mkdir()
            literal = 'v = "2026-11-27",\nroutes = {\n["Orc:WARRIOR:tank"] = {\n"q|1|42",\n},\n},\n}'
            path.write_text(literal)
            local, bundled = voidquest.fast_paths(folder)
            self.assertEqual(local["routes"]["Orc:WARRIOR:tank"], ["q|1|42"])
            self.assertEqual(len(bundled["routes"]), 56)
            with self.assertRaises(ValueError):
                parse(literal[:-1])
            path.write_text(literal[:-4])
            self.assertEqual(voidquest.fast_paths(folder)[0], {})
            with self.assertRaises(ValueError):
                parse(literal.replace('"q|1|42"', "run()"))
