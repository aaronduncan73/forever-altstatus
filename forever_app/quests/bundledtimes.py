"""Quest times from other players that were accepted and come with the program. Nothing here is ever written by it."""
from functools import lru_cache
import json
from pathlib import Path
from typing import NamedTuple

from forever_app.program import errlog, folders
from forever_altstatus.journeys import exchange
from forever_altstatus.quests.effort import Others

PATH = Path(folders.PROGRAM) / "data/questtimes/times.json"
FORMAT = "forever-altstatus.bundled-quest-times"


class Bundled(NamedTuple):
    quests: dict        # {quest: Others}
    by: tuple           # the players who wanted credit


def check(doc):
    """What a file holds. ValueError when anything is unexpected."""
    if not isinstance(doc, dict) or set(doc) != {"format", "licence", "by", "quests"} or doc["format"] != FORMAT \
            or doc["licence"] != exchange.LICENCE or not isinstance(doc["quests"], dict) or not isinstance(doc["by"], list) \
            or not all(isinstance(name, str) and name for name in doc["by"]):
        raise ValueError("Unknown file of bundled quest times")
    quests = {int(quest): Others(seconds, players) for quest, (seconds, players) in doc["quests"].items()}
    if any(not 1 <= time.seconds <= 6 * 3600 or time.players < 3 for time in quests.values()):
        raise ValueError("Invalid bundled quest time")
    return Bundled(quests, tuple(doc["by"]))


@lru_cache(maxsize=2)
def load(path=PATH):
    try:
        return check(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        errlog.note()
    return Bundled({}, ())
