"""Invented recordings only. No copies of player traces."""
import unittest

from forever_altstatus.saved import companion
from forever_altstatus.quests import experience, effort
from forever_app.quests import questshare
from forever_app.saved.altdata import _companion_parts
from forever_app.characters import session


def sample():
    row = dict(level=12, map=7, zone="Vale", s=dict(fight=30, still=30, away=60),
               xp=dict(quest=120, kill=60, rest=30), money=dict(loot=10, mail=25, repair=-15))
    return dict(session=dict(rows={"7:12": row}, at=1800000100, start=1800000000),
                quests={1: dict(id=22, seconds=60, level=12, at=1800000000, kills=0.5)})


class Recordings(unittest.TestCase):
    def test_session_summary_excludes_afk_and_bonus(self):
        data = _companion_parts({"v": 2, "chars": {"Ada": {"ledger": sample()}}})
        report = "".join(p[0] for p in session.details(data["ledgers"]["Ada"]["session"]))
        self.assertIn("50% fighting", report)
        self.assertIn("180 XP", report)
        self.assertIn("Vale", report)

    def test_short_visit_does_not_replace_the_last_session(self):
        data, visit = sample(), sample()["session"]
        data["kept"] = data["session"]
        visit.update(start=1800086400)
        visit["rows"]["7:12"].update(s=dict(still=44), xp={})
        data["session"] = visit
        ledger = companion.recordings({"v": 2, "chars": {"Ada": {"ledger": data}}})["ledgers"]["Ada"]
        report = "".join(p[0] for p in session.details(ledger["session"], ledger["visit"]))
        self.assertIn("180 XP", report)
        self.assertRegex(report, r"A short visit since then on \d.* isn't counted here · 0m 44s active")
        del data["kept"]                # older files, and a last session that is long enough
        ledger = companion.recordings({"v": 2, "chars": {"Ada": {"ledger": data}}})["ledgers"]["Ada"]
        report = "".join(p[0] for p in session.details(ledger["session"], ledger["visit"]))
        self.assertIn("0m 44s active", report)
        self.assertNotIn("visit", report)

    def test_brief_activities_and_singular_counts(self):
        row = sample()["session"]["rows"]["7:12"]
        row.update(s=dict(still=800, flight=196, dead=4), kills=1, deaths=1)
        report = "".join(p[0] for p in session.details({"rows": [row]}))
        self.assertIn("<1% dead (0m 04s)", report)
        self.assertIn("20% flying (3m 16s)", report)
        self.assertIn("1 kill · 1 death\n", report)

    def test_old_release_and_invalid_rows(self):
        self.assertEqual(companion.recordings({"v": 1})["ledgers"], {})
        data = sample()
        data["quests"][1]["seconds"] = float("nan")
        data["session"]["rows"]["7:12"]["s"]["away"] = -10
        data["mobs"] = {1: "bad"}
        result = companion.recordings({"v": 3, "chars": {"Ada": {"ledger": data}}})
        self.assertTrue(result["companion_warning"])
        self.assertFalse(result["ledgers"]["Ada"]["quests"])
        self.assertFalse(result["ledgers"]["Ada"]["mobs"])
        self.assertNotIn("away", result["ledgers"]["Ada"]["session"]["rows"][0]["s"])

    def test_pace_precedence_and_private_share(self):
        rows = [dict(id=22, level=12, seconds=n, at=1800000000, complete=True) for n in (60, 120, 300, 600)]
        history = {"Ada": [dict(Timestamp=t, Event="Quest", Quest=q, SubType=e, Level=12)
                           for q in (22, 23) for e, t in (("Accept", 1), ("Complete", 201))]}
        pace = experience.quest_pace(history, lambda q: "Vale", recordings={"Ada": {"quests": rows}})
        self.assertEqual(effort.quest_minutes(pace, 22, "Vale", 30), (1.5, "timed"))
        self.assertEqual(effort.quest_minutes(pace, 23, "Vale"), (200/60, "timed"))
        self.assertEqual(effort.quest_minutes(pace, 24, "Vale", 9), (9, "counted"))
        records = questshare.mine(pace)
        self.assertEqual(len(records[0].times), 4)
        self.assertNotIn("Ada", str(records))
        self.assertEqual(records[0].times[0], (12, 60))

    def test_unverified_handins_cannot_displace_questie_or_be_exported(self):
        history = {str(i): [dict(Timestamp=t, Event="Quest", Quest=22, SubType=e, Level=12)
                            for e, t in (("Accept", 1), ("Complete", 1201))] for i in range(5)}
        ledger = sample()
        row = ledger["quests"][1]
        row["seconds"] = 40
        ledger["quests"].update({2: dict(row, seconds=3, complete=False),
                                 3: dict(row, id=23, complete=1)})
        data = companion.recordings({"v": 2, "chars": {"Ada": {"ledger": ledger}}})
        pace = experience.quest_pace(history, lambda q: "Vale", gap=1500, recordings=data["ledgers"])
        self.assertFalse(pace["measured"])
        self.assertAlmostEqual(effort.quest_minutes(pace, 22, "Vale", 15)[0], 130 / 7)
        records = questshare.mine(pace)
        self.assertEqual(len(records), 1)
        self.assertEqual(set(records[0].times), {(12, 1200)})

    def test_verified_timings_have_a_floor_and_blend_sparse_samples(self):
        ledger = sample()
        row = ledger["quests"][1]
        row.update(seconds=3, complete=True)
        for n in (1, 2):
            ledger["quests"][n] = row.copy()
            data = companion.recordings({"v": 2, "chars": {"Ada": {"ledger": ledger}}})
            pace = experience.quest_pace({}, lambda q: "Vale", recordings=data["ledgers"])
            self.assertEqual(effort.quest_minutes(pace, 22, "Vale"), (0.5, "timed"))
            self.assertEqual(effort.quest_minutes(pace, 22, "Vale", 0), (0.5, "timed"))
            self.assertAlmostEqual(effort.quest_minutes(pace, 22, "Vale", 15)[0], (n * 0.5 + 30) / (n + 2))

    def test_diagnostic_bounds(self):
        data = companion.recordings(dict(v=2, addon="1.21.0", game="1.60",
                                          errors=[dict(job="quests", count=3, message="failure", at=1800000000)]*60))
        self.assertEqual(len(data["diagnostics"][0]["errors"]), 50)
