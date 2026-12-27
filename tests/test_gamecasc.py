"""A two-file, synthetic CASC store. No game data or network required."""
from hashlib import md5
from io import BytesIO
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from forever_app.maps import gamecasc


def fake_game(game):
    key = "aa" * 16
    config = game / "Data/config/aa/aa"
    config.mkdir(parents=True)
    (game / ".build.info").write_text("Active!DEC:1|Product|Build Key\n1|wow|other\n1|wowf|" + key)
    folder = game / "Data/data"
    folder.mkdir()
    archive, buckets = bytearray(), {}
    entries = {}

    def store(content):
        payload = b"BLTE" + bytes(4) + b"Z" + zlib.compress(content)
        encoded = md5(payload).digest()
        bucket = 0
        for byte in encoded[:9]:
            bucket ^= byte
        bucket = (bucket ^ (bucket >> 4)) & 15
        record = encoded[::-1] + bytes(14) + payload
        buckets.setdefault(bucket, []).append(encoded[:9] + len(archive).to_bytes(5, "big")
                                               + struct.pack("<I", len(record)))
        archive.extend(record)
        digest = md5(content).digest()
        entries[digest] = encoded
        return digest

    keys = store(b"first") + store(b"second")
    root = store(struct.pack("<4s5I4IB2I", b"TSFM", 24, 2, 2, 0, 0, 2, 2, 0, 0x10000000, 0, 4, 2) + keys)
    page = b"".join(b"\x01" + bytes(5) + k + entries[k] for k in sorted(entries)).ljust(4096, b"\0")
    encoding = store(b"EN\x01\x10\x10" + struct.pack(">HHIIBI", 4, 4, 1, 0, 0, 0)
                     + min(entries) + md5(page).digest() + page)
    (config / key).write_text(f"root = {root.hex()}\nencoding = {encoding.hex()} {entries[encoding].hex()}")
    (folder / "data.000").write_bytes(archive)
    for bucket, records in buckets.items():
        header = bytes(8) + bytes((7, 0, bucket, 0, 4, 5, 9, 30)) + bytes(16)
        (folder / f"{bucket:02x}00000001.idx").write_bytes(
            header + struct.pack("<II", len(records) * 18, 0) + b"".join(sorted(records)))


class LocalStoreTests(unittest.TestCase):
    def test_file_ids_and_absent_file(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            fake_game(game)
            reader = gamecasc.Storage(gamecasc.installation(game / "_forever_"))
            reader.retain([4, 7])
            self.assertEqual(reader.read(4), b"first")
            self.assertEqual(reader.read(7), b"second")
            with self.assertRaises(FileNotFoundError):
                reader.read(8)

    def test_encrypted_and_truncated(self):
        for payload in (b"BLTE" + bytes(4) + b"E", b"BLTE" + bytes(3)):
            with self.assertRaises(ValueError):
                gamecasc.blte(BytesIO(payload), len(payload))

    def test_chunk_checksums(self):
        packet = b"Nhello"
        header = struct.pack(">4s5I", b"BLTE", 36, 0x0f000001, 6, 5, 0)[:-4]
        stream = header + md5(packet).digest() + packet
        self.assertEqual(gamecasc.blte(BytesIO(stream), len(stream)), b"hello")
        with self.assertRaises(ValueError):
            gamecasc.blte(BytesIO(stream[:-1] + b"x"), len(stream))
