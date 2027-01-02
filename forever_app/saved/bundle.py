"""One file with everything that a player can share: quest times, flight times and play.

It holds the document of each kind just as swaps.py makes it, so each is checked by its own rules, and the windows and tools for
one kind read their part of it too.
"""
import json
from datetime import date
from pathlib import Path

from forever_app.saved import swaps
from forever_altstatus import messages

ENDING = ".share.json"
FILES = [("Shared recordings", "*" + ENDING), ("JSON", "*.json"), ("Text", "*.txt")]
NOT_ONE = "a file of shared recordings"


def pack(parts, credit, reuse):
    """The document for [(a Swap, the records of it)]. Kinds without records stay out."""
    docs = [swap.pack(records, swap.sender(), credit, reuse) for swap, records in parts if records]
    if not docs:
        raise ValueError("There is nothing to share yet.")
    return {"format": swaps.WHOLE, "version": 1, "parts": docs}


def unpack(data, kinds):
    """-> {a Swap: its records} in the bytes of a file, whether it holds one kind or all of them. ValueError when anything in it is
    unexpected."""
    if messages.holds(data.decode("utf-8", "replace")):
        raise ValueError("This is a text from a chat. Import it under Data, Quest times or Data, Flight times.")
    doc = messages.parse(data, NOT_ONE, swaps.LIMIT)
    if not isinstance(doc, dict):
        raise ValueError(f"This isn't {NOT_ONE}.")
    parts = [doc]
    if doc.get("format") == swaps.WHOLE:
        if type(doc.get("version")) is not int or doc["version"] != 1:
            raise ValueError("The file is from a newer version of the program.")
        if set(doc) != {"format", "version", "parts"} or not isinstance(doc["parts"], list) or not doc["parts"]:
            raise ValueError("Unexpected content in the file.")
        parts = doc["parts"]
    known, found = {swap.format: swap for swap in kinds}, {}
    for part in parts:
        swap = known.get(part.get("format")) if isinstance(part, dict) else None
        if swap is None:
            raise ValueError(f"This isn't {NOT_ONE}." if part is doc else "The file is from a newer version of the program.")
        if swap in found:
            raise ValueError("Unexpected content in the file.")
        found[swap] = swap.unpack(part)
    return found


def read(path, kinds):
    with open(path, "rb") as stream:
        return unpack(stream.read(swaps.LIMIT + 1), kinds)


def encode(doc):
    data = (json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    if len(data) > swaps.LIMIT:
        raise ValueError("Too much for one file.")
    return data


def save(doc, folder):
    """Write it into a folder under a name that is still free. -> the path"""
    data, name = encode(doc), "forever-altstatus-%s" % date.today().isoformat()
    for n in range(1, 1000):
        path = Path(folder) / (name + (f"-{n}" if n > 1 else "") + ENDING)
        try:
            write(path, data)
        except FileExistsError:
            continue
        return path
    raise FileExistsError(name)


def write(path, data):
    """Save beside what is there. An existing file is never replaced."""
    with open(path, "xb") as stream:
        try:
            stream.write(data)
        except OSError:
            stream.close()
            Path(path).unlink(missing_ok=True)
            raise


def lines(doc):
    """Everything in a document, one line for each record."""
    for part in doc["parts"]:
        yield part["format"].rpartition(".")[2].replace("-", " ").capitalize(), True
        yield json.dumps({key: value for key, value in part.items() if not isinstance(value, list)}, ensure_ascii=False), False
        for row in next(value for value in part.values() if isinstance(value, list)):
            inner = {key: value for key, value in row.items() if isinstance(value, list) and key in INSIDE}
            yield json.dumps({key: value for key, value in row.items() if key not in inner}, ensure_ascii=False), False
            for key, rows in inner.items():
                yield from ((f"    {key}: {json.dumps(one, ensure_ascii=False)}", False) for one in rows)


INSIDE = {"zones", "areas", "kills", "fights", "drops", "runs"}     # the lists of a character
