"""Read local WoW Forever CASC files by FileDataID. No downloads or keys.

Only the tested v7 local indices, EN v1, MFST v2 and plain/zlib BLTE chunks
are supported. A missing or unsupported object raises OSError or ValueError.
"""
from array import array
from bisect import bisect_right
from hashlib import md5
from itertools import accumulate
from pathlib import Path
import re
import struct
import zlib


def installation(folder):
    """Return (WoW root, active build key, text locale) for _forever_."""
    game = Path(folder)
    if game.name.lower() == "_forever_":
        game = game.parent
    lines = (game / ".build.info").read_text("utf-8-sig").splitlines()
    fields = [s.split("!")[0] for s in lines[0].split("|")]
    for line in lines[1:]:
        row = dict(zip(fields, line.split("|")))
        if row.get("Product") == "wowf" and row.get("Active") == "1":
            key = row["Build Key"].lower()
            if not re.fullmatch("[a-f0-9]{32}", key):
                break
            language = re.search(r"([a-z]{2}[A-Z]{2}) text", row.get("Tags", ""))
            return game, key, language[1] if language else "enUS"
    raise ValueError("No active Forever build")


def exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Short CASC record")
    return data


def blte(stream, size, encoding=False):
    """Read a BLTE payload. For EN stop after its content-key pages."""
    if not 9 <= size <= 256 * 1024**2:
        raise ValueError("Invalid BLTE size")
    magic, length = struct.unpack(">4sI", exact(stream, 8))
    if magic != b"BLTE" or length > min(size, 1024**2):
        raise ValueError("Invalid BLTE header")
    chunks = [(size - 8, None, None)]
    if length:
        count = int.from_bytes(exact(stream, 4)[1:])
        if not count or length != 12 + count * 24:
            raise ValueError("Invalid BLTE chunk count")
        chunks = list(struct.iter_unpack(">II16s", exact(stream, length - 12)))
        if sum(c[0] for c in chunks) != size - length:
            raise ValueError("Invalid BLTE chunk lengths")
    result = bytearray()
    for packed, expected, digest in chunks:
        # The large uncompressed EN page block can be read straight into
        # the final buffer. Avoid a second, temporary 80 MiB copy.
        if encoding and packed > 1024**2 and expected == packed - 1 and digest:
            mode = exact(stream, 1)
            if mode != b"N":
                raise ValueError("Unsupported large encoding block")
            offset = len(result)
            buffer = bytearray(offset + expected)
            buffer[:offset] = result
            result = buffer
            if stream.readinto(memoryview(result)[offset:]) != expected:
                raise ValueError("Short encoding pages")
            check = md5(mode)
            check.update(memoryview(result)[offset:])
            if check.digest() != digest:
                raise ValueError("Damaged encoding pages")
            if len(result) >= page_layout(result)[2]:
                break
            continue
        block = exact(stream, packed)
        if digest and md5(block).digest() != digest:
            raise ValueError("Damaged BLTE block")
        if block[:1] == b"N":
            data = memoryview(block)[1:]
        elif block[:1] == b"Z":
            data = zlib.decompress(block[1:])
        else:
            raise ValueError("Encrypted or unsupported BLTE chunk")
        if expected is not None and len(data) != expected:
            raise ValueError("Invalid decoded length")
        if len(result) + len(data) > 256 * 1024**2:
            raise ValueError("Oversized BLTE result")
        result.extend(data)
        if encoding and len(result) >= 22 and len(result) >= page_layout(result)[2]:
            break
    return result


def page_layout(header):
    if header[:5] != b"EN\x01\x10\x10":
        raise ValueError("Unsupported encoding table")
    size, _, count, _, _, strings = struct.unpack_from(">HHIIBI", header, 5)
    if size != 4 or not count:
        raise ValueError("Unsupported encoding pages")
    first = 22 + strings
    start = first + 32 * count
    return first, start, start + count * 4096


def root_groups(root, language):
    """MFST v2 stores ID deltas, then content keys, then optional name hashes."""
    magic, offset, version, total = struct.unpack_from("<4sIII", root)
    if magic != b"TSFM" or version != 2 or offset != 24:
        raise ValueError("Unsupported Forever root")
    locale = {"enUS": 2, "koKR": 4, "frFR": 16, "deDE": 32, "zhCN": 64,
              "esES": 128, "zhTW": 256, "enGB": 512, "esMX": 4096,
              "ruRU": 8192, "ptBR": 16384, "itIT": 32768}.get(language, 2)
    groups = []
    while offset < len(root):
        count, mask, _, flags, _ = struct.unpack_from("<IIIIB", root, offset)
        offset += 17
        if mask & (locale | 2) and not flags & 0x80000000:
            groups.append((bool(mask & locale), offset, count))
        offset += count * (20 if flags & 0x10000000 else 28)
        total -= count
    if offset != len(root) or total:
        raise ValueError("Incomplete root table")
    return sorted(groups, reverse=True)


class Storage:
    """Short-lived index for the map worker. Keep just the required keys afterwards."""

    def __init__(self, install):
        game, key, language = install
        self.directory = game / "Data/data"
        self.indices = {}
        self.keys = {}
        self.locations = None
        config = game / "Data/config" / key[:2] / key[2:4] / key
        fields = dict(line.split(" = ", 1) for line in config.read_text().splitlines() if " = " in line)
        self.encoding = self._read(bytes.fromhex(fields["encoding"].split()[1]), encoding=True)
        first, self.start, end = page_layout(self.encoding)
        if len(self.encoding) < end:
            raise ValueError("Short encoding table")
        self.pages = [self.encoding[i:i+16] for i in range(first, self.start, 32)]
        root_key = bytes.fromhex(fields["root"].split()[0])
        self.root = self._content(root_key)
        self.groups = root_groups(self.root, language)

    def _locate(self, key):
        bucket = 0
        for byte in key[:9]:
            bucket ^= byte
        bucket = (bucket ^ (bucket >> 4)) & 15
        if bucket not in self.indices:
            path = max(self.directory.glob("%02x*.idx" % bucket), default=None)
            if not path:
                raise FileNotFoundError("Missing CASC index")
            index = path.read_bytes()
            length = struct.unpack_from("<I", index, 32)[0]
            if (index[8:16] != bytes((7, 0, bucket, 0, 4, 5, 9, 30))
                    or length % 18 or length + 40 > len(index)):
                raise ValueError("Unsupported CASC index")
            self.indices[bucket] = index
        index = self.indices[bucket]
        prefix = key[:9]
        low, high = 0, struct.unpack_from("<I", index, 32)[0] // 18
        while low < high:
            mid = (low + high) // 2
            pos = 40 + 18 * mid
            if index[pos:pos+9] < prefix:
                low = mid + 1
            else:
                high = mid
        pos = 40 + 18 * low
        if index[pos:pos+9] != prefix:
            raise FileNotFoundError("File is not installed locally")
        address = int.from_bytes(index[pos+9:pos+14], "big")
        size = struct.unpack_from("<I", index, pos+14)[0]
        return address, size, prefix

    def _read(self, key, encoding=False):
        return self._payload(self._locate(key), encoding)

    def _payload(self, location, encoding=False):
        address, size, prefix = location
        with (self.directory / ("data.%03d" % (address >> 30))).open("rb") as stream:
            stream.seek(address & 0x3fffffff)
            header = exact(stream, 30)
            if header[15:6:-1] != prefix:
                raise ValueError("Stale CASC index")
            return blte(stream, size - 30, encoding)

    def _encoded(self, key):
        page = bisect_right(self.pages, key) - 1
        start = self.start + page * 4096
        i = self.encoding.find(key, start, start + 4096)
        if page < 0 or i < start + 6:
            raise FileNotFoundError("Content key absent")
        return bytes(self.encoding[i+16:i+32])

    def _content(self, key):
        payload = self._read(self._encoded(key))
        if md5(payload).digest() != key:
            raise ValueError("CASC content hash mismatch")
        return payload

    def select(self, ids):
        """Resolve a batch together, without building a dictionary of millions of files."""
        wanted = sorted(set(ids) - self.keys.keys())
        for _, offset, count in self.groups:
            if not count or not wanted:
                continue
            end = offset + count * 4
            deltas = memoryview(self.root)[offset:end].cast("I")
            if deltas[0] > wanted[-1]:
                continue
            sums = array("I", accumulate(deltas))
            for file_id in wanted:
                if file_id < sums[0]:
                    continue
                if file_id > sums[-1] + count - 1:
                    break
                low, high = 0, count
                while low < high:
                    mid = (low + high) // 2
                    if sums[mid] + mid < file_id:
                        low = mid + 1
                    else:
                        high = mid
                if low < count and sums[low] + low == file_id:
                    pos = end + 16 * low
                    self.keys[file_id] = self.root[pos:pos+16]
            wanted = [i for i in wanted if i not in self.keys]

    def retain(self, ids):
        """Keep only locations for these assets. Release the large manifests."""
        self.select(ids)
        self.locations = {}
        for file_id, key in self.keys.items():
            try:
                self.locations[file_id] = self._locate(self._encoded(key))
            except FileNotFoundError:
                continue
        self.root = self.encoding = self.pages = None
        self.indices.clear()

    def read(self, file_id):
        if self.locations is not None:
            location = self.locations.get(file_id)
            if location is None:
                raise FileNotFoundError("Missing FileDataID %d" % file_id)
            payload = self._payload(location)
            if md5(payload).digest() != self.keys[file_id]:
                raise ValueError("Stale map data")
            return payload
        if file_id not in self.keys:
            self.select([file_id])
        if file_id not in self.keys:
            raise FileNotFoundError("Missing FileDataID %d" % file_id)
        return self._content(self.keys[file_id])
