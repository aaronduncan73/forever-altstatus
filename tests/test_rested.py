"""Slow rested XP is said to be slow, and only when it still builds."""
import unittest

from forever_app.characters.tab_characters import rested, rests_slowly


def row(**changes):
    return dict(dict(rest_pct_est=103.2, rest_full_seconds=1_076_400, rested_logout=False), **changes)


class Rested(unittest.TestCase):
    def test_away_from_an_inn(self):
        self.assertTrue(rests_slowly(row()))
        self.assertEqual(rested(row()), "103% slow")

    def test_not_worth_saying(self):
        for other in (dict(rested_logout=True), dict(online=True), dict(rest_full_seconds=0)):
            with self.subTest(other=other):
                self.assertEqual(rested(row(**other)), "103%")
        self.assertEqual(rested(row(rest_pct_est=None, rest_full_seconds=None)), "-")


if __name__ == "__main__":
    unittest.main()
