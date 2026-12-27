"""Two copies of the program on one folder: the second start steps back, and no save undoes the other's."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from forever_app.dungeons import journal
from forever_app.program import ownfiles, safefile
from forever_app.start import onecopy

ROOT = Path(__file__).resolve().parents[1]
OTHER = """
import sys, time
from forever_app.program import ownfiles
from forever_app.start import onecopy
ownfiles.HERE = sys.argv[1]
print(onecopy.take(patience=10), flush=True)
time.sleep(float(sys.argv[2]))
"""


class OneWindow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        here = patch.object(ownfiles, "HERE", str(self.home))
        here.start()
        self.addCleanup(here.stop)
        self.addCleanup(onecopy.release)

    def other(self, stays=0):
        """Another copy of the program, started now."""
        process = subprocess.Popen([sys.executable, "-c", OTHER, str(self.home), str(stays)], cwd=ROOT,
                                   stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def wait_for(self, wanted):
        until = time.monotonic() + 10
        while not wanted() and time.monotonic() < until:
            time.sleep(.02)
        self.assertTrue(wanted())

    def test_the_second_start_steps_back_once_the_window_answers(self):
        self.assertTrue(onecopy.take())
        second = self.other()
        self.wait_for((self.home / onecopy.ASK).exists)
        onecopy._forget()                                   # what listen does when it has come forward
        self.assertEqual(second.stdout.readline().strip(), "False")

    def test_a_crash_leaves_nothing_locked(self):
        first = self.other(stays=60)
        self.assertEqual(first.stdout.readline().strip(), "True")
        first.kill()
        first.wait()
        self.assertTrue(onecopy.take(patience=5))

    def test_a_start_waits_for_a_copy_that_is_closing(self):
        """An update starts the new version while the old one is still going away."""
        first = self.other(stays=.6)
        self.assertEqual(first.stdout.readline().strip(), "True")
        self.assertTrue(onecopy.take(patience=10))
        self.assertFalse((self.home / onecopy.ASK).exists())

    def test_nobody_is_stuck_behind_a_window_that_hangs(self):
        first = self.other(stays=60)
        self.assertEqual(first.stdout.readline().strip(), "True")
        for answer in (True, False):
            with patch("forever_app.start.onecopy._open_anyway", return_value=answer) as asked:
                self.assertIs(onecopy.take(patience=.3), answer)
            asked.assert_called_once_with()
            self.assertFalse((self.home / onecopy.ASK).exists())

    def test_a_folder_without_locks_still_opens(self):
        with patch("forever_app.start.onecopy._locked", side_effect=OSError("no locks")), patch("forever_app.program.errlog.note"):
            self.assertTrue(onecopy.take(patience=0))
        onecopy.release()
        with patch("forever_app.start.onecopy.open", side_effect=PermissionError("read only"), create=True), patch("forever_app.program.errlog.note"):
            self.assertTrue(onecopy.take(patience=0))

    def test_the_open_window_comes_forward(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(root.destroy)
        root.withdraw()
        (self.home / onecopy.ASK).touch()
        onecopy.listen(root)
        root.update()
        self.assertFalse((self.home / onecopy.ASK).exists())
        self.assertEqual(root.state(), "normal")

    def test_a_second_run_opens_nothing(self):
        import altgui
        with patch("forever_app.start.onecopy.take", return_value=False), patch("altgui.keep_open") as opened, patch("builtins.print"):
            altgui.run("somewhere")
        opened.assert_not_called()


class BothSave(unittest.TestCase):
    """Two copies can still be open: on a drive without locks, or when the player says so."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.path = self.home / "settings.json"

    def elsewhere(self, path, **changes):
        """What the other copy writes: the whole file, with its own changes."""
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(changes)
        path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}), encoding="utf-8")

    def disk(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_closing_an_idle_window_keeps_the_others_reminder(self):
        with patch.object(ownfiles, "SETTINGS_FILE", str(self.path)):
            ownfiles.save_settings({"reminders": [], "text_size": 9})
            mine = ownfiles.load_settings()
            self.elsewhere(self.path, reminders=["Buy arrows"])
            self.assertTrue(ownfiles.save_settings({**mine, "window": {"tab": "Zones"}}))
            self.assertEqual(self.disk()["reminders"], ["Buy arrows"])
            # Still so at the next save, although this window never saw the reminder.
            ownfiles.save_settings({**mine, "text_size": 11})
        self.assertEqual(self.disk()["reminders"], ["Buy arrows"])
        self.assertEqual(self.disk()["text_size"], 11)
        self.assertNotIn("window", self.disk())

    def test_what_was_removed_here_stays_removed(self):
        safefile.write_json(self.path, {"goals": [1], "skip": "1.0", "roles": {"Ada": "Tank"}})
        self.elsewhere(self.path, roles=None, savings=[5])
        safefile.write_json(self.path, {"goals": [], "roles": {"Ada": "Tank"}})
        self.assertEqual(self.disk(), {"goals": [], "savings": [5]})

    def test_notes_on_two_dungeons(self):
        journal.save_notes(self.home, {"Cave": {"general": "left first"}})
        notes = journal.load_notes(self.home)
        self.elsewhere(self.home / journal.NOTES_FILE, Hall={"general": "bring water"})
        notes["Cave"]["general"] = "right first"
        journal.save_notes(self.home, notes)
        self.assertEqual({k: v["general"] for k, v in journal.load_notes(self.home).items()},
                         {"Cave": "right first", "Hall": "bring water"})

    def test_a_file_made_meanwhile(self):
        self.assertEqual(safefile.load(self.path), {})
        self.path.write_text('{"goals": [1]}', encoding="utf-8")
        safefile.write_json(self.path, {"text_size": 12})
        self.assertEqual(self.disk(), {"goals": [1], "text_size": 12})


if __name__ == "__main__":
    unittest.main()
