"""Keeps the companion addon (ForeverAltStatus) in the game's AddOns folder
in step with the copy that ships with this program.

The program carries the addon in addon/ForeverAltStatus beside it. The game's
copy lives in <WoW>/_forever_/Interface/AddOns/ForeverAltStatus, found from the
SavedVariables folder the program reads (<_forever_>/WTF/Account/<name>/
SavedVariables), so it is only ever written where the characters' data
actually comes from. What the addon records is in WTF and is never touched.
"""
import os
import re
import shutil
import sys

NAME = "ForeverAltStatus"


def bundled_dir():
    """addon/ForeverAltStatus beside the program (beside the .exe when built)."""
    here = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    return os.path.join(here, "addon", NAME)


def addons_dir(sv_dir):
    """The game's Interface/AddOns folder for a SavedVariables folder, or None."""
    if not sv_dir:
        return None
    parts = os.path.normpath(os.path.abspath(sv_dir))
    for _ in range(4):                    # SavedVariables, <account>, Account, WTF
        parts = os.path.dirname(parts)
    folder = os.path.join(parts, "Interface", "AddOns")
    return folder if os.path.isdir(folder) else None


def version(folder):
    """The "## Version:" of an addon folder's .toc, or None."""
    try:
        with open(os.path.join(folder, NAME + ".toc"), encoding="utf-8-sig") as f:
            for line in f:
                m = re.match(r"##\s*Version:\s*(\S+)", line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def _key(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")) or (0,)


def _linked(path):
    if os.path.islink(path):
        return True
    is_junction = getattr(os.path, "isjunction", None)          # Python 3.12+
    return bool(is_junction and is_junction(path))


def status(sv_dir, bundled=None):
    """{"state", "bundled", "installed", "target"}. state is one of: missing,
    older, same, newer (the game has a newer copy), linked (a link to a
    development copy: never written), no-game (AddOns folder not found),
    no-bundle (this program has no copy to install)."""
    bundled = bundled or bundled_dir()
    have = version(bundled)
    addons = addons_dir(sv_dir)
    out = {"bundled": have, "installed": None,
           "target": os.path.join(addons, NAME) if addons else None}
    if not have:
        out["state"] = "no-bundle"
    elif not addons:
        out["state"] = "no-game"
    elif _linked(out["target"]):
        out["installed"] = version(out["target"])
        out["state"] = "linked"
    else:
        out["installed"] = version(out["target"])
        if not out["installed"]:
            out["state"] = "missing"
        else:
            a, b = _key(out["installed"]), _key(have)
            out["state"] = "same" if a == b else "older" if a < b else "newer"
    return out


def install(sv_dir, bundled=None):
    """Copy the bundled addon into the game's AddOns folder (its files only;
    anything else in that folder stays). Returns the new status. Raises
    ValueError when it can't be done safely."""
    bundled = bundled or bundled_dir()
    now = status(sv_dir, bundled)
    if now["state"] in ("no-bundle", "no-game", "linked"):
        raise ValueError({
            "no-bundle": "This copy of the program has no companion addon to install.",
            "no-game": "The game's AddOns folder wasn't found next to your saved data. "
                       "Check Data > Choose WoW folder.",
            "linked": "The game's ForeverAltStatus folder is a link to another copy; "
                      "it was left alone.",
        }[now["state"]])
    os.makedirs(now["target"], exist_ok=True)
    # Publish the version last. If a Lua copy fails, Refresh must still
    # offer the update instead of reporting a partially installed version.
    for name in sorted(os.listdir(bundled), key=lambda n: (n == NAME + ".toc", n)):
        source = os.path.join(bundled, name)
        if os.path.isfile(source):
            shutil.copy2(source, os.path.join(now["target"], name))
    return status(sv_dir, bundled)
