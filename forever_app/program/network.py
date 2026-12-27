"""The one gate every download passes. Settings say what may use the internet.

Opening a page in the browser is not a download and is never stopped here.
"""
from contextlib import contextmanager
import time
import urllib.error
import urllib.request

GIVE_UP = 3             # connections in a row that came to nothing
REST = 300              # seconds before that site is tried again

# purpose -> (site, label). Pictures and updates have their own switches already.
PURPOSES = {
    "wowhead": ("Wowhead", "Item names and icons"),
    "items": ("foreverbuilds.io", "Item stats"),
    "notes": ("GitHub", "Shared quest notes"),
    "pictures": ("the armory", "Character pictures"),
    "updates": ("GitHub", "New versions"),
}
SWITCHES = ("wowhead", "items", "notes")


class Offline(OSError):
    """A download the settings don't allow. Nothing was sent."""


class Unreachable(Offline):
    """The last few connections to this site failed, so it is left alone for a while."""


class _State:
    offline = False
    off = frozenset()
    failed = {}         # purpose -> connections in a row that came to nothing
    until = {}          # purpose -> when it may be tried again


def configure(settings):
    """Take over what the settings say. Unknown or damaged values leave a purpose on."""
    _State.offline = settings.get("work_offline") is True
    off = settings.get("network_off")
    _State.off = frozenset(p for p in off if p in SWITCHES) if isinstance(off, list) else frozenset()
    try_again()


def offline():
    return _State.offline


def allowed(purpose):
    if purpose not in PURPOSES:
        raise KeyError(purpose)
    return not _State.offline and purpose not in _State.off


def message(purpose):
    if _State.offline:
        return "Working offline. Untick Data > Work offline to download again."
    if resting(purpose):
        return f"Can't reach {PURPOSES[purpose][0]}. Showing the details saved before."
    return f"Downloads from {PURPOSES[purpose][0]} are switched off in Settings."


def check(purpose):
    """Call right before each connection, so a change also stops a list of downloads half way."""
    if not allowed(purpose):
        raise Offline(message(purpose))
    if resting(purpose):
        raise Unreachable(message(purpose))


def resting(purpose):
    """True while a site that didn't answer is left alone. A poor connection then costs seconds, not minutes."""
    return time.monotonic() < _State.until.get(purpose, 0)


def try_again(purpose=None):
    """Somebody pressed a button: forget that this site (or any) didn't answer."""
    for known in (_State.failed, _State.until):
        if purpose is None:
            known.clear()
        else:
            known.pop(purpose, None)


@contextmanager
def watched(purpose):
    """Around one connection. An answer of any kind, "not found" too, means the site can be reached."""
    try:
        yield
    except urllib.error.HTTPError:
        try_again(purpose)
        raise
    except OSError:
        _State.failed[purpose] = _State.failed.get(purpose, 0) + 1
        if _State.failed[purpose] >= GIVE_UP:
            _State.until[purpose] = time.monotonic() + REST
            _State.failed[purpose] = GIVE_UP - 1        # after the rest, one more failure is enough
        raise
    try_again(purpose)


def read(purpose, url, headers, timeout=30):
    check(purpose)
    asked = urllib.request.Request(url, headers=headers)
    with watched(purpose), urllib.request.urlopen(asked, timeout=timeout) as response:
        return response.read()
