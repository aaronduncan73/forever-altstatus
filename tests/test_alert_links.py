"""Alert destinations and strip redraws, without an account or display."""
import unittest
from unittest.mock import Mock, patch

from forever_app.characters.alerts import Actions, Known, char_alerts, summary_alerts


class Alerts(unittest.TestCase):
    def setUp(self):
        self.training = Mock()
        self.rank = Mock()
        self.hint = Mock(return_value=("nearest trainer", []))
        self.row = dict(level=45, rest_full_seconds=0)
        self.mail = [dict(name="Linen Cloth", left=2)]
        self.bag = {"bags": [{"free": 1}, {"free": 2}]}
        self.skills = {"Tailoring": (75, 75), "Cooking": (150, 150)}

    def alerts(self, name="Ada", train=2):
        with patch("forever_app.quests.voidquest.training", return_value={"now": [1] * train}):
            return char_alerts(name, Known(self.row, self.mail, self.bag, self.skills),
                               Actions(self.hint, self.training, self.rank))

    def test_table_text_and_strip_destinations(self):
        alerts = self.alerts()
        self.assertEqual([row[1] for row in alerts],
                         ["2 to train", "mail 2d 0h", "bags 3 free",
                          "train Cooking", "train Tailoring", "rested full"])
        self.assertEqual(alerts[0][2], "Spells to train now · 2")
        self.assertEqual(alerts[2][2], "only 3 free bag slots")
        self.assertEqual(alerts[1][3], ("mail", "Ada"))
        self.assertEqual(alerts[2][3], ("bags", "Ada"))
        self.assertEqual(alerts[-1][3], ("char", "Ada"))
        self.assertEqual(alerts[0][3][0], "call")
        self.training.assert_not_called()
        alerts[0][3][1]()
        self.training.assert_called_once_with("Ada")

    def test_two_ranks_do_not_share_the_last_profession(self):
        alerts = self.alerts("Bram")
        self.rank.assert_not_called()
        for row, profession in zip(alerts[3:5], ["Cooking", "Tailoring"]):
            self.assertEqual(row[3][0], "call")
            row[3][1]()
            self.rank.assert_called_with("Bram", profession)

    def test_missing_hint_keeps_character_and_profession_for_fallback(self):
        self.hint.return_value = None
        row = self.alerts()[4]
        self.assertIn("(visit a trainer)", row[2])
        row[3][1]()
        self.rank.assert_called_once_with("Ada", "Tailoring")

    def test_urgent_mail_and_full_bags(self):
        self.mail[:] = [dict(name="A letter", left=None), dict(name="Linen Cloth", left=.5)]
        self.bag["bags"] = [{"free": 0}]
        mail, bag = self.alerts("Bram", train=0)[:2]
        self.assertEqual(mail[1:3], ("mail 12h 0m", "1 mail item runs out within 3 days (soonest: Linen Cloth)"))
        self.assertEqual(mail[3], ("mail", "Bram"))
        self.assertEqual(bag[0], "bad")
        self.assertEqual(bag[3], ("bags", "Bram"))

    def test_no_unnecessary_alerts(self):
        self.row["level"] = 60
        self.mail[0]["left"] = 8
        self.bag["bags"] = [{"free": 4}]
        self.skills = {"Cooking": (35, 75)}
        self.assertEqual(self.alerts(train=0), [])

    def test_summary_reuses_destinations_except_its_own_link(self):
        follow = Mock()
        alerts = self.alerts()
        parts = summary_alerts("Ada", alerts, follow)
        for _, _, label, link in alerts[:-1]:
            part = next(p for p in parts if p[0] == label)
            self.assertEqual(part[2][0], "call")
            part[2][1]()
            follow.assert_called_with("Ada", link, summary=True)
        self.assertIn(("rested XP is full (150%)", "warn"), parts)
