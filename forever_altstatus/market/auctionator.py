"""Auctionator's Lua strings and CBOR blocks. No launcher or UI dependencies."""
import re


class Cbor:
    """Just enough CBOR to read Auctionator's blobs."""

    def __init__(self, data):
        self.d, self.i = data, 0

    def byte(self):
        b = self.d[self.i]
        self.i += 1
        return b

    def take(self, n):
        s = self.d[self.i:self.i + n]
        self.i += n
        return s

    def uint(self, info):
        if info < 24:
            return info
        if info == 24:
            return self.byte()
        if info in (25, 26, 27):
            n = {25: 2, 26: 4, 27: 8}[info]
            return int.from_bytes(self.take(n), "big")
        if info == 31:
            return None                      # indefinite length
        raise ValueError("bad length info %d at %d" % (info, self.i))

    def item(self):
        b = self.d[self.i]
        self.i += 1
        major, info = b >> 5, b & 0x1F
        if major == 0:
            return info if info < 24 else self.uint(info)
        if major == 1:
            return -1 - self.uint(info)
        if major in (2, 3):
            n = self.uint(info)
            if n is None:                    # indefinite: chunks until break
                parts = []
                while self.d[self.i] != 0xFF:
                    parts.append(self.item())
                self.i += 1
                return ("" if major == 3 else b"").join(parts)
            raw = self.take(n)
            return raw.decode("utf-8", "replace") if major == 3 else raw
        if major in (4, 5):
            return self.collection(major, self.uint(info))
        if major == 6:
            self.uint(info)                  # tag: ignore, read the payload
            return self.item()
        return self.simple(info)  # major 7

    def simple(self, info):
        if info == 20:
            return False
        if info == 21:
            return True
        if info in (22, 23):
            return None
        if info == 25:
            return self.float16()
        if info == 26:
            import struct
            return struct.unpack(">f", self.take(4))[0]
        if info == 27:
            import struct
            return struct.unpack(">d", self.take(8))[0]
        if info == 31:
            raise StopIteration
        return self.uint(info)

    def collection(self, major, n):
        if major == 4:
            if n is not None:
                return [self.item() for _ in range(n)]
            values = []
            while self.d[self.i] != 0xFF:
                values.append(self.item())
            self.i += 1
            return values
        out = {}
        if n is None:
            while self.d[self.i] != 0xFF:
                key = self.map_key()
                out[key] = self.item()
            self.i += 1
            return out
        for _ in range(n):
            key = self.map_key()
            out[key] = self.item()
        return out

    def float16(self):
        import struct
        return struct.unpack(">e", self.take(2))[0]

    def map_key(self):
        header = self.d[self.i]
        if 0x40 <= header <= 0x57:
            self.i += 1
            return self.take(header - 0x40).decode("utf-8", "replace")
        return self.key(self.item())

    @staticmethod
    def key(k):
        return k.decode("utf-8", "replace") if isinstance(k, bytes) else k

    def all(self):
        out = {}
        while self.i < len(self.d):
            v = self.item()
            if isinstance(v, dict):
                out.update(v)
        return out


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
    end = text.find("\n}", start)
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


def decode(path, report):
    realms = read_strings(path)
    out = {}
    for realm, parts in realms.items():
        merged = {}
        for blob in parts:
            try:
                merged.update(Cbor(blob).all())
            except Exception as exc:                      # noqa: BLE001
                report("  (skipped a damaged block in %s: %s)" % (realm, exc))
        out[realm] = merged
    return out
