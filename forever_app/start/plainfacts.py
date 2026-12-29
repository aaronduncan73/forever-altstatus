"""What the program reads, what it changes and what it asks the internet for: one page, in the first window and under Help."""
import os
import webbrowser

from forever_app.program import folders, network
from forever_app.start import companion, gamelist
from forever_app.window import theme, widgets

TITLE = "What it reads and changes"
HOME = "https://github.com/" + theme.REPO
ASKS = {                # network.PURPOSES -> what for, and what goes out with it
    "wowhead": "item names, tooltips and icons, by the number of the item",
    "items": "the stats of every item, as one file",
    "pictures": "pictures of your characters, by their name. Their armory pages are public",
    "notes": "places and tips for quests that players sent in",
    "updates": "whether there is a newer version of this program"}


def facts(saved, addons):
    """[(words, style)] for these folders of saved files and the game's AddOns folder, or None for one that wasn't found."""
    def ours(name, words):
        there = bool(addons) and os.path.isdir(os.path.join(addons, name))
        return [("%s: " % name, "b"), (words + (" It is there now.\n" if there else " It isn't there now.\n"), "")]

    parts = [("It reads\n", "h"), ("What the game has saved for its addons on this computer", "")]
    parts += [(":\n%s\n" % "\n".join(saved), "dim")] if saved else [(".\n", "")]
    parts += [("What some of those addons know, and the maps and pictures in the game's own folder.\n", ""),
              ("It changes\n", "h"),
              ("Nothing that belongs to the game or that anything else has saved. It writes only two folders of its own in the game's "
               "AddOns folder:\n", ""), (addons + "\n" if addons else "", "dim"),
              *ours(companion.NAME, "its addon, when you press the button that adds or updates it."),
              *ours(gamelist.NAME, "your to-do list, for /fas in the game. View > Settings can take it out."),
              ("While you play it has no part in the game. It presses no keys and doesn't look at the game's memory.\n", ""),
              ("It asks the internet for\n", "h")]
    for purpose, what in ASKS.items():
        site, _label = network.PURPOSES[purpose]
        parts += [((site if "." in site else site[0].upper() + site[1:]) + ": ", "b"), (what + ".\n", "")]
    return parts + [
        ("Nothing else about you goes out. It uploads nothing and never asks for a password. Data > Work offline stops all of it.\n", ""),
        ("It keeps\n", "h"), ("Your settings, your notes and what it has downloaded, in one folder:\n", ""), (folders.HERE + "\n", "dim"),
        ("To see for yourself\n", "h"), ("All of the program can be read at ", ""), (HOME, "link"), (".", "")]


def show(root, saved, addons):
    window = widgets.child_window(root, TITLE)
    text = widgets.text_area(window, 84, 34)
    text.configure(spacing3=theme.dense(3))
    text.tag_configure("link", foreground=theme.LINK, underline=True)
    text.tag_bind("link", "<Button-1>", lambda _e: webbrowser.open(HOME))
    text.tag_bind("link", "<Enter>", lambda _e: text.configure(cursor="hand2"))
    text.tag_bind("link", "<Leave>", lambda _e: text.configure(cursor="arrow"))
    for words, style in facts(saved, addons):
        text.insert("end", words, style)
    text.configure(state="disabled")
    text.focus_set()
    return window
