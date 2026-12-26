"""Finding WoW Forever's saved files on this computer."""
import glob
import os
import re
import sys

from ownfiles import HERE, SETTINGS_FILE
import safefile

SV_FILE = os.path.join(HERE, "sv-path.txt")         # optional, one line
GAME = "_forever_"
CHOSEN = "game_folder"          # the setting for a folder that was chosen before it had any characters
WOW_FOLDERS = ("World of Warcraft",
               os.path.join("Program Files (x86)", "World of Warcraft"),
               os.path.join("Program Files", "World of Warcraft"),
               os.path.join("Games", "World of Warcraft"),
               os.path.join("Blizzard", "World of Warcraft"))
MAC_FOLDERS = ("/Applications", "~/Applications", "~", "~/Games", "~/Documents")


def _accounts(wow):
    """SavedVariables folders under <wow>\\_forever_ that DataStore has written."""
    return glob.glob(os.path.join(wow, "_forever_", "WTF", "Account", "*",
                                  "SavedVariables", "DataStore_Characters.lua"))


def _registry_wow():
    """The WoW folder Battle.net recorded, or None (Windows only)."""
    try:
        import winreg
    except ImportError:
        return None
    for key in (r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft",
                r"SOFTWARE\Blizzard Entertainment\World of Warcraft"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                path = winreg.QueryValueEx(k, "InstallPath")[0]
        except OSError:
            continue
        # InstallPath points at a flavour folder such as ...\_retail_\
        path = os.path.normpath(path)
        if os.path.basename(path).startswith("_"):
            path = os.path.dirname(path)
        return path
    return None


def forever(folder):
    r"""The game's _forever_ folder, from any folder someone picks: that one, the WoW folder around it, or one inside either.
    None when it isn't there."""
    here = os.path.normpath((folder or "").strip().strip('"'))
    while folder:
        game = here if os.path.basename(here).casefold() == GAME else os.path.join(here, GAME)
        if os.path.isdir(game):
            return game
        above = os.path.dirname(here)
        if above in ("", here):
            break
        here = above
    return None


def installed():
    """The _forever_ folder in one of the usual places, also when no addon has saved anything in it yet."""
    return forever(HERE) or next((os.path.join(wow, GAME) for wow in (_registry_wow(), *_usual_places())
                                  if wow and os.path.isdir(os.path.join(wow, GAME))), None)


def trouble(folder):
    """What is wrong with a folder that should be the game's. "" when nothing is."""
    if not folder or forever(folder):
        return ""
    here, _, inside = os.path.normpath(folder).partition(GAME)
    if not os.path.isdir(folder):
        return "%s isn't there now. If it is on another drive, connect that. If the game moved, choose its new folder." % (
            here + GAME if inside else folder)
    version = re.compile(r"_\w+_").fullmatch
    if any(map(version, [os.path.basename(here), *os.listdir(folder)])):
        return "World of Warcraft is there, but WoW Forever isn't. Install it with the Battle.net app, or choose another folder."
    return "There is no _forever_ folder in %s. Choose your World of Warcraft folder." % folder


def account_folders(sv_dir):
    """[(account, SavedVariables folder)] for every account beside sv_dir
    that DataStore has written, sorted by name."""
    if not sv_dir:
        return []
    account_root = os.path.dirname(os.path.dirname(os.path.normpath(sv_dir)))
    hits = glob.glob(os.path.join(account_root, "*", "SavedVariables",
                                  "DataStore_Characters.lua"))
    return sorted(((os.path.basename(os.path.dirname(os.path.dirname(h))),
                    os.path.dirname(h)) for h in hits), key=lambda a: a[0].lower())


def resolve_sv(path):
    r"""Turn any folder someone picks into SavedVariables folders.

    Accepts the WoW folder, _forever_, WTF, WTF\Account, an account folder or
    SavedVariables itself. -> [SavedVariables folders DataStore has written],
    most recently written first (empty if none)."""
    if not path:
        return []
    path = os.path.normpath(path.strip().strip('"'))
    patterns = [
        ("DataStore_Characters.lua",),
        ("SavedVariables", "DataStore_Characters.lua"),
        ("*", "SavedVariables", "DataStore_Characters.lua"),
        ("Account", "*", "SavedVariables", "DataStore_Characters.lua"),
        ("WTF", "Account", "*", "SavedVariables", "DataStore_Characters.lua"),
        ("_forever_", "WTF", "Account", "*", "SavedVariables", "DataStore_Characters.lua"),
    ]
    hits = []
    for parts in patterns:
        hits = glob.glob(os.path.join(glob.escape(path), *parts))
        if hits:
            break
    hits.sort(key=os.path.getmtime, reverse=True)
    return [os.path.dirname(h) for h in hits]


def _saved_choice(setting="sv_path"):
    """The folder picked in the window (Data > Choose WoW folder), or None."""
    try:
        value = safefile.load(SETTINGS_FILE).get(setting)
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value.strip() else None


def _usual_places():
    """Where the game is normally installed on this kind of computer."""
    if sys.platform == "darwin":
        return [os.path.join(os.path.expanduser(f), WOW_FOLDERS[0]) for f in MAC_FOLDERS]
    if os.name != "nt":
        return []
    drives = [letter + ":\\" for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ"]
    return [os.path.join(drive, f) for drive in drives if os.path.exists(drive) for f in WOW_FOLDERS]


def _default_sv():
    r"""Find the SavedVariables folder, so no account name or drive letter is
    baked in. In order:
      1. the ALTSTATUS_SV environment variable
      2. the folder picked in the window (altstatus-settings.json), then
         sv-path.txt beside this script (Get-AltStatus.ps1 -Sv ... -Remember)
      3. a World of Warcraft folder this script sits inside
      4. the install folder Battle.net recorded in the registry
      5. <drive>:\World of Warcraft and the other usual places, every drive
         (on a Mac, Applications or your home folder)
    The WoW folder holds _forever_\WTF\Account\<ACCOUNT>\SavedVariables. With
    several accounts, the one whose DataStore_Characters.lua was written most
    recently wins. Returns None if nothing is found."""
    env = os.environ.get("ALTSTATUS_SV", "").strip().strip('"')
    if env:
        return env
    picked = _saved_choice()
    if picked:
        return picked
    try:
        with open(SV_FILE, encoding="utf-8-sig") as fh:
            saved = fh.readline().strip().strip('"')
        if saved:
            return saved
    except OSError:
        pass

    chosen = _saved_choice(CHOSEN)
    candidates = [os.path.dirname(chosen)] if chosen else []
    folder = HERE
    while True:
        candidates.append(folder)
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    reg = _registry_wow()
    if reg:
        candidates.append(reg)
    candidates.extend(_usual_places())

    for wow in candidates:
        hits = _accounts(wow)
        if hits:
            return os.path.dirname(max(hits, key=os.path.getmtime))
    return None


def require_sv(sv_dir):
    """Stop with directions if the SavedVariables folder can't be used."""
    if not sv_dir:
        raise SystemExit(
            "Couldn't find WoW Forever's SavedVariables folder. Point at it once with\n"
            "  .\\Get-AltStatus.ps1 -Sv '<WoW>\\_forever_\\WTF\\Account\\<ACCOUNT>\\SavedVariables' -Remember\n"
            "(or set ALTSTATUS_SV, or put the path in sv-path.txt beside the scripts).\n"
            "In the Forever Alt Status window, Data > Choose WoW folder... does the same.")
    if not os.path.exists(os.path.join(sv_dir, "DataStore_Characters.lua")):
        raise SystemExit(
            "No DataStore_Characters.lua in %s\n"
            "Is Altoholic (DataStore) installed, and has each character logged out once since?"
            % sv_dir)
    return sv_dir


DEFAULT_SV = _default_sv()
