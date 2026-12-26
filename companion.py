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

import folders
from forever_altstatus.wording import listed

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


def version(folder, name=NAME, *, strict=False):
    """The "## Version:" of an addon folder's .toc, or None."""
    try:
        with open(os.path.join(folder, name + ".toc"), encoding="utf-8-sig") as f:
            for line in f:
                m = re.match(r"##\s*Version:\s*(\S+)", line)
                if m:
                    return m.group(1)
    except (OSError, UnicodeError):
        if strict:
            raise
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


ALTOHOLIC_PAGE = "https://www.curseforge.com/wow/addons/altoholic/files/all"
REQUIRED = ("Altoholic", "DataStore") + tuple(
    "DataStore_" + module for module in
    ("Characters", "Inventory", "Crafts", "Reputations", "Containers", "Mails", "Quests"))


def _packed_wrong(entries, missing):
    """What was done with a download instead of unzipping its folders into AddOns. `entries`: {name in small letters: path}."""
    found = []
    for key, path in entries.items():
        if not key.startswith(("altoholic", "datastore")) or _linked(path):
            continue
        own = next((n for n in missing if re.match(re.escape(n.casefold()) + r"[-_ .](?:v?\d|main|master)", key)), None)
        if key.endswith(".zip"):
            found.append(f"{path.name} still has to be unzipped")
        elif (path / "Altoholic").is_dir():
            found.append(f"it is one folder too deep, in {path.name}")
        elif own:
            found.append(f"the folder {path.name} has to be called {own}")
    return found


def _modules(folder):
    """(the parts of Altoholic that aren't in this AddOns folder, what is wrong). A link isn't followed: it raises ValueError."""
    entries = {p.name.casefold(): p for p in folder.iterdir()}
    missing = []
    for name in REQUIRED:
        path = entries.get(name.casefold())
        if path and (_linked(path) or _linked(path / (name + ".toc"))):
            raise ValueError(f"Its folder {name}")
        try:
            version(path or folder / name, name, strict=True)
        except (FileNotFoundError, NotADirectoryError):
            missing.append(name)
    return missing, _packed_wrong(entries, missing) if missing else []


def altoholic(sv_dir):
    """Whether Altoholic is installed and has saved something, in words, with what to do about it. It only looks: nothing is
    unpacked, and no link followed. The states: missing, partial, linked, unreadable, empty (nothing saved yet), installed."""
    from pathlib import Path
    target = addons_dir(sv_dir, existing=False)

    def result(state, message, hint=None):
        return dict(state=state, message=message, target=target, hint=hint or (
            f"Download the build for WoW Forever. Unzip its folders straight into {target or 'Interface/AddOns'}. "
            "Tick them under AddOns on the character screen, then log in and out once."))

    if not target:
        return result("missing", "Altoholic isn't installed.")
    folder = Path(target)
    try:
        if _linked(folder.parent) or _linked(folder):
            raise ValueError("The game's AddOns folder")
        missing, wrong = _modules(folder)
        if "Altoholic" in missing:
            return result("missing", f"Altoholic isn't installed yet: {listed(wrong)}." if wrong else "Altoholic isn't installed.")
        if missing:
            wrong.append(f"{listed(missing)} {'is' if len(missing) == 1 else 'are'} missing")
            return result("partial", f"Altoholic isn't complete: {listed(wrong)}.")
        saved = Path(sv_dir) / "DataStore_Characters.lua"
        if saved.is_file() and saved.stat().st_size:
            return result("installed", "Altoholic is installed and has saved your characters.")
        return result("empty", "Altoholic is installed, and hasn't saved a character yet.",
                      "Tick it under AddOns on the character screen, then log each character in and out once. A /reload saves too.")
    except FileNotFoundError:
        return result("missing", "Altoholic isn't installed: the game has no AddOns folder yet.")
    except ValueError as linked:
        return result("linked", f"{linked} is a link to another place, so it wasn't looked into.")
    except (OSError, UnicodeError):
        return result("unreadable", "The game's addon folders can't be read now.")
