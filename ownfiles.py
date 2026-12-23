"""The program's own folder, and the settings it keeps there."""
import os
import sys

import safefile

# Beside the scripts, or beside the .exe when built with PyInstaller.
HERE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
ROLES_FILE = os.path.join(HERE, "gear-roles.json")       # role picked per character
SETTINGS_FILE = os.path.join(HERE, "altstatus-settings.json")
# auto_download: look up missing icons and item names on Wowhead without being
# asked (when a bags window opens, a character is picked on the Equipment tab,
# and at startup). Off means only the Data menu and Fetch buttons download.
# portraits: show each character's armory picture on the Equipment tab.
DEFAULT_SETTINGS = {"auto_download": True, "portraits": True}


def load_settings():
    return {**DEFAULT_SETTINGS, **safefile.load(SETTINGS_FILE)}


def save_settings(settings):
    return safefile.write_json(SETTINGS_FILE, settings)
