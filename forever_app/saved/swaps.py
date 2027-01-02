"""What players swap, such as flight times and quest times: what leaves, what comes in, and the private file that keeps it.

A document holds only what the player ticked. No character, account or exact moment is in it. A random number stands for
the copy of the program that made it, so that the same recordings never count twice.
"""
from pathlib import Path
import re
from uuid import uuid4

from forever_app.program import folders, safefile
from forever_altstatus import messages
from forever_altstatus.journeys import exchange

NEW, SAME, NEWER, OLDER = "New", "You have this", "Newer than you have", "Older than you have"
TAKEN = NEW, NEWER  # ticked to start with
WHOLE = "forever-altstatus.share"       # a file with every kind of recording in it, each a document of its own (bundle.py)
LIMIT = 8 * 1024 * 1024                 # bytes of a file. Discord takes 10 MB
HEAD = "format", "version", "sender", "by", "licence"


def is_sender(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{32}", value))


def is_month(value):
    return isinstance(value, str) and bool(re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value))


def new_sender():
    return uuid4().hex


class Swap:
    """One kind of recording. `what` it is called ("flight times"), and `things` is where a document holds them ("flights").

    A record has a `key` (its sender, and what was timed), a `month`, a `count` and who it is `by`. `row(record)` writes one
    without its sender, and `record(raw, sender, by, reuse)` reads it again, or raises ValueError when anything is unexpected.
    `unknown` is said of a record about something that isn't in the game."""

    def __init__(self, what, things, row, record, unknown, most=5000, kept=5000):
        self.what, self.things, self.row, self.record, self.unknown = what, things, row, record, unknown
        self.most, self.kept = most, kept                   # in one document, and from all players together
        self.format = "forever-altstatus." + what.replace(" ", "-")
        self.ending = f".{things}.json"
        self.files = [(what.capitalize(), "*" + self.ending), ("JSON", "*.json"), ("Text", "*.txt")]
        self.file = f"shared-{things}.json"
        self.path = Path(folders.HERE).resolve() / self.file

    # ---- a document for someone else

    def pack(self, records, sender, credit, reuse):
        if not records:
            raise ValueError(f"Tick at least one {self.things[:-1]}.")
        doc = {"format": self.format, "version": 1, "sender": sender, "by": credit, "licence": exchange.LICENCE if reuse else "",
               self.things: list(map(self.row, records))}
        self.unpack(doc)
        return doc

    def unpack(self, doc):
        """The records of a document. ValueError when anything in it is unexpected."""
        if not isinstance(doc, dict) or doc.get("format") != self.format:
            raise ValueError(f"This isn't a file of {self.what}.")
        if type(doc.get("version")) is not int or doc["version"] != 1:
            raise ValueError("The file is from a newer version of the program.")
        rows = doc.get(self.things)
        if set(doc) != {*HEAD, self.things} or doc["licence"] not in ("", exchange.LICENCE) or not is_sender(doc["sender"]) \
                or not isinstance(doc["by"], str) or not doc["by"].isprintable() or exchange.credit(doc["by"]) != doc["by"] \
                or not isinstance(rows, list) or not 1 <= len(rows) <= self.most:
            raise ValueError("Unexpected content in the file.")
        found = [self.record(raw, doc["sender"], doc["by"], bool(doc["licence"])) for raw in rows]
        if len({r.key for r in found}) != len(found):
            raise ValueError(f"The file has the same {self.things[:-1]} twice.")
        return found

    def part(self, doc):
        """This kind's document out of a file that holds every kind, or the document as it is."""
        if not isinstance(doc, dict) or doc.get("format") != WHOLE or not isinstance(doc.get("parts"), list):
            return doc
        found = next((part for part in doc["parts"] if isinstance(part, dict) and part.get("format") == self.format), None)
        if found is None:
            raise ValueError(f"There are no {self.what} in this file.")
        return found

    def bring(self, data, inbox=None):
        """-> (records, [what is wrong with others]) in the bytes of a file or of the clipboard: a document, or messages that hold
        parts of some. `inbox` keeps the parts from one time to the next."""
        text = data.decode("utf-8", "replace")
        if not messages.holds(text):
            return self.unpack(self.part(messages.parse(data, f"a file of {self.what}", LIMIT))), []
        records, (docs, wrong) = [], (inbox or messages.Inbox(f"a text of {self.what}")).take(text)
        for doc in docs:
            try:
                records += self.unpack(doc)
            except ValueError as err:
                wrong.append(str(err))
        return records, wrong

    def read(self, path):
        """The records of a file. ValueError when anything in it is unexpected or missing."""
        with open(path, "rb") as stream:
            data = stream.read(LIMIT + 1)
        inbox = messages.Inbox(f"a text of {self.what}")
        records, wrong = self.bring(data, inbox)
        if wrong or inbox.missing:
            raise ValueError(" ".join(wrong + inbox.missing))
        return records

    # ---- the private file

    def valid(self, path):
        data = safefile.read_object(Path(path))
        if set(data) != {"version", "me", self.things} or data["version"] != 1 or not isinstance(data[self.things], list) \
                or not is_sender(data["me"]) or len(data[self.things]) > self.kept:
            raise ValueError(f"Unknown file of shared {self.things}")
        list(map(self._kept, data[self.things]))
        return data

    def _kept(self, raw):
        if not isinstance(raw, dict) or not isinstance(raw.get("sender"), str) or not isinstance(raw.get("by"), str) \
                or type(raw.get("reuse")) is not bool:
            raise ValueError(f"Invalid shared {self.things[:-1]}")
        row = {k: v for k, v in raw.items() if k not in ("sender", "by", "reuse")}
        return self.record(row, raw["sender"], raw["by"], raw["reuse"])

    def load(self):
        """(this copy's random number, what others sent). A damaged file raises, so that it is never written over."""
        if not self.path.exists() and not safefile.backup(self.path).is_file():
            return "", ()
        data = safefile.read_json(self.path, self.valid)
        return data["me"], tuple(map(self._kept, data[self.things]))

    def _store(self, me, records):
        rows = [dict(self.row(r), sender=r.sender, by=r.by, reuse=r.reuse) for r in sorted(records, key=lambda r: r.key)]
        if len(rows) > self.kept:
            raise ValueError(f"That is more {self.things} than can be kept.")
        safefile.replace_json(self.path, {"version": 1, "me": me, self.things: rows}, self.valid)

    def sender(self):
        """This copy's random number, made the first time something is shared."""
        me, records = self.load()
        if not me:
            me = new_sender()
            self._store(me, records)
        return me

    def add(self, records):
        """Keep these. What the same player sent before for the same thing is replaced, never added to."""
        me, before = self.load()
        self._store(me or new_sender(), {r.key: r for r in (*before, *records)}.values())

    def remove(self, keys):
        me, before = self.load()
        self._store(me, [r for r in before if r.key not in keys])

    # ---- what comes in, beside what is here

    def offers(self, incoming, against):
        """[(record, what it is beside what you have)]. ValueError when all of it is your own. `against(record)` says what speaks
        against one, or nothing."""
        me, kept = self.load()
        theirs = {}
        for record in sorted(incoming, key=lambda r: (r.month, r.count)):       # of two texts from one player the newer one counts
            if record.sender != me:
                theirs[record.key] = record
        if not theirs:
            raise ValueError("You made this yourself, so there is nothing new in it.")
        have = {r.key: r for r in kept}
        return [(r, self.beside(r, have.get(r.key), against(r))) for r in incoming if theirs.get(r.key) is r]

    def beside(self, record, old, wrong):
        if wrong in (self.unknown, SAME):
            return wrong
        if old and self.row(old) == self.row(record):
            return SAME
        if old and (old.month, old.count) > (record.month, record.count):
            return OLDER
        return wrong or (NEWER if old else NEW)

    def can_take(self, state):
        return state not in (SAME, self.unknown)
