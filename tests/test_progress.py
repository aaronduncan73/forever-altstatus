"""What each character gained, from the records of their logouts."""
import datetime as dt
from pathlib import Path
import time
import unittest

from forever_app.characters import progressui
from forever_app.program import safefile
from forever_altstatus.saved import progress
from tests import realistic

NOON = int(dt.datetime(2026, 12, 20, 12).timestamp())
DAY = progress.DAY


def at(days, level=20, xp=0.0, gold=100, played=1000, **skills):
    return progress.State(int(NOON + days * DAY), level, xp, gold, played, skills)


class Records(unittest.TestCase):
    def test_the_last_of_a_day_stands_for_it_but_the_first_record_stays(self):
        states = []
        for one in (at(0), at(.1, gold=150), at(.2, gold=170), at(1, gold=200), at(1.1, gold=220)):
            states = progress.added(states, one)
        self.assertEqual([s.gold for s in states], [100, 170, 220])
        self.assertIs(progress.added(states, at(2, gold=220)), states)          # nothing happened
        self.assertIs(progress.added(states, at(.5, gold=999)), states)         # an older copy of the files

    def test_old_records_become_weekly_and_then_go(self):
        states = []
        for n in range(500):
            states = progress.added(states, at(n, gold=n))
        ages = [(states[-1].at - s.at) / DAY for s in states]
        self.assertEqual(sum(a <= 40 for a in ages), 41)
        self.assertLess(len(states), 100)
        self.assertLess(max(ages), 401)

    def test_gains_count_from_the_last_record_before_the_day(self):
        states = [at(0, 20, 50, 100, 1000, Fishing=10), at(3, 21, 0, 90, 2000, Fishing=10, Cooking=1), at(5, 21, 40, 300, 5000, Fishing=30, Cooking=5)]
        gain = progress.gain(states, NOON + 4 * DAY)
        self.assertEqual((gain.gold, gain.played, round(gain.levels, 2), gain.since), (210, 3000, .4, None))
        self.assertEqual(gain.skills, [("Fishing", 10, 30), ("Cooking", 1, 5)])
        gain = progress.gain(states, NOON - DAY)
        self.assertEqual((gain.gold, round(gain.levels, 2), gain.since), (200, .9, NOON))
        self.assertIn(("Cooking", 0, 5), gain.skills)
        self.assertFalse(progress.gain(states, NOON + 9 * DAY).any)
        self.assertIsNone(progress.gain([], NOON))

    def test_level_ups_noted_in_game_reach_further_back(self):
        ups = {18: dict(at=NOON - 9 * DAY), 19: dict(at=NOON - 2 * DAY), 20: dict(at=NOON - DAY), 21: dict(at=NOON + DAY), 17: {}}
        gain = progress.gain([at(0), at(2, 21, 30)], NOON - 5 * DAY, ups)
        self.assertEqual((gain.first_level, gain.levels, gain.exact), (18, 3, False))

    def test_a_damaged_file_costs_only_the_damaged_records(self):
        good = progress.document({"Ada": [at(0, Fishing=3)]})
        self.assertEqual(progress.valid(good), {"Ada": [at(0, Fishing=3)]})
        good["characters"]["Ada"] += [None, {"at": "x"}, dict(at(1)._asdict(), gold=-5), dict(at(1)._asdict(), skills={"Fishing": "3"})]
        good["characters"]["Bram"] = "lost"
        self.assertEqual(progress.valid(good), {"Ada": [at(0, Fishing=3)]})
        self.assertEqual(progress.valid({}), {})


class Page(unittest.TestCase):
    def test_from_the_link_to_another_span(self):
        with realistic.window(self) as ui:
            app, page, panel = ui.app, ui.characters.progress, ui.details.drawer_text
            page.keep()
            path = Path(progressui.path())
            book = page.stored()
            self.assertEqual(len(book), len(app.by_name))
            who = app.who.visible()[0]
            owner = app.who.char_key(who)
            now = book[owner][-1]
            book[owner] = [now._replace(at=int(time.time()) - 20 * DAY, gold=now.gold + 500, played=0, skills={}), now]
            safefile.write_json(path, progress.document(book))
            page.open()
            page.show(30)
            text = panel.get("1.0", "end")
            self.assertIn("-5s 00c", text)
            self.assertIn(who, text)
            self.assertEqual(len([p for p in ui.details.nav["stack"] if p.key == ("progress",)]), 1)
            before = path.read_bytes()
            page.keep()                         # the same saved data, so there is nothing to write
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
