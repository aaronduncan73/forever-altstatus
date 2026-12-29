from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.professions import whatstraining as wt
from forever_app.quests import voidquest


class TrainingPrices(unittest.TestCase):
    def setUp(self):
        self.data = wt.load()

    def test_base_rep_rounding_and_total(self):
        self.assertEqual(self.data["classes"]["SHAMAN"]["6495"]["cost"], 8000)
        self.assertEqual(wt.discount(self.data, "SHAMAN", "Horde", {76: 9000}), 76)
        self.assertIsNone(wt.discount(self.data, "SHAMAN", "Horde", {76: 8999, 47: 42000}))
        self.assertEqual(wt.price(15, 10), 14)
        self.assertEqual(wt.total([(1, 2, 0), (2, 3, 0), (3, 4, 0)],
                                  {1: {"cost": 15}, 2: {"cost": 15}}, 10), (28, 1))

    def test_added_rank_and_known_chain(self):
        row = dict(level=36, race="Human", **{"class": "Mage"}, known_spells={1326079})
        groups = voidquest.training(row, self.data)
        self.assertNotIn(1326080, [s[0] for s in voidquest.SPELLS["MAGE"]])
        self.assertIn((1326080, 36, 0), groups["now"])
        row["known_spells"] = {1326081}
        groups = voidquest.training(row, self.data)
        self.assertIn(1326080, [s[0] for s in groups["known"]])
        self.assertFalse(any(s[0] == 1326080 for s in groups["now"]))

    def test_level_override_and_multiple_requirements(self):
        data = {"classes": {"MAGE": {"123": {"level": 15, "cost": 50, "requires": [9, 10]}}}}
        row = {"level": 15, "class": "Mage", "race": "Human", "known_spells": {9}}
        with patch.dict(voidquest.SPELLS, {"MAGE": [(123, 24, 0, 0)]}):
            groups = voidquest.training(row, data)
            self.assertEqual(groups["blocked"], [(123, 15, 10)])
            row["known_spells"].add(10)
            self.assertEqual(voidquest.training(row, data)["now"], [(123, 15, 0)])

    def test_optional_lessons_and_faction(self):
        row = {"class": "Hunter", "level": 20, "known_spells": {1}, "race": "Orc"}
        groups = voidquest.training(row, self.data)
        self.assertIn(4187, [s[0] for s in groups["pet"]])
        self.assertNotIn(4187, [s[0] for s in groups["now"]])
        row["class"] = "Warlock"
        groups = voidquest.training(row, self.data)
        imp = next(t for t in groups["tomes"] if t["item"] == 16321)
        self.assertEqual((imp["cost"], imp["family"]), (100, "Imp"))
        row["known_spells"].add(imp["spell"])
        self.assertNotIn(imp, voidquest.training(row, self.data)["tomes"])
        row.update({"class": "Mage", "race": "Human", "level": 10})
        upcoming = [s[0] for s in voidquest.training(row, self.data)["later"]]
        self.assertIn(3561, upcoming)
        self.assertNotIn(3563, upcoming)

    def test_newer_camelot_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "WhatsTraining"
            data = folder / "Classes/Camelot"
            data.mkdir(parents=True)
            for f in wt.FILES:
                (data / (f + ".lua")).touch()
            toc = folder / "WhatsTraining.toc"

            def change(version, interface="16001"):
                toc.write_text("## Interface: " + interface + "\n## Version: " + version + "\n")
                wt._load.cache_clear()

            with patch.object(wt, "convert", return_value=self.data) as convert:
                for old in ("12.0.9", "12.1.0-beta1", "@project-version@"):
                    change(old)
                    self.assertFalse(wt.load(tmp).get("installed"))
                convert.assert_not_called()
                change("12.1.0")
                self.assertTrue(wt.load(tmp)["installed"])
                convert.assert_called_once_with(data)
                change("12.2.0", "11508, 16002")            # the next patch of Forever
                self.assertTrue(wt.load(tmp)["installed"])
                change("12.2.0", "11508")                   # Classic Era only
                self.assertFalse(wt.load(tmp).get("installed"))
            change("12.1.1")
            self.assertEqual(wt.load(tmp), self.data)  # malformed update
