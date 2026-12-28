"""The program's own folder, and the settings it keeps there."""
import os

from forever_app.program import safefile

from forever_app.program.folders import HERE
ROLES_FILE = os.path.join(HERE, "gear-roles.json")       # role picked per character
SETTINGS_FILE = os.path.join(HERE, "altstatus-settings.json")
# auto_download: look up missing icons and item names on Wowhead without being
# asked (when a bags window opens, a character is picked on the Equipment tab,
# and at startup). Off means only the Data menu and Fetch buttons download.
# portraits: show each character's armory picture on the Equipment tab.
DEFAULT_SETTINGS = {"auto_download": True, "portraits": True}
# What the window needs these to be before it can open. Anything else in their place, such as after an edit by hand, is left out.
KINDS = {"goals": list, "map_characters": dict, "map_layers": dict, "removed": dict, "seen_version": str, "window": dict}


def load_settings():
    saved = safefile.load(SETTINGS_FILE, DEFAULT_SETTINGS)
    settings = {**DEFAULT_SETTINGS, **{key: value for key, value in saved.items() if isinstance(value, KINDS.get(key, object))}}
    if "removed" in settings:
        settings["removed"] = {key: gone for key, gone in settings["removed"].items() if isinstance(gone, dict) and "name" in gone}
    return settings


def save_settings(settings):
    return safefile.write_json(SETTINGS_FILE, settings)
