"""Verify a tagged GitHub release before asking the UI to finish closing."""
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
from typing import NamedTuple
import urllib.parse
import urllib.request

from forever_app.program import folders, network
from forever_app.window import theme

EXE = "ForeverAltStatus-Mac.dmg" if folders.MAC_APP else "ForeverAltStatus-Setup.exe"
SUMS = "SHA256SUMS"
PREFIX = "ForeverAltStatus-Setup-"
LIMIT = 200 * 1024 * 1024
BASE = "https://github.com/" + theme.REPO + "/releases/"
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
BUILDING = timedelta(hours=1)           # GitHub needs some 15 minutes. Without files after this, something went wrong.


class Offer(NamedTuple):
    version: str
    tag: str | None                     # None without the files that this copy can install by itself
    page: str
    building: bool                      # it has only just come out, and GitHub is still making its files


def attached(release, tag, name):
    """Whether this file is there. While it is being uploaded it is listed already."""
    assets = [a for a in release.get("assets", []) if a.get("name") == name and a.get("state", "uploaded") == "uploaded"]
    return len(assets) == 1 and assets[0].get("browser_download_url") == asset(tag, name)


def offer(release, now=None):
    tag = release.get("tag_name", "")
    if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+){2,3}", tag):
        raise ValueError("Unrecognised release tag")
    page = BASE + "tag/" + tag
    if release.get("html_url") != page or release.get("draft") or release.get("prerelease"):
        raise ValueError("Unexpected release")
    files = attached(release, tag, EXE) and attached(release, tag, SUMS)
    age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(release["published_at"])
    return Offer(tag[1:], tag if files else None, page, not files and abs(age) < BUILDING)


def asset(tag, name):
    if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+){2,3}", tag) or name not in (EXE, SUMS):
        raise ValueError("Unexpected release asset")
    return BASE + "download/" + tag + "/" + name


def check_host(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError("Unexpected asset host")


class AssetRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_host(newurl)
        if urllib.parse.urlsplit(newurl).netloc == "github.com" and newurl != req.full_url:
            raise ValueError("Unexpected redirect to another release")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def stream(open_url, url, limit, write):
    network.check("updates")
    request = urllib.request.Request(url, headers={"User-Agent": theme.APP_NAME})
    with open_url(request, timeout=120) as response:
        check_host(response.geturl())
        if urllib.parse.urlsplit(response.geturl()).netloc == "github.com" and response.geturl() != url:
            raise ValueError("Unexpected release URL")
        size = response.headers.get("Content-Length")
        if response.status != 200 or (size is not None and not 0 < int(size) <= limit):
            raise ValueError("Invalid release asset size or response")
        count = 0
        while True:
            chunk = response.read(min(65536, limit - count + 1))
            if not chunk:
                break
            count += len(chunk)
            if count > limit:
                raise ValueError("Release asset too large")
            write(chunk)
        if not count or (size is not None and count != int(size)):
            raise ValueError("Incomplete release asset")


def cleanup(target):
    # Never recursively remove a directory or follow a junction.
    try:
        parent = target.parent
        if not parent.name.startswith(PREFIX) or linked(parent):
            return
        target.unlink(missing_ok=True)
        parent.rmdir()
    except OSError:
        pass  # e.g. still locked by the installer


def linked(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                     & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def prune():
    cutoff = time.time() - 86400
    for path in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
        try:
            if linked(path) or path.stat().st_mtime >= cutoff:
                continue
            if path.is_dir() and re.fullmatch(PREFIX + r"[a-z0-9_]{8}", path.name):
                cleanup(path / EXE)
            elif path.is_file() and re.fullmatch(PREFIX + r"\d+(?:\.\d+){2,3}\.exe", path.name):
                path.unlink()
        except OSError:
            continue


def download(tag, open_url=None):
    prune()
    open_url = open_url or urllib.request.build_opener(AssetRedirect()).open
    manifest = bytearray()
    stream(open_url, asset(tag, SUMS), 65536, manifest.extend)
    matches = [line.split() for line in manifest.decode("utf-8-sig").splitlines()
               if line.strip() and line.split()[-1].lstrip("*") == EXE]
    if (len(matches) != 1 or len(matches[0]) != 2 or matches[0][1] not in (EXE, "*" + EXE)
            or not re.fullmatch("[a-fA-F0-9]{64}", matches[0][0])):
        raise ValueError("Missing or ambiguous installer checksum")
    target = Path(tempfile.mkdtemp(prefix=PREFIX)) / EXE
    try:
        with target.open("xb") as out:
            stream(open_url, asset(tag, EXE), LIMIT, out.write)
            out.flush()
            os.fsync(out.fileno())
        digest = hashlib.sha256()
        with target.open("rb") as saved:
            for block in iter(lambda: saved.read(65536), b""):
                digest.update(block)
        if digest.hexdigest() != matches[0][0].lower():
            raise ValueError("Installer checksum mismatch")
        return target
    except BaseException:
        cleanup(target)
        raise


def finish(target, close, launch=subprocess.Popen):
    """Run at the last reversible point of close, after the save guard."""
    started = False

    def start():
        nonlocal started
        launch([str(target), "/SILENT", "/SP-", "/NOCANCEL", "/CLOSEAPPLICATIONS"],
               close_fds=True)
        started = True

    try:
        return close(before_destroy=start)
    finally:
        if not started:
            cleanup(target)
