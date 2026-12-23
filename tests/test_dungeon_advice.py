"""Dungeon or questing: the verdict, and that every page gives the same one."""
import unittest

from forever_altstatus.quests.dungeonworth import (
    CLOSED, GO, QUESTING, QUESTS, UNKNOWN, WAIT, Case, Prize, Work, about, judge, run_gain)
from tests.realistic import window

LEVELS = 15, 20, 28
ALL_DONE = Work(done=3)


def case(level=22, prizes=(), work=ALL_DONE, **more):
    return Case(level, LEVELS, prizes, 100, work, **more)


class Verdicts(unittest.TestCase):
    def test_a_big_weapon_ranks_above_small_upgrades(self):
        big = judge(case(prizes=(Prize(1, 40, 16, .2),)))
        small = judge(case(prizes=tuple(Prize(i, 6, i, .3) for i in range(1, 5))))
        self.assertEqual((big.kind, small.kind), (GO, GO))
        self.assertLess(big.order, small.order)
        self.assertIn("One is a big weapon upgrade", " ".join(big.reasons))

    def test_nothing_left_there_means_questing(self):
        verdict = judge(case())
        self.assertEqual(verdict.kind, QUESTING)
        self.assertEqual(verdict.reasons, ("Nothing in there beats what they wear.", "Its quests are done."))

    def test_too_hard_is_never_go_now(self):
        prizes = (Prize(1, 90, 16, .9),)
        for level in range(1, 20):
            verdict = judge(case(level, prizes, Work(ready=5, ready_levels=2)))
            self.assertEqual((verdict.kind, verdict.level, verdict.text), (WAIT, 20, "Wait until level 20"))

    def test_quests_alone_can_make_the_trip(self):
        self.assertEqual(judge(case(work=Work(ready=3, ready_levels=.6))).kind, QUESTS)
        after = judge(case(work=Work(first=2, first_levels=.4)))
        self.assertEqual(after.kind, QUESTS)
        self.assertIn("2 quests once an earlier quest is done, worth about 40% of a level.", after.reasons)
        self.assertEqual(judge(case(work=Work(ready=1, ready_levels=.05))).kind, QUESTING)

    def test_wait_for_quests_that_open_later(self):
        verdict = judge(case(work=Work(later=4, later_levels=.9, later_at=25)))
        self.assertEqual((verdict.kind, verdict.short), (WAIT, "At 25"))
        self.assertEqual(judge(case(work=Work(later=4, later_levels=.9, later_at=31))).kind, QUESTING)

    def test_what_is_missing_is_said_not_judged(self):
        verdict = judge(case(prizes=None))
        self.assertEqual((verdict.kind, verdict.missing), (UNKNOWN, ("loot",)))
        self.assertEqual(judge(case(prizes=None, work=Work(ready=3, ready_levels=.6))).kind, QUESTS)
        self.assertEqual(judge(case(work=None)).missing, ("quests",))

    def test_at_the_cap_only_gear_counts(self):
        work = Work(ready=3, ready_levels=.6)
        self.assertEqual(judge(Case(60, (50, 55, 60), (), 100, work)).kind, QUESTING)
        self.assertEqual(judge(Case(60, (50, 55, 60), (Prize(1, 30, 5, .2),), 100, work)).kind, GO)

    def test_the_other_factions_dungeon(self):
        self.assertEqual(judge(case(may_enter=False)).kind, CLOSED)

    def test_a_rare_drop_is_not_called_likely_or_decisive(self):
        verdict = judge(case(prizes=(Prize(1, 40, 16, .01),)))
        self.assertEqual(verdict.kind, QUESTING)
        self.assertEqual(verdict.reasons[0], "1 upgrade, but a rare drop.")

    def test_one_run_brings_the_best_that_turns_up_in_each_slot(self):
        self.assertAlmostEqual(run_gain((Prize(1, 10, 5, .5), Prize(2, 4, 5, .5), Prize(3, 2, 6, 1.0))), 5 + 1 + 2)

    def test_amounts_in_words(self):
        self.assertEqual([about(x) for x in (.02, .43, 1.24)],
                         ["less than a tenth of a level", "about 45% of a level", "about 1.2 levels"])


class InTheWindow(unittest.TestCase):
    def test_the_list_the_overview_and_what_next_agree(self):
        with window(self) as ui:
            app, tab = ui.app, ui.app.dungeons_tab
            tab.index.dungeon_only.set(False)
            ui.notebook.select(tab.dungeon_frame)
            app.root.update()
            who = app.who.picked()
            tab.index.fill_dungeons(True)
            self.assertTrue(tab.index.dungeon_rows)
            table = tab.index.dungeon_tab
            self.assertIn("Fit", table.hidden)
            for iid, entry in tab.index.dungeon_rows.items():
                verdict = tab.advice.of(entry, who)
                self.assertEqual(table.tree.set(iid, "Advice"), verdict.short)
                self.assertIn(verdict.text, "".join(p[0] for p in tab.advice.overview(entry, who)))
            rows = dict((e["name"], v) for e, v in tab.advice.ranked(who))
            said = "".join(p[0] for p in tab.advice.beside_route(who, None))
            for name, verdict in rows.items():
                if name in said:
                    self.assertIn(name + ": " + verdict.text, said)
            tab.index.everyone.set(True)
            tab.index.toggle_everyone()
            self.assertIn("Advice", table.hidden)


if __name__ == "__main__":
    unittest.main()
