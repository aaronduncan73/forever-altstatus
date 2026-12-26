"""The newest usable Auctionator scans of one account."""
from functools import lru_cache
import os

from ..saved.reader import ChangedInput, revision
from . import auctionator, prices


@lru_cache(maxsize=4)
def _scan(path, stamp):
    """Bounded, read-only by convention. Never retain the raw CBOR or a torn scan."""
    messages = []
    realms = prices.by_side(auctionator.decode(path, messages.append))
    markets = {side: prices.scan(db) for side, db in realms.items()}
    if revision(path) != stamp:
        raise ChangedInput(f"Saved file changed during refresh: {path}")
    return markets, tuple(messages)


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
