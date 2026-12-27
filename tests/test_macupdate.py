"""The Mac app replaces itself, or leaves everything as it was. Apple's own programs are stood in for."""
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from forever_app.help import helpui
from forever_app.program import background, folders, macupdate as m, network, updater

VERSION = "9.9.0"


def make(app, version=VERSION, identifier=m.IDENTIFIER):
    (app / "Contents/MacOS").mkdir(parents=True)
    with (app / "Contents/Info.plist").open("wb") as file:
        plistlib.dump({"CFBundleIdentifier": identifier, "CFBundleShortVersionString": version}, file)
    return app


def refuse(turn, rename=os.rename):
    """os.rename, which macOS refuses the given time it is asked."""
    turns = []

    def asked(source, target):
        turns.append(source)
        if len(turns) == turn:
            raise PermissionError("Operation not permitted")
        rename(source, target)
    return asked


class Applications(unittest.TestCase):
    """A folder with version 1.0.0 of the app in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.app = make(self.home / "Applications/Forever Alt Status.app", "1.0.0")
        self.inside = {}                                    # what the disk image's app differs in
        self.asked, self.fails = [], None
        for patched in (patch.object(tempfile, "tempdir", folder.name), patch.object(m, "run", self.run_tool),
                        patch.object(m, "installed", return_value=self.app)):
            patched.start()
            self.addCleanup(patched.stop)

    def run_tool(self, command, env=None):
        name = Path(command[0]).name
        self.asked.append(command[1] if name == "hdiutil" else name)
        if name == self.fails:
            raise PermissionError("Operation not permitted")
        if name == "ditto":
            make(command[2], **self.inside)

    def version(self):
        with (self.app / "Contents/Info.plist").open("rb") as file:
            return plistlib.load(file)["CFBundleShortVersionString"]

    def alone(self):
        """Nothing but the app is left beside it, and no mount point either."""
        self.assertEqual([p.name for p in self.app.parent.iterdir()], [self.app.name])
        self.assertEqual([p.name for p in self.home.iterdir()], ["Applications"])

    def unpack(self):
        return m.unpack(self.home / "image.dmg", VERSION, self.app)


class MacUpdate(Applications):
    def test_the_new_app_takes_the_old_ones_place(self):
        new = self.unpack()
        self.assertEqual(self.asked, ["attach", "ditto", "detach", "codesign", "altstatus-cmdline"])
        self.assertEqual(self.version(), "1.0.0")           # nothing changes until the window closes
        launch = Mock()

        def close(before_destroy):
            launch.assert_not_called()
            before_destroy()
            return True

        self.assertTrue(m.finish(new, close, launch))
        self.assertEqual(self.version(), VERSION)
        self.assertEqual(launch.call_args.args[0][-3:], [str(os.getpid()), str(self.app), str(new.parent)])
        self.assertTrue((new.parent / m.REPLACED).is_dir())     # the script removes it

    def test_unsaved_changes_or_a_failure_leave_the_old_app(self):
        def go(before_destroy):
            before_destroy()

        self.assertFalse(m.finish(self.unpack(), lambda **kw: False, Mock()))
        self.alone()
        with self.assertRaises(OSError):
            m.finish(self.unpack(), go, Mock(side_effect=OSError("no shell")))
        self.assertEqual(self.version(), "1.0.0")
        self.alone()
        for turn in (1, 2):                                 # moving the old one away, or the new one in
            with self.subTest(turn):
                new = self.unpack()
                with patch.object(os, "rename", refuse(turn)), self.assertRaises(PermissionError):
                    m.finish(new, go, Mock())
                self.assertEqual(self.version(), "1.0.0")
                self.alone()

    def test_a_wrong_or_broken_app_is_not_kept(self):
        for inside in ({"version": "9.8.0"}, {"identifier": "org.example.other"}):
            self.inside = inside
            with self.subTest(inside), self.assertRaises(ValueError):
                self.unpack()
            self.alone()
        self.inside = {}
        for self.fails in ("ditto", "codesign", "altstatus-cmdline"):
            self.asked.clear()
            with self.subTest(self.fails), self.assertRaises(PermissionError):
                self.unpack()
            self.assertIn("detach", self.asked)
            self.alone()

    def test_the_disk_image_goes_whatever_happens(self):
        image = Path(tempfile.mkdtemp(prefix=updater.PREFIX)) / updater.EXE
        image.touch()
        self.fails = "codesign"
        with patch.object(updater, "download", return_value=image), self.assertRaises(PermissionError):
            m.download("v" + VERSION)
        self.alone()

    def test_only_an_app_in_a_folder_of_its_own_can_be_replaced(self):
        self.assertTrue(m.possible(self.app))
        self.assertFalse(m.possible(make(self.home / "AppTranslocation/1/d/Forever Alt Status.app")))
        self.assertFalse(m.possible(self.home / "forever-altstatus"))
        with patch.object(os, "access", return_value=False):        # the disk image, or another person's app
            self.assertFalse(m.possible(self.app))

    def test_leftovers_go_after_a_day(self):
        beside = self.app.parent
        for name, age in (("old", 1000), ("new", None)):
            (beside / (m.PREFIX + name) / m.REPLACED).mkdir(parents=True)
            if age:
                os.utime(beside / (m.PREFIX + name), (age, age))
        m.prune(beside)
        self.assertEqual({p.name for p in beside.iterdir()}, {self.app.name, m.PREFIX + "new"})
        m.cleanup(self.app)                                 # never a folder that isn't an update's
        self.assertTrue(self.app.is_dir())

    def test_the_new_app_does_not_inherit_the_old_ones_files(self):
        ours = {"HOME": "/Users/ada", "SSL_CERT_FILE": f"{self.app.as_posix()}/Contents/Frameworks/certifi/cacert.pem",
                "_PYI_PARENT_PROCESS_LEVEL": "1"}
        with patch.dict(os.environ, ours, clear=True):
            self.assertEqual(m.environment(self.app), {"HOME": "/Users/ada"})


@unittest.skipIf(os.name == "nt", "The Mac's shell")
class Reopened(Applications):
    """The script that waits for the old app to close, with a stand-in for the programs that open and list apps."""

    def reopen(self, opens=True, runs=True, settles=False):
        """-> how often the app was opened. `opens` is whether macOS will open the new one, and `runs` whether it is
        seen running after that."""
        self.new = self.unpack()
        with patch.object(os, "getpid", return_value=2 ** 22 + 1):          # it has closed already
            launch = Mock()
            m.finish(self.new, lambda before_destroy: before_destroy() or True, launch)
        log = self.home / "opened"
        begun = f'mv "{self.new.parent}/{m.REPLACED}" "{self.new.parent}/gone"' if settles else "true"
        refused = "false" if opens else f'grep -q "{VERSION}" "$1/Contents/Info.plist"'
        stand_ins = {"/usr/bin/open": f'echo "$1" >> "{log}"; {begun}; if {refused}; then exit 1; fi',
                     "/bin/ps": f'echo "/private{self.app if runs else "/Other.app"}/Contents/MacOS/Forever Alt Status"', "sleep": "true"}
        command = list(launch.call_args.args[0])
        for name, does in stand_ins.items():
            program = self.home / Path(name).name
            program.write_text("#!/bin/sh\n" + does, encoding="utf-8")
            program.chmod(0o755)
            command[2] = command[2].replace(name + " ", f"{program} ")
        subprocess.run(command, check=True, timeout=60)
        for name in stand_ins:
            (self.home / Path(name).name).unlink()
        opened = log.read_text(encoding="utf-8").split("\n")[:-1]
        log.unlink()
        self.assertEqual(set(opened), {str(self.app)})
        return len(opened)

    def test_a_new_app_that_has_started_stays(self):
        self.assertEqual(self.reopen(settles=True), 1)
        self.assertEqual(self.version(), VERSION)

    def test_a_new_app_that_takes_its_time_is_left_alone(self):
        self.assertEqual(self.reopen(), 1)
        self.assertEqual(self.version(), VERSION)
        self.assertTrue((self.new.parent / m.REPLACED).is_dir())            # until the new one is ready
        self.assertIsNone(m.settle())
        self.alone()

    def test_the_old_app_comes_back(self):
        for opens, turns in ((False, 5), (True, 2)):                        # macOS won't open it, or it stops at once
            with self.subTest(opens=opens):
                self.assertEqual(self.reopen(opens, runs=False), turns)
                self.assertEqual(self.version(), "1.0.0")
                self.assertEqual(m.settle(), VERSION)                       # which the old one tells
                self.alone()

    def test_an_old_app_that_cannot_be_removed_yet(self):
        self.reopen()
        with patch.object(Path, "rename", side_effect=PermissionError), patch.object(m.errlog, "note") as note:
            self.assertIsNone(m.settle())
        note.assert_called_once_with()
        m.settle()                                                          # at the next start
        self.alone()

    def test_an_update_that_is_being_unpacked_is_left_alone(self):
        new = self.unpack()
        self.assertIsNone(m.settle())
        self.assertTrue(new.is_dir())


class Button(unittest.TestCase):
    """What "Update now" does on a Mac, with the work done at once."""

    def press(self, error=None):
        def start(_callbacks, work, done, failed, *, dropped):
            try:
                result = work()
            except OSError as problem:
                failed(problem)
            else:
                done(result)

        menu = helpui.HelpMenu(Mock(), None, None, None)
        menu.update = {"latest": VERSION, "setup": "v" + VERSION, "page": None}
        with patch.object(folders, "MAC_APP", True), patch.object(background, "start", start), \
                patch.object(network, "allowed", return_value=True), patch.object(helpui.errlog, "note"), \
                patch.object(m, "download", side_effect=error) as download, patch.object(m, "finish") as finish:
            menu.install_update()
        download.assert_called_once_with("v" + VERSION)
        return menu.app, finish

    def test_it_replaces_the_app(self):
        app, finish = self.press()
        self.assertIs(finish.call_args.args[1], app.on_close)
        app.update_bar.show.assert_not_called()

    def test_an_app_that_was_put_back_says_so_once(self):
        menu = helpui.HelpMenu(Mock(settings={}), None, None, None)
        for version, times in ((None, 0), (VERSION, 1)):
            with patch.object(background, "start", lambda _callbacks, work, done: done(work())), \
                    patch.object(m, "settle", return_value=version):
                menu.settle_update()
            self.assertEqual(menu.app.update_bar.show.call_count, times)
        self.assertIn(f"Version {VERSION} didn't open", menu.app.update_bar.show.call_args.args[1])
        self.assertEqual(menu.app.settings["skip_version"], VERSION)        # or it would be offered again at once

    def test_a_refusal_names_the_setting_that_allows_it(self):
        for error, words in ((PermissionError(), "App Management"), (OSError(), "Nothing installed")):
            app, finish = self.press(error)
            finish.assert_not_called()
            self.assertIn(words, app.update_bar.show.call_args.args[1])


class Tools(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "The Mac's shell")
    def test_a_refusal_by_macos_is_told_apart(self):
        m.run(["/bin/sh", "-c", "exit 0"])
        with self.assertRaises(PermissionError):
            m.run(["/bin/sh", "-c", "echo 'ditto: x: Operation not permitted' >&2; exit 1"])
        with self.assertRaisesRegex(OSError, "no space"):
            m.run(["/bin/sh", "-c", "echo 'no space' >&2; exit 1"])


if __name__ == "__main__":
    unittest.main()
