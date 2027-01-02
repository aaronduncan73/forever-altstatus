"""Recorded dungeon runs, from the saved record to XP an hour. All of them are invented."""
import unittest

from forever_altstatus.quests import dungeonruns
from forever_altstatus.saved import companion

LAST = {642}                    # the dungeon's last boss


def sample(**changes):
    """50 minutes, five of them away: 18,000 XP from kills with 3,000 rested in it, and 4,500 from quests."""
    return dict(map=36, name="The Sunken Pantry", difficulty=1, start=1800000000, at=1800003000, outside=40, bosses={1: 644, 2: 642}, parts=[
        dict(level=18, party={1: 17, 2: 18, 3: 18, 4: 20}, s=dict(fight=1500, way=600, still=500, dead=100, away=300),
             xp=dict(kill=18000, quest=4500, rest=3000, group=900), kills=96, deaths=1, mobs={18: dict(n=40, xp=7200)})], **changes)


def read(*rows):
    data = companion.recordings({"v": 2, "chars": {"Ada": {"ledger": {"runs": dict(enumerate(rows, 1))}}}})
    return [dungeonruns.run(row) for row in data["ledgers"]["Ada"]["runs"]]


class DungeonRuns(unittest.TestCase):
    def test_the_agreed_example(self):
        runs = read(sample())
        pace = dungeonruns.pace(runs)
        self.assertEqual((runs[0].active, runs[0].xp, runs[0].deaths, runs[0].outside), (2700, 22500, 1, 40))
        self.assertEqual((pace.kills_hour, pace.all_hour, pace.minutes), (24000, 30000, 45))
        self.assertAlmostEqual(pace.rested, 1 / 6)
        self.assertFalse(pace.enough)
        self.assertTrue(dungeonruns.pace(runs * 2).enough)

    def test_all_xp_by_all_time(self):
        long = sample()
        long["parts"][0].update(s=dict(fight=5400), xp=dict(kill=18000), deaths=0)
        pace = dungeonruns.pace(read(sample(), long))
        self.assertAlmostEqual(pace.kills_hour, 3600 * 36000 / 8100)
        self.assertEqual((pace.minutes, pace.deaths), (67.5, 1))

    def test_a_new_level_splits_a_run_and_nothing_else(self):
        row = sample()
        row["parts"].append(dict(row["parts"][0], level=19, party=[17, 18, 0, 24]))
        run, = read(row)
        self.assertEqual((run.levels, run.active, run.kill, run.party[0]), ((18, 19), 5400, 36000, 24))
        self.assertTrue(run.carried)
        self.assertFalse(run.known)

    def test_only_whole_runs_at_a_similar_level_compare(self):
        other, early, unseen = sample(), sample(), sample(partial=True)
        other["map"], early["bosses"] = 43, [644]
        runs = read(sample(), other, early, unseen)
        self.assertEqual(len(runs), 4)                   # each is still there to look at
        self.assertEqual(dungeonruns.comparable(runs, 36, 20, LAST), runs[:1])
        self.assertEqual(dungeonruns.comparable(runs, 36, 18, LAST, 1), runs[:1])
        for asked in ((36, 21, LAST), (36, 18, LAST, 2), (36, 18, set())):
            self.assertFalse(dungeonruns.comparable(runs, *asked))

    def test_a_fight_that_was_won_counts_by_its_name(self):
        row = sample(encounters={1: dict(id=2741, name="The Pastry Chef"), 2: dict(id=2742)})
        row["bosses"] = {}
        run, = read(row)
        self.assertEqual(run.bosses, {"The Pastry Chef"})
        self.assertTrue(run.whole({642, "The Pastry Chef"}))
        self.assertFalse(run.whole(LAST))

    def test_the_moment_before_the_difficulty_was_known_is_no_run(self):
        moment = sample()
        moment.update(difficulty=0, bosses={}, parts=[dict(moment["parts"][0], s=dict(still=0.95), xp={}, kills=0, deaths=0, mobs={})])
        self.assertEqual(len(read(moment, sample())), 1)
        short = dict(moment, parts=[dict(moment["parts"][0], s=dict(still=12))])
        self.assertEqual(len(read(short)), 1)

    def test_no_time_gives_no_rate(self):
        away = sample()
        away["parts"][0]["s"] = dict(away=300)
        self.assertIsNone(dungeonruns.pace(read(away)))
        self.assertIsNone(dungeonruns.pace([]))

    def test_damaged_rows(self):
        bad = sample()
        bad["parts"][0].update(party="none", mobs=[1], s=dict(fight=-5, way=60), xp=dict(kill=float("nan")))
        run, = read(bad, dict(sample(), parts=[]), dict(sample(), map="x"), dict(sample(), start=None), 7)
        self.assertEqual((run.active, run.xp, run.party), (60, 0, ()))
        self.assertEqual(companion.recordings({"v": 2, "chars": {"Ada": {"ledger": {}}}})["ledgers"]["Ada"]["runs"], [])


if __name__ == "__main__":
    unittest.main()
