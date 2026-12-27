"""Mailbox snapshots use the same synthetic Ada and Bram as the sample saves."""
import unittest
from pathlib import Path

from forever_app.saved import altdata
from forever_altstatus.saved import mail as mail_rules
from tests import realistic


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
        self.assertIsNone(slots[-1]["left"])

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


def letter(item, left, count=1, sender="Bram", returned=False, read=True, money=0):
    return {"item_id": item, "name": "Thing %s" % item, "count": count, "left": left, "sender": sender, "returned": returned,
            "money": money, "quality": 1, "read": read}


def attached(item, left=None, count=1):
    return {"id": item, "name": "Thing %d" % item, "count": count, "left": left, "quality": 1, "bound": False, "link": None}


class Newest(unittest.TestCase):
    """Two addons read the mailbox, and not always at the same time."""

    def boxes(self, letters, stacks, bags=(), **more):
        entry = {"mail_slots": stacks, "bag_slots": [[attached(i) for i in bags]], "bank_slots": None}
        return [(c["id"], c["left"]) for c in mail_rules.mailboxes({"Ada": letters}, {"Ada": entry}, **more)["Ada"]]

    def test_the_deadline_comes_with_the_attachment(self):
        self.assertEqual(self.boxes([], [attached(1, 4.5)]), [(1, 4.5)])
        cell, other = mail_rules.mail_cells([letter(1, 2, sender="Cora"), letter(1, 9, sender="Dora")],
                                            [attached(1, 9.001), attached(1, 2.001)])
        self.assertEqual([(c["left"], c["sender"]) for c in (cell, other)], [(2.001, "Cora"), (9.001, "Dora")])

    def test_what_was_taken_out_since_is_not_there(self):
        read, sent = [letter(1, 20), letter(2, 20)], letter(3, 30, read=False)
        self.assertEqual(self.boxes([*read, sent], [attached(2, 20), attached(3, 30)]), [(2, 20), (3, 30)])
        self.assertEqual(self.boxes([*read, sent], [attached(3, 30)], bags=[1]), [(3, 30)])

    def test_a_mailbox_the_other_addon_never_opened(self):
        """Syndicator starts everyone with an empty mailbox, and adds what your others send there."""
        read, sent = [letter(1, 20), letter(2, 20)], letter(3, 30, read=False)
        self.assertEqual(self.boxes(read, []), [(1, 20), (2, 20)])
        self.assertEqual(self.boxes([*read, sent], [attached(3, 30)]), [(1, 20), (2, 20), (3, 30)])
        self.assertEqual(self.boxes([], []), [])

    def test_an_addon_that_was_switched_off(self):
        self.assertEqual(self.boxes([letter(1, 20)], [attached(2, 3)], stale={"Ada"}), [(1, 20)])


class RanOut(unittest.TestCase):
    """A letter waits 30 days. Then its sender has 30 days to take it back."""

    def settle(self, read_at=None, **boxes):
        there, out = mail_rules.settled({who: [dict(c, id=c["item_id"]) for c in cells] for who, cells in boxes.items()},
                                        read_at or {}, realistic.NOW)
        return ({who: [(c["id"], c["left"], c["returned"]) for c in cells] for who, cells in there.items()},
                {who: [c["went"] for c in cells] for who, cells in out.items()})

    def test_back_to_one_of_your_own(self):
        there, out = self.settle(Ada=[letter(1, -2), letter(2, .04)], Bram=[letter(3, 5)])
        self.assertEqual(there, {"Ada": [(2, .04, False)], "Bram": [(3, 5, False), (1, 28, True)]})
        self.assertEqual(out, {"Ada": ["back to Bram"]})

    def test_their_mailbox_was_opened_since(self):
        there, _out = self.settle({"Bram": realistic.NOW - 86400}, Ada=[letter(1, -2), letter(2, -.5)], Bram=[])
        self.assertEqual(there["Bram"], [(2, 29.5, True)])          # the first was in the mailbox when it was read

    def test_gone_for_good(self):
        there, out = self.settle(Bram=[], Ada=[
            letter(1, -1, returned=True), letter(2, -31), letter(3, -1, sender="Stormwind Auction House"),
            letter(4, -1, sender="Zed"), letter(5, -1, sender="")])
        self.assertEqual(there, {"Ada": [], "Bram": []})
        self.assertEqual(out["Ada"], ["gone", "gone", "gone", "back to Zed", "back to its sender"])

    def test_a_letter_with_only_words_is_no_loss(self):
        self.assertEqual(self.settle(Ada=[letter(None, -1)]), ({"Ada": []}, {}))


class EveryPage(unittest.TestCase):
    def test_they_all_say_the_same(self):
        """One letter is left, one ran out, and one more came back for its sender."""
        heron, cloth = 900007, 2589

        def page():
            return ui.app.panel.drawer_text.get("1.0", "end")
        with realistic.window(self) as ui:
            app = ui.app
            data = dict(app.loaded)
            boxes = {"Ada": [dict(attached(heron, .04, 20), sender="Bram", returned=False, money=0),
                             dict(attached(cloth, -60, 5), name="Linen Cloth", sender="Zed", returned=False, money=0)],
                     "Bram": [], "Cora": [dict(attached(cloth, -2, 7), sender="Bram", returned=False, money=0)], "Dora": []}
            data["mail"], data["mail_gone"] = mail_rules.settled(boxes, {}, realistic.NOW)
            app.publish(app.prepare(data))
            ui.characters.fill_characters()
            self.assertEqual({w: len(app.mail[w]) for w in boxes}, {"Ada": 1, "Bram": 1, "Cora": 0, "Dora": 0})
            urgent = [t for t in ui.characters.todo.tasks if t.kind == "mail"]
            self.assertEqual([(t.who, t.what) for t in urgent], [("Ada", "Collect 1 mail item: it runs out in 57m")])
            ui.characters.open_character("Ada")
            self.assertIn("Mail (1)", page())
            self.assertRegex(page(), r"Linen Cloth x5 +went back to Zed")
            app.routes.errands.trips["Ada"] = [], [], None, {}
            app.routes.errands.open("Ada")
            self.assertIn("Collect 1 mail item", page())
            ui.notebook.select(ui.bags.bag_frame)
            app.root.update()
            words = [ui.bags.inv_canvas.itemcget(i, "text") for i in ui.bags.inv_canvas.find_all()
                     if ui.bags.inv_canvas.type(i) == "text"]
            self.assertIn("Mail \N{MIDDLE DOT} 1 letter", words)
            self.assertTrue(any("Linen Cloth x5 went back to Zed" in w for w in words), words)

