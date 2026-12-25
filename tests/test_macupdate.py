"""The Mac app replaces itself, or leaves everything as it was. Apple's own programs are stood in for."""
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import Mock, patch

import background
import folders
import helpui
import macupdate as m
import network
import updater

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


class MacUpdate(unittest.TestCase):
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
