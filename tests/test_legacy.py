"""Legacy catalogue, SavedVariables, suggestions and real Tk controls."""
import json
import shutil
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock

from forever_app.legacy import legacy, legacydata
from forever_app.saved import altdata
from forever_app.start import companion
from forever_app.legacy.legacyui import LegacyPage
from tools import make_legacy


SOURCE = """-- Source snapshot: 2026-12-15
local _, ns = ...
ns.Data = {
    build = "1.60.1.71427",
    rewards = { [1] = true, [2] = true, [3] = true },
    feeds = { [99] = { 1 } },
    zones = {
        [1411] = {
            { achievement = 99, criteria = 55, key = "area", kind = "explore", x = 0.4, y = 0.7 },
            { achievement = 99, criteria = 56, kind = "explore" },
        },
    },
    completion = {
        [1411] = {
            areas = { { key = "area", name = "Razor Hill" },
                      { achievement = 99, criteria = 56, name = "Town" } },
            dungeons = { { name = "Ragefire Chasm", refs = { { 2, 21 } } } },
            raids = { { name = "Barrow Deeps", bosses = {
                { name = "Chillhowl", refs = { { 3, 31 } } },
            } } },
        },
    },
}
"""

SAVED = """ForeverAltStatusDB = {
    legacy = {
        who = "Ada", updated = 1797296400,
        listed = { [1] = true, [2] = true },
        achievements = {
            [1] = { name = "Explore", points = 20, done = false, count = 2,
                    criteria = { { text = "Area", done = true, quantity = 1, required = 1 } } },
            [2] = { name = "Dungeon", done = true, date = "2026-12-15", points = 5 },
            [3] = { name = "Raid", done = false, points = 90 },
        },
    },
}
"""


def state_for(*items):
    records = {}
    for i, (name, kind, points, left) in enumerate(items, 1):
        criteria = {j: {"done": j > left, "kind": kind, "text": name} for j in range(1, 4)}
        records[i] = dict(name=name, done=not left, points=points, criteria=criteria)
    data = dict(rewards=list(records), feeds={}, places=[], factions={})
    return data, dict(achievements=records, who="Ada", updated=1797296400)


class CatalogueTests(unittest.TestCase):
    def test_references_and_coordinates_survive_conversion(self):
        data = legacydata.parse(SOURCE)
        self.assertEqual(data["rewards"], [1, 2, 3])
        self.assertEqual(data["feeds"], {"99": [1]})
        self.assertIn("addon.rewards = {", make_legacy.ids(data))
        self.assertIn("    99,", make_legacy.ids(data))
        rows = legacy.challenges(data, {})
        self.assertEqual(rows[0].places[0]["name"], "Razor Hill")
        self.assertEqual(rows[0].places[1]["name"], "Town")
        self.assertTrue(rows[0].matches("razor hill"))
        self.assertEqual(rows[0].places[0]["x"], 0.4)
        self.assertEqual(rows[1].places[0]["dungeon"], "Ragefire Chasm")
        self.assertTrue(rows[2].places[0]["raid"])
        self.assertTrue(all(r.status == "Unknown" for r in rows))

    def test_newer_wrapped_addon_and_safe_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LegacyForever/Data/Legacy.lua"
            path.parent.mkdir(parents=True)
            bundle = Path(tmp) / "legacy.json"
            bundle.write_text(json.dumps(legacydata.parse(SOURCE)), encoding="utf-8")
            for version, expected in (("71426", "Bundled"), ("71428", "Legacy Forever")):
                path.write_text("local wrapper = function(...)\n" + SOURCE.replace("71427", version)
                                + "\nend wrapper(...)", encoding="utf-8")
                self.assertEqual(legacydata.catalogue(tmp, bundle)[1], expected)
            path.write_text(SOURCE.replace("true", "run()"), encoding="utf-8")
            self.assertEqual(legacydata.catalogue(tmp, bundle)[1], "Bundled")

    def test_shipped_ids_and_licence(self):
        data, source = legacydata.catalogue()
        self.assertEqual(source, "Bundled")
        self.assertGreaterEqual(len(data["rewards"]), 130)
        self.assertGreaterEqual(len(data["feeds"]), 46)
        addon = Path(companion.bundled_dir())
        self.assertEqual((addon / "LegacyIDs.lua").read_text(encoding="utf-8"), make_legacy.ids(data))
        for name in ("LICENSE", "NOTICE.txt"):
            self.assertTrue((legacydata.BUNDLE.parent / name).is_file())

    def test_installer_offers_upgrade_in_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            sv = Path(tmp) / "_forever_/WTF/Account/Ada/SavedVariables"
            sv.mkdir(parents=True)
            target = Path(tmp) / "_forever_/Interface/AddOns/ForeverAltStatus"
            target.mkdir(parents=True)
            (target / "ForeverAltStatus.toc").write_text("## Version: 1.5.0\n", encoding="utf-8")
            self.assertEqual(companion.status(sv)["state"], "older")
            self.assertEqual(companion.install(sv)["installed"], companion.version(companion.bundled_dir()))
            self.assertTrue((target / "LegacyIDs.lua").is_file())
            self.assertEqual(list(sv.iterdir()), [])

    def test_partial_saved_record_and_missing_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(Path(__file__).parent / "sample-sv", tmp, dirs_exist_ok=True)
            (Path(tmp) / "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3117},{name="Bram",BaseInfo=2236}}',
                encoding="utf-8")
            self.assertEqual(altdata.load_all(tmp)["legacy"], {})
            (Path(tmp) / "ForeverAltStatus.lua").write_text(SAVED, encoding="utf-8")
            state = altdata.load_all(tmp)["legacy"]
        rows = legacy.challenges(legacydata.parse(SOURCE), state)
        self.assertIn("Ada", legacy.recorded(state))
        self.assertEqual(rows[0].progress, "1/2 +")
        self.assertEqual(rows[1].date, "2026-12-15")
        self.assertEqual(rows[2].status, "Unlisted")
        self.assertIn("5 / 25 Legacy points", legacy.totals(rows))
        self.assertFalse(legacy.quickest(rows))

    def test_unconfirmed_scope_never_adds_two_reward_sets(self):
        data, state = state_for(("Ada", 7, 20, 1), ("Bram", 7, 20, 1))
        state["scopeKnown"] = False
        rows = legacy.challenges(data, state)
        self.assertFalse(legacy.quickest(rows))
        self.assertNotIn("40", legacy.totals(rows))

    def test_missing_criteria_and_variant_scope(self):
        data = legacydata.parse(SOURCE)
        state = {"achievements": {1: {"done": False, "count": 1, "points": 20},
                                  2: {"criteria": {1: None}}, 3: False}}
        rows = legacy.challenges(data, state)
        self.assertEqual(rows[0].progress, "0/1 +")
        self.assertEqual(rows[2].status, "Unknown")
        self.assertFalse(legacy.quickest(rows))
        state["scopeKnown"] = False
        self.assertIn("pending", legacy.totals(legacy.challenges(data, state)))

    def test_ranking_uses_remaining_then_points_and_caps_five(self):
        data, state = state_for(("First", 0, 20, 2), ("Second", 7, 5, 1), ("Third", 5, 10, 1),
                                ("Done", 43, 100, 0), ("Unknown", 27, None, 1),
                                ("Fourth", 27, 8, 2), ("Fifth", 27, 6, 2), ("Sixth", 27, 2, 2))
        self.assertEqual([r.id for r in legacy.quickest(legacy.challenges(data, state))], [3, 2, 1, 6, 7])

    def test_level_challenges_use_the_nearest_character(self):
        records = {n: dict(name=name, points=5, done=done, criteria={}, description=f"Reach level {level} for the first time on a {cls}.")
                   for n, (name, cls, level, done) in enumerate((
                       ("Novice Mage", "Mage", 25, False), ("Novice Warrior", "Warrior", 25, False), ("Novice Druid", "Druid", 25, False),
                       ("Old Warrior", "Warrior", 45, True), ("Novice Rogue", "Rogue", 25, None)), 1)}
        data = dict(rewards=list(records), feeds={}, places=[], factions={})
        people = {"Ada": dict(level=23, **{"class": "Mage"}), "Bram": dict(level=26, **{"class": "Warrior"}), "Cora": dict(level=9, **{"class": "Rogue"})}
        rows = {r.name: r for r in legacy.challenges(data, dict(achievements=records, who="Ada", updated=1797296400), people)}
        mage = rows["Novice Mage"]
        self.assertEqual((mage.progress, mage.status, mage.left), ("23/25", "In progress", "2 levels to go"))
        self.assertEqual(rows["Novice Warrior"].progress, "25/25")              # the game hasn't said it's done
        self.assertEqual([rows[n].progress for n in ("Novice Druid", "Old Warrior", "Novice Rogue")], ["—", "100%", "—"])
        self.assertEqual([r.name for r in legacy.quickest(rows.values())], ["Novice Mage"])

    def test_all_groups_and_best_eligible_character(self):
        data, state = state_for(("Explore", 43, 5, 2), ("Dungeon", 165, 5, 2), ("Rare", 0, 5, 1),
                                ("Quest", 27, 5, 1), ("Alchemy", 7, 10, 1), ("Mage", 5, 5, 2),
                                ("Stormwind", 46, 5, 1), ("Unknown", 99, 5, 2))
        people = {"Ada": {"level": 48, "class": "Mage"}, "Bram": {"level": 59, "class": "Warrior"}}
        ranks = {"Ada": {"Alchemy": (240, 300)}, "Bram": {"Alchemy": (275, 300)}}
        rows = legacy.challenges(data, state, people, ranks, {72: "Stormwind"})
        self.assertEqual(tuple(r.group for r in rows), (*legacy.GROUPS[:7], "Other"))
        self.assertIn("Bram", rows[4].best)
        self.assertIn("Ada", rows[5].best)
        self.assertEqual(rows[6].links[0][1], ("reputation", "Stormwind", 72))

    def test_gathering_without_a_route_names_the_alt_without_a_dead_link(self):
        data, state = state_for(("Mining", 7, 5, 1))
        rows = legacy.challenges(data, state, {"Bram": {}}, {"Bram": {"Mining": (274, 300)}})
        self.assertIn("Bram", rows[0].best)
        self.assertFalse(rows[0].links)

    def test_links_resolve_only_available_instances(self):
        rows = legacy.challenges(legacydata.parse(SOURCE), {}, instances={"Barrow Deeps": True})
        self.assertIn(("Durotar", ("zone", "Durotar")), rows[0].links)
        self.assertIn(("Barrow Deeps", ("instance", "Barrow Deeps", True)), rows[2].links)
        self.assertFalse(any(t[0] == "instance" for _, t in rows[1].links))


class Contributions(unittest.TestCase):
    def setUp(self):
        self.data, self.state = state_for(("Artisan Alchemist", 7, 5, 3))
        self.record = self.state["achievements"][1]
        self.record["criteria"] = {1: dict(kind=7, quantity=121, required=300, done=False,
                                           text="300 Alchemy Skill", asset=2937)}
        self.people = {"Ada": {"level": 35, "class": "Mage"},
                       "Bram": {"level": 34, "class": "Warrior"}}

    def row(self):
        return legacy.challenges(self.data, self.state, self.people,
                                 {"Bram": {"Alchemy": (104, 150)}, "Ada": {"Enchanting": (85, 150)}})[0]

    def test_dropped_profession_is_evidence_but_not_best_to_finish(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ForeverAltStatus.lua.bak"
            path.write_text('ForeverAltStatusDB = { chars={Ada={professions={Alchemy={rank=131}}}}}')
            self.state["backups"] = altdata.legacy_backups(folder)
        row = self.row()
        self.assertEqual(row.criteria[0]["evidence"], "probably Ada")
        self.assertEqual(row.contributors, {"Ada"})
        self.assertEqual(row.candidate, "Bram")

    def test_unknown_then_recorded_beats_inference(self):
        self.assertEqual(self.row().criteria[0]["evidence"], "unknown")
        self.state.update(ranks={"Ada": {"Alchemy": 131}}, credit={1: {1: {"Bram": 5}}})
        row = self.row()
        self.assertEqual(row.criteria[0]["evidence"], "Recorded · Bram +5, 116 unknown")
        self.assertEqual(row.contributors, {"Bram"})

    def test_exploration_requires_the_matching_criterion(self):
        self.record.update(name="Explore", criteria={1: dict(kind=43, id=822, done=True)})
        self.state["explored"] = {"Ada": {823: True}, "Bram": {822: True}}
        self.assertEqual(self.row().contributors, {"Bram"})

    def test_level_without_criteria_requires_completion_and_the_right_class(self):
        self.record.update(name="Novice Warrior", description="Reach level 25 as a Warrior.", criteria={})
        self.assertFalse(self.row().contributors)
        self.record["done"] = True
        self.assertEqual(self.row().evidence, "probably Bram")

    def test_latest_allocation_distinguishes_unread_from_zero(self):
        self.assertIn("Nothing is recorded", legacy.allocation({}, "Ada")[0])
        state = {"allocations": {"Ada": {"legacySpent": {}, "legacyPoints": 0},
                                 "Bram": {"legacySpent": {12: 2}, "legacyNodes": {12: {"cost": 3}}}}}
        self.assertEqual(legacy.allocation(state, "Ada"), ["0 Legacy points spent"])
        self.assertIn("Node 12 · rank 2 · listed cost 3", legacy.allocation(state, "Bram"))
        self.assertNotIn("6", "".join(legacy.allocation(state, "Bram")))

    def test_cold_catalogue_and_unknown_future_id(self):
        data, _ = legacydata.catalogue(None)
        known = legacy.challenges(data, {})
        self.assertTrue(all(r.group != "Other" for r in known if r.id in legacy.BY_ID))
        self.assertTrue(all(r.points is None for r in known))
        self.assertEqual(next(r.group for r in known if r.id == 62034), "Dungeons and raids")
        self.assertEqual(legacy.challenges(dict(data, rewards=[999999]), {})[0].group, "Other")


class PageTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda typ, exc, tb: self.errors.append(exc)
        self.root.geometry("900x430")
        self.follow = Mock()
        self.page = LegacyPage(self.root, self.follow)
        self.page.pack(fill="both", expand=True)

    def settle(self):
        self.root.update()
        if self.errors:
            raise self.errors[0]

    def test_unlisted_opt_in(self):
        data = legacydata.parse(SOURCE)
        state = {"listed": {1: True}, "achievements": {
            1: {"name": "Dungeon", "points": 5, "done": True},
            2: {"name": "Dungeon", "points": 5, "done": True}}}
        self.page.load(legacy.challenges(data, state), state, "Sample")
        self.settle()
        self.assertTrue(self.page.tree.exists("1"))
        self.assertFalse(self.page.tree.exists("2"))
        self.page.only.invoke()
        self.settle()
        self.assertTrue(self.page.tree.exists("2"))
        self.assertIn("5 / 5", self.page.score.cget("text"))

    def test_who_has_seen_each_area(self):
        state = {"listed": {1: True}, "achievements": {1: {"name": "Explore Durotar", "points": 5}},
                 "explored": {"Ada": {55: True}, "Bram": {56: True}}}
        self.page.load(legacy.challenges(legacydata.parse(SOURCE), state), state, "Sample")
        self.settle()
        self.page.tree.selection_set("1")
        self.settle()
        shown = self.page.detail.get("1.0", "end")
        self.assertRegex(shown, r"Razor Hill.*Seen by Ada")
        self.assertRegex(shown, r"Town.*Seen by Bram")

    def test_no_data_filter_sort_collapse_and_keyboard_link(self):
        page = self.page
        page.load(legacy.challenges(legacydata.parse(SOURCE), {}), {}, "Bundled")
        self.settle()
        self.assertIn("log in", page.info.cget("text"))
        self.assertEqual(len(page.rows), 3)
        self.assertGreater(page.detail.winfo_width(), 200)
        self.assertIn("click a challenge", page.detail.get("1.0", "end"))
        page.show("1")
        page.links.arrive()
        page.links.press()
        self.follow.assert_called_once_with(("zone", "Durotar"))
        page.kind.set("Dungeons and raids")
        page.tree.item("Dungeons and raids", open=False)
        page.sort_by("points")
        self.settle()
        self.assertFalse(page.tree.item("Dungeons and raids", "open"))
        self.assertFalse(page.tree.exists("1"))

    def test_character_filter_keeps_account_total_and_allocation(self):
        data, state = state_for(("Alchemy", 7, 10, 1), ("Raid", 165, 20, 1))
        state["credit"] = {1: {1: {"Ada": 3}}, 2: {1: {"Bram": 4}}}
        state["allocations"] = {"Ada": {"legacySpent": {3: 1}, "legacyPoints": 2}}
        page = self.page
        page.load(legacy.challenges(data, state), state, "Bundled")
        total = page.score.cget("text")
        page.character.set("Ada")
        self.settle()
        self.assertTrue(page.tree.exists("1"))
        self.assertFalse(page.tree.exists("2"))
        self.assertIn("2 Legacy points spent", page.detail.get("1.0", "end"))
        self.assertEqual(page.score.cget("text"), total)
        page.character.set("Bram")
        self.assertFalse(page.tree.exists("1"))
        self.assertTrue(page.tree.exists("2"))

    def test_quick_links_and_filtered_rows(self):
        page = self.page
        data, state = state_for(("Ada", 7, 5, 2), ("Bram", 7, 10, 1), ("Finished", 7, 20, 0))
        page.load(legacy.challenges(data, state), state, "Bundled")
        page.hide.set(True)
        page.sort_by("points")
        self.settle()
        self.assertEqual(page.tree.get_children("Professions"), ("2", "1"))
        page.sort_by("progress")
        self.assertEqual(page.tree.get_children("Professions"), ("2", "1"))
        page.search.set("Ada")
        self.settle()
        self.assertEqual([r.id for r in page.picks], [1])
        self.assertEqual(page.selected, "1")
        page.search.set("no matches")
        self.settle()
        self.assertIn("No matches", page.detail.get("1.0", "end"))
