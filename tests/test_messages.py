"""What players send each other as text for a chat: in parts that fit a message, and back again."""
import base64
import hashlib
import random
import unittest
import zlib

from forever_altstatus import messages

WORDS = "Quest times for Forever Alt Status."


def document(seed=1, rows=1500):
    """One that hardly gets smaller when it is packed."""
    chance = random.Random(seed)
    return {"by": "Zoë", "rows": [chance.randrange(10**6) for _ in range(rows)]}


def message(packed, part=1, parts=1):
    """A whole message around bytes that `write` would never pack."""
    return "[FAS %d/%d %s %s]" % (part, parts, hashlib.sha256(packed).hexdigest()[:10], base64.b64encode(packed).decode())


class Messages(unittest.TestCase):
    def setUp(self):
        self.inbox = messages.Inbox("a text of quest times")

    def take(self, *texts):
        return self.inbox.take("\n".join(texts))

    def test_each_fits_a_message_and_says_what_it_is(self):
        parts = messages.write(document(), WORDS)
        self.assertGreater(len(parts), 3)
        for n, part in enumerate(parts, 1):
            self.assertLessEqual(len(part), 1900)
            words, text = part.split("\n")
            self.assertEqual(words, f"{WORDS} (part {n} of {len(parts)})")
            self.assertRegex(text, r"^\[FAS \d+/\d+ [0-9a-f]{10} [A-Za-z0-9+/=]+\]$")       # nothing that a chat makes bold or a smiley
        small, = messages.write({"rows": [1]}, WORDS)
        self.assertTrue(small.startswith(WORDS + "\n[FAS 1/1 "))

    def test_back_in_any_order_with_the_rest_of_the_chat_in_between(self):
        doc = document()
        parts = messages.write(doc, WORDS)
        random.Random(3).shuffle(parts)
        chat = [f"Bram — Today at 19:0{n}\n{part}\nthanks! [nice]\n" for n, part in enumerate(parts)]
        self.assertTrue(messages.holds("".join(chat)))
        self.assertEqual(self.take(*chat), ([doc], []))
        self.assertEqual(self.inbox.missing, [])

    def test_a_chat_that_breaks_long_words(self):
        doc = document()
        parts = [part[:700] + "\u200b\r\n  " + part[700:] for part in messages.write(doc, WORDS)]
        self.assertEqual(self.take(*parts), ([doc], []))

    def test_one_part_at_a_time_and_two_players_at_once(self):
        one, other = document(1), document(2)
        first, second = messages.write(one, WORDS), messages.write(other, WORDS)
        self.assertEqual(self.take(first[0], *second[:-1]), ([], []))
        last = len(first)
        self.assertEqual(self.inbox.missing, [
            "Parts %s and %d of %d are still missing." % (", ".join(map(str, range(2, last))), last, last),
            f"Part {len(second)} of {len(second)} is still missing."])
        self.assertEqual(self.take(second[-1], first[0]), ([other], []))
        self.assertEqual(self.take(*first[1:]), ([one], []))
        self.assertEqual(self.inbox.missing, [])

    def test_damaged_or_cut_off(self):
        whole, = messages.write({"rows": list(range(50))}, WORDS)
        middle = len(whole) - 30
        other = "A" if whole[middle] != "A" else "B"
        for text, words in (
                (whole[:middle] + other + whole[middle + 1:], "damaged"), (whole[:middle], "cut off"),
                (whole[:middle] + "[" + whole[middle:], "cut off"), (whole.replace("[FAS 1/1 ", "[FAS 1/1 0"), "cut off"),
                (whole.replace("1/1", "2/1"), "damaged"), (whole.replace("1/1", "0/1"), "damaged"), (whole.replace("1/1", "1/0"), "damaged"),
                ("[FAS 1/1 0123456789 AAAA]", "damaged"), ("[FAS 1/1 0123456789 é]", "damaged")):
            with self.subTest(words=words, text=text[-60:]):
                docs, wrong = self.take(text)
                self.assertEqual((docs, len(wrong), self.inbox.missing), ([], 1, []))
                self.assertIn(words, wrong[0])
        two = messages.write(document(), WORDS)
        self.assertIn("Part 2 of", self.take(two[1][:900])[1][0])

    def test_one_that_is_right_comes_through_beside_a_wrong_one(self):
        good, = messages.write({"rows": [1]}, WORDS)
        bad, = messages.write({"rows": [2]}, WORDS)
        self.assertEqual(self.take(bad[:-9] + bad[-8:], good), ([{"rows": [1]}], ["The text is damaged. Copy every part of it again."]))

    def test_too_long(self):
        with self.assertRaisesRegex(ValueError, "file"):
            messages.write(document(rows=60_000), WORDS)
        for size in (messages.LIMIT + 1, messages.LIMIT * 40):       # a few kilobytes that unpack to more than any document
            with self.subTest(size=size):
                docs, wrong = self.take(message(zlib.compress(b" " * size, 9)))
                self.assertEqual((docs, len(wrong)), ([], 1))
        with self.assertRaisesRegex(ValueError, "too large"):
            messages.parse(b"[" + b" " * messages.LIMIT + b"]", "a file")

    def test_what_is_no_document(self):
        for data in (b"", b"hello", b"{", b"\xff\xfe", b'{"a": 1, "a": 2}', b'{"a": NaN}', b"[" * 100_000, b"9" * 5000, b'{"a": Infinity}'):
            with self.subTest(data=data[:20]):
                with self.assertRaisesRegex(ValueError, "^This isn't a file of quest times.$"):
                    messages.parse(data, "a file of quest times")
                self.assertEqual(self.take(message(zlib.compress(data))), ([], ["This isn't a text of quest times."]))
        self.assertEqual(self.take(message(b"not packed at all"), message(zlib.compress(b"{}") + b"more")),
                         ([], ["The text is damaged. Copy every part of it again."] * 2))
        self.assertEqual(messages.parse(b'\xef\xbb\xbf{"a": 1}', "a file"), {"a": 1})        # as Notepad saves it

    def test_nothing_in_it(self):
        self.assertFalse(messages.holds("Anyone for Deadmines? [LFG] FAS 1/1"))
        self.assertEqual(self.take("Anyone for Deadmines? [LFG]"), ([], []))


if __name__ == "__main__":
    unittest.main()
