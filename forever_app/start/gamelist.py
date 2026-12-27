"""The to-do list in the game. The companion addon shows it, out of an addon that this program writes beside it.

That one holds nothing but the list, and it is the switch as well: the list is in the game while its folder is there. The
companion addon's own folder can be a link to a copy of the source, where the names of somebody's characters don't belong.
"""
from functools import partial
import os
import time

from forever_app.program import errlog
from forever_app.start import companion
from forever_altstatus import ingame
from forever_altstatus.saved.luatext import saved
from forever_app.panel import panelpages
from forever_app.program import safefile

NAME = companion.NAME + "_List"
SETTING = "game_list"               # False once somebody took it out of the game
PAGE = "gamelist",
SHOWN_BY = "1.19.0"                 # the first companion addon with a page for it
TOC = """## Interface: %s
## Title: Forever Alt Status: to-do list
## Notes: Your to-do list, written by the Forever Alt Status program on your computer. Type /fas to see it.
## Author: Aaron
## Dependencies: %s

List.lua
"""


# ---- In the game's folder ------------------------------------------------------------------------
def folder(sv_dir):
    """Where the list goes for these saved files, or None where the game has no addons."""
    addons = companion.addons_dir(sv_dir)
    return addons and os.path.join(addons, NAME)


def there(sv_dir):
    path = folder(sv_dir)
    return bool(path) and os.path.isfile(os.path.join(path, NAME + ".toc"))


def put(sv_dir, listing):
    """Write the list where the game reads it at the next login or /reload."""
    path = folder(sv_dir)
    if not path or companion.linked(path):
        raise ValueError("The game has no folder for it. Check Data > Choose WoW folder.")
    os.makedirs(path, exist_ok=True)
    toc = TOC % (companion.version(companion.bundled_dir(), "Interface"), companion.NAME)
    for name, text in (("List.lua", saved(ForeverAltStatusList=listing).lstrip()), (NAME + ".toc", toc)):
        safefile.write_text(os.path.join(path, name), text)


def start(sv_dir, settings):
    """With the companion addon comes an empty list, which fills as soon as there are characters."""
    if settings.get(SETTING) is not False and folder(sv_dir) and not there(sv_dir):
        put(sv_dir, ingame.listing((), (), int(time.time())))


def remove(sv_dir):
    path = folder(sv_dir)
    if not path:
        return
    for name in ("List.lua", NAME + ".toc"):
        try:
            os.remove(os.path.join(path, name))
        except FileNotFoundError:
            pass
    try:
        os.rmdir(path)
    except OSError:
        pass                        # somebody keeps something else in it


# ---- In the window -------------------------------------------------------------------------------
class GameList:
    """Keep the game's list in step with the one on the Characters tab, which is `todo`."""

    def __init__(self, todo):
        self.todo, self.app = todo, todo.app
        self.app.commands.add("gamelist", "Your list in the game", self.open, aliases=("fas", "in game", "show in the game"))

    def games(self):
        """The saved files of one account in each game folder that is shown here."""
        return list({companion.addons_dir(path): path for _account, path in self.app.folders if companion.addons_dir(path)}.values())

    def on(self):
        return any(map(there, self.games()))

    def listing(self):
        people = []
        for who in self.todo.names:
            row = self.app.by_name[who]
            people.append(ingame.Person(who, row["name"], row.get("guid") or "", row["class"], row["level"], row.get("logout") or 0,
                                        self.todo.tab.parked(row)[0]))
        return ingame.listing(people, self.todo.tasks, int(time.time()))

    def follow(self):
        """The list changed. Several changes at once are written once."""
        self.app.callbacks.after(1000, self.write, name="game-list")

    def write(self):
        try:
            for sv_dir in filter(there, self.games()):
                put(sv_dir, self.listing())
        except (OSError, ValueError):
            errlog.note()           # the game is reading it, or the drive is gone: the next change tries again

    def arrived(self):
        """The companion addon was installed or updated from here."""
        try:
            for sv_dir in self.games():
                start(sv_dir, self.app.settings)
        except (OSError, ValueError):
            errlog.note()
        self.follow()

    def turn(self, on):
        """Put the list in the game, or take it out. -> whether it is there now"""
        try:
            for sv_dir in self.games():
                if not on:
                    remove(sv_dir)
                    continue
                if companion.status(sv_dir)["state"] in ("missing", "older"):
                    companion.install(sv_dir)               # which is what shows it
                put(sv_dir, self.listing())
        except (OSError, ValueError) as error:
            self.app.say("The to-do list couldn't be %s the game. %s" % ("put in" if on else "taken out of", error))
        else:
            self.app.settings[SETTING] = bool(on)
            self.app.saving.persist_settings()
            self.app.say("The to-do list is in the game. Type /reload there, and then /fas." if on else "The to-do list is out of the game.")
        self.todo.tab.refresh_notice()
        self.todo.tab.show_game_link()
        nav = self.app.panel.nav
        if nav["open"] and nav["stack"] and nav["stack"][-1].key == PAGE:
            self.open()
        return self.on()

    # ---- Its page --------------------------------------------------------------------
    def open(self):
        text = self.app.panel.detail_window(PAGE, "Your list in the game", self.open, refresh=True, after=panelpages.in_place)
        if text is None:
            return
        parts = [("Your list in the game\n", "head"),
                 ("Type /fas in the game to see this list there: what the character you are playing can do next, and what waits for the "
                  "others. Click a line there to tick it off.\n\n", "")]
        if self.on():
            parts += [("It is in the game. ", "gain"),
                      ("The game reads it when you log in, and when you type /reload. Leave this program open while you play, and it "
                       "writes a new list each time the game saves.\n\n", ""),
                      ("Take it out of the game", "link", ("call", partial(self.turn, False))), ("\n", "")]
        else:
            parts += [("Show in the game", "link", ("call", partial(self.turn, True))),
                      ("\n    This puts a small addon with the list in the game's AddOns folder, beside the companion addon that shows it.\n",
                       "dim")]
        self.app.panel.rich_text(text, [*parts, *self.too_old()])

    def too_old(self):
        """A companion addon that this program doesn't update may be older than the list."""
        states = [companion.status(sv_dir) for sv_dir in self.games()]
        old = [s for s in states if s["state"] == "linked" and companion.older(s["installed"], SHOWN_BY)]
        return [("\nThe companion addon in the game is a link to another copy, which is version %s. Version %s or newer shows the list.\n" % (
            old[0]["installed"], SHOWN_BY), "sub")] if old else []
