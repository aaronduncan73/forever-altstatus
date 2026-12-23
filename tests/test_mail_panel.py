"""Mailbox snapshots use the same synthetic Ada and Bram as the sample saves."""
import unittest
from pathlib import Path

import altdata
from forever_altstatus.saved import mail as mail_rules


SAMPLE = Path(__file__).parent / "sample-sv"


class TestMailPanel(unittest.TestCase):
    def setUp(self):
        self.bags = altdata.collect_bags(SAMPLE)["Ada"]
        self.mail = altdata.collect_mail(SAMPLE)
        self.cash, self.cloth = self.mail["Ada"]
        self.slots = self.bags["mail_slots"]

    def test_an_unseen_mailbox_is_different_from_an_empty_one(self):
        self.assertIsNone(mail_rules.mail_cells(None, None))
        self.assertEqual(mail_rules.mail_cells(self.mail["Bram"], None), [])
        self.assertEqual(mail_rules.mail_cells(None, []), [])

    def test_sample_stacks_merge_once_and_cash_stays_separate(self):
        cells = mail_rules.mail_cells(self.mail["Ada"], self.slots)
        self.assertEqual([cell["id"] for cell in cells], [None, 2589])
        self.assertEqual(cells[0]["money"], 1500)
        self.assertEqual(cells[1]["sender"], "Bram")
        self.assertEqual(cells[1]["count"], 20)
        self.assertIs(cells[1]["bound"], False)

    def test_equal_attachments_take_one_letter_each_and_keep_earliest_first(self):
        first = dict(self.cloth, returned=True, left=1)
        last = dict(self.cloth, left=5)
        slots = [None, self.slots[0], dict(self.slots[0], quality=3, bound=True)]
        cells = mail_rules.mail_cells([last, first, self.cash], slots)
        self.assertEqual([c["left"] for c in cells], [1, self.cash["left"], 5])
        self.assertTrue(cells[0]["returned"])
        self.assertTrue(cells[0]["bound"])
        self.assertEqual(cells[0]["quality"], 3)
        self.assertFalse(cells[-1]["returned"])
        self.assertNotIn("id", self.cloth)
        self.assertNotIn("left", slots[-1])

    def test_changed_stack_does_not_borrow_a_deadline_or_add_a_second_value(self):
        slots = [dict(self.slots[0], count=7)]
        cells = mail_rules.mail_cells(self.mail["Ada"], slots)
        self.assertEqual([s["id"] for s in cells], [None, 2589])
        self.assertIsNone(cells[1]["left"])
        self.assertEqual(mail_rules.inventory_worth(None, cells, {2589: 10}), 70)

    def test_seen_empty_attachments_still_keep_cash_and_text(self):
        text = dict(self.cash, money=0, name="Hello", left=6)
        cells = mail_rules.mail_cells(self.mail["Ada"] + [text], [])
        self.assertEqual([c["name"] for c in cells], [self.cash["name"], "Hello"])
        self.assertEqual(mail_rules.inventory_worth(None, cells, {None: 999}), 0)

    def test_datastore_only_and_syndicator_only(self):
        cells = mail_rules.mail_cells(self.mail["Ada"], None)
        self.assertIsNone(cells[1]["bound"])
        self.assertEqual(mail_rules.inventory_worth(None, cells, {2589: 2}), 40)
        cells = mail_rules.mail_cells(None, self.slots)
        self.assertEqual(cells[0]["count"], 20)
        self.assertIsNone(cells[0]["left"])
        self.assertEqual(cells[0]["sender"], "")

    def test_auction_value_combines_all_three_places_without_cash(self):
        bag = dict(self.bags, bank_slots=[[None, dict(self.slots[0], count=4)]])
        cells = mail_rules.mail_cells(self.mail["Ada"], self.slots)
        self.assertEqual(mail_rules.inventory_worth(bag, cells, {2589: 25}), (8 + 4 + 20) * 25)
        self.assertEqual(mail_rules.inventory_worth(bag, cells, {}), 0)
        self.assertEqual(mail_rules.inventory_worth(None, None, {}), 0)

    def test_cash_survives_a_removed_attachment(self):
        cells = mail_rules.mail_cells([dict(self.cloth, money=1200)], [])
        self.assertEqual(len(cells), 1)
        self.assertIsNone(cells[0]["id"])
        self.assertEqual(cells[0]["money"], 1200)
        self.assertEqual(mail_rules.inventory_worth(None, cells, {2589: 25}), 0)

    def test_quality_from_both_link_formats(self):
        self.assertEqual(mail_rules.link_quality("|cnIQ3:|Hitem:6472"), 3)
        self.assertEqual(mail_rules.link_quality("|cff1eff00|Hitem:774"), 2)
        self.assertEqual(mail_rules.link_quality(""), 1)
        cells = mail_rules.mail_cells([dict(self.cloth, quality=2)], self.slots)
        self.assertEqual(cells[0]["quality"], 2)

    def test_time_is_an_estimate_in_whole_hours(self):
        for days, expected in [(None, "Unknown"), (-1, "Expired?"), (0, "Expired?"),
                               (0.01, "<1h"), (0.5, "12h"), (3 + 4/24, "3d 4h")]:
            with self.subTest(days=days):
                self.assertEqual(mail_rules.mail_time(days), expected)
