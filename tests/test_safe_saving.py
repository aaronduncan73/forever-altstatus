"""Offline write faults, recovery and retention through the Tk refresh path."""
import json
import os
from pathlib import Path
from tests.window_fixture import opened, route_shown
import tempfile
import unittest
from unittest.mock import patch

from forever_app.dungeons import journal
from forever_app.professions import profplan
from forever_app.program import ownfiles, safefile
from forever_app.quests import questnotes
from forever_app.saved import accounts
from forever_app.start import carryover
from forever_app.window import theme


def window(test, folder, check, more=None):
    settings = dict(more or {}, setup_shown=True, auto_download=False, check_updates_on_start=False,
                    portraits=False)
    (folder / "DataStore_Characters.lua").write_text(
        'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092,zone="Elwynn Forest"}}')
    (folder / "ForeverAltStatus.lua").write_text(
        'ForeverAltStatusDB = {chars={Ada={level=20,professions={Alchemy={rank=121,max=150}}}}}')
    (folder / "DataStore.lua").write_text('DataStore_CharacterGUIDs = {"Player-1"}')

    with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
            patch.multiple(ownfiles, HERE=str(folder), ROLES_FILE=str(folder / "roles.json"),
                           SETTINGS_FILE=str(folder / "settings.json"), load_settings=lambda: settings):
        with opened(test, folder) as ui:
            check(ui)


class SafeSaving(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "altstatus-settings.json"
        settings = patch.object(ownfiles, "SETTINGS_FILE", str(self.path))
        settings.start()
        self.addCleanup(settings.stop)
        log = patch("forever_app.program.errlog.note")
        self.log = log.start()
        self.addCleanup(log.stop)
        self.addCleanup(safefile.unreadable.clear)

    def test_failed_dump_sync_or_publish_never_truncates(self):
        self.assertTrue(ownfiles.save_settings({"goals": [1]}))
        old = self.path.read_bytes()

        def fail(data, f, **options):
            f.write("{")
            raise OSError("disk full")

        for method, error in (("json.dump", fail), ("os.fsync", OSError), ("os.replace", OSError)):
            with self.subTest(method=method), patch(method, side_effect=error):
                self.assertIs(ownfiles.save_settings({"goals": [2]}), False)
                self.assertEqual(self.path.read_bytes(), old)
                self.assertFalse(list(self.home.glob("*.tmp")))

    def test_a_file_that_somebody_reads_is_replaced_a_moment_later(self):
        """Windows refuses to replace a file while a virus scanner or OneDrive has it open."""
        self.assertTrue(ownfiles.save_settings({"goals": [1]}))
        replace, left = os.replace, [3]

        def busy(temp, path):
            left[0] -= 1
            if left[0] >= 0:
                raise PermissionError(13, "Access is denied")
            replace(temp, path)
        with patch("os.replace", busy), patch.object(safefile.time, "sleep") as waits:
            self.assertTrue(ownfiles.save_settings({"goals": [2]}))
        self.assertEqual(waits.call_count, 3)
        self.assertEqual(ownfiles.load_settings()["goals"], [2])

        old = self.path.read_bytes()            # and one that nobody lets go of stays as it is
        with patch("os.replace", side_effect=PermissionError(13, "Access is denied")), patch.object(safefile.time, "sleep") as waits:
            self.assertIs(ownfiles.save_settings({"goals": [3]}), False)
        self.assertLess(sum(call.args[0] for call in waits.mock_calls), .5)
        self.assertEqual(self.path.read_bytes(), old)
        self.assertFalse(list(self.home.glob("*.tmp")))

    def test_missing_empty_invalid_primary_and_repair(self):
        ownfiles.save_settings({"text_size": 11})
        ownfiles.save_settings({"text_size": 12})
        for broken in (b"", b"{", b"[]", None):
            if broken is None:
                self.path.unlink()
            else:
                self.path.write_bytes(broken)
            self.assertEqual(ownfiles.load_settings()["text_size"], 11)
        self.log.assert_called()
        self.path.write_bytes(b"{")
        self.assertTrue(ownfiles.save_settings({"text_size": 14}))
        self.assertEqual(json.loads(safefile.backup(self.path).read_bytes()), {"text_size": 11})

    def test_what_cannot_be_read_is_kept_for_somebody_to_mend(self):
        slip = b'{"reminders": [{"text": "sell the pet"}],}'            # a comma too many, as after an edit by hand
        self.path.write_bytes(slip)
        settings = ownfiles.load_settings()
        self.assertEqual(safefile.unreadable, {self.path.name: "it starts empty"})
        for size in (12, 13):
            settings["text_size"] = size
            self.assertTrue(ownfiles.save_settings(settings))
        self.assertEqual(ownfiles.load_settings()["text_size"], 13)
        kept = self.path.with_suffix(".damaged.json")
        self.assertEqual(kept.read_bytes(), slip)
        self.path.write_bytes(b"{")                                     # and again, another day
        self.assertTrue(ownfiles.save_settings(settings))
        self.assertEqual((kept.read_bytes(), kept.with_name(self.path.stem + "-2.damaged.json").read_bytes()), (slip, b"{"))

    def test_a_file_that_was_locked_for_a_moment_loses_nothing(self):
        kept = {"reminders": [{"text": "sell the pet"}], "text_size": 11, "auto_download": False}
        ownfiles.save_settings(kept)
        ownfiles.save_settings(kept)
        with patch.object(Path, "open", side_effect=PermissionError(13, "used by another process")):
            settings = ownfiles.load_settings()
        self.assertNotIn("reminders", settings)
        for size in (12, 13):
            settings["text_size"] = size
            self.assertTrue(ownfiles.save_settings(settings))
        self.assertEqual(ownfiles.load_settings(), {**ownfiles.DEFAULT_SETTINGS, **kept, "text_size": 13})

    def test_the_window_says_which_file_it_could_not_read(self):
        (self.home / "settings.json").write_bytes(b"{,}")
        safefile.load(self.home / "settings.json")

        def check(ui):
            bar = ui.app.update_bar
            words = bar.notices[bar.OWN][0].winfo_children()[1].cget("text")
            self.assertEqual(words, "settings.json can't be read, so it starts empty.")

        window(self, self.home, check)

    def test_a_setting_of_another_kind_does_not_keep_the_window_shut(self):
        for wrong in (7, "text", True, None, [[1]], {"a": 1}):
            self.path.write_text(json.dumps(dict.fromkeys(ownfiles.KINDS, wrong) | {"text_size": 11, "work_offline": True}))
            settings = ownfiles.load_settings()
            self.assertEqual(settings["text_size"], 11)
            self.assertEqual([key for key, kind in ownfiles.KINDS.items() if not isinstance(settings.get(key, kind()), kind)], [])
            self.assertFalse(settings.get("removed"))

            def check(ui):
                self.assertTrue(ui.app.by_name)

            with patch.object(ownfiles, "load_settings", return_value=settings):
                window(self, self.home, check, settings)

    def test_plan_role_retained_on_f5_and_retry(self):
        def check(ui):
            with patch("json.dump", side_effect=OSError("disk full")):
                ui.professions.change_plan("Ada", "Alchemy", target=144)
                self.assertFalse(ui.equipment.save_role("Ada", "Frost"))
                ui.apply(accounts.load(ui.app.folders))
                self.assertEqual(ui.professions.plan_target("Ada", "Alchemy"), 144)
                self.assertEqual(ui.equipment.load_roles()["Ada"], "Frost")
                self.assertIn("profession plan", ui.saving.save_warning["text"])
                self.assertFalse(ui.on_close())
                self.assertTrue(ui.app.root.winfo_exists())
            self.assertTrue(ui.saving.retry_writes())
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

    def test_both_writes_fail_refresh_retry_then_switch(self):
        from unittest.mock import Mock
        other = str(self.home / "Bram")

        def check(ui):
            notes = ui.dungeons
            notes.book.note_entry("Cave")["general"] = "first"
            notes.book.save_notes_soon()
            saved = ownfiles.save_settings
            before = Mock()
            with patch("forever_app.dungeons.journal.save_notes", side_effect=OSError("disk full")), \
                    patch("forever_app.program.ownfiles.save_settings", side_effect=OSError("disk full")):
                ui.app.settings["text_size"] = 12
                self.assertFalse(ui.saving.persist_settings())
                self.assertFalse(ui.on_close(before_destroy=before))
                self.assertEqual(set(ui.saving.pending_writes), {"settings", "dungeon notes"})
                ui.apply(accounts.load(ui.app.folders))
                self.assertEqual(notes.book.notes()["Cave"]["general"], "first")
                notes.book.note_entry("Cave")["general"] = "second"
                notes.book.save_notes_soon()
                ui.app.settings["text_size"] = 13
                ui.switch_to(other)
                self.assertFalse(ui.on_close(next_sv=ui.app.sv_dir))
                self.assertIsNone(ui.reopen["sv"])
                self.assertFalse(ui.app.callbacks.closed)
                before.assert_not_called()
            # The retry resolves the writer at call time and reads the latest values.
            ui.saving.retry_button.invoke()
            self.assertFalse(ui.saving.pending_writes)
            self.assertEqual(journal.load_notes(self.home)["Cave"]["general"], "second")
            self.assertEqual(safefile.load(self.home / "settings.json")["text_size"], 13)
            with patch("forever_app.program.ownfiles.save_settings", wraps=saved) as writer:
                ui.switch_to(other)
                self.assertEqual(writer.call_args.args[0]["sv_path"], other)
            self.assertEqual(ui.reopen["sv"], other)

        window(self, self.home, check)

    def test_final_write_failure_does_not_commit_a_switch(self):
        def check(ui):
            ui.who.choose_character("Ada")
            with patch("forever_app.program.ownfiles.save_settings", return_value=False):
                ui.switch_to(str(self.home / "Bram"))
                self.assertIsNone(ui.reopen["sv"])
                self.assertTrue(ui.app.root.winfo_exists())
                self.assertIn("settings", ui.saving.pending_writes)
                self.assertNotIn("sv_path", ui.app.settings)
                self.assertFalse(ui.on_close(next_sv=ui.app.sv_dir))
            ui.saving.retry_button.invoke()
            self.assertNotIn("sv_path", safefile.load(self.home / "settings.json"))
            self.assertTrue(ui.on_close(next_sv=ui.app.sv_dir))
            data = safefile.load(self.home / "settings.json")
            self.assertEqual(data["current_character"], ui.who.char_key("Ada"))
            self.assertIn("tab", data["window"])
            self.assertIn("shares", data["window"])

        window(self, self.home, check)

    def test_only_explicit_discard_can_bypass_failed_notes(self):
        def check(ui):
            ui.dungeons.book.note_entry("Cave")["general"] = "unsaved"
            ui.dungeons.book.save_notes_soon()
            with patch("forever_app.dungeons.journal.save_notes", return_value=False):
                self.assertFalse(ui.on_close())
                self.assertTrue(ui.app.root.winfo_exists())
                self.assertEqual(ui.saving.discard_button.winfo_manager(), "pack")
                ui.saving.discard_button.invoke()
                self.assertTrue(ui.app.callbacks.closed)
            self.assertFalse((self.home / journal.NOTES_FILE).exists())

        window(self, self.home, check)

    def test_import_validates_first_and_recovers_backups(self):
        old = self.home / "old"
        old.mkdir()
        ownfiles.save_settings({"old": True})
        safefile.backup(old / self.path.name).write_text('{"new": true}')
        bad = old / journal.NOTES_FILE
        bad.write_text('{"Hall": 3}')
        with self.assertRaises(ValueError):
            carryover.carry_over(old, self.home)
        self.assertTrue(ownfiles.load_settings()["old"])
        bad.write_text("{}")
        carryover.carry_over(old, self.home)
        self.assertTrue(ownfiles.load_settings()["new"])
        self.assertEqual(safefile.load(safefile.backup(self.path)), {"old": True})


class FreshRead(unittest.TestCase):
    def test_next_rebuilt_after_f5_and_closed_when_owner_disappears(self):
        from unittest.mock import MagicMock

        def check(ui):
            zx = MagicMock()
            zx.plan_route.return_value = {"stops": [], "others": []}
            ui.app.reference.zones = zx
            drawer = ui.details.drawer_text
            ui.routeui.open_next("Ada")
            route_shown(ui)
            self.assertIn("Level 20.", drawer.get("1.0", "end"))
            fresh = accounts.load(ui.app.folders)
            fresh["characters"][0]["level"] = 28
            ui.apply(fresh)
            route_shown(ui)
            self.assertIn("Level 28.", drawer.get("1.0", "end"))
            self.assertEqual(zx.plan_route.call_args.args[2], 28)
            self.assertEqual(len(ui.details.nav["stack"]), 1)
            fresh = accounts.load(ui.app.folders)
            fresh["characters"][0]["name"] = "Bram"
            ui.apply(fresh)
            self.assertFalse(ui.details.nav["open"])

        with tempfile.TemporaryDirectory() as folder:
            window(self, Path(folder), check)

    def test_hand_in_certainty_follows_latest_scan(self):
        from forever_app.equipment import gearplan

        def check(ui):
            zx = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
            zx.zones, zx.instances, zx.parent, zx._needed_by = {1: "Westfall"}, set(), {}, {}
            zx.records = {111: dict(zone=1, name="Report back", level=20, req=1)}
            zx.quests = lambda: []
            zx.open_quests = lambda *_: ({}, set())
            zx.xp_at = lambda *_: 400
            zx.quest_places = lambda _: {"end": (1, 42, 65, "Bram"), "do": None, "start": None}
            ui.app.reference.zones = zx
            for stamp, likely in [(110, True), (100, True), (90, False)]:
                (folder / "ForeverAltStatus.lua").write_text(
                    'ForeverAltStatusDB = {chars={Ada={quests={[111]=1},questsAt=100,'
                    'questsPartial=%d}}}' % stamp)
                fresh = accounts.load(ui.app.folders)
                fresh["quest_logs"] = {"Ada": {111}}
                ui.apply(fresh)
                ui.routeui.open_next("Ada")
                route_shown(ui)
                text = ui.details.drawer_text.get("1.0", "end")
                self.assertIn("Report back", text)
                self.assertIn("done, hand in", text)
                self.assertEqual("probably done" in text, likely)
                self.assertEqual("incomplete" in text, likely)

            # Completion history alone removes a stale ready hand-in.
            # Keep real routing with synthetic definitions and no Questie.lua.
            self.assertFalse((folder / "Questie.lua").exists())
            (folder / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Ada={completed={111,222},quests={[111]=1}}}}')
            fresh = accounts.load(ui.app.folders)
            self.assertEqual(fresh["completed"], {"Ada": {111, 222}})
            fresh["quest_logs"] = {"Ada": {111}}
            ui.apply(fresh)
            route_shown(ui)
            text = ui.details.drawer_text.get("1.0", "end")
            self.assertNotIn("Report back", text)
            self.assertIn("No quests to plan", text)
            ui.open_setup_check()
            self.assertIn("Companion 2", ui.details.drawer_text.get("1.0", "end"))

        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)
            window(self, folder, check)

class GearPreferences(unittest.TestCase):
    def test_guid_survives_refresh_role_switch_and_import(self):

        def check(ui):
            rules = {"main": {"hand": "one", "mode": "strict"}}
            self.assertTrue(ui.equipment.save_preferences("Ada", rules))
            ui.equipment.save_role("Ada", "Frost")
            ui.apply(accounts.load(ui.app.folders))
            self.assertEqual(ui.equipment.preferences("Ada"), rules)
            other = accounts.load(ui.app.folders)
            other["characters"][0]["guid"] = "Player-2"
            ui.apply(other)
            self.assertEqual(ui.who.char_key("Ada"), "Player-2")
            self.assertFalse(ui.equipment.preferences("Ada"))
            ui.apply(accounts.load(ui.app.folders))
            self.assertEqual(ui.equipment.preferences("Ada"), rules)
            ui.equipment.open_preferences("Ada")
            self.assertIn("Preferences for Ada", ui.details.drawer_text.get("1.0", "end"))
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
        from forever_app.equipment import gearplan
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
        from forever_app.equipment import gearplan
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
        from forever_app.equipment import gearplan, gearprefs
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
