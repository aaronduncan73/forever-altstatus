"""Look around first: the whole window on made-up characters, before there are any of your own.

They are in data/example/characters.json, in the layout of the companion addon's saved file. Each start writes them as
the game would have, with its times counted from now, into the folder that folders.HERE is with --example. A second copy
of the program runs on that, so the first window and your own settings stay as they are, and the folder goes away again.
"""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

from forever_app.program import about, errlog, folders
from forever_app.start import companion
from forever_altstatus.saved import cbor, luatext
from forever_app.help import whatsnew
from forever_app.program import ownfiles, safefile
from forever_app.start import onecopy

DATA = Path(folders.PROGRAM) / "data" / "example" / "characters.json"
WINDOW = "Forever Alt Status"
KEPT = "text_size", "work_offline", "auto_download", "portraits"            # of your own settings, if there are any
SETTINGS = {"setup_shown": True, "check_updates_on_start": False, whatsnew.SEEN: about.VERSION}
DAYS = 21                               # of prices
FIRST_DAY = 1577836800                  # Auctionator counts from the start of 2020


# ---- A window of its own ------------------------------------------------------------------
def command(*options):
    """What starts the window: the program beside this one, or the script."""
    if not folders.FROZEN:
        return [sys.executable, os.path.join(folders.PROGRAM, WINDOW + ".pyw"), *options]
    window = os.path.join(os.path.dirname(sys.executable), WINDOW + (".exe" if sys.platform == "win32" else ""))
    return [window if os.path.exists(window) else sys.executable, *options]


def start(*options):
    """Another copy, which goes on when this one closes."""
    subprocess.Popen(command(*options), env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


def look_around():
    """Open the made-up characters, or bring them forward when they are open already."""
    start("--example")


def notice(window):
    """What stays at the top, so that nobody takes them for their own."""
    bar = window.app.update_bar
    bar.show(bar.EXAMPLE, "These characters are made up, to look around with. Nothing you change here is kept.",
             [("Set up my own", lambda: leave(window))])


def leave(window):
    """Back to the first steps. That window is usually still open, and otherwise it opens again."""
    start()
    window.on_close()


# ---- The files ----------------------------------------------------------------------------
def _numbered(node, now) -> Any:
    """JSON only has text for keys, and a time is written as "@-3600": an hour ago."""
    if isinstance(node, dict):
        return {int(key) if key.isdigit() else key: _numbered(held, now) for key, held in node.items()}
    if isinstance(node, list):
        return [_numbered(held, now) for held in node]
    if isinstance(node, str) and node.startswith("@"):
        return now + int(node[1:])
    return node


def _prices(prices, now):
    """Three weeks of them, each item going up and down a little in its own time."""
    day, table = (now - FIRST_DAY) // 86400, {}
    for item, price in prices.items():
        dear = {n: max(1, round(price * (1 + .14 * math.sin(item + n / 2.5)))) for n in range(DAYS)}
        table[str(item)] = {"m": dear[0], "h": {str(day - n): round(p * 1.08) for n, p in dear.items()},
                            "l": {str(day - n): p for n, p in dear.items()},
                            "a": {str(day - n): 12 + (item + n * 7) % 60 for n in dear}}
    blob = "".join("\\%03d" % byte for byte in cbor.packed(table))
    return ('AUCTIONATOR_PRICE_DATABASE = {\n["__dbversion"] = 8,\n["PvE Alliance"] = {\n"%s",\n},\n}\n' % blob
            + luatext.saved(AUCTIONATOR_SAVEDVARS={"TimeOfLastBrowseScan": now - 5 * 3600}))


def write(home=None, *, now=None):
    """The made-up characters as the game saves them, with the program's own settings beside them. -> their SavedVariables"""
    home, now = Path(home or folders.HERE), int(now or time.time())
    clear(home, onecopy.LOCK)
    with DATA.open(encoding="utf-8") as stream:
        data = _numbered(json.load(stream), now)
    game = home / "World of Warcraft" / "_forever_"
    saved = game / "WTF" / "Account" / "Example" / "SavedVariables"
    saved.mkdir(parents=True)
    (saved / "ForeverAltStatus.lua").write_text(luatext.saved(ForeverAltStatusDB=data["companion"]), encoding="utf-8")
    (saved / "Auctionator.lua").write_text(_prices(data["prices"], now), encoding="latin-1")
    auctionator = game / "Interface" / "AddOns" / "Auctionator"
    auctionator.mkdir(parents=True)
    (auctionator / "Auctionator.toc").write_text("## Title: Auctionator\n", encoding="utf-8")
    companion.install(str(saved))
    own = safefile.load(os.path.join(folders.OWN, "altstatus-settings.json"))
    ownfiles.save_settings({**{key: own[key] for key in KEPT if key in own}, **SETTINGS})
    return str(saved)


def clear(home=None, *but):
    """Take away what the last one left. A file that is still in use may stay: the system clears that folder too."""
    home = Path(home or folders.HERE)
    for held in list(home.iterdir()) if home.is_dir() else ():
        if held.name in but:
            continue
        if held.is_dir():
            shutil.rmtree(held, ignore_errors=True)
        else:
            try:
                held.unlink()
            except OSError:
                errlog.note()
