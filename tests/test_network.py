"""Work offline, the switch for each site, and the diagnostic report."""
import ast
import os
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch
import urllib.request

import altgui
from forever_app.equipment import itemstats
from forever_app.online import armory, wowhead
from forever_app.program import diagnostics, errlog, network, ownfiles, updater
from forever_app.quests import questnotes
from forever_app.window import theme
from tests.window_fixture import FAULTS, opened

ROOT = Path(__file__).resolve().parent.parent
REFUSE = AssertionError("a connection was opened")


class Quiet(unittest.TestCase):
    """No connection can be made in these tests, and the switches are put back."""

    def setUp(self):
        self.addCleanup(network.configure, {})
        for target in ("urlopen", "build_opener"):
            p = patch.object(urllib.request, target, side_effect=REFUSE)
            p.start()
            self.addCleanup(p.stop)


class Gate(Quiet):
    def test_every_module_that_connects_asks_first(self):
        connects = {"urlopen", "build_opener", "urlretrieve", "HTTPSConnection", "HTTPConnection", "create_connection"}
        found = set()
        for path in [*ROOT.glob("*.py"), *ROOT.glob("*.pyw"), *ROOT.glob("forever_*/**/*.py")]:
            tree = ast.parse(path.read_text("utf-8"))
            for function in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                calls = {getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(function)
                         if isinstance(c, ast.Call)}
                if calls & connects:
                    found.add(path.name)
                    asks = "check" in calls or path.name == "updater.py"        # there, stream() asks
                    self.assertTrue(asks, f"{path.name}: {function.name} connects without network.check")
        self.assertEqual(found, {"wowhead.py", "armory.py", "questnotes.py", "network.py", "helpui.py", "updater.py"})

    def test_offline_stops_every_download_before_it_connects(self):
        network.configure({"work_offline": True})
        with tempfile.TemporaryDirectory() as tmp:
            for work in (lambda: wowhead.fetch(1), lambda: armory.fetch("Ada Lovelace"),
                         lambda: questnotes.fetch_main("delivery.json", 10)):
                with self.assertRaises(network.Offline):
                    work()
            self.assertIn("Working offline", itemstats.update_item_db(tmp, force=True))
            self.assertIsNone(questnotes.refresh(tmp, True))
            with self.assertRaises(network.Offline):
                updater.stream(lambda *a, **k: self.fail("connected"), "https://github.com/x", 10, None)
            with patch.multiple(wowhead, CACHE_FILE=str(Path(tmp)/"c.json"), ICON_DIR=tmp), \
                    patch.object(wowhead.time, "sleep", side_effect=AssertionError("waited")):
                self.assertEqual(wowhead.prime([1, 2]), (0, 2, 0))

    def test_one_site_can_be_off(self):
        network.configure({"network_off": ["items", "updates", 7]})
        self.assertFalse(network.allowed("items"))
        self.assertTrue(network.allowed("wowhead"))
        self.assertTrue(network.allowed("updates"))         # not one of the switches
        self.assertIn("foreverbuilds", network.message("items"))
        for damaged in ({"network_off": "items"}, {"work_offline": "no"}, {"network_off": None}):
            network.configure(damaged)
            self.assertTrue(all(map(network.allowed, network.PURPOSES)))


class Masking(unittest.TestCase):
    def test_folders_and_names_are_taken_out(self):
        mask = diagnostics.masker({"Ada", "Bram Stone", "MYACCOUNT", "Old Realm"}, home="/home/someone")
        samples = [
            r'File "C:\Users\someone\My Games\altgui.py", line 12, in run',
            r"PermissionError: [Errno 13] denied: 'D:\\WoW\\WTF\\Account\\MYACCOUNT\\SavedVariables\\Questie.lua'",
            r"missing D:\World of Warcraft\_forever_\WTF\Account\MYACCOUNT\Old Realm\Ada\x.lua",
            r"\\nas\share\someone\y.txt", "/home/someone/games/z.py failed", "~/games/q.py",
            "Bram Stone's bag, mail me@example.com"]
        text = mask("\n".join(samples))
        for gone in ("someone", "MYACCOUNT", "Ada", "Bram", "Stone", "Old Realm", "World of", "Users", "nas",
                     "share", "games", "example"):
            self.assertNotIn(gone, text)
        for kept in ('File "altgui.py", line 12, in run', "'Questie.lua'", "x.lua", "y.txt", "z.py failed", "q.py"):
            self.assertIn(kept, text)

    def test_only_plain_choices_are_listed(self):
        lines = diagnostics.settings_lines({"portraits": False, "text_size": 11, "map_style": "/home/x",
                                            "sv_dir": "/home/x", "share_credit": "Ada", "show_account": "Ada"})
        self.assertEqual(lines, ["portraits: off", "text_size: 11"])

    def test_newest_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/"log"
            self.assertEqual(diagnostics.recent_errors(log), [])
            log.write_text("".join(f"2026-01-0{n} 10:00:00  a.py:1 x\nTrace\n\n  more {n}\n\n" for n in range(1, 8)))
            self.assertEqual([e[-1] for e in diagnostics.recent_errors(log)], list("34567"))


class Window(Quiet):
    def launch(self, settings, check):
        saved = dict(setup_shown=True, auto_download=True, portraits=True, check_updates_on_start=True, **settings)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.object(errlog, "LOG_FILE", str(Path(tmp)/"error.log")), \
                patch.multiple(ownfiles, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: saved):
            folder = Path(tmp)/"HIDDENACCOUNT"/"SavedVariables"
            folder.mkdir(parents=True)
            (folder/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Zelphine",BaseInfo=3092}}')
            with opened(self, folder) as ui:
                check(ui, saved, folder)

    def test_offline_is_remembered_and_quiet(self):
        def check(ui, saved, folder):
            app = ui.app
            self.assertFalse(app.internet.auto_var.get())
            self.assertTrue(app.internet.auto_var.chosen())
            with patch.object(app, "say") as say, patch("forever_app.program.background.Thread", side_effect=REFUSE):
                app.downloads.fetch_missing_names()
                ui.commands.run("artwork")
                ui.commands.run("update")
                self.assertEqual([c.args[0] for c in say.call_args_list], [network.message("wowhead")]*2)
                app.downloads.toggle_auto()
            self.assertTrue(saved["auto_download"])         # offline does not change the other ticks
            app.internet.offline.set(False)
            app.internet.toggle()
            self.assertFalse(saved["work_offline"])
            self.assertTrue(app.internet.auto_var.get())
        self.launch({"work_offline": True}, check)

    def test_settings_switches(self):
        def check(ui, saved, folder):
            ui.commands.run("settings")
            net = ui.app.internet
            self.assertTrue(all(box.instate(["disabled"]) for box in net.waiting))
            box = next(b for b in net.waiting if b.cget("text") == "Item stats")
            net.offline.set(False)
            net.toggle()
            self.assertTrue(all(box.instate(["!disabled"]) for box in net.waiting))
            self.assertTrue(box.instate(["selected"]))
            box.invoke()
            self.assertEqual(saved["network_off"], ["items", "notes"])
            self.assertFalse(network.allowed("items"))
        self.launch({"work_offline": True, "network_off": ["notes"]}, check)

    def test_how_often_a_new_version_is_offered(self):
        def check(ui, saved, folder):
            ui.commands.run("settings")
            each, weekly, asked = [box for box in ui.app.internet.waiting if box.winfo_class() == "TRadiobutton"]
            self.assertTrue(each.instate(["selected"]))
            for box, expected in ((weekly, (True, "weekly")), (asked, (False, None)), (each, (True, None))):
                box.invoke()
                self.assertTrue(box.instate(["selected"]))
                self.assertEqual((saved["check_updates_on_start"], saved["update_offers"]), expected)
        self.launch({}, check)

    def test_report_has_no_private_details(self):
        def check(ui, saved, folder):
            Path(errlog.LOG_FILE).write_text(
                f"2026-01-01 10:00:00  a.py:1 x\nOSError: '{folder}/Questie.lua' for Zelphine\n\n")
            text = diagnostics.report(ui.app)
            for gone in ("Zelphine", "HIDDENACCOUNT", str(folder), os.path.dirname(errlog.LOG_FILE)):
                self.assertNotIn(gone, text)
            for kept in (theme.VERSION, "Characters: 1", "'Questie.lua'", "wowhead: allowed", "Altoholic: not found"):
                self.assertIn(kept, text)
        self.launch({}, check)

    def test_a_failed_click_is_said_and_logged(self):
        def check(ui, saved, folder):
            root, say = ui.app.root, Mock()
            before = root.report_callback_exception
            altgui.log_failures(root, say)
            tk.Button(root, command=lambda: {}["gone"]).invoke()
            root.report_callback_exception = before
            self.assertIn("error log", say.call_args.args[0])
            self.assertIn("KeyError: 'gone'", Path(errlog.LOG_FILE).read_text())
            FAULTS.clear()              # that was the test
        self.launch({}, check)


if __name__ == "__main__":
    unittest.main()
