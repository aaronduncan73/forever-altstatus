"""Prices you asked to be told about: buy below one, sell above one."""
from collections.abc import Mapping
import re
from typing import NamedTuple

BUY, SELL = "buy", "sell"
_PART = re.compile(r"(\d+(?:\.\d+)?)\s*(g|gold|s|silver|c|copper)?(?![a-z])\s*", re.IGNORECASE)
FRESH = 7                               # days
COINS = {"g": 10000, "s": 100, "c": 1}
_SMALLER = {"g": "s", "s": "c", "c": "c"}
_THOUSANDS = re.compile(r"(?<=\d)[,\s](?=\d{3}(?!\d))")          # "1,000", and "1 000" as much of Europe writes it


class Watch(NamedTuple):
    owner: str                          # the character key it was asked for
    item: int
    kind: str
    price: int                          # copper for one


def copper(text: str, bare: str = "s") -> int | None:
    """"1g 50s", "80s", "2.5g" or "1,000g" in copper. None when it can't be read, or names a coin twice. A bare number is
    silver, or the coin in `bare`. After another coin it is the next smaller one, so "1g 50" is 1g 50s."""
    text, found, at = _THOUSANDS.sub("", text.strip()), {}, 0
    for part in _PART.finditer(text):
        coin = (part[2] or bare)[0].lower()
        if part.start() != at or coin in found:
            return None
        found[coin] = float(part[1]) * COINS[coin]
        at, bare = part.end(), _SMALLER[coin]
    total = sum(found.values())
    return round(total) if at == len(text) and total >= 1 else None


def read(saved: object) -> list[Watch]:
    """The saved list without whatever can't be read."""
    out = []
    for row in saved if isinstance(saved, list) else ():
        if (isinstance(row, dict) and isinstance(row.get("char"), str) and row.get("kind") in (BUY, SELL)
                and type(row.get("item")) is int and type(row.get("price")) is int and row["price"] > 0):
            out.append(Watch(row["char"], row["item"], row["kind"], row["price"]))
    return out


def written(watches) -> list[dict]:
    return [{"char": w.owner, "item": w.item, "kind": w.kind, "price": w.price} for w in watches]


def changed(watches, new: Watch, keep: bool = True) -> list[Watch]:
    """With `new` in place of an earlier one for the same character, item and side, or without it."""
    others = [w for w in watches if w[:3] != new[:3]]
    return [*others, new] if keep else others


def met(watch: Watch, record: Mapping | None) -> bool:
    """Whether its last listing had that price or better. One from over a week before the newest scan is too old to go by."""
    days = (record or {}).get("days")
    if not record or record.get("m") is None or not days or (record["today"] - days[-1][0]).days > FRESH:
        return False
    return record["m"] <= watch.price if watch.kind == BUY else record["m"] >= watch.price
