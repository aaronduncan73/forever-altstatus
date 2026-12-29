"""The one CBOR reader. The standard library has none, and both QuestieDB and Auctionator save it.

Only what those two write: numbers, text, true, false, nil, lists and tables, with or without a
length given up front. Byte strings come back as text, because Lua doesn't tell the two apart.
`packed` writes the little of it that Auctionator's prices need, for the made-up characters.
"""
import struct

INTEGERS = {24: 1, 25: 2, 26: 4, 27: 8}
FLOATS = {25: struct.Struct(">e"), 26: struct.Struct(">f"), 27: struct.Struct(">d")}
SIMPLE = {20: False, 21: True}          # anything else is nil
OPEN = 31                               # no length given: a list or table runs until BREAK
BREAK = 0xFF


def loads(data, at=0):
    """The first value in `data`, or the one that starts at `at`. Raises ValueError or IndexError when it is cut short."""
    return _item(data, at)[0]


def tables(data, step=None):
    """Every table in `data`, one after the other, merged into one. `step(key, data, at)` can say where the value
    of a key nobody needs ends, and it isn't built. None from it means that it is read like any other."""
    found, at = {}, 0
    while at < len(data):
        head = data[at]
        if step is None or head >> 5 != 5 or head & 31 == OPEN:
            value, at = _item(data, at)
            if isinstance(value, dict):
                found.update(value)
            continue
        count, at = _number(data, at + 1, head & 31)
        for _ in range(count):
            key, at = _name(data, at)
            end = step(key, data, at)
            if end is None:
                found[key], at = _item(data, at)
            else:
                at = end
    return found


def _name(data, at):
    """A key. Nearly all of them are short, and quicker read here than with a call for each part."""
    head = data[at]
    if 0x40 <= head < 0x58 or 0x60 <= head < 0x78:
        end = at + 1 + (head & 31)
        return data[at + 1:end].decode("utf-8", "replace"), end
    return _item(data, at)


def _number(data, at, info):
    """-> (the length or whole number that `info` announces, where the next byte is)."""
    if info < 24:
        return info, at
    size = INTEGERS.get(info)
    if size is None:
        raise ValueError(f"CBOR length {info} isn't supported")
    end = at + size
    if end > len(data):
        raise ValueError("CBOR is cut short")
    return int.from_bytes(data[at:end], "big"), end


def _text(data, at, info):
    if info == OPEN:
        parts = []
        while data[at] != BREAK:
            part, at = _item(data, at)
            parts.append(str(part))
        return "".join(parts), at + 1
    size, at = _number(data, at, info)
    end = at + size
    if end > len(data):
        raise ValueError("CBOR is cut short")
    return data[at:end].decode("utf-8", "replace"), end


def _list(data, at, info):
    out = []
    if info == OPEN:
        while data[at] != BREAK:
            value, at = _item(data, at)
            out.append(value)
        return out, at + 1
    count, at = _number(data, at, info)
    for _ in range(count):
        value, at = _item(data, at)
        out.append(value)
    return out, at


def _table(data, at, info):
    out = {}
    if info == OPEN:
        while data[at] != BREAK:
            key, at = _item(data, at)
            out[key], at = _item(data, at)
        return out, at + 1
    count, at = _number(data, at, info)
    for _ in range(count):
        # An auction house scan is a hundred thousand short names with a number each, so
        # those two are read here rather than with a call apiece.
        head = data[at]
        if 0x40 <= head < 0x58 or 0x60 <= head < 0x78:
            end = at + 1 + (head & 31)
            key, at = data[at + 1:end].decode("utf-8", "replace"), end
        else:
            key, at = _item(data, at)
        head = data[at]
        if head < 24:
            out[key] = head
            at += 1
        elif head == 0x19:
            out[key] = data[at + 1] << 8 | data[at + 2]
            at += 3
        else:
            out[key], at = _item(data, at)
    return out, at


def _item(data, at):
    head = data[at]
    kind, info = head >> 5, head & 31
    at += 1
    if kind == 5:
        return _table(data, at, info)
    if kind == 0:
        return _number(data, at, info)
    if kind == 1:
        value, at = _number(data, at, info)
        return -1 - value, at
    if kind in (2, 3):
        return _text(data, at, info)
    if kind == 4:
        return _list(data, at, info)
    if kind == 6:                       # a tag: only what it marks matters
        return _item(data, _number(data, at, info)[1])
    if info in FLOATS:
        form = FLOATS[info]
        if at + form.size > len(data):
            raise ValueError("CBOR is cut short")
        return form.unpack_from(data, at)[0], at + form.size
    if info == OPEN:
        raise ValueError("CBOR ends where a value should be")
    return SIMPLE.get(info), _number(data, at, info)[1]


def packed(value):
    """A table of whole numbers, text and more of such tables, as Auctionator packs its prices."""
    if isinstance(value, dict):
        return _head(5, len(value)) + b"".join(packed(key) + packed(held) for key, held in value.items())
    if isinstance(value, str):
        text = value.encode()
        return _head(3, len(text)) + text
    return _head(0, value)


def _head(major, number):
    if number < min(INTEGERS):
        return bytes([major << 5 | number])
    info, size = next((info, size) for info, size in INTEGERS.items() if number < 256 ** size)
    return bytes([major << 5 | info]) + number.to_bytes(size, "big")
