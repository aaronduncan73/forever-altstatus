"""The tool that turns what players sent into the quest times that come with the program (invented players and times)."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from forever_app.quests import bundledtimes, questshare as qs
from forever_altstatus import messages
from tools import make_questtimes as tool

FARGODEEP, KOBOLDS, NONE = 62, 7, 987654        # two short quests of Elwynn Forest, and one that doesn't exist
WORDS = "Quest times for Forever Alt Status."


def sender(player):
    return "%x" % player * 32


def document(player, seconds=300, *, by="", quests=(FARGODEEP, KOBOLDS), reuse=True, month="2026-12"):
    """What one player sent: the same time for each quest, except that no two players' are ever quite the same."""
    records = [qs.Record(quest, ((8 + player, seconds + n),), month) for n, quest in enumerate(quests)]
    return qs.SWAP.pack(records, sender(player), by, reuse)


class Collected(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.sent, self.ledger, self.output = home / "sent", home / "accepted.json", home / "data/questtimes"
        self.sent.mkdir()

    def save(self, name, *docs):
        """As the text of a chat, or as a file where the name ends like one."""
        text = json.dumps(docs[0]) if name.endswith(".json") else "".join(
            "Somebody 19:04\n%s\nthanks!\n" % part for doc in docs for part in messages.write(doc, WORDS))
        (self.sent / name).write_text(text, encoding="utf-8")

    def run_tool(self, *args):
        """What it says."""
        with redirect_stdout(io.StringIO()) as said:
            tool.main([str(arg) for arg in args], self.ledger, self.output)
        return said.getvalue()

    def refused(self, *args):
        with redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit):
            tool.main([str(arg) for arg in args], self.ledger, self.output)
        return said.getvalue()

    def times(self):
        return bundledtimes.load.__wrapped__(self.output / "times.json")

    def three(self):
        self.save("chat.txt", document(1, 300, by="Bram"), document(2, 330))
        self.save("cora.quests.json", document(3, 420, by="Cora"))

    def test_nothing_changes_until_it_is_accepted(self):
        self.three()
        said = self.run_tool(self.sent)
        self.assertIn("Bram (11111111): 2 new", said)
        self.assertIn("Three players agree, so these come with the program: 2 quests", said)
        self.assertEqual((self.ledger.exists(), self.output.exists()), (False, False))

    def test_the_middle_one_of_three_players_ships_and_two_are_not_enough(self):
        self.three()
        (self.sent / "cora.quests.json").rename(self.sent / ".later")
        self.assertIn("Timed by two players so far: 2 quests", self.run_tool(self.sent, "--accept"))
        self.assertEqual((self.ledger.exists(), self.output.exists()), (True, False))
        (self.sent / ".later").rename(self.sent / "cora.quests.json")
        self.run_tool(self.sent, "--accept")
        self.assertEqual(self.times(), ({FARGODEEP: (330, 3), KOBOLDS: (331, 3)}, ("Bram", "Cora")))
        self.assertIn("CC-BY-4.0", (self.output / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("2 bundled quest times checked", self.run_tool("--check"))

    def test_the_same_recordings_build_the_same_files_byte_for_byte(self):
        self.three()
        self.run_tool(self.sent, "--accept")
        kept = [path.read_bytes() for path in (self.ledger, self.output / "times.json", self.output / "LICENSE")]
        self.assertIn("2 here already", self.run_tool(self.sent, "--accept"))           # twice
        self.assertEqual([path.read_bytes() for path in (self.ledger, self.output / "times.json", self.output / "LICENSE")], kept)
        for path in self.ledger, self.output / "times.json", self.output / "LICENSE", *self.sent.iterdir():
            path.unlink()
        for name, doc in (("a.txt", document(3, 420, by="Cora")), ("b.txt", document(1, 300, by="Bram")), ("c.txt", document(2, 330))):
            self.save(name, doc)
            self.run_tool(self.sent, "--accept")                                        # one after another, in another order
        self.assertEqual([path.read_bytes() for path in (self.ledger, self.output / "times.json", self.output / "LICENSE")], kept)
        self.assertNotIn(b"\r", b"".join(kept))

    def test_only_what_may_be_passed_on(self):
        self.three()
        self.save("cora.quests.json", document(3, 420, by="Cora", reuse=False))
        self.assertIn("Cora (33333333): 2 left out as not free to share on", self.run_tool(self.sent, "--accept"))
        self.assertFalse(self.output.exists())
        self.assertNotIn("Cora", self.ledger.read_text(encoding="utf-8"))

    def test_what_cannot_be_right_is_left_out(self):
        self.save("chat.txt", document(1, 300, quests=(NONE, FARGODEEP)), document(2, 5 * 3600, quests=(FARGODEEP,)))
        low = document(3, 300, quests=(FARGODEEP,))
        low["quests"][0]["times"][0][0] = 1
        self.save("low.txt", low)
        said = self.run_tool(self.sent, "--accept")
        for words in ("1 new, 1 left out for a quest nobody knows", "1 left out for an unusual time", "1 left out for too low a level"):
            self.assertIn(words, said)
        self.assertEqual([record.sender for record in tool.load(self.ledger)], [sender(1)])

    def test_a_newer_text_replaces_the_older_one(self):
        self.three()
        self.run_tool(self.sent, "--accept")
        for path in self.sent.iterdir():
            path.unlink()
        self.save("again.txt", document(1, 500, by="Bram", month="2027-01"), document(2, 9, month="2026-11"))
        said = self.run_tool(self.sent, "--accept")
        self.assertIn("Bram (11111111): 2 newer than before", said)
        self.assertIn("A player (22222222): 2 older than what is here", said)
        self.assertEqual(self.times().quests[FARGODEEP], (420, 3))

    def test_the_parts_of_a_text_may_be_in_several_files(self):
        zones = tool.gearplan.ZoneXP("no game", tool.questdata.BundledDB())
        zones.quests()
        quests = sorted(zones.records)[:900]
        long = document(1, 300, quests=quests)
        long["quests"] = [{**row, "times": [[60 - n % 7, 300 + n * 7919 % 400] for n in range(at % 5, at % 5 + 6)]} for at, row in enumerate(long["quests"])]
        parts = messages.write(long, WORDS)
        self.assertGreater(len(parts), 2)
        for n, part in enumerate(parts):
            (self.sent / ("%d.txt" % (9 - n))).write_text(part, encoding="utf-8")
        self.assertIn("A player (11111111): ", self.run_tool(self.sent))
        (self.sent / "9.txt").unlink()
        said = self.run_tool(self.sent)
        self.assertNotIn("A player", said)
        self.assertIn("Part 1 of %d is still missing." % len(parts), said)

    def test_files_that_are_something_else(self):
        self.three()
        (self.sent / "picture.png").write_bytes(bytes(range(256)))
        (self.sent / "cut.txt").write_text(messages.write(document(5), WORDS)[0][:150], encoding="utf-8")
        said = self.run_tool(self.sent, "--accept")
        self.assertIn("picture.png: This isn't a file of quest times.", said)
        self.assertIn("cut.txt: The text is cut off.", said)
        self.assertEqual(len(self.times().quests), 2)

    def test_forgetting_a_player(self):
        self.three()
        self.run_tool(self.sent, "--accept")
        self.assertIn("Bram (11111111): 2 quests", self.run_tool("--list"))
        self.assertIn("No players have a number", self.refused("--forget", "f"))
        self.assertIn("3 players have a number", self.refused("--forget", ""))
        self.assertIn("0 of 2 quests", self.run_tool("--forget", "11111111"))
        self.assertEqual((self.output.exists(), {record.by for record in tool.load(self.ledger)}), (False, {"", "Cora"}))
        self.run_tool("--forget", sender(2), sender(3))
        self.assertEqual((self.ledger.exists(), self.run_tool("--list")), (False, "Nobody yet.\n"))

    def test_the_check_sees_a_file_that_was_changed_by_hand(self):
        self.assertIn("0 bundled quest times checked", self.run_tool("--check"))
        self.three()
        self.run_tool(self.sent, "--accept")
        path = self.output / "times.json"
        path.write_bytes(path.read_bytes().replace(b"330", b"331"))
        self.assertIn("differ from the accepted ones", self.refused("--check"))
        self.refused(self.sent / "nowhere")


class Shipped(unittest.TestCase):
    def test_what_is_in_the_repository_matches(self):
        with redirect_stdout(io.StringIO()) as said:
            tool.main(["--check"])
        self.assertIn("bundled quest times checked", said.getvalue())


if __name__ == "__main__":
    unittest.main()
