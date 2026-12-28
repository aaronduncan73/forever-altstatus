"""Auctionator's Lua strings and CBOR blocks. No launcher or UI dependencies."""
import re

from ..saved import cbor


# ------------------------------------------------- saved-variable reading

LUA_ESCAPES = {"a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11,
               "\\": 92, '"': 34, "'": 39}


def unescape(text):
    """A Lua string literal's body -> bytes."""
    out = bytearray()
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c != "\\":
            # Copy the whole run up to the next escape at once.
            end = text.find("\\", i)
            if end < 0:
                end = n
            out.extend(text[i:end].encode("latin-1"))
            i = end
            continue
        i += 1
        c = text[i]
        if c.isdigit():                      # \ddd, up to three digits
            j = i
            while j < n and j - i < 3 and text[j].isdigit():
                j += 1
            out.append(int(text[i:j]) & 0xFF)
            i = j
        elif c == "x":                       # \xHH (rare, but cheap to support)
            out.append(int(text[i + 1:i + 3], 16))
            i += 3
        elif c in LUA_ESCAPES:
            out.append(LUA_ESCAPES[c])
            i += 1
        elif c == "\n":
            out.append(10)
            i += 1
        else:
            out.extend(c.encode("latin-1"))
            i += 1
    return bytes(out)


def read_strings(path):
    """Every Lua string literal inside AUCTIONATOR_PRICE_DATABASE, by realm."""
    # latin-1 maps every byte to one character, so the binary blobs survive
    # the round trip; CBOR does its own UTF-8 decoding of the strings inside.
    with open(path, encoding="latin-1") as stream:
        text = stream.read()
    start = text.find("AUCTIONATOR_PRICE_DATABASE = {")
    if start < 0:
        if "AUCTIONATOR_" not in text:
            raise ValueError("Not an Auctionator file: %s" % path)
        return {}           # installed, with no scan yet
    end = (text + "\n").find("\n}\n", start)      # "}," closes one auction house. There is one for each side.
    if end < 0:
        raise ValueError("Auctionator's prices are cut short: %s" % path)
    block = text[start:end]

    realms, current = {}, None
    for line in block.split("\n"):
        header = re.match(r'\s*\["([^"]+)"\] = \{\s*$', line)
        if header:
            name = header.group(1)
            if name != "__dbversion":
                current = name
                realms.setdefault(current, [])
            continue
        if current is None:
            continue
        literal = re.match(r'\s*"(.*)",\s*$', line)
        if literal:
            realms[current].append(unescape(literal.group(1)))
    return {k: v for k, v in realms.items() if v}


# Most of a scan is gear with a random enchantment ("gr:<item>:<suffix>"), which nothing here has a price for. Building
# the history of all of it to drop it again took longer than the rest of the file, so such a record is matched whole:
# four fields of one letter, each a number, or a list or table of days with a number each.
_NUMBER = rb"(?:[\x00-\x17]|\x18.|\x19..|\x1a.{4}|\x1b.{8})"
_DAY = rb"(?:[\x43\x63][0-9]{3}|[\x44\x64][0-9]{4}|[\x45\x65][0-9]{5})"
_ENCHANTED = re.compile(rb"\xa4(?:[\x41\x61][a-z](?:%s|(?:[\x80\xa0-\xb7]|\xb8.|\xb9..)(?:%s%s)*+)){4}"
                        % (_NUMBER, _DAY, _NUMBER), re.DOTALL)


def past_enchanted(key, data, at):
    """For cbor.tables: where the record of a randomly enchanted item ends."""
    found = _ENCHANTED.match(data, at) if key[:3] == "gr:" else None
    return found and found.end()


def decode(path, report, *, strings=None, step=None):
    """{realm: {item: its record}}. `strings` when read_strings was asked before, `step` as for cbor.tables."""
    realms = read_strings(path) if strings is None else strings
    out = {}
    for realm, parts in realms.items():
        merged = {}
        for blob in parts:
            try:
                merged.update(cbor.tables(blob, step))
            except Exception as exc:                      # noqa: BLE001
                report("  (skipped a damaged block in %s: %s)" % (realm, exc))
        out[realm] = merged
    return out
