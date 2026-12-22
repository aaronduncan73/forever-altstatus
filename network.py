"""The one gate every download passes. Settings say what may use the internet.

Opening a page in the browser is not a download and is never stopped here.
"""
import urllib.request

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


class _State:
    offline = False
    off = frozenset()


def configure(settings):
    """Take over what the settings say. Unknown or damaged values leave a purpose on."""
    _State.offline = settings.get("work_offline") is True
    off = settings.get("network_off")
    _State.off = frozenset(p for p in off if p in SWITCHES) if isinstance(off, list) else frozenset()


def offline():
    return _State.offline


def allowed(purpose):
    if purpose not in PURPOSES:
        raise KeyError(purpose)
    return not _State.offline and purpose not in _State.off


def message(purpose):
    if _State.offline:
        return "Working offline. Untick Data > Work offline to download again."
    return f"Downloads from {PURPOSES[purpose][0]} are switched off in Settings."


def check(purpose):
    """Call right before each connection, so a change also stops a list of downloads half way."""
    if not allowed(purpose):
        raise Offline(message(purpose))


def read(purpose, url, headers, timeout=30):
    check(purpose)
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as response:
        return response.read()
