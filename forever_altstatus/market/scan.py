"""The newest usable Auctionator scans of one account."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
import hashlib
import os
from typing import Any, NamedTuple

from ..saved.reader import ChangedInput, revision
from . import auctionator, prices

Records = dict[Any, dict[str, Any]]


class Scan(NamedTuple):
    """What is kept of one file. Read-only by convention, but for the endings that are looked up later."""
    stamp: tuple[int, int]              # which version of the file it was
    text: bytes                         # a fingerprint of the prices in it
    realms: Mapping[str, str]           # side -> where its prices are in the file
    markets: dict[str, Records]         # side -> {item: record}
    endings: dict[str, Records]         # side -> {key: the record of gear with an ending}, for those in `asked`
    asked: set[str]
    damaged: tuple[str, ...]


_read: dict[str, Scan] = {}             # path -> the last one from there


def _fingerprint(strings: Mapping[str, list[bytes]]) -> bytes:
    text = hashlib.blake2b()
    for realm, parts in strings.items():
        for part in (realm.encode("latin-1"), *parts):
            text.update(b"%d:%b" % (len(part), part))
    return text.digest()


def _scan(path: str, stamp: tuple[int, int], keys: Iterable[str]) -> Scan:
    """Never retain the raw CBOR or a torn scan.

    The file is new after every logout, but Auctionator writes the same text back unless the auction house was opened:
    decode it only when it is another. An ending that nobody had before is looked up by itself."""
    known, wanted = _read.get(path), set(keys)
    if known and known.stamp == stamp and wanted <= known.asked:
        return known
    strings = auctionator.read_strings(path)
    text = _fingerprint(strings)
    if known is None or known.text != text:
        damaged: list[str] = []
        varied: set[str] = set()
        realms = auctionator.decode(path, damaged.append, strings=strings, step=auctionator.past_endings(varied, wanted))
        sides = prices.by_side(realms)
        found = Scan(stamp, text, sides, {side: prices.scan(realms[realm], varied) for side, realm in sides.items()},
                     {side: {} for side in sides}, set(), tuple(damaged))
        looked = {side: {key: realms[realm].get(key) for key in wanted} for side, realm in sides.items()}
    else:
        found = known._replace(stamp=stamp)
        looked = {side: {key: auctionator.one(strings[realm], key) for key in wanted - known.asked} for side, realm in known.realms.items()}
    if revision(path) != stamp:
        raise ChangedInput(f"Saved file changed during refresh: {path}")
    for side, saved in looked.items():
        records = {key: record for key, raw in saved.items() if (record := prices.history(raw))}
        found.endings[side].update(prices.dated(records, prices.day(found.markets[side])))
    found.asked.update(wanted)
    _read[path] = found
    return found


def newest(folder: str, messages: list[str], note: Callable[[], None], keys: Iterable[str] = ()) -> tuple[dict[str, Records], dict[str, Records]]:
    """-> ({side: its prices}, {side: {key: the price of gear with that ending}}) from the current file, or its backup when
    that is damaged. Problems go in `messages`."""
    path = os.path.normcase(os.path.abspath(os.path.join(folder, "Auctionator.lua")))
    if revision(path) is None:
        return {}, {}
    for copy in (path, path + ".bak"):
        stamp = revision(copy)
        if stamp is None:
            continue
        try:
            found = _scan(copy, stamp, keys)
        except ChangedInput:
            raise
        except Exception:           # whatever a damaged block turned into
            note()
            messages.append(os.path.basename(copy) + " is damaged.")
        else:
            messages.extend(found.damaged)
            return found.markets, found.endings
    return {}, {}
