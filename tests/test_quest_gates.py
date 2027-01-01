"""Who may take a quest, and what comes first, rule by rule (invented quests)."""
import unittest

from forever_altstatus.quests import eligibility as rules


def quest(**more):
    return {"req": 1, "level": 10, "special": False, "repeatable": False, "starter": [1], "next": None, "until": None, "breadcrumb_for": None, **more}


class Gates(unittest.TestCase):
    def test_one_answer_and_the_first_that_counts(self):
        """Facts before restrictions: done, in the log, not theirs, not in the game, ruled out, too high, not yet."""
        q = quest(req=20, max_level=30, exclusive=[2], breadcrumb_for=3, pre_all=[4, 5])
        for level, done, active, fits, answer in (
                (10, {1}, {1}, False, "done"), (10, {4}, {1}, False, "log"), (40, {2}, (), False, "character"), (31, {2}, (), True, "unavailable"),
                (10, {2}, (), True, "conflict"), (10, (), {2}, True, "conflict"), (10, (), {3}, True, "conflict"), (19, {4, 5}, (), True, "level"),
                (20, {4}, (), True, "locked"), (20, {4, 5}, (), True, "open"), (30, {4, 5}, (), True, "open"), (0, {4, 5}, (), True, "open"),
                (20, {3, 4, 5}, (), True, "locked")):
            with self.subTest(answer, level=level, done=done, active=active):
                self.assertEqual(rules.status(1, q, level, set(done), set(active), fits=fits), answer)
        self.assertEqual(rules.status(1, quest(gate=False), 20, set()), "unavailable")
        self.assertEqual(rules.status(1, quest(gate="Honored with the Argent Dawn"), 20, set()), "locked")

    def test_what_must_be_done_before(self):
        for q, done, met in ((quest(pre_all=[4, 5]), {4}, False), (quest(pre_all=[4, 5]), {4, 5}, True), (quest(pre_any=[4, 5]), {5}, True),
                             (quest(pre_any=[4, 5]), {6}, False), (quest(parent=4), set(), False), (quest(parent=4, start_with=5), {4}, False),
                             (quest(parent=4, start_with=5), {4, 5}, True), (quest(), set(), True)):
            with self.subTest(q=q, done=done):
                self.assertIs(rules.prerequisites_met(q, done), met)
        for q in quest(until=7), quest(breadcrumb_for=7), quest(exclusive=[7]):
            self.assertEqual([rules.ready(q, done) for done in ({7}, {8})], [False, True])

    def test_two_that_shut_each_other_out(self):
        records = {1: quest(exclusive=[2]), 2: quest(), 3: quest(breadcrumb_for=2), 4: quest()}
        self.assertEqual([rules.conflict(records, a, b) for a, b in ((1, 2), (2, 1), (3, 2), (2, 3), (1, 3), (2, 4))], [True, True, True, True, False, False])

    def test_who_it_is_for(self):
        q = quest(races=0b01, classes=0b10)
        self.assertEqual([rules.matches(q, *who) for who in ((0b10, 0b01), (0b01, 0b01), (0b10, 0b10), (0, 0))], [True, False, False, True])


class Chains(unittest.TestCase):
    def test_a_side_step_that_is_past(self):
        """A quest that only leads to another, or one of several ways: skipped once the other one is taken, and not only when done."""
        for state, kind, done, active, answer in (
                ("open", "lead", {9}, (), "skipped"), ("open", "lead", (), {9}, "skipped"), ("open", "lead", (), (), "open"), ("open", "step", {9}, (), "open"),
                ("open", "any", {8}, (), "skipped"), ("open", "lead", {8}, (), "skipped"), ("open", "step", {8}, (), "open"), ("open", "any", (), {8}, "open"),
                ("open", "any", {9}, (), "open"), ("done", "any", {8}, (), "done"), ("log", "lead", {9}, (), "log"), ("conflict", "step", (), (), "skipped"),
                ("unavailable", "step", (), (), "locked"), ("character", "step", (), (), "locked"), ("level", "step", (), (), "level")):
            with self.subTest(state=state, kind=kind, done=done, active=active):
                self.assertEqual(rules.chain_state(state, kind, 9, [7, 8], set(done), set(active)), answer)

    def test_the_shortest_way_counts(self):
        records = {1: quest(pre_any=[2, 3]), 2: quest(pre_all=[4, 5]), 3: quest(pre_all=[6]), 4: quest(), 5: quest(), 6: quest(), 7: quest(pre_all=[1, 6])}
        self.assertEqual(rules.steps_before(records, 1, set(), lambda i: True), 2)
        self.assertEqual(rules.steps_before(records, 1, set(), lambda i: i != 3), 3)        # the other side's way
        self.assertEqual(rules.steps_before(records, 1, {2}, lambda i: True), 0)
        self.assertEqual(rules.steps_before(records, 7, set(), lambda i: True), 3)          # one of them is needed twice

    def test_why_not_yet(self):
        records = {2: quest(name="Two"), 3: quest(name="Three"), 4: quest(name="Four")}

        def why(level=10, done=(), active=(), fits=lambda i: True, **more):
            return rules.reasons(quest(**more), level, set(done), set(active), records, fits)
        self.assertEqual(why(req=11), [("level 11", None)])
        self.assertEqual(why(req=10), [])
        self.assertEqual(why(pre_all=[2, 3, 99], done=[3]), [("Two", 2), ("quest 99", 99)])
        self.assertEqual(why(pre_any=[2, 3]), [("Two", 2)])
        self.assertEqual(why(pre_any=[2, 3], active=[3]), [("Three", 3)])                   # the one they are on
        self.assertEqual(why(pre_any=[2, 3], fits=lambda i: i == 3), [("Three", 3)])
        self.assertEqual(why(pre_any=[2, 3], done=[2]), [])
        self.assertEqual(why(pre_any=[2, 3], fits=lambda i: False), [])                     # nothing they can do about it
        self.assertEqual(why(gate="Exalted", parent=4), [("Exalted", None), ("Four", 4)])


class Reach(unittest.TestCase):
    def reach(self, level=10, above=3, done=(), active=(), fits=lambda i: True, **quests):
        records = {int(name[1:]): q for name, q in quests.items()}
        todo, counted = rules.reachable(records, fits, level, set(done), set(active), above)
        self.assertLessEqual(counted, set(todo))
        return sorted(counted)

    def test_up_to_a_few_levels_higher(self):
        self.assertEqual(self.reach(q1=quest(level=13), q2=quest(level=14), q3=quest(req=13), q4=quest(req=14)), [1, 3])

    def test_a_whole_chain_and_nothing_behind_a_closed_door(self):
        chain = {"q3": quest(pre_all=[2]), "q2": quest(pre_all=[1]), "q1": quest(), "q4": quest(pre_all=[5]), "q5": quest(gate="Exalted")}
        self.assertEqual(self.reach(**chain), [1, 2, 3])
        self.assertEqual(self.reach(**chain, fits=lambda i: i != 2), [1])
        self.assertEqual(self.reach(**chain, done=[1]), [2, 3])

    def test_what_never_counts(self):
        never = [quest(special=True), quest(repeatable=True), quest(starter=[]), quest(next=9), quest(until=9), quest(breadcrumb_for=9), quest(exclusive=[9]),
                 quest(max_level=9), quest(gate=False)]
        self.assertEqual(self.reach(done=[9], **{f"q{n}": q for n, q in enumerate(never, 1)}), [])
        self.assertEqual(self.reach(active=[9], q1=quest(breadcrumb_for=9), q2=quest(exclusive=[9]), q3=quest(until=9)), [3])
        self.assertEqual(self.reach(q1=quest(exclusive=[2]), q2=quest(exclusive=[1])), [1, 2])        # either of them, so both can be reached


class WhateverIsDone(unittest.TestCase):
    def test_it_agrees_with_the_full_answer(self):
        """A route asks the short way for every quest. Each change is tried with each level and each state of the other quest (2)."""
        changes = [{}, {"gate": False}, {"gate": ("Needs Fishing",)}, {"req": 12}, {"max_level": 9}, {"pre_all": [2]}, {"pre_any": [2]},
                   {"parent": 2}, {"start_with": 2}, {"exclusive": [2]}, {"until": 2}, {"breadcrumb_for": 2}]
        settled = 0
        for change in changes:
            for level in (8, 10, 12):
                short = rules.whatever_is_done(change, level)
                settled += short is not None
                for done, active in ((set(), set()), ({2}, set()), (set(), {2})):
                    full = rules.status(1, change, level, done, active) == "open"
                    with self.subTest(change=change, level=level, done=done, active=active):
                        self.assertIn(short, (None, full))
        self.assertEqual(settled, 15)                # the first five, at three levels: nothing else is needed for those


if __name__ == "__main__":
    unittest.main()
