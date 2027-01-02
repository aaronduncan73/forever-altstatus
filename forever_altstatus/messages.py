"""What players send each other, as text for a chat such as Discord: a document in numbered parts, and back.

A part is one message. It says in words what it is, and carries `[FAS 2/3 1f0c9a7b42 ...]`: which part, a check on the whole
document, and a piece of the document itself, packed. Whatever is copied along with it, such as names, times and other
messages, is passed over.
"""
import base64
import hashlib
import json
import re
import zlib

from .wording import listed

LIMIT = 2 * 1024 * 1024     # bytes of a document
LONGEST = 1900              # characters in a message. Discord takes 2,000
MOST = 99                   # parts
START = re.compile(r"\[FAS\s+(\d{1,2})/(\d{1,2})\b")
PART = re.compile(r"\[FAS\s+(\d{1,2})/(\d{1,2})\s+([0-9a-f]{10})\s+([^\[\]]+)\]")
BLANK = re.compile(r"[\s\u200b\u2060\ufeff]+")      # some chats break a long word, a few of them with marks that nobody sees


def _once(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("Repeated field")
    return found


def _no_constant(name):
    raise ValueError("Invalid number " + name)


def parse(data, what, limit=LIMIT):
    """The document in the bytes of a file or a text. Its reader still has to check everything in it."""
    if len(data) > limit:
        raise ValueError("The file is too large.")
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_once, parse_constant=_no_constant)
    except (ValueError, RecursionError) as err:
        raise ValueError(f"This isn't {what}.") from err


def _check(packed):
    return hashlib.sha256(packed).hexdigest()[:10]


def _message(words, part, parts, check, piece):
    return f"{words}{f' (part {part} of {parts})' if parts > 1 else ''}\n[FAS {part}/{parts} {check} {piece}]"


def write(doc, words):
    """The messages that carry a document. `words` tell whoever reads them in the chat what they are."""
    packed = zlib.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"), 9)
    text, check = base64.b64encode(packed).decode("ascii"), _check(packed)
    room = LONGEST - len(_message(words, MOST, MOST, check, ""))
    pieces = [text[at:at + room] for at in range(0, len(text), room)]
    if len(pieces) > MOST:
        raise ValueError("Too much for messages. Save it as a file.")
    return [_message(words, n, len(pieces), check, piece) for n, piece in enumerate(pieces, 1)]


def holds(text):
    """Whether there is any part of a document in a text."""
    return bool(START.search(text))


def _whole(pieces, check, what):
    try:
        packed = base64.b64decode("".join(pieces), validate=True)
        opened = zlib.decompressobj()
        data = opened.decompress(packed, LIMIT + 1)
        good = _check(packed) == check and opened.eof and not opened.unused_data
    except (ValueError, zlib.error):
        good = False
    if not good:
        raise ValueError("The text is damaged. Copy every part of it again.")
    return parse(data, what)


class Inbox:
    """Puts documents together from their parts, which may come in any order, from several players at once."""

    def __init__(self, what):
        self.what = what            # "a text of quest times": what it is meant for
        self.waiting = {}           # (check, how many parts) -> {part: its piece}

    def take(self, text):
        """-> ([documents that are whole now], [what is wrong with others]). `missing` tells what is still to come."""
        wrong = []
        for start in START.finditer(text):
            found = PART.match(text, start.start())
            part, parts = int(start[1]), int(start[2])
            if not 1 <= part <= parts:
                wrong.append("The text is damaged. Copy every part of it again.")
            elif not found:
                wrong.append("Part %d of %d is cut off. Copy the whole message." % (part, parts) if parts > 1 else
                             "The text is cut off. Copy the whole message.")
            else:
                self.waiting.setdefault((found[3], parts), {})[part] = BLANK.sub("", found[4])
        whole = []
        for key in [key for key, pieces in self.waiting.items() if len(pieces) == key[1]]:
            pieces = self.waiting.pop(key)
            try:
                whole.append(_whole([pieces[n] for n in sorted(pieces)], key[0], self.what))
            except ValueError as err:
                wrong.append(str(err))
        return whole, wrong

    @property
    def missing(self):
        """'Part 2 of 3 is still missing.' for each document that isn't whole yet."""
        said = []
        for (_, parts), pieces in self.waiting.items():
            left = [str(n) for n in range(1, parts + 1) if n not in pieces]
            said.append(("Part %s of %d is" if len(left) == 1 else "Parts %s of %d are") % (listed(left), parts) + " still missing.")
        return said
