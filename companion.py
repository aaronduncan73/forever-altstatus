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


def altoholic(sv_dir):
    """Local inspection only. Never descend through links or unpack an archive."""
    from pathlib import Path
    target = addons_dir(sv_dir, existing=False)
    hint = (f"Download the Forever build. Unzip the folders directly into {target or 'Interface/AddOns'}. "
            "Enable them at character selection, then log in and out once.")

    def result(state, message):
        return dict(state=state, message="Altoholic · " + message, hint=hint, target=target)

    if not target:
        return result("missing", "choose your WoW folder")
    folder = Path(target)
    try:
        if _linked(folder.parent) or _linked(folder):
            return result("linked", "linked AddOns path left alone")
        try:
            entries = {p.name.casefold(): p for p in folder.iterdir()}
        except FileNotFoundError:
            return result("missing", "AddOns folder missing")
        missing = []
        for name in REQUIRED:
            path = entries.get(name.casefold())
            if path is None:
                missing.append(name)
                continue
            if _linked(path) or _linked(path / (name + ".toc")):
                return result("linked", f"linked {name} left alone")
            try:
                version(path, name, strict=True)
            except (FileNotFoundError, NotADirectoryError):
                missing.append(name)
        if missing:
            state = "missing" if "Altoholic" in missing else "partial"
            issues = []
            for key, path in entries.items():
                if not key.startswith(("altoholic", "datastore")) or _linked(path):
                    continue
                if key.endswith(".zip"):
                    issues.append(f"unextracted ZIP {path.name}")
                elif (path / "Altoholic").is_dir():
                    issues.append(f"nested folder {path.name}/Altoholic")
                elif any(re.match(re.escape(n.casefold()) + r"[-_ .](?:v?\d|main|master)", key)
                         for n in missing):
                    issues.append(f"folder with suffix {path.name}")
            if not issues or state == "partial":
                issues.append("missing " + (", ".join(missing) if state == "partial" else "Altoholic"))
            return result(state, " · ".join(issues))
        try:
            if (Path(sv_dir) / "DataStore_Characters.lua").stat().st_size:
                return result("installed", "installed with saved data")
        except FileNotFoundError:
            pass
        return result("empty", "installed but no character data saved yet")
    except (OSError, UnicodeError):
        return result("unreadable", "cannot read the addon folders or saved data")
