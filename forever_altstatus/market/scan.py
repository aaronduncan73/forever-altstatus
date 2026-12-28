"""The newest usable Auctionator scans of one account."""
from functools import lru_cache
import hashlib
import os

from ..saved.reader import ChangedInput, revision
from . import auctionator, prices


_read = {}      # {path: (fingerprint of the saved text, its prices, what was damaged)}


@lru_cache(maxsize=4)
def _scan(path, stamp):
    """Bounded, read-only by convention. Never retain the raw CBOR or a torn scan.

    The file is new after every logout, but Auctionator writes the same text back unless the
    auction house was opened: decode it only when it is another."""
    strings = auctionator.read_strings(path)
    text = hashlib.blake2b()
    for realm, parts in strings.items():
        for part in (realm.encode("latin-1"), *parts):
            text.update(b"%d:%b" % (len(part), part))
    text = text.digest()
    if _read.get(path, (None,))[0] != text:
        messages = []
        realms = prices.by_side(auctionator.decode(path, messages.append, strings=strings,
                                                   step=auctionator.past_enchanted))
        markets = {side: prices.scan(db) for side, db in realms.items()}
        if revision(path) != stamp:
            raise ChangedInput(f"Saved file changed during refresh: {path}")
        _read[path] = text, markets, tuple(messages)
    return _read[path][1:]


def newest(folder, messages, note):
    """{side: its prices} from the current file, or its backup when that is damaged. Problems go in `messages`."""
    path = os.path.normcase(os.path.abspath(os.path.join(folder, "Auctionator.lua")))
    if revision(path) is None:
        return {}
    for copy in (path, path + ".bak"):
        stamp = revision(copy)
        if stamp is None:
            continue
        try:
            markets, found = _scan(copy, stamp)
        except ChangedInput:
            raise
        except Exception:           # whatever a damaged block turned into
            note()
            messages.append(os.path.basename(copy) + " is damaged.")
        else:
            messages.extend(found)
            return markets
    return {}
