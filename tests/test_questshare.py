"""Quest times swapped with other players: what leaves, what comes in, and what they add up to (invented quests)."""
from functools import partial
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from forever_app.maps import journeyshare
from forever_app.program import errlog
from forever_app.quests import bundledtimes, questshare as qs
from forever_app.saved import swaps
from forever_altstatus import messages
from forever_altstatus.quests.effort import Others
from forever_altstatus.quests.experience import Took

BRAM, CORA, DORA = "a" * 32, "b" * 32, "c" * 32
WHEN = 1_797_930_000            # in December 2026
# quest: (the level it can be taken at, the minutes its work should take, or None where nobody knows)
QUESTS = {1: (10, 5), 2: (20, 30), 3: (10, None)}


def zones():
    """As much of the quest data as this needs."""
    def info(quest):
        return {"req": QUESTS[quest][0]} if quest in QUESTS else None

    def work(quest, _side):
        return QUESTS[quest][1] and SimpleNamespace(minutes=QUESTS[quest][1])
    return SimpleNamespace(info=info, db=SimpleNamespace(other_faction=lambda _quest, _horde: False, work=work))


def record(quest=1, times=((12, 300),), sender=BRAM, by="Bram", month="2026-12", reuse=True):
    return qs.Record(quest, tuple(times), month, sender, by, reuse)


def pace(**quests):
    return {"quests": {int(quest[1:]): took for quest, took in quests.items()}}


class Home(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        moved = patch.object(qs.SWAP, "path", self.home / qs.SWAP.file)
        moved.start()
        self.addCleanup(moved.stop)

    def states(self, *records, own=None):
        return [state for _, state in qs.SWAP.offers(records, partial(qs.against, zones(), pace=own))]


class Text(Home):
    def test_only_the_quest_the_level_and_the_seconds_leave(self):
        found = qs.mine(pace(q1=[Took(90.4, 12, WHEN), Took(.2, 11, WHEN - 90 * 86400)], q2=[Took(50, None, WHEN)], q3=[Took(7 * 3600, 20, WHEN)]))
        self.assertEqual(found, [qs.Record(1, ((11, 1), (12, 90)), "2026-12")])         # the others have no level, or took too long
        doc = qs.SWAP.pack(found, BRAM, "", False)
        self.assertEqual(doc, {"format": "forever-altstatus.quest-times", "version": 1, "sender": BRAM, "by": "", "licence": "",
                               "quests": [{"quest": 1, "times": [[11, 1], [12, 90]], "month": "2026-12"}]})

    def test_the_last_fifty_times(self):
        found, = qs.mine(pace(q1=[Took(n, 12, WHEN) for n in range(1, 61)]))
        self.assertEqual((found.count, found.times[0]), (50, (12, 11)))

    def test_there_and_back_as_text_and_as_a_file(self):
        doc = qs.SWAP.pack([record(), record(2, ((25, 1500), (21, 2000)))], BRAM, "Bram", True)
        journeyshare.write(self.home / "x.quests.json", doc)
        (self.home / "x.txt").write_text("Bram 19:04\n" + "\n".join(messages.write(doc, "Quest times")), encoding="utf-8")
        for name in "x.quests.json", "x.txt":
            with self.subTest(name=name):
                self.assertEqual(qs.SWAP.read(self.home / name), [record(), record(2, ((25, 1500), (21, 2000)))])

    def test_a_file_that_lacks_a_part(self):
        many = qs.SWAP.pack([record(n, ((n % 60 + 1, n * 37 % 9000 + 1), (n * 7 % 60 + 1, n * 911 % 20000 + 1))) for n in range(1, 900)], BRAM, "", True)
        parts = messages.write(many, "Quest times")
        self.assertGreater(len(parts), 2)
        (self.home / "x.txt").write_text(parts[0] + parts[2], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Part 2 of|Parts 2"):
            qs.SWAP.read(self.home / "x.txt")

    def test_anything_unexpected_is_refused(self):
        good = qs.SWAP.pack([record()], BRAM, "Bram", True)
        row = good["quests"][0]
        for change in (dict(format="forever-altstatus.flight-times"), dict(version=2), dict(version=True), dict(who="Ada"), dict(sender="Ada"),
                       dict(by=5), dict(by="a\nb"), dict(by="x" * 200), dict(licence="mine"), dict(quests=[]), dict(quests=[row, row]), dict(quests=row),
                       *(dict(quests=[{**row, **bad}]) for bad in (
                           dict(quest=0), dict(quest="1"), dict(quest=True), dict(quest=10**7), dict(times=[]), dict(times=[[12]]), dict(times=[[12, 300, 1]]),
                           dict(times=[[0, 300]]), dict(times=[[61, 300]]), dict(times=[[12, 0]]), dict(times=[[12, 6 * 3600 + 1]]), dict(times=[[12, 1.5]]),
                           dict(times=[["12", 300]]), dict(times=[[12, 300]] * 51), dict(times={"12": 300}), dict(month="2026-13"), dict(month=None),
                           dict(who="Ada")))):
            with self.subTest(change=str(change)[:90]):
                with self.assertRaises(ValueError):
                    qs.SWAP.unpack({**good, **change})
                text, = messages.write({**good, **change}, "x")
                records, wrong = qs.SWAP.bring(text.encode())
                self.assertEqual((records, len(wrong)), ([], 1))
        for doc in ([], None, 5, {}, "x", [good]):
            with self.assertRaisesRegex(ValueError, "file of quest times"):
                qs.SWAP.unpack(doc)
        with self.assertRaisesRegex(ValueError, "Tick"):
            qs.SWAP.pack([], BRAM, "", False)


class Kept(Home):
    def test_the_same_text_twice_changes_nothing_and_a_newer_one_replaces(self):
        self.assertEqual(self.states(record()), [swaps.NEW])
        qs.SWAP.add([record()])
        first = qs.SWAP.path.read_bytes()
        self.assertEqual(self.states(record()), [swaps.SAME])
        qs.SWAP.add([record()])
        self.assertEqual(qs.SWAP.path.read_bytes(), first)
        more = record(times=((14, 200), (12, 300)))
        self.assertEqual(self.states(record(), more, record()), [swaps.NEWER])          # both in one import: only the newer one is offered
        qs.SWAP.add([more])
        self.assertEqual((qs.SWAP.load()[1], self.states(record())), ((more,), [swaps.OLDER]))
        self.assertEqual(self.states(record(sender=CORA)), [swaps.NEW])                 # another player with the very same time
        qs.SWAP.remove({more.key})
        self.assertEqual(qs.SWAP.load()[1], ())

    def test_what_isnt_ticked_and_why(self):
        for given, state in ((record(9), qs.UNKNOWN), (record(times=((9, 300),)), qs.TOO_LOW),
                             (record(times=((12, 2401),)), qs.ODD),             # the work of 5 minutes: 40 are still possible
                             (record(times=((12, 2400),)), swaps.NEW),
                             (record(times=((12, 1),)), swaps.NEW),             # so short a quest can go by in a second
                             (record(2, ((22, 59),)), qs.ODD), (record(2, ((22, 60),)), swaps.NEW),
                             (record(3, ((12, 1200),)), swaps.NEW), (record(3, ((12, 1201),)), qs.ODD)):
            with self.subTest(given=given):
                self.assertEqual(self.states(given), [state])
        self.assertEqual([qs.SWAP.can_take(state) for state in (swaps.NEW, swaps.OLDER, qs.ODD, qs.TOO_LOW, swaps.SAME, qs.UNKNOWN)],
                         [True, True, True, True, False, False])

    def test_your_own(self):
        with self.assertRaisesRegex(ValueError, "yourself"):
            self.states(record(sender=qs.SWAP.sender()))
        own = pace(q1=[Took(299.6, 12, WHEN), Took(80, 13, WHEN)])
        self.assertEqual(self.states(record(), record(2, ((22, 900),)), own=own), [swaps.SAME, swaps.NEW])     # from your other computer

    def test_the_number_stays(self):
        me = qs.SWAP.sender()
        qs.SWAP.add([record()])
        qs.SWAP.remove({record().key})
        self.assertRegex(me, "^[0-9a-f]{32}$")
        self.assertEqual(qs.SWAP.sender(), me)

    def test_a_damaged_file_is_never_written_over(self):
        qs.SWAP.path.write_text("{")
        for change in (partial(qs.SWAP.add, [record()]), qs.SWAP.sender, partial(qs.SWAP.remove, set())):
            with self.assertRaises(ValueError):
                change()
        self.assertEqual(qs.SWAP.path.read_text(), "{")


class Together(Home):
    def test_each_player_counts_once(self):
        """With the middle one of their times, and the same characters read by two computers are one player."""
        bram = record(times=((12, 100), (13, 200), (14, 900)))
        self.assertEqual(qs.together([bram]), {1: Others(200, 1)})
        self.assertEqual(qs.together([bram, record(times=((12, 100), (13, 200)), sender=CORA)]), {1: Others(200, 1)})
        self.assertEqual(qs.together([bram, record(times=((12, 400),), sender=CORA), record(2, ((22, 7),), sender=CORA)]), {1: Others(300, 2), 2: Others(7, 1)})

    def test_three_have_to_agree_before_a_time_comes_with_the_program(self):
        for seconds, found in (((100, 200), {}), ((100, 100, 110), Others(100, 3)), ((100, 200, 400), Others(200, 3)), ((100, 200, 401), {}),
                               ((9, 100, 110, 120, 900), Others(110, 5)), ((9, 10, 100, 110, 120, 900), {}), ((1, 1, 1, 800, 900, 999), {})):
            with self.subTest(seconds=seconds):
                players = [record(times=((12 + n, secs),), sender="%032x" % n) for n, secs in enumerate(seconds)]
                self.assertEqual(qs.agreed(players), {1: found} if found else {})

    def test_the_time_that_rests_on_more_players_counts(self):
        shipped = bundledtimes.Bundled({1: Others(500, 3), 2: Others(900, 4)}, ("Dora",))
        qs.SWAP.add([record(times=((12 + n, 300),), sender=sender) for n, sender in enumerate((BRAM, CORA, DORA))] + [record(2, ((22, 600),))])
        with patch.object(bundledtimes, "load", return_value=shipped):
            self.assertEqual(qs.others(), {1: Others(300, 3), 2: Others(900, 4)})
            qs.SWAP.path.write_text("{")
            with patch.object(errlog, "note") as noted:
                self.assertEqual(qs.others(), shipped.quests)           # a damaged file never stops the plans
            noted.assert_called_once()

    def test_the_file_that_comes_with_the_program(self):
        path = self.home / "times.json"
        good = {"format": bundledtimes.FORMAT, "licence": "CC-BY-4.0", "by": ["Bram"], "quests": {"5": [300, 3]}}
        path.write_text(json.dumps(good))
        self.assertEqual(bundledtimes.load.__wrapped__(path), ({5: Others(300, 3)}, ("Bram",)))
        self.assertEqual(bundledtimes.load.__wrapped__(self.home / "none.json"), ({}, ()))
        for change in (dict(format="x"), dict(licence=""), dict(by=[5]), dict(quests={"5": [300, 2]}), dict(quests={"5": [0, 3]}), dict(quests={"x": [300, 3]}),
                       dict(quests={"5": 300}), dict(quests=[]), dict(who="Ada")):
            path.write_text(json.dumps({**good, **change}))
            with self.subTest(change=change), patch.object(errlog, "note") as noted:
                self.assertEqual(bundledtimes.load.__wrapped__(path), ({}, ()))
                noted.assert_called_once()


if __name__ == "__main__":
    unittest.main()
