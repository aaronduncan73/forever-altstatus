"""Regression tests for named instance strategies. No addon or display required."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.dungeons import dungeonshare as share, instanceref, journal, strategies as sets


INSTANCE = "Onyxia's Lair"
BOSS = "Onyxia"


class StrategySets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.legacy = {"general": "Gather", "trash": "Wait", "bosses": {BOSS: "Position"},
                       "routes": {"1": [[0.1, 0.4]]}, "route_variants": {"Spare": {}},
                       "active_route": "Short", "map_source": "game",
                       "maps": {"game": {"routes": {"1": [[0.2, 0.6]]}}}}
        self.entry = deepcopy(self.legacy)
        sets.prepare(INSTANCE, self.entry)

    def test_missing_is_empty_but_unreadable_is_not_an_empty_library(self):
        self.assertEqual(journal.load_notes(self.folder, strict=True), {})
        path = self.folder / journal.NOTES_FILE
        for bad in ("{", "[]", '{"Example": "truncated"}'):
            path.write_text(bad, encoding="utf-8")
            with self.assertRaises(OSError):
                journal.load_notes(self.folder, strict=True)
            self.assertEqual(path.read_text(encoding="utf-8"), bad)

    def test_route_only_file_cannot_erase_a_set(self):
        art = self.folder / "floor"
        art.write_bytes(b"art")
        floors = [{"file": art, "right": 1, "bottom": 1}]
        doc = share.pack(INSTANCE, {"routes": self.legacy["routes"]}, floors)
        with self.assertRaises(ValueError):
            share.import_set(INSTANCE, self.entry, doc, floors, "Personal", replace=True)
        e, label = share.import_set(INSTANCE, self.entry, doc, floors, "")
        self.assertTrue(label)
        self.assertEqual(e["strategies"], self.entry["strategies"])
        self.assertEqual(e["active_strategy"], "Personal")

    def test_lazy_migration_and_failed_replace(self):
        journal.save_notes(self.folder, {INSTANCE: self.legacy})
        notes = journal.load_notes(self.folder)
        old = self.folder / journal.NOTES_FILE
        before = old.read_bytes()
        entry = notes[INSTANCE]
        self.assertEqual(sets.prepare(INSTANCE, entry), "Personal")
        sets.editable(entry)["bosses"][BOSS] = "New position"
        with patch("forever_app.dungeons.journal.os.replace", side_effect=PermissionError("locked")):
            with self.assertRaises(OSError):
                journal.save_notes(self.folder, notes)
        self.assertEqual(old.read_bytes(), before)
        self.assertEqual(entry["bosses"][BOSS], "Position")
        self.assertEqual(sets.editable(entry)["bosses"][BOSS], "New position")
        journal.save_notes(self.folder, notes)
        saved = journal.load_notes(self.folder)[INSTANCE]
        self.assertNotIn("bosses", saved)
        self.assertEqual(sets.active(INSTANCE, saved)["bosses"][BOSS], "New position")
        for key in ("routes", "route_variants", "active_route", "maps", "map_source"):
            self.assertEqual(saved[key], self.legacy[key])

    def test_select_rename_delete_and_boss_hints(self):
        e = self.entry
        sets.create(e, "Guild", {"bosses": {BOSS: "Alternate"}})
        self.assertCountEqual(sets.also_has(INSTANCE, e, BOSS), ["Personal", "Default"])
        sets.select(INSTANCE, e, "Personal")
        self.assertEqual(sets.editable(e)["bosses"][BOSS], "Position")
        sets.rename(e, "Solo")
        sets.select(INSTANCE, e, "Guild")
        self.assertEqual(sets.editable(e)["bosses"][BOSS], "Alternate")
        sets.delete(e)
        self.assertEqual(e["active_strategy"], "Solo")
        sets.delete(e)
        self.assertEqual(e["strategies"], {"Personal": {}})
        self.assertEqual(e["maps"], self.legacy["maps"])

    def test_invalid_or_duplicate_name_does_not_mutate(self):
        before = deepcopy(self.entry)
        for name in (" ", "DeFaUlt", " default (link)", "Rename…", "a\nb", "x" * 65, "personal"):
            with self.assertRaises(ValueError):
                sets.create(self.entry, name)
        self.assertEqual(self.entry, before)
        sets.create(self.entry, "Guild")
        with self.assertRaises(ValueError):
            sets.rename(self.entry, "personal")
        self.assertIn("Guild", self.entry["strategies"])

    def test_empty_named_sets_survive_tidy(self):
        sets.create(self.entry, "Blank", {"bosses": {"One": ""}, "source": {"label": ""}, "trash": ""})
        journal.save_notes(self.folder, {INSTANCE: self.entry})
        e = journal.load_notes(self.folder)[INSTANCE]
        self.assertEqual(e["strategies"]["Blank"], {})
        self.assertEqual(sets.prepare(INSTANCE, e), "Blank")

    def test_default_read_only_and_copy_is_independent(self):
        self.assertEqual(sets.carry("Example", {}, "Default"), "Personal")
        for instance, boss in instanceref.GUIDES:
            e = {}
            self.assertEqual(sets.carry(instance, e, "Default"), "Default")
            for mutate in (sets.editable, sets.delete, lambda x: sets.rename(x, "New")):
                with self.assertRaises(ValueError):
                    mutate(e)
            data = sets.active(instance, e)
            self.assertTrue(data["bosses"][boss])
            self.assertNotIn("Default", e["strategies"])
            sets.create(e, "Guild", data)
            sets.editable(e)["bosses"][boss] = "Altered"
            self.assertNotEqual(instanceref.default_strategy(instance)["bosses"][boss], "Altered")
            self.assertEqual(sets.prepare(instance, e), "Guild")

    def test_the_last_choice_carries_but_an_empty_set_never_opens(self):
        blank = {"strategies": {"Personal": {"source": {"label": "Guide"}, "trash": " "}},
                 "active_strategy": "Personal"}
        for chosen in (None, "Personal", "Guild", "Default"):
            self.assertEqual(sets.carry(INSTANCE, deepcopy(blank), chosen), "Default")
            self.assertEqual(sets.carry("Example", deepcopy(blank), chosen), "Personal")
        # Notes of one's own open first, until Default is picked anywhere.
        e = self.entry
        self.assertEqual(sets.carry(INSTANCE, e, None), "Personal")
        self.assertEqual(sets.carry(INSTANCE, e, "Default"), "Default")
        self.assertEqual(sets.carry(INSTANCE, e, "Elsewhere only"), "Personal")
        self.assertEqual(sets.editable(e)["bosses"][BOSS], "Position")
        sets.create(e, "Guild", {"general": "Together"})
        self.assertEqual(sets.carry(INSTANCE, e, "Elsewhere only"), "Guild")
        self.assertEqual(sets.carry(INSTANCE, e, "Personal"), "Personal")

    def test_v2_round_trip_excludes_private_sets_and_routes(self):
        credit = sets.source_credit("Guide", "https://example.org/guide")
        sets.create(self.entry, "Guild", {"general": "Shared only", "source": credit})
        doc = share.pack(INSTANCE, self.entry, [], include_routes=False)
        path = self.folder / "test.json"
        share.write(path, doc)
        doc = share.read(path)
        self.assertEqual((doc["version"], doc["set"], doc["source"]), (2, "Guild", credit))
        self.assertEqual(doc["notes"], {"general": "Shared only"})
        self.assertEqual(doc["routes"], {})
        self.assertEqual(share.suggested_set(self.entry, doc), "Guild (2)")
        added, _ = share.import_set(INSTANCE, self.entry, doc, [], "Guild (2)")
        self.assertEqual(sets.editable(added), sets.editable(self.entry))
        self.assertNotIn("Guild (2)", self.entry["strategies"])
        changed, _ = share.import_set(INSTANCE, self.entry, doc, [], "Personal", replace=True)
        self.assertEqual(sets.editable(changed), sets.editable(self.entry))
        self.assertEqual(changed["maps"], self.legacy["maps"])
        with self.assertRaises(ValueError):
            share.import_set(INSTANCE, self.entry, doc, [], "Default", replace=True)

    def test_default_export_imports_as_editable_copy(self):
        sets.select(INSTANCE, self.entry, "Default")
        doc = share.pack(INSTANCE, self.entry, [], False)
        self.assertEqual(doc["set"], "Default")
        name = share.suggested_set(self.entry, doc)
        e, _ = share.import_set(INSTANCE, {}, doc, [], name)
        self.assertEqual(name, "Imported Default")
        self.assertEqual(sets.editable(e), instanceref.default_strategy(INSTANCE))

    def test_v1_add_never_overwrites_or_crosses_instances(self):
        doc = {"format": share.FORMAT, "version": 1, "dungeon": INSTANCE,
               "notes": {"trash": "Incoming"}, "routes": {}}
        e, _ = share.import_set(INSTANCE, self.entry, doc, [], share.suggested_set(self.entry, doc))
        self.assertEqual(sets.editable(e), {"trash": "Incoming"})
        self.assertEqual(e["strategies"]["Personal"]["trash"], "Wait")
        with self.assertRaises(ValueError):
            share.import_set("Elsewhere", self.entry, doc, [], "Other")

    def test_unsafe_links_and_malformed_metadata(self):
        doc = share.pack(INSTANCE, self.entry, [], False)
        for url in ["file:///example", "javascript:alert(1)", "https://user@example.org",
                    "https://", "https://example.org/\n", "https://example.org:invalid", 0]:
            with self.assertRaises(ValueError):
                share.validate(dict(doc, source={"url": url}))
        for fields in ({"set": ""}, {"source": {"extra": "field"}}, {"version": 1}):
            with self.assertRaises(ValueError):
                share.validate(dict(doc, **fields))

    def test_route_is_independent_and_mismatches_are_optional(self):
        art = self.folder / "floor"
        art.write_bytes(b"art")
        floors = [{"file": art, "right": 1, "bottom": 1}]
        doc = share.pack(INSTANCE, self.entry, floors)
        out, label = share.import_set(INSTANCE, self.entry, doc, floors, "Guild")
        self.assertEqual(label, "Imported strategy")
        self.assertEqual(out["route_variants"]["Short"], self.legacy["routes"])
        sets.select(INSTANCE, out, "Personal")
        self.assertEqual(out["active_route"], label)
        self.assertFalse(share.matching_routes(doc, []))
        e, _ = share.import_set(INSTANCE, self.entry, doc, [], "Guild", include_routes=False)
        self.assertEqual(e["active_route"], "Short")
        self.assertEqual(e["routes"], self.legacy["routes"])
