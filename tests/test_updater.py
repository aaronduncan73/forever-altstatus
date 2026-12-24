"""Local byte streams and process doubles only."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import network
import updater as u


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
        self.page = dict(tag_name=self.tag, html_url=u.BASE + "tag/" + self.tag, assets=[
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
