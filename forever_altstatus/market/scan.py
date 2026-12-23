"""The newest usable Auctionator scan of one account."""
from functools import lru_cache
import os

from ..saved.reader import ChangedInput, revision
from . import auctionator, prices


@lru_cache(maxsize=4)
def _scan(path, stamp, realm):
    """Bounded, read-only by convention. Never retain the raw CBOR or a torn scan."""
    messages = []
    realms = auctionator.decode(path, messages.append)
    market = prices.scan(*prices.select(realms, realm)) if realms else {}
    if revision(path) != stamp:
        raise ChangedInput(f"Saved file changed during refresh: {path}")
    return market, tuple(messages)


def newest(folder, realm, messages, note):
    """The current file, or its backup when that is damaged. Problems go in `messages`."""
    path = os.path.normcase(os.path.abspath(os.path.join(folder, "Auctionator.lua")))
    if revision(path) is None:
        return {}
    for copy in (path, path + ".bak"):
        stamp = revision(copy)
        if stamp is None:
            continue
        try:
            market, found = _scan(copy, stamp, realm)
        except ChangedInput:
            raise
        except Exception:           # whatever a damaged block turned into
            note()
            messages.append(os.path.basename(copy) + " is damaged.")
        else:
            messages.extend(found)
            return market
    return {}
