"""Share and import hazards and saved journeys as a file, for one window's map tab."""
import json
from pathlib import Path

from forever_app.maps import outdoor, travel, zoneart, zoneborders
from forever_app.program import errlog, ownfiles
from forever_app.quests import questnotes
from forever_altstatus.journeys import book, exchange
from forever_altstatus.maps.request import ZoneRequest
from forever_ui.journey_share import ImportJourneys, ShareJourneys

ENDING = ".maproutes.json"
LIMIT = 2 * 1024 * 1024
FILES = [("Shared journeys", "*" + ENDING), ("JSON", "*.json")]
PREVIEW = 460


def encode(doc):
    data = (json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(data) > LIMIT:
        raise ValueError("Too much for one file. Tick fewer.")
    return data


def _once(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("Repeated field")
    return found


def _no_constant(name):
    raise ValueError("Invalid number " + name)


def document(path, what="a shared journeys file"):
    """The JSON of a file from another player. Its reader still has to check everything in it."""
    with open(path, "rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("The file is too large.")
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_once, parse_constant=_no_constant)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as err:
        raise ValueError(f"This isn't {what}.") from err


def read(path):
    """A file from another player as a Book. ValueError when anything in it is unexpected."""
    return exchange.unpack(document(path), travel.zone_at)


def write(path, doc):
    """Save beside nothing: an existing file is never replaced."""
    path = Path(path)
    data = encode(doc)
    if path.name in (book.FILE, ownfiles.SETTINGS_FILE):
        raise ValueError("Choose another name.")
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        raise ValueError("That file exists already. Choose a new name.") from None
    except OSError:
        path.unlink(missing_ok=True)
        raise


def scrubber(app):
    """What masks the names of this computer's characters and accounts, or None when they can't be read."""
    try:
        return questnotes.scrubber(app.local_names())
    except (OSError, ValueError, TypeError, AttributeError):
        errlog.note()
        return None


def position(spot):
    mid = zoneborders.zone_of(spot)
    if not mid:
        return "%.0f, %.0f" % spot[1:]
    x, y = travel.to_zone(mid, *spot)
    return "%s %.1f, %.1f" % (outdoor.ZONES[mid][0], x*100, y*100)


def request(item, style, layers=frozenset(("zones", "route")), width=PREVIEW):
    """The map that shows a whole record."""
    spots = exchange.spots(item)
    radius = getattr(item, "radius", 0)
    if radius:
        continent, x, y = spots[0]
        spots = [(continent, x-radius, y-radius), spots[0], (continent, x+radius, y+radius)]
    walk = dict(kind="walk", start=spots[0], end=spots[-1], path=[s[1:] for s in spots], src=("a", 0), dst="G",
                yards=exchange.length([s[1:] for s in spots]), seconds=0, to="", **{"from": ""})
    return ZoneRequest(exchange.zone(item, travel.zone_at), width, style, layers,
                       goal=spots[-1], goal_layer="none", journey=dict(legs=[walk], seconds=0), trace=False)


class Sharing:
    """What the two windows need from the map tab. They hold no paths, settings or worker."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    @property
    def book(self):
        return self.tab.book

    @property
    def credit(self):
        return self.app.settings.get("share_credit", "")

    def names(self):
        return scrubber(self.app)

    def pack(self, chosen, credit, reuse, scrub):
        self.app.settings["share_credit"] = credit
        self.app.saving.persist_settings()
        return exchange.pack(chosen, credit, reuse, scrub, travel.zone_at)

    def save(self, window, doc):
        """The name of the file written, or None when the player cancelled."""
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=window, title="Share journeys and hazards", filetypes=FILES,
                                            initialfile="journeys" + ENDING, defaultextension=ENDING)
        if path:
            write(path, doc)
        return Path(path).name if path else None

    def choose(self, window):
        """(file name, its records), or None when the player cancelled."""
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=window, title="Import journeys and hazards", filetypes=FILES)
        return (Path(path).name, read(path)) if path else None

    def keep(self, changed):
        """Store the whole import at once, or refuse it and leave everything as it was."""
        book.parse(book.document(changed))
        self.tab.keep_book(changed)

    position = staticmethod(position)

    def preview(self, item, finished, visit, **drawn):
        """Draw the map around a record on the map worker, then finished(picture, its bounds)."""
        wanted, addons = request(item, self.tab.map_style(), **drawn), self.tab.game_addons

        def work(maps=None):
            sources = zoneart.Sources(addons, travel.OpenMap(addons), maps, self.tab.artwork)
            return zoneart.draw(wanted, sources)

        def ready(image):
            finished(image, image and image.info["bounds"])

        if wanted.style == "game":      # without the game's own files, draw what the program carries
            self.tab.request_map(work, lambda image: ready(image) if image else self.tab.map_task(work, ready, visit), visit)
        else:
            self.tab.map_task(work, ready, visit)


def share(tab):
    return ShareJourneys(tab.app.layout.child_window("Share journeys and hazards"), Sharing(tab))


def bring(tab):
    return ImportJourneys(tab.app.layout.child_window("Import journeys and hazards"), Sharing(tab))
