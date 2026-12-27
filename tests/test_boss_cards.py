"""Selection and order on the shared Strategy page."""
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from forever_app.dungeons import dungeonshare as share, journal, strategies


class BossList(unittest.TestCase):
    def setUp(self):
        pins = [dict(name=name, x=x, y=.5, floor=1)
                for name, x in [("First", .2), ("Second", .7), ("First", .25)]]
        self.j = SimpleNamespace(
            maps={"Hall": {"bosses": pins + [{"name": "Unmatched", "floor": 2}]}},
            source=lambda _: "journal", floors=lambda _: [{}],
            markers=lambda *_: {"bosses": pins},
            itinerary=lambda _: [{"boss": "Second", "floor": 1}])

    def test_authored_and_estimated_order_include_unmapped_bosses(self):
        listed = ["Loot", "First"]
        self.assertEqual(strategies.boss_order(self.j, "Hall", listed),
                         ["Second", "Loot", "First", "Unmatched"])
        self.assertEqual(strategies.boss_order(self.j, "Hall", listed, estimated=True),
                         ["First", "Second", "Loot", "Unmatched"])
        self.assertEqual(strategies.boss_order(None, "Hall", listed), listed)

    def test_personal_stops_only_match_nearby_pins_on_same_floor(self):
        routes = {"1": [[.4, .5], [.72, .5]], "2": [[.2, .5]]}
        self.assertEqual(strategies.boss_order(self.j, "Hall", ["Loot"], routes),
                         ["Second", "Loot", "First", "Unmatched"])

    def test_atlas_ignores_non_boss_labels(self):
        self.j.maps = {"Hall": {"bosses": [{"name": "Boss"}]}}
        self.j.source = lambda _: "atlas"
        self.j.floors = lambda _: [{"atlas": True, "legend": [
            {"name": "Door", "kind": "e", "spots": [[.1, .4]]},
            {"name": "Object", "kind": "b", "spots": [[.8, .4]]},
            {"name": "Boss (Upper)", "kind": "b", "spots": [[.5, .8]]}]}]
        self.assertEqual(strategies.map_bosses(self.j, "Hall", 1),
                         [{"name": "Boss", "x": .5, "y": .8, "floor": 1}])


class Cards(unittest.TestCase):
    def test_old_notes_and_compact_writes(self):
        self.assertEqual(strategies.as_card("Text"), {"notes": "Text"})
        self.assertEqual(strategies.as_card(""), {})
        self.assertEqual(strategies.compact_card({"notes": "Text", "tank": ""}), "Text")
        self.assertEqual(strategies.compact_card({"tank": "Task"}), {"tank": "Task"})
        self.assertEqual(strategies.preview({"summary": "First", "healer": "Next"}), "First")

    def test_tidy_round_trip_preserves_legacy_string_and_nested_credit(self):
        sets = {"Personal": {"bosses": {
            "First": "Old", "Second": {"notes": "Old", "abilities": "", "source": {}},
            "Third": {"tank": "Hold", "source": {"label": "Team", "url": ""}},
            "Fourth": {"positioning": ""}}}}
        expected = {"First": "Old", "Second": "Old",
                    "Third": {"tank": "Hold", "source": {"label": "Team"}}}
        self.assertEqual(strategies.tidy(sets)["Personal"]["bosses"], expected)
        with tempfile.TemporaryDirectory() as folder:
            journal.save_notes(folder, {"Hall": {"strategies": sets}})
            saved = journal.load_notes(folder, strict=True)["Hall"]
            self.assertEqual(saved["strategies"]["Personal"]["bosses"], expected)
            self.assertIn("abilities", sets["Personal"]["bosses"]["Second"])

    def test_versions_and_imported_credit(self):
        for version in (1, 2, 3):
            entry = {"bosses": {"First": "Old"}}
            if version > 1:
                strategies.prepare("Hall", entry)
            if version == 3:
                card = dict.fromkeys(strategies.SECTIONS, "Task")
                card["source"] = {"label": "Team", "url": "https://example.org/card"}
                strategies.editable(entry)["bosses"]["Second"] = card
            doc = share.pack("Hall", entry, [])
            self.assertEqual(doc["version"], version)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "set.json"
                share.write(path, doc)
                copy = share.read(path)
            imported, _ = share.import_set("Hall", {}, copy, [], "Team")
            self.assertEqual(strategies.active("Hall", imported), doc["notes"])
            if version == 3:
                with self.assertRaises(ValueError):
                    share.merge("Hall", {}, doc, [])

    def test_validate_before_import(self):
        doc = share.pack("Hall", {"bosses": {"First": {"notes": "Test", "tank": "Task"}}}, [])
        for bad in ({"unexpected": "x"}, {"tank": 4}, {"summary": "a\nb"},
                    {"notes": "x" * 65537}, {"healer": "\x00"}, {"source": {"name": "x"}},
                    {"source": {"url": "file:///example"}}, {"abilities": []}):
            with self.assertRaises(ValueError):
                share.validate(dict(doc, notes={"bosses": {"First": bad}}))
        with self.assertRaises(ValueError):
            share.validate(dict(doc, version=2))

    def test_role_mapping(self):
        for cls, spec, role in (("Druid", "Feral", "tank"), ("Paladin", "Holy", "healer"),
                                ("Shaman", "Enhancement", "melee"), ("Shaman", "Elemental", "ranged"),
                                ("Rogue", "Damage", "melee"), ("Hunter", "Damage", "ranged"),
                                ("Shaman", "Damage", None), (None, None, None)):
            self.assertEqual(strategies.viewer_role(cls, spec), role)


class Assignments(unittest.TestCase):
    def setUp(self):
        self.entry = {"bosses": {"First": {"summary": "One line", "slots": {"Main tank": "Start"}}}}
        strategies.prepare("Hall", self.entry)
        self.day = "2026-12-14"

    def assign(self, day, name="Ada"):
        strategies.assign(self.entry, day, "Personal", "First", "Main tank", name)

    def test_last_five_nights_survive_atomic_save(self):
        for day in (11, 9, 10, 14, 13, 12):
            self.assign(f"2026-12-{day:02d}")
        with tempfile.TemporaryDirectory() as folder:
            journal.save_notes(folder, {"Hall": self.entry})
            result = journal.load_notes(folder, strict=True)["Hall"]
        self.assertEqual(sorted(result["roster"]), [f"2026-12-{n}" for n in range(10, 15)])
        self.assertEqual(strategies.names_for(result, self.day, "Personal", "First"),
                         {"Main tank": "Ada"})
        self.assign(self.day, "")
        self.assertNotIn(self.day, self.entry["roster"])

    def test_slots_travel_names_stay_local(self):
        self.assign(self.day)
        doc = share.pack("Hall", self.entry, [])
        self.assertEqual(doc["version"], 3)
        self.assertNotIn("Ada", str(doc))
        self.assertNotIn("roster", str(doc))
        imported, _ = share.import_set("Hall", self.entry, doc, [], "Team")
        self.assertEqual(strategies.editable(imported)["bosses"]["First"]["slots"],
                         {"Main tank": "Start"})
        self.assertFalse(strategies.names_for(imported, self.day, "Team", "First"))
        strategies.rename(self.entry, "Team")
        self.assertEqual(strategies.names_for(self.entry, self.day, "Team", "First"),
                         {"Main tank": "Ada"})
        replaced, _ = share.import_set("Hall", self.entry, doc, [], "Team", replace=True)
        self.assertFalse(strategies.names_for(replaced, self.day, "Team", "First"))
        strategies.delete(self.entry)
        self.assertNotIn("Ada", str(self.entry.get("roster")))

    def test_reject_nested_names_bad_slots_and_unknown_keys(self):
        doc = share.pack("Hall", self.entry, [])
        for slots in ([], {"Slot": {}}, {"A": "x", "a": "y"}, {"Slot": "a\nb"},
                      {"": "Task"}, {"Task": "x"*513}, {str(i): "x" for i in range(65)}):
            with self.assertRaises(ValueError):
                share.validate(dict(doc, notes={"bosses": {"First": {"slots": slots}}}))
        for injected in ({"roster": {}}, {"bosses": {"First": {"roster": {"Main tank": "Ada"}}}}):
            with self.assertRaises(ValueError):
                share.validate(dict(doc, notes=injected))

    def test_brief_order_abilities_and_unlimited_copy(self):
        self.assign(self.day, "Bram")
        bosses = strategies.editable(self.entry)["bosses"]
        bosses["First"]["abilities"] = "One\n\nTwo\nThree\nFour"
        bosses["Second"] = {"summary": "æ" * 400 + " " + "x" * 500}
        bosses["Third"] = "Private notes"
        text = strategies.brief(self.entry, self.day, "Personal", ["Second", "First", "Third"], bosses)
        self.assertTrue(text.startswith("[Second]"))
        self.assertIn("Main tank — Bram — Start", text)
        self.assertIn("Three", text)
        self.assertNotIn("Four", text)
        self.assertNotIn("Private", text)
        self.assertEqual(strategies.brief(self.entry, self.day, "Personal", ["Third"], bosses), "")
        self.assertEqual(text.count("æ"), 400)
        self.assertEqual(text.splitlines()[0], "[Second] " + bosses["Second"]["summary"])
        single = strategies.brief(self.entry, "2026-12-15", "Personal", ["First"], bosses)
        self.assertNotIn("[Second]", single)
        self.assertIn("Unassigned", single)
