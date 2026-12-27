"""Local byte streams and process doubles only."""
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

from forever_app.help import helpui
from forever_app.program import background, folders, network, updater as u
from forever_app.window import theme


class Update(unittest.TestCase):
    tag = "v1.63.1"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        where = patch.object(tempfile, "tempdir", tmp.name)
        where.start()
        self.addCleanup(where.stop)
        network.configure({})                   # another test's window may have left it offline
        self.addCleanup(network.configure, {})
        self.content = b"installer" * 10000
        self.digest = hashlib.sha256(self.content).hexdigest()
        self.length = len(self.content)
        self.page = dict(tag_name=self.tag, html_url=u.BASE + "tag/" + self.tag, published_at="2026-07-01T10:00:00Z", assets=[
            dict(name=key, browser_download_url=u.asset(self.tag, key)) for key in (u.EXE, u.SUMS)])

    def stream(self, request, timeout):
        checksum = request.full_url.endswith(u.SUMS)
        data = (self.digest + "  " + u.EXE + "\r\n").encode() if checksum else self.content
        response = io.BytesIO(data)
        response.status = 200
        response.geturl = lambda: request.full_url
        response.headers = {"Content-Length": str(len(data) if checksum else self.length)}
        return response

    def test_good(self):
        self.assertEqual(u.offer(self.page)[1], self.tag)
        target = u.download(self.tag, self.stream)
        self.assertEqual(target.read_bytes(), self.content)
        launch = Mock()

        def close(before_destroy):
            launch.assert_not_called()
            before_destroy()
            return True

        self.assertTrue(u.finish(target, close, launch))
        self.assertEqual(launch.call_count, 1)
        self.assertEqual(launch.call_args.args[0][0], str(target))

    def test_cancel_or_failed_launch(self):
        for accepted in (False, True):
            target = u.download(self.tag, self.stream)
            launch = Mock(side_effect=OSError("blocked"))
            if accepted:
                with self.assertRaises(OSError):
                    u.finish(target, lambda before_destroy: before_destroy(), launch)
            else:
                self.assertFalse(u.finish(target, lambda **kw: False, launch))
                launch.assert_not_called()
            self.assertFalse(target.parent.exists())

    def test_reject_invalid_downloads(self):
        for length, digest in [(self.length + 1, self.digest), (self.length, "0" * 64),
                               (u.LIMIT + 1, self.digest), (self.length, "")]:
            self.length, self.digest = length, digest
            with self.assertRaises(ValueError):
                u.download(self.tag, self.stream)
            self.assertEqual(list(self.home.iterdir()), [])
        with self.assertRaises(OSError):
            u.download(self.tag, Mock(side_effect=OSError("404")))
        with patch.object(u, "LIMIT", 100):
            self.length = 50
            self.digest = "0" * 64
            with self.assertRaisesRegex(ValueError, "too large"):
                u.download(self.tag, self.stream)

    def test_wrong_tag_repository_or_missing_manifest(self):
        self.page["assets"][0]["browser_download_url"] = u.asset("v1.63.0", u.EXE)
        self.assertIsNone(u.offer(self.page)[1])
        self.page["assets"][0]["browser_download_url"] = u.asset(self.tag, u.EXE)
        self.page["assets"].pop()
        self.assertIsNone(u.offer(self.page)[1])
        self.page["html_url"] = "https://github.com/other/project/releases/tag/" + self.tag
        with self.assertRaises(ValueError):
            u.offer(self.page)
        with self.assertRaises(ValueError):
            u.check_host("https://github.com.example.org/asset")

    def test_final_url_must_not_change_release(self):
        def wrong(request, timeout):
            response = self.stream(request, timeout)
            response.geturl = lambda: u.asset("v1.60.0", u.SUMS)
            return response

        with self.assertRaises(ValueError):
            u.download(self.tag, wrong)

    def test_prune_legacy_only(self):
        import os
        paths = [self.home / (u.PREFIX + name) for name in ("1.60.0.exe", "notes.exe", "1.63.0.exe")]
        for path in paths:
            path.touch()
        for path in paths[:2]:
            os.utime(path, (1000, 1000))
        u.prune()
        self.assertEqual([p.exists() for p in paths], [False, True, True])

    def test_files_that_are_still_being_made(self):
        out = datetime(2026, 7, 1, 10, tzinfo=timezone.utc)
        whole, self.page["assets"] = self.page["assets"], self.page["assets"][:1]
        for minutes, building in ((0, True), (59, True), (61, False), (-5, True), (-61, False)):    # clocks differ
            with self.subTest(minutes):
                offer = u.offer(self.page, out + timedelta(minutes=minutes))
                self.assertEqual((offer.tag, offer.building), (None, building))
        self.page["assets"] = whole
        self.assertEqual(u.offer(self.page, out)[1:], (self.tag, self.page["html_url"], False))
        whole[1]["state"] = "starter"                           # on its way to GitHub
        self.assertTrue(u.offer(self.page, out).building)


class Check(unittest.TestCase):
    """What the window makes of a new release, with the work done at once."""

    def check(self, minutes, *, files=True, quiet=True, frozen=True, version="9.9.0", settings=None):
        out = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        release = dict(tag_name="v" + version, html_url=u.BASE + "tag/v" + version, published_at=out.isoformat(), assets=[
            dict(name=name, browser_download_url=u.asset("v" + version, name)) for name in (u.EXE, u.SUMS) if files])
        menu = helpui.HelpMenu(MagicMock(settings={} if settings is None else settings), None, None, None)
        menu.INSTALLED, menu.update, menu.help_menu, menu.download_index = frozen, {}, Mock(), 0
        with patch.object(background, "start", lambda _callbacks, work, done, failed: done(work())), \
                patch.object(helpui.HelpMenu, "check_notes"), patch.object(network, "allowed", return_value=True), \
                patch.object(network, "check"), patch.object(folders, "FROZEN", frozen), \
                patch("urllib.request.urlopen") as page:
            answer = page.return_value.__enter__.return_value
            answer.read.return_value = json.dumps(release).encode()
            answer.geturl.return_value = f"https://api.github.com/repos/{theme.REPO}/releases/latest"
            menu.check_updates(quiet)
        return menu.app

    def test_a_release_is_offered_when_its_files_are_there(self):
        app = self.check(5)
        self.assertIn("Version 9.9.0 is available", app.update_bar.show.call_args.args[1])
        app.callbacks.after.assert_not_called()

    def test_until_then_it_is_quiet_and_looks_again(self):
        app = self.check(5, files=False)
        app.update_bar.show.assert_not_called()
        app.say.assert_not_called()
        delay, again = app.callbacks.after.call_args.args
        self.assertEqual((delay, app.callbacks.after.call_args.kwargs), (helpui.AGAIN, {"name": "updates"}))
        with patch.object(helpui.HelpMenu, "check_updates") as check:
            again()
        check.assert_called_once_with(quiet=True)

    def test_whoever_asks_is_told(self):
        app = self.check(5, files=False, quiet=False)
        app.update_bar.show.assert_not_called()
        self.assertIn("isn't ready yet", app.say.call_args.args[0])

    def test_after_an_hour_the_page_is_offered(self):
        app = self.check(61, files=False)
        self.assertEqual(app.update_bar.show.call_args.args[2][0][0], "Open the download page")

    def test_the_scripts_need_no_files(self):
        self.assertTrue(self.check(5, files=False, frozen=False).update_bar.show.called)

    def test_once_a_week_at_most(self):
        settings, day = {helpui.OFFERS: helpui.WEEKLY}, 24 * 3600
        with patch.object(helpui, "time") as clock:
            def offered(after, **asked):
                clock.time.return_value = 1_000_000 + after * day
                return self.check(5, settings=settings, **asked).update_bar.show.called
            self.assertFalse(offered(0))                    # this version has only just come here
            self.assertEqual(settings[helpui.TOLD], [theme.VERSION, 1_000_000])
            self.assertFalse(offered(6))
            self.assertTrue(offered(6, quiet=False))        # whoever asks is told
            self.assertTrue(offered(7))
            self.assertFalse(offered(8))
            self.assertTrue(offered(14))
            settings["skip_version"] = "9.9.0"
            self.assertFalse(offered(30))
            del settings["skip_version"]
            settings[helpui.TOLD] = ["0.1", 1_000_000]      # updated since: a week from now
            self.assertFalse(offered(31))
            self.assertTrue(offered(38))
            settings[helpui.TOLD] = [theme.VERSION, 9_000_000]      # the clock was wrong
            self.assertTrue(offered(39))
            settings[helpui.OFFERS] = None                  # every one, as whoever had the program before this always got
            self.assertTrue(offered(39))
            self.assertTrue(offered(39))

    def test_nothing_newer(self):
        app = self.check(5, version=theme.VERSION, quiet=False)
        app.update_bar.show.assert_not_called()
        self.assertIn("latest version", app.say.call_args.args[0])
