#!/usr/bin/env python3
"""Character pictures from Blizzard's armory, for the Equipment tab.

WoW Forever characters have a public armory page, no login needed:

    https://worldofwarcraft.blizzard.com/en-us/forever/us/armory/character/<first>-<surname>

Forever has no realms: a character is "First Surname", and the page's address
is the two names in lower case joined by a hyphen. The page embeds the
character's data as JSON, including a full-length picture of them in their
gear with a transparent background:

    "render": {... "foreground": {"url": "https://render.worldofwarcraft.com/
               forever-us/character/.../NNN-main-raw.png"} ...}

Blizzard redraws that picture when it refreshes the armory, usually soon
after the character logs out. Each picture is saved in portraits/ in
your own files and only downloaded again once the character has logged out since.

    python -m forever_app.online.armory "First Surname"     # download one picture, print the path
"""
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from forever_app.program import network, safefile

from forever_app.program.folders import HERE

PORTRAIT_DIR = os.path.join(HERE, "portraits")

PAGE_URL = "https://worldofwarcraft.blizzard.com/en-us/forever/%s/armory/character/%s"
HEADERS = {"User-Agent": "Mozilla/5.0 (altstatus offline tool; personal use)"}
# The page's JSON may have its quotes escaped (\") or not.
FOREGROUND = re.compile(r'\\?"foreground\\?"\s*:\s*\{\s*\\?"url\\?"\s*:\s*\\?"(https?://[^"\\]+)')
AVATAR = re.compile(r'(https?://render\.worldofwarcraft\.com/[^"\\]+?)-avatar\.jpg')


def slug(full_name):
    """'Ada Lovelace' -> 'ada-lovelace' (the armory page's address)."""
    return "-".join(full_name.strip().lower().split())


def page_url(full_name, region="us"):
    return PAGE_URL % (region, urllib.parse.quote(slug(full_name)))


def portrait_file(full_name):
    return os.path.join(PORTRAIT_DIR, slug(full_name) + ".png")


def cached(full_name):
    """The saved picture's path, or None. Never touches the network."""
    path = portrait_file(full_name)
    return path if os.path.exists(path) else None


def stale(full_name, logout_time):
    """True if there is no picture, or the character has logged out since it
    was saved (so Blizzard may have redrawn them in new gear)."""
    path = cached(full_name)
    if not path:
        return True
    return bool(logout_time) and os.path.getmtime(path) < logout_time


def region_from_config(game_dir):
    """'us' or 'eu' etc. from WTF/Config.wtf's portal setting, else 'us'."""
    try:
        with open(os.path.join(game_dir, "WTF", "Config.wtf"),
                  encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r'\s*SET\s+portal\s+"([^"]+)"', line, re.I)
                if m and m.group(1).strip().isalpha():
                    return m.group(1).strip().lower()
    except OSError:
        pass
    return "us"


def _get(url, binary=False):
    network.check("pictures")
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()
    return payload if binary else payload.decode("utf-8", "replace")


def picture_url(page):
    """The full-length picture's address from an armory page, or None. Only Blizzard's own."""
    m = FOREGROUND.search(page)
    if m:
        parts = urllib.parse.urlsplit(m.group(1))
        own = (parts.hostname or "").endswith((".worldofwarcraft.com", ".blizzard.com"))
        return parts._replace(scheme="https").geturl() if own else None
    m = AVATAR.search(page)                 # same picture, other suffix
    return re.sub("^http:", "https:", m.group(1)) + "-main-raw.png" if m else None


def fetch(full_name, region="us"):
    """Download one character's picture. -> path; raises with a short
    reason if the armory has no page or no picture for them."""
    try:
        page = _get(page_url(full_name, region))
    except urllib.error.HTTPError as err:
        if err.code in (404, 500):   # the armory sends 500 for unknown characters
            raise LookupError("the armory has no page for %s" % full_name) from err
        raise
    url = picture_url(page)
    if not url:
        raise LookupError("the armory page for %s has no picture" % full_name)
    blob = _get(url, binary=True)
    if not blob.startswith(b"\x89PNG"):
        raise LookupError("the armory picture for %s isn't a PNG" % full_name)
    os.makedirs(PORTRAIT_DIR, exist_ok=True)
    path = portrait_file(full_name)
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        fh.write(blob)
    safefile.put(tmp, path)
    now = time.time()
    os.utime(path, (now, now))
    return path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        print(fetch(" ".join(sys.argv[1:])))
    except Exception as err:                  # noqa: BLE001 - a CLI report
        sys.exit("No picture: %s" % err)
