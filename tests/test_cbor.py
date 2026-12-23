"""The CBOR that QuestieDB and Auctionator save."""
import unittest

from forever_altstatus.saved import cbor


class CborTests(unittest.TestCase):
    def test_values(self):
        for text, value in (("00", 0), ("17", 23), ("1818", 24), ("190100", 256), ("1a00010000", 65536),
                            ("1b0000000100000000", 1 << 32), ("20", -1), ("3863", -100), ("f4", False), ("f5", True),
                            ("f6", None), ("f7", None), ("f93e00", 1.5), ("fa3fc00000", 1.5),
                            ("fb3ff8000000000000", 1.5), ("63616263", "abc"), ("43616263", "abc"), ("c11a00010000", 65536),
                            ("83010203", [1, 2, 3]), ("9f0102ff", [1, 2]), ("7f61616162ff", "ab"),
                            ("a2616101416219012c", {"a": 1, "b": 300}), ("bf6161820102ff", {"a": [1, 2]})):
            with self.subTest(text):
                self.assertEqual(cbor.loads(bytes.fromhex(text)), value)

    def test_tables_follow_each_other(self):
        self.assertEqual(cbor.tables(bytes.fromhex("a1616101 05 a2616102616203")), {"a": 2, "b": 3})

    def test_cut_short_is_an_error_not_a_shorter_answer(self):
        whole = bytes.fromhex("a3616101 6162 83 1903e8 63616263 fb3ff8000000000000 616319ffff")
        self.assertEqual(cbor.loads(whole), {"a": 1, "b": [1000, "abc", 1.5], "c": 65535})
        for end in range(len(whole)):
            with self.subTest(end), self.assertRaises((ValueError, IndexError)):
                cbor.loads(whole[:end])
