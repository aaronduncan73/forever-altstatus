"""Walked journeys and paths that come with the program. Nothing here is ever written by it."""
from functools import lru_cache
import json
from pathlib import Path
import sys

import errlog
import travel
from forever_altstatus.journeys import exchange
from forever_altstatus.journeys.book import Book

PATH = (Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
        / "data/journeys/journeys.json")


def check(doc):
    """The records, each credited, free to pass on and without hazards."""
    found = exchange.unpack(doc, travel.zone_at)
    if found.hazards or not all(item.by and item.reuse for item in (*found.journeys, *found.paths)):
        raise ValueError("Only credited journeys and paths may come with the program")
    return found


@lru_cache(maxsize=2)
def load(path=PATH):
    try:
        return check(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return Book()
    except (OSError, ValueError, RecursionError):
        errlog.note()
        return Book()
