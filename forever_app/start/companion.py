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

from forever_app.program import folders, safefile

NAME = "ForeverAltStatus"


def bundled_dir():
    """addon/ForeverAltStatus beside the program (beside the .exe when built)."""
    return os.path.join(folders.PROGRAM, "addon", NAME)


def addons_dir(sv_dir, *, existing=True):
    """The game's Interface/AddOns folder for a SavedVariables folder, or None."""
    if not sv_dir:
        return None
    parts = os.path.normpath(os.path.abspath(sv_dir))
    for _ in range(4):                    # SavedVariables, <account>, Account, WTF
        parts = os.path.dirname(parts)
    folder = os.path.join(parts, "Interface", "AddOns")
    return folder if not existing or os.path.isdir(folder) else None


def version(folder, field="Version"):
    """The "## Version:" of the companion addon in this folder, or another line of that kind. None without one."""
    try:
        with open(os.path.join(folder, NAME + ".toc"), encoding="utf-8-sig") as f:
            for line in f:
                m = re.match(r"##\s*%s:\s*(\S.*)" % field, line)
                if m:
                    return m.group(1).strip()
    except (OSError, UnicodeError):
        pass
    return None


def _key(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")) or (0,)


def older(one, other):
    return _key(one) < _key(other)


def linked(path):
    """A link leads to somebody's own copy of the files, which isn't for this program to write in."""
    if os.path.islink(path):
        return True
    is_junction = getattr(os.path, "isjunction", None)          # Python 3.12+
    return bool(is_junction and is_junction(path))


def _in_the_game(addons):
    """Whether this is where the game looks for addons, also when nobody ever had one. A copy of what the game saved, such as
    one from another computer, has a WTF folder and no more."""
    game = os.path.dirname(os.path.dirname(addons))
    try:
        return os.path.isdir(addons) or any(name == "Interface" or name.lower().endswith((".exe", ".app", ".flavor.info"))
                                            for name in os.listdir(game))
    except OSError:
        return False


def status(sv_dir, bundled=None):
    """{"state", "bundled", "installed", "target"}. state is one of: missing,
    older, same, newer (the game has a newer copy), linked (a link to a
    development copy: never written), no-game (the game isn't there),
    no-bundle (this program has no copy to install)."""
    bundled = bundled or bundled_dir()
    have = version(bundled)
    addons = addons_dir(sv_dir, existing=False)
    if addons and not _in_the_game(addons):
        addons = None
    out = {"bundled": have, "installed": None,
           "target": os.path.join(addons, NAME) if addons else None}
    if not have:
        out["state"] = "no-bundle"
    elif not addons:
        out["state"] = "no-game"
    elif linked(out["target"]):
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
            "no-game": "The game isn't where your characters were saved. "
                       "Check Data > Choose WoW folder.",
            "linked": "The game's ForeverAltStatus folder is a link to another copy; "
                      "it was left alone.",
        }[now["state"]])
    os.makedirs(now["target"], exist_ok=True)
    # Publish the version last. If a Lua copy fails, Refresh must still
    # offer the update instead of reporting a partially installed version.
    names = sorted((n for n in os.listdir(bundled) if os.path.isfile(os.path.join(bundled, n))), key=lambda n: (n == NAME + ".toc", n))
    fresh = {name: os.path.join(now["target"], name + ".new") for name in names}
    try:
        for name in names:                  # all of them beside the old ones first: a full disk must not cost the game its addon
            shutil.copy2(os.path.join(bundled, name), fresh[name])
        for name in names:
            safefile.put(fresh[name], os.path.join(now["target"], name))
    finally:
        for path in fresh.values():
            if os.path.exists(path):
                os.unlink(path)
    return status(sv_dir, bundled)


ALTOHOLIC_PAGE = "https://www.curseforge.com/wow/addons/altoholic/files/all"
ALTOHOLIC = ("Altoholic", "DataStore") + tuple(
    "DataStore_" + module for module in
    ("Characters", "Inventory", "Crafts", "Reputations", "Containers", "Mails", "Quests"))


def altoholic(sv_dir):
    """Whether Altoholic is there with all its parts, and saves characters too."""
    folder = addons_dir(sv_dir)
    return bool(folder) and all(os.path.isfile(os.path.join(folder, name, name + ".toc")) for name in ALTOHOLIC)
