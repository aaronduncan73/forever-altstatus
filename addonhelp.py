"""What to do about an addon that is missing or too old: the same words and the same button on every page."""
from collections.abc import Callable
from typing import NamedTuple
import webbrowser

from addonsource import installed
import capabilities
import companion

OWN = "ForeverAltStatus"
MISSING = "It isn't installed."


class Fix(NamedTuple):
    """`words` say what is the matter, and `button` what `run` does about it, where this program can do anything. All empty
    for an addon that is fine."""
    words: str = ""
    button: str = ""
    run: Callable[[], object] = lambda: None


def fix(app, addon):
    """For the addon in this folder, as it is now."""
    if addon == OWN:
        return _own(app)
    name, page = capabilities.BY_FOLDER[addon].name, capabilities.BY_FOLDER[addon].page

    def get():
        webbrowser.open(page)
    if addon == "Altoholic":
        info = companion.altoholic(app.sv_dir)
        return Fix(str(info["message"]), "Get Altoholic", get) if info["state"] in ("missing", "partial") else Fix()
    return Fix() if installed(companion.addons_dir(app.sv_dir), addon) else Fix(MISSING, f"Get {name}", get)


def _own(app):
    info = companion.status(app.sv_dir)
    install = app.characters_tab.install_companion
    if info["state"] == "missing":
        return Fix(MISSING, "Install addon", install)
    if info["state"] == "older":
        return Fix(f"Yours is version {info['installed']}, and {info['bundled']} comes with this program.", "Update addon", install)
    return Fix({"no-game": "The game's AddOns folder wasn't found next to your saved data.",
                "no-bundle": "This copy of the program doesn't have it to install."}.get(info["state"], ""))
