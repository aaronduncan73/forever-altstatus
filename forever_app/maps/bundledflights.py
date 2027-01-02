"""Flight times from other players that were reviewed and come with the program. Nothing here is ever written by it."""
from functools import lru_cache
import json
from pathlib import Path

from forever_app.program import errlog, folders

PATH = Path(folders.PROGRAM) / "data/flighttimes/flights.json"
FORMAT = "forever-altstatus.bundled-flights"
FIELDS = {"side", "from", "to", "seconds", "flights", "by"}


def check(doc):
    """{(side, start, end): seconds}. ValueError when anything is unexpected."""
    if not isinstance(doc, dict) or set(doc) != {"format", "licence", "flights"} or doc["format"] != FORMAT:
        raise ValueError("Unknown file of bundled flight times")
    out = {}
    for row in doc["flights"]:
        if set(row) != FIELDS or not isinstance(row["by"], list) or not 5 <= row["seconds"] <= 3600:
            raise ValueError("Invalid bundled flight time")
        out[row["side"], row["from"], row["to"]] = row["seconds"]
    return out


@lru_cache(maxsize=2)
def load(path=PATH):
    try:
        return check(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        errlog.note()
        return {}
