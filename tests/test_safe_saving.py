"""Offline write faults, recovery and retention through the Tk refresh path."""
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

import altgui
import carryover
import journal
import profplan
import questnotes
import safefile
import theme


def window(test, folder, check):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        test.skipTest("Needs Tk display")
    settings = dict(setup_shown=True, auto_download=False, check_updates_on_start=False,
                    portraits=False)
    (folder / "DataStore_Characters.lua").write_text(
        'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092,zone="Elwynn Forest"}}')
    (folder / "ForeverAltStatus.lua").write_text(
        'ForeverAltStatusDB = {chars={Ada={level=20,professions={Alchemy={rank=121,max=150}}}}}')
    (folder / "DataStore.lua").write_text('DataStore_CharacterGUIDs = {"Player-1"}')

    def inspect(root):
        # Exercise launch's real callbacks in a temporary profile.
        try:
            check(sys._getframe(1).f_locals)
        finally:
            for event in root.tk.call("after", "info"):
                root.tk.call("after", "cancel", event)
            root.destroy()

    with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
            patch.object(tk.Tk, "mainloop", inspect), \
            patch.multiple(altgui, HERE=str(folder), ROLES_FILE=str(folder / "roles.json"),
                           SETTINGS_FILE=str(folder / "settings.json"), load_settings=lambda: settings):
        altgui.launch(str(folder))


class SafeSaving(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "altstatus-settings.json"
        settings = patch.object(altgui, "SETTINGS_FILE", str(self.path))
        settings.start()
        self.addCleanup(settings.stop)
        log = patch("errlog.note")
        self.log = log.start()
        self.addCleanup(log.stop)

    def test_failed_dump_sync_or_publish_never_truncates(self):
        self.assertTrue(altgui.save_settings({"goals": [1]}))
        old = self.path.read_bytes()

        def fail(data, f, **options):
            f.write("{")
            raise OSError("disk full")

        for method, error in (("json.dump", fail), ("os.fsync", OSError), ("os.replace", OSError)):
            with self.subTest(method=method), patch(method, side_effect=error):
                self.assertIs(altgui.save_settings({"goals": [2]}), False)
                self.assertEqual(self.path.read_bytes(), old)
                self.assertFalse(list(self.home.glob("*.tmp")))

    def test_missing_empty_invalid_primary_and_repair(self):
        altgui.save_settings({"text_size": 11})
        altgui.save_settings({"text_size": 12})
        for broken in (b"", b"{", b"[]", None):
            if broken is None:
                self.path.unlink()
            else:
                self.path.write_bytes(broken)
            self.assertEqual(altgui.load_settings()["text_size"], 11)
        self.log.assert_called()
        self.path.write_bytes(b"{")
        self.assertTrue(altgui.save_settings({"text_size": 14}))
        self.assertEqual(json.loads(safefile.backup(self.path).read_bytes()), {"text_size": 11})

    def test_plan_role_retained_on_f5_and_retry(self):
        def check(ui):
            with patch("json.dump", side_effect=OSError("disk full")):
                ui["change_plan"]("Ada", "Alchemy", target=144)
                self.assertFalse(ui["save_role"]("Ada", "Frost"))
                ui["apply"](altgui.accounts.load(ui["folders"]))
                self.assertEqual(ui["plan_target"]("Ada", "Alchemy"), 144)
                self.assertEqual(ui["load_roles"]()["Ada"], "Frost")
                self.assertIn("profession plan", ui["save_warning"]["text"])
                self.assertFalse(ui["on_close"]())
                self.assertTrue(ui["root"].winfo_exists())
            self.assertTrue(ui["retry_writes"]())
            self.assertEqual(profplan.load_plans(self.home)["plans"]["Player-1"]["Alchemy"]["target"], 144)
            self.assertEqual(safefile.load(self.home / "roles.json")["Player-1"], "Frost")

        window(self, self.home, check)

    def test_quest_edit_retained_for_another_view_and_retried(self):
        book = questnotes.Book(self.home)
        tip = dict(tip="Turn left", spots=[], checked="2026-12-18")
        with patch("json.dump", side_effect=OSError("full")):
            self.assertFalse(book.save(123, tip, keep_edit=True))
            self.assertEqual(next(book.layers(123))[1]["tip"], "Turn left")
        self.assertTrue(book.save(124, tip, keep_edit=True))
        self.assertEqual(set(questnotes.Book(self.home).personal["notes"]), {"123", "124"})
        book.save(123, None)
        book.path.write_bytes(b"{")
        self.assertEqual(set(questnotes.Book(self.home).personal["notes"]), {"123", "124"})

    def test_import_validates_first_and_recovers_backups(self):
        old = self.home / "old"
        old.mkdir()
        altgui.save_settings({"old": True})
        safefile.backup(old / self.path.name).write_text('{"new": true}')
        bad = old / journal.NOTES_FILE
        bad.write_text('{"Hall": 3}')
        with self.assertRaises(ValueError):
            carryover.carry_over(old, self.home)
        self.assertTrue(altgui.load_settings()["old"])
        bad.write_text("{}")
        carryover.carry_over(old, self.home)
        self.assertTrue(altgui.load_settings()["new"])
        self.assertEqual(safefile.load(safefile.backup(self.path)), {"old": True})


class FreshRead(unittest.TestCase):
    def test_next_rebuilt_after_f5_and_closed_when_owner_disappears(self):
        from unittest.mock import MagicMock
        import gearplan

        def check(ui):
            zx = MagicMock()
            zx.plan_route.return_value = {"stops": []}
            planner = MagicMock(completed={}, zones={}, dungeons=[])
            drawer = ui["drawer_text"]
            with patch.object(gearplan, "Planner", return_value=planner), \
                    patch.object(gearplan, "ZoneXP", return_value=zx):
                ui["open_next"]("Ada")
                self.assertIn("Level 20.", drawer.get("1.0", "end"))
                fresh = altgui.accounts.load(ui["folders"])
                fresh["characters"][0]["level"] = 28
                ui["apply"](fresh)
                self.assertIn("Level 28.", drawer.get("1.0", "end"))
                self.assertEqual(zx.plan_route.call_args.args[2], 28)
                self.assertEqual(len(ui["nav"]["stack"]), 1)
                fresh = altgui.accounts.load(ui["folders"])
                fresh["characters"][0]["name"] = "Bram"
                ui["apply"](fresh)
                self.assertFalse(ui["nav"]["open"])

        with tempfile.TemporaryDirectory() as folder:
            window(self, Path(folder), check)

    def test_hand_in_certainty_follows_latest_scan(self):
        from unittest.mock import MagicMock
        import gearplan

        def check(ui):
            zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
            zx.zones, zx.instances, zx.parent, zx._needed_by = {1: "Westfall"}, set(), {}, {}
            zx.records = {111: dict(zone=1, name="Report back", level=20, req=1)}
            zx.quests = lambda: []
            zx.open_quests = lambda *_: ({}, set())
            zx.xp_at = lambda *_: 400
            zx.quest_places = lambda _: {"end": (1, 42, 65, "Bram"), "do": None, "start": None}
            with patch.object(gearplan, "QuestieDB", return_value=MagicMock()), \
                    patch.object(gearplan, "ZoneXP", return_value=zx):
                for stamp, likely in [(110, True), (100, True), (90, False)]:
                    (folder / "ForeverAltStatus.lua").write_text(
                        'ForeverAltStatusDB = {chars={Ada={quests={[111]=1},questsAt=100,'
                        'questsPartial=%d}}}' % stamp)
                    fresh = altgui.accounts.load(ui["folders"])
                    fresh["quest_logs"] = {"Ada": {111}}
                    ui["apply"](fresh)
                    ui["open_next"]("Ada")
                    text = ui["drawer_text"].get("1.0", "end")
                    self.assertIn("Report back", text)
                    self.assertIn("done, hand in", text)
                    self.assertEqual("probably done" in text, likely)
                    self.assertEqual("incomplete" in text, likely)

                # Completion history alone removes a stale ready hand-in.
                # Keep real routing with synthetic definitions and no Questie.lua.
                self.assertFalse((folder / "Questie.lua").exists())
                (folder / "ForeverAltStatus.lua").write_text(
                    'ForeverAltStatusDB = {chars={Ada={completed={111,222},quests={[111]=1}}}}')
                fresh = altgui.accounts.load(ui["folders"])
                self.assertEqual(gearplan.completed_quests(folder), {"Ada": {111, 222}})
                self.assertEqual(fresh["completed"], {"Ada": {111, 222}})
                fresh["quest_logs"] = {"Ada": {111}}
                ui["apply"](fresh)
                text = ui["drawer_text"].get("1.0", "end")
                self.assertNotIn("Report back", text)
                self.assertIn("No quests to plan", text)
                ui["open_setup_check"]()
                self.assertIn("Companion 2", ui["drawer_text"].get("1.0", "end"))

        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)
            window(self, folder, check)

class GearPreferences(unittest.TestCase):
    def test_guid_survives_refresh_role_switch_and_import(self):
        import altgui

        def check(ui):
            rules = {"main": {"hand": "one", "mode": "strict"}}
            self.assertTrue(ui["save_preferences"]("Ada", rules))
            ui["save_role"]("Ada", "Frost")
            ui["apply"](altgui.accounts.load(ui["folders"]))
            self.assertEqual(ui["preferences"]("Ada"), rules)
            other = altgui.accounts.load(ui["folders"])
            other["characters"][0]["guid"] = "Player-2"
            ui["apply"](other)
            self.assertEqual(ui["char_key"]("Ada"), "Player-2")
            self.assertFalse(ui["preferences"]("Ada"))
            ui["apply"](altgui.accounts.load(ui["folders"]))
            self.assertEqual(ui["preferences"]("Ada"), rules)
            ui["open_preferences"]("Ada")
            self.assertIn("Preferences for Ada", ui["drawer_text"].get("1.0", "end"))
            (folder / "roles.json").rename(folder / "gear-roles.json")
            target = folder / "other"
            target.mkdir()
            carryover.carry_over(folder, target)
            saved = safefile.load(target / "gear-roles.json")
            self.assertEqual(saved["_prefs"]["Player-1"], rules)

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            window(self, folder, check)

    def test_item_ranking_and_strict(self):
        import gearplan
        plan = gearplan.Planner.__new__(gearplan.Planner)
        tips = {i: ["Test", slot, kind, "+%d Stamina" % n] for i, slot, kind, n in [
            (1, "One-Hand", "Mace", 10), (2, "Off Hand", "Shield", 5),
            (3, "One-Hand", "Mace", 20), (4, "Two-Hand", "Staff", 27),
            (5, "Two-Hand", "Staff", 45)]}
        prefs = {"main": {"hand": "one"}, "off": {"hand": "shield"}}

        def check():
            return plan.upgrades("Shaman", 30, "Damage", {16: 1, 17: 2}, tips,
                                 {i: [{"kind": "quest", "name": "Test"}] for i in (3, 4, 5)},
                                 prefs=prefs)

        rows, places, cur = check()
        self.assertEqual([r["item"] for r in rows], [5, 3, 4])
        self.assertEqual(places[0]["total"], rows[0]["gain"])
        self.assertEqual(rows[0]["base"], cur[16] + cur[17])
        self.assertTrue(rows[0]["not_preferred"])
        prefs["main"]["mode"] = "strict"
        self.assertEqual([r["item"] for r in check()[0]], [3])

    def test_material_and_rogue(self):
        import gearplan
        plan = gearplan.Planner.__new__(gearplan.Planner)
        prefs = {"armour": {"hand": "heaviest"}}
        for level, first in ((39, "Leather"), (40, "Mail")):
            tips = {i: ["Test", "Chest", kind, "+10 Stamina"]
                    for i, kind in enumerate(["Cloth", "Leather", "Mail"], 1)}
            rows = plan.upgrades("Shaman", level, "Damage", {}, tips,
                                 dict.fromkeys(tips, []), prefs=prefs)[0]
            self.assertEqual(rows[0]["info"]["type"], first)
            self.assertAlmostEqual(rows[1]["gain"], rows[0]["gain"] * .6)
        tips = {1: ["Test", "Main Hand", "Dagger", "+10 Stamina"],
                2: ["Test", "Main Hand", "Sword", "+10 Stamina"]}
        rows = plan.upgrades("Rogue", 30, "Damage", {}, tips, {1: [], 2: []},
                             prefs={"main": {"types": ["Sword"]}})[0]
        self.assertEqual([r["item"] for r in rows], [2, 1])

    def test_other_destinations_and_unaffected_slots(self):
        import gearplan
        import gearprefs
        prefs = {"off": {"hand": "weapon", "types": ["Sword"], "mode": "strict"},
                 "armour": {"hand": "heaviest", "mode": "strict"},
                 "ranged": {"types": ["Gun"]}}
        factor = gearplan.preference_factor
        self.assertEqual(factor(prefs, "Warrior", 40, 17, dict(type="Shield", slot="offhand")), 0)
        self.assertEqual(factor(prefs, "Warrior", 40, 17, dict(type="Sword", slot="onehand")), 1)
        self.assertEqual(factor(prefs, "Warrior", 40, 18, dict(type="Bow", slot="ranged")), .6)
        self.assertEqual(factor(prefs, "Warrior", 40, 15, dict(type="Cloth", slot="back")), 1)
        self.assertIn("Switch to Prefer", gearprefs.empty_hint(prefs, "Chest", [], "Warrior", 40))
        self.assertEqual(gearplan.heaviest("Warrior", 40), "Plate")
