"""Everybody's whole record from the companion addon or Alts Forever, with and without Altoholic (invented people)."""
import copy
import datetime as dt
import time
import unittest
from unittest.mock import patch

from forever_app.saved import altdata, luasv
from forever_app.start import gamefolder
from forever_altstatus.saved import people
from tests import realistic

OURS, THEIRS = "ForeverAltStatus.lua", "AltsForever.lua"


def shown(slots):
    return [slot and (slot["id"], slot["count"], slot["name"]) for slot in slots or ()]


class Day(unittest.TestCase):
    def test_everybody_logged_out_an_hour_ago_whatever_day_it_is(self):
        """The sample had a date of its own and the program went by today's: a release failed once everybody was fully rested."""
        clock = time.time
        for day in (0, 30, 1000):
            with self.subTest(day), patch.object(time, "time", side_effect=lambda ahead=day * 86400: clock() + ahead), \
                    realistic.sample() as sv:
                self.assertEqual({row["offline_seconds"] // 3600 for row in altdata.load_all(sv)["characters"]}, {1})
                self.assertEqual(dt.date.today(), dt.date.fromtimestamp(time.time()))       # a later Python may not ask time.time()
        self.assertIs(time.time, clock)


class Sources(unittest.TestCase):
    """The same people were saved by every addon, so it must not matter which of them there is."""

    def setUp(self):
        context = realistic.sample()
        self.sv = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.all = altdata.load_all(self.sv)

    def leave(self, *names):
        for path in self.sv.iterdir():
            if path.name not in names:
                path.unlink()
        return altdata.load_all(self.sv)

    def change(self, name, table, edit):
        path = self.sv / name
        data = luasv.load(path.read_text(encoding="utf-8"))
        edit(data[table])
        path.write_text("\n".join("%s = %s" % (key, realistic.lua(value)) for key, value in data.items()), encoding="utf-8")

    def assertSame(self, found, races=True):
        self.assertNotIn("load_warnings", found)
        for was, now in zip(self.all["characters"], sorted(found["characters"], key=lambda row: row["name"])):
            for key in ("name", "level", "class", "xp", "max_xp", "copper", "played", *(["race", "zone"] if races else [])):
                self.assertEqual(now[key], was[key], key)
        for who, gear in self.all["equipment"].items():
            self.assertEqual(found["equipment"][who]["slots"], gear["slots"])
            for part in "bag_slots", "bank_slots":
                self.assertEqual([shown(bag) for bag in found["bags"][who][part]], [shown(bag) for bag in self.all["bags"][who][part]])
            self.assertEqual([(cell["id"], cell["count"]) for cell in found["mail"][who]], [(900007, 20)])
        self.assertEqual(found["reputation"][1], self.all["reputation"][1])

        def counted(data):
            return sorted((row["item"], row["character"], row["where"], row["count"]) for row in data["items"])
        self.assertEqual(counted(found), counted(self.all))

    def test_the_companion_alone_is_enough(self):
        self.change(OURS, "ForeverAltStatusDB", lambda db: db["chars"]["Ada Lovelace"]["status"].update(spells="133,1459,2136,5143"))
        found = self.leave(OURS)
        self.assertSame(found)
        self.assertEqual({row["source"] for row in found["characters"]}, {"Companion"})
        hearth = found["bags"]["Ada"]["bag_slots"][0][0]
        self.assertTrue(hearth["bound"])
        self.assertIs(found["bags"]["Ada"]["bag_slots"][0][1]["bound"], False)
        self.assertEqual(found["bags"]["Ada"]["bags"][1]["name"], "Patched Travel Cloak")
        self.assertEqual(found["quest_logs"]["Ada"], {56, 57, 163, 166})
        self.assertEqual(found["mail"]["Ada"][0]["sender"], "Bram")
        self.assertEqual(found["reputation"][0][72], "Stormwind")
        self.assertEqual({row["name"]: row["known_spells"] for row in found["characters"]}["Ada Lovelace"], {133, 1459, 2136, 5143})

    def test_alts_forever_alone_is_enough(self):
        found = self.leave(THEIRS)
        self.assertSame(found, races=False)
        self.assertEqual({(row["source"], row["race"]) for row in found["characters"]}, {("Alts Forever", "Alliance")})
        self.assertIsNone(found["bags"]["Ada"]["bag_slots"][0][0]["bound"])      # it doesn't say

    def test_whoever_saw_them_last_counts(self):
        def later(db):
            ada = db["chars"]["Ada Lovelace"]
            ada.update(level=27)
            ada["status"].update(at=realistic.NOW + 5000, money=77, zone="Westfall", subzone=None, mail=[], mailAt=realistic.NOW + 5000,
                                 gear={1: realistic.link(900002)}, bags={0: {"slots": "2589:3,"}})
        self.change(OURS, "ForeverAltStatusDB", later)
        for name in "Syndicator.lua", THEIRS:
            (self.sv / name).unlink()
        found = altdata.load_all(self.sv)
        rows = {row["name"]: row for row in found["characters"]}
        ada, bram = rows["Ada Lovelace"], rows["Bram Stoker"]
        self.assertEqual((ada["source"], ada["level"], ada["copper"], ada["zone"], ada["race"]), ("Companion", 27, 77, "Westfall", "Human"))
        self.assertEqual((bram["source"], bram["level"]), ("Altoholic", 36))
        self.assertEqual(list(found["equipment"]["Ada"]["slots"]), [1])
        self.assertEqual([(r["item"], r["count"]) for r in found["items"] if r["character"] == "Ada" and r["where"] == "bags"],
                         [("Linen Cloth", 3)])
        self.assertEqual(found["mail"]["Ada"], [])

    def test_an_addon_that_went_doesnt_keep_old_standings(self):
        (self.sv / OURS).unlink()
        self.change("DataStore_Reputations.lua", "DataStore_Reputations_Characters", lambda rows: rows[1].update(
            lastUpdate=realistic.NOW + 5000, Factions={72: 9000 << 8}))
        reps = altdata.load_all(self.sv)["reputation"][1]
        self.assertEqual((reps["Ada"], reps["Bram"][72]), ({72: 9000}, 7300))

    def test_altoholic_marks_a_standing_below_zero_with_a_bit(self):
        """It saves Hated, 8,000 below zero, as 8000 << 8 | standing 1 << 4 | 8. That was shown as Friendly."""
        (self.sv / OURS).unlink()
        self.change("DataStore_Reputations.lua", "DataStore_Reputations_Characters", lambda rows: rows[1].update(
            lastUpdate=realistic.NOW + 5000, Factions={72: 9000 << 8 | 6 << 4, 87: 2048024}))
        self.assertEqual(altdata.load_all(self.sv)["reputation"][1]["Ada"], {72: 9000, 87: -8000})

    def test_baganator_counts_until_it_is_switched_off(self):
        self.assertEqual({r["source"] for r in self.all["items"] if r["where"] == "bags"}, {"Baganator"})
        stamp = (self.sv / "Syndicator.lua").stat().st_mtime

        def later(db):
            db["chars"]["Ada Lovelace"]["status"].update(at=int(stamp) + 4000)
        self.change(OURS, "ForeverAltStatusDB", later)
        found = altdata.load_all(self.sv)
        self.assertEqual({r["character"]: r["source"] for r in found["items"] if r["where"] == "bags"},
                         {"Ada": "Companion", "Bram": "Baganator", "Cora": "Baganator", "Dora": "Baganator"})

    def test_somebody_deleted_in_altoholic_stays_away(self):
        def delete(ids):
            ids["List"] = {n: key for key, n in ids["Set"].items()}
            del ids["Set"]["Default..Dora Maar"]
        self.change("DataStore.lua", "DataStore_CharacterIDs", delete)
        self.change("DataStore_Characters.lua", "DataStore_Characters_Info", lambda rows: rows.pop(4))
        self.assertEqual([row["name"] for row in altdata.load_all(self.sv)["characters"]], ["Ada Lovelace", "Bram Stoker", "Cora Pearl"])

        def played_since(db):
            db["chars"]["Dora Maar"]["status"]["at"] = realistic.NOW + 9000
        self.change(OURS, "ForeverAltStatusDB", played_since)
        self.assertIn("Dora Maar", [row["name"] for row in altdata.load_all(self.sv)["characters"]])

    def test_a_folder_counts_as_soon_as_it_has_a_character(self):
        texts = {name: (self.sv / name).read_text(encoding="utf-8") for name in (OURS, THEIRS, "DataStore_Characters.lua")}
        for name, text in texts.items():
            for other in self.sv.iterdir():
                other.unlink()
            self.assertIsNone(people.saved_in(self.sv))
            self.assertEqual(gamefolder.resolve_sv(str(self.sv)), [])
            (self.sv / name).write_text(text, encoding="utf-8")
            self.assertIsNotNone(people.saved_in(self.sv))
            self.assertEqual(gamefolder.resolve_sv(str(self.sv.parents[2])), [str(self.sv)])
            self.assertEqual(gamefolder.account_folders(str(self.sv)), [("SAMPLE", str(self.sv))])
        (self.sv / "DataStore_Characters.lua").unlink()
        (self.sv / OURS).write_text("ForeverAltStatusDB = {\n[\"chars\"] = {\n},\n}\n")
        self.assertIsNone(people.saved_in(self.sv))


class Damaged(unittest.TestCase):
    """No value that a file could have may stop the others from being read."""
    JUNK = None, "", "many", -1, 1.5, float("inf"), True, [], {}, {1: 2}, {"a": {}}

    def places(self, value, way=()):
        if isinstance(value, dict):
            for key in value:
                yield (*way, key)
                yield from self.places(value[key], (*way, key))

    def test_any_value_can_be_wrong(self):
        ours = luasv.load("x = " + realistic.lua(realistic._companion()))["x"]
        theirs = luasv.load("x = " + realistic.lua(realistic._altsforever()))["x"]
        for saved, read in ((ours, lambda db: people.read(db, {}, now=realistic.NOW)), (theirs, lambda db: people.read({}, db, now=realistic.NOW))):
            good = read(saved)
            self.assertEqual(len(good), 4)
            ada = next(key for key in saved["chars"] if key.startswith("Ada"))
            saved = dict(saved, chars={ada: saved["chars"][ada], "Bram Stoker": saved["chars"][next(
                key for key in saved["chars"] if key.startswith("Bram"))]})
            for way in list(self.places(saved["chars"][ada])):
                for junk in self.JUNK:
                    damaged = dict(saved, chars=dict(saved["chars"], **{ada: copy.deepcopy(saved["chars"][ada])}))
                    at = damaged["chars"][ada]
                    for key in way[:-1]:
                        at = at[key]
                    at[way[-1]] = junk
                    found = read(damaged)
                    self.assertEqual(found["Bram Stoker"], good["Bram Stoker"])
                    for person in found.values():
                        people.bags(person, {})
                        people.held(person)
                        list(person.links())
                    people.joined([], found, now=realistic.NOW, with_spells=True)


if __name__ == "__main__":
    unittest.main()
